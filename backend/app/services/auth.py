import hashlib
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..database import get_db
from ..models import AdminSession, AdminUser

security = HTTPBearer(auto_error=False)

SESSION_COOKIE = "fossert_session"
PBKDF2_ITERATIONS = 600_000
# Hashes stored before the iteration count was recorded used this value.
LEGACY_PBKDF2_ITERATIONS = 100_000


def hash_password(password: str, salt: str | None = None, iterations: int | None = None) -> tuple[str, str]:
    """Derives a salted PBKDF2-HMAC-SHA256 password hash."""
    salt = salt or secrets.token_hex(16)
    pw_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations or PBKDF2_ITERATIONS,
    ).hex()
    return pw_hash, salt


def verify_password(password: str, password_hash: str, salt: str, iterations: int | None = None) -> bool:
    """Verifies a password against the stored salt and hash."""
    expected_hash, _ = hash_password(password, salt, iterations)
    return secrets.compare_digest(expected_hash, password_hash)


def token_digest(token: str) -> str:
    """Sessions are stored by digest so a database leak does not expose usable tokens."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class RateLimiter:
    """Counts recent failures per key and blocks a key that reaches the limit."""

    # shortcut: kept in process memory, so it resets on restart and is not shared
    # between instances; move it to MongoDB before running more than one instance.
    def __init__(self, limit: int, window_seconds: float, max_keys: int = 10_000):
        self.limit = limit
        self.window = window_seconds
        self.max_keys = max_keys
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque[float]:
        hits = self._hits.get(key)
        if hits is None:
            return deque()
        while hits and now - hits[0] >= self.window:
            hits.popleft()
        if not hits:
            del self._hits[key]
        return hits

    def blocked(self, key: str) -> bool:
        with self._lock:
            return len(self._recent(key, time.monotonic())) >= self.limit

    def record(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            hits = self._recent(key, now)
            if key not in self._hits:
                if len(self._hits) >= self.max_keys:
                    del self._hits[next(iter(self._hits))]
                self._hits[key] = hits
            hits.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


# Failed logins per client address. Successful logins are not counted, so an
# admin is only held back by failures coming from the same address.
login_limiter = RateLimiter(limit=10, window_seconds=15 * 60)


def client_address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def create_admin_session(db: Any, user: AdminUser, duration_hours: int = 72) -> tuple[str, datetime]:
    """Creates a new durable admin session and returns its token."""
    token = secrets.token_urlsafe(48)
    expires = datetime.now(timezone.utc) + timedelta(hours=duration_hours)
    session_obj = AdminSession(token=token_digest(token), user_id=user.id, expires_at=expires)
    db.admin_sessions.insert_one(session_obj.to_doc())
    return token, expires


def revoke_admin_session(db: Any, token: str) -> bool:
    """Revokes an existing admin session token."""
    res = db.admin_sessions.delete_one({"_id": token_digest(token)})
    return bool(res.deleted_count > 0)


def session_token(request: Request, credentials: HTTPAuthorizationCredentials | None) -> str | None:
    if credentials and credentials.credentials:
        return credentials.credentials.strip()
    return request.cookies.get(SESSION_COOKIE) or None


def get_current_admin(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Security(security),
    db: Any = Depends(get_db),
) -> AdminUser:
    """Dependency that enforces superuser authentication via the session cookie or a Bearer token."""
    token = session_token(request, credentials)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")
    now = datetime.now(timezone.utc)
    session_doc = db.admin_sessions.find_one({"_id": token_digest(token)})
    if not session_doc:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    session = AdminSession.from_doc(session_doc)
    exp = session.expires_at
    if exp:
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < now:
            raise HTTPException(status_code=401, detail="Invalid or expired session")
    user_doc = db.admin_users.find_one({"_id": session.user_id})
    if not user_doc:
        raise HTTPException(status_code=401, detail="User not found")
    return AdminUser.from_doc(user_doc)

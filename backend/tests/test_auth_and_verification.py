from datetime import datetime, timezone
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import get_settings
from app.database import SessionLocal
from app.main import app
from app.models import Batch, Participant
from app.services.codes import generate_certificate_code
from app.services.fonts import resolve_font_path
from app.services.rendering import render_certificate

client = TestClient(app)


def test_login_and_auth_flow(real_auth):
    settings = get_settings()
    browser = TestClient(app)

    bad_login = browser.post("/api/auth/login", json={"username": "admin", "password": "wrongpassword"})
    assert bad_login.status_code == 401

    login_resp = browser.post("/api/auth/login", json={
        "username": settings.superuser_username,
        "password": settings.superuser_password,
    })
    assert login_resp.status_code == 200
    data = login_resp.json()
    assert data["username"] == settings.superuser_username
    token = data["token"]

    # The browser session lives in an HttpOnly, same-site cookie.
    set_cookie = login_resp.headers["set-cookie"].lower()
    assert set_cookie.startswith("fossert_session=")
    assert "httponly" in set_cookie
    assert "samesite=strict" in set_cookie
    assert browser.get("/api/auth/me").json() == {"authenticated": True, "username": settings.superuser_username}
    assert browser.get("/api/batches").status_code == 200

    # API clients may send the same token as a Bearer header.
    api_client = TestClient(app)
    me_resp = api_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200

    # Tokens in the query string are not accepted, and anonymous requests are rejected.
    assert api_client.get(f"/api/auth/me?token={token}").status_code == 401
    assert api_client.get("/api/auth/me").status_code == 401
    assert api_client.get("/api/batches").status_code == 401
    assert api_client.get("/api/smtp/status").status_code == 401

    # Only a digest of the token is stored.
    with SessionLocal() as db:
        stored = list(db.admin_sessions.find())
    assert len(stored) == 1
    assert token not in str(stored[0])

    logout_resp = browser.post("/api/auth/logout")
    assert logout_resp.status_code == 200
    assert browser.get("/api/auth/me").status_code == 401
    assert api_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_failed_logins_are_rate_limited_per_address(real_auth):
    settings = get_settings()
    good = {"username": settings.superuser_username, "password": settings.superuser_password}
    attacker = TestClient(app, client=("203.0.113.9", 50000))

    # Successful logins never use up the allowance.
    assert [attacker.post("/api/auth/login", json=good).status_code for _ in range(12)] == [200] * 12

    statuses = [
        attacker.post("/api/auth/login", json={"username": "admin", "password": f"wrong-{i}"}).status_code
        for i in range(11)
    ]
    assert statuses[:10] == [401] * 10
    assert statuses[10] == 429
    assert attacker.post("/api/auth/login", json=good).status_code == 429

    # Another address is unaffected.
    assert TestClient(app, client=("198.51.100.7", 50000)).post("/api/auth/login", json=good).status_code == 200


def test_ipv6_logins_are_limited_by_prefix(real_auth):
    wrong = {"username": "admin", "password": "wrong-password"}
    for i in range(10):
        assert TestClient(app, client=(f"2001:db8:0:1::{i + 1:x}", 50000)).post("/api/auth/login", json=wrong).status_code == 401
    assert TestClient(app, client=("2001:db8:0:1::ffff", 50000)).post("/api/auth/login", json=wrong).status_code == 429
    assert TestClient(app, client=("2001:db8:0:2::1", 50000)).post("/api/auth/login", json=wrong).status_code == 401


def test_rate_limiter_memory_is_bounded_without_forgetting_blocks():
    from app.services.auth import RateLimiter

    limiter = RateLimiter(limit=2, window_seconds=60, max_keys=3)
    for key in ("a", "b", "c", "d"):
        assert limiter.acquire(key)
    assert len(limiter._hits) == 3
    assert "a" not in limiter._hits

    full = RateLimiter(limit=1, window_seconds=60, max_keys=2)
    assert full.acquire("x") and full.acquire("y")
    assert not full.acquire("z")
    assert not full.acquire("x")
    full.release("y")
    assert full.acquire("z")


def test_legacy_password_hash_still_logs_in_and_is_upgraded(real_auth):
    from app.database import ensure_default_admin
    from app.services import auth

    settings = get_settings()
    legacy_hash, salt = auth.hash_password(settings.superuser_password, iterations=auth.LEGACY_PBKDF2_ITERATIONS)
    with SessionLocal() as db:
        db.admin_users.update_one(
            {"username": settings.superuser_username},
            {"$set": {"password_hash": legacy_hash, "salt": salt}, "$unset": {"iterations": ""}},
        )
    login_resp = TestClient(app).post("/api/auth/login", json={
        "username": settings.superuser_username,
        "password": settings.superuser_password,
    })
    assert login_resp.status_code == 200

    with SessionLocal() as db:
        ensure_default_admin(db)
        upgraded = db.admin_users.find_one({"username": settings.superuser_username})
    assert upgraded["iterations"] == auth.PBKDF2_ITERATIONS
    assert upgraded["password_hash"] != legacy_hash


def test_cross_origin_writes_are_rejected_and_responses_carry_security_headers(clean_database):
    browser = TestClient(app)
    foreign = browser.post("/api/batches", json={"name": "From elsewhere"}, headers={"Origin": "https://evil.example"})
    assert foreign.status_code == 403

    same_site = browser.post(
        "/api/batches", json={"name": "From the app"}, headers={"Origin": get_settings().frontend_origin}
    )
    assert same_site.status_code == 200
    assert same_site.headers["x-content-type-options"] == "nosniff"
    assert same_site.headers["x-frame-options"] == "DENY"
    assert same_site.headers["referrer-policy"] == "no-referrer"


def test_public_certificate_verification_and_download(real_auth, tmp_path):
    settings = get_settings()

    # Non-existent code returns 404
    missing = client.get("/api/verify/FOSS-NOT-FOUND")
    assert missing.status_code == 404

    # Seed a batch and participant with generated certificate
    code = generate_certificate_code()
    template_path = tmp_path / "cert_template.png"
    Image.new("RGB", (800, 600), "white").save(template_path)

    render_result = render_certificate(
        template_path=template_path,
        font_path=resolve_font_path(None),
        output_dir=tmp_path,
        participant_id="part-123",
        name="Nipun Pramoditha",
        region={"x": 0.1, "y": 0.4, "w": 0.8, "h": 0.15, "font_size": 36, "min_font_size": 18, "alignment": "center"},
        certificate_code=code,
    )

    with SessionLocal() as db:
        batch = Batch(name="SLIIT FOSS Hackathon 2026", name_normalized="sliit foss hackathon 2026")
        db.add(batch)
        db.flush()

        participant = Participant(
            batch_id=batch.id,
            row_number=1,
            name="Nipun Pramoditha",
            email="nipun@example.com",
            normalized_email="nipun@example.com",
            canonical_email="nipun@example.com",
            is_valid=True,
            is_current_import=True,
            certificate_code=code,
            certificate_path=str(render_result.pdf_path),
            preview_path=str(render_result.preview_path),
            filename=render_result.filename,
            idempotency_key="cert-test-key-1",
        )
        db.add(participant)
        db.commit()

    # Public verification endpoint works without token
    resp = client.get(f"/api/verify/{code}")
    assert resp.status_code == 200
    info = resp.json()
    assert info["found"] is True
    assert info["certificate_code"] == code
    assert info["recipient_name"] == "Nipun Pramoditha"
    assert info["workshop_name"] == "SLIIT FOSS Hackathon 2026"
    assert info["issuer"] == "SLIIT FOSS Community"
    assert info["verified"] is True
    assert info["has_pdf"] is True
    assert info["has_preview"] is True

    # Case insensitivity test
    resp_lower = client.get(f"/api/verify/{code.lower()}")
    assert resp_lower.status_code == 200
    assert resp_lower.json()["certificate_code"] == code

    # Public preview image endpoint works without token
    preview_resp = client.get(f"/api/verify/{code}/preview")
    assert preview_resp.status_code == 200
    assert preview_resp.headers["content-type"] == "image/png"
    assert len(preview_resp.content) > 0

    # Public download PDF endpoint works without token
    download_resp = client.get(f"/api/verify/{code}/download")
    assert download_resp.status_code == 200
    assert download_resp.headers["content-type"] == "application/pdf"
    assert len(download_resp.content) > 0


def test_revoke_and_reactivate_certificate(real_auth, tmp_path):
    settings = get_settings()

    # 1. Login as admin
    login_resp = client.post("/api/auth/login", json={
        "username": settings.superuser_username,
        "password": settings.superuser_password,
    })
    assert login_resp.status_code == 200
    token = login_resp.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Seed batch and participant
    code = generate_certificate_code()
    template_path = tmp_path / "cert_template_revoke.png"
    Image.new("RGB", (800, 600), "white").save(template_path)
    render_result = render_certificate(
        template_path=template_path,
        font_path=resolve_font_path(None),
        output_dir=tmp_path,
        participant_id="part-rev-1",
        name="Wrong Recipient",
        region={"x": 0.1, "y": 0.4, "w": 0.8, "h": 0.15, "font_size": 36, "min_font_size": 18, "alignment": "center"},
        certificate_code=code,
    )

    with SessionLocal() as db:
        batch = Batch(name="Test Workshop", name_normalized="test workshop")
        db.add(batch)
        db.flush()
        part = Participant(
            batch_id=batch.id,
            row_number=1,
            name="Wrong Recipient",
            email="wrong@example.com",
            normalized_email="wrong@example.com",
            certificate_code=code,
            certificate_path=str(render_result.pdf_path),
            preview_path=str(render_result.preview_path),
            filename="cert.pdf",
            idempotency_key="part-rev-1-key",
        )
        db.add(part)
        db.commit()
        batch_id = batch.id
        part_id = part.id

    # 3. Unauthenticated revoke is rejected
    unauth_resp = TestClient(app).post(f"/api/batches/{batch_id}/participants/{part_id}/revoke", json={"reason": "Wrong person"})
    assert unauth_resp.status_code == 401

    # 4. Authenticated admin revokes the certificate
    revoke_resp = client.post(
        f"/api/batches/{batch_id}/participants/{part_id}/revoke",
        json={"reason": "Issued to wrong person by mistake"},
        headers=headers,
    )
    assert revoke_resp.status_code == 200
    batch_data = revoke_resp.json()
    part_data = next(p for p in batch_data["participants"] if p["id"] == part_id)
    assert part_data["is_revoked"] is True
    assert part_data["revocation_reason"] == "Issued to wrong person by mistake"
    assert part_data["revoked_at"] is not None

    # 5. Public verification endpoint reflects revoked status
    verify_resp = client.get(f"/api/verify/{code}")
    assert verify_resp.status_code == 200
    v_data = verify_resp.json()
    assert v_data["found"] is True
    assert v_data["verified"] is False
    assert v_data["is_revoked"] is True
    assert v_data["status"] == "REVOKED"
    assert v_data["revocation_reason"] == "Issued to wrong person by mistake"
    assert v_data["has_pdf"] is False
    assert v_data["has_preview"] is False

    # 6. Public download of revoked certificate is blocked (HTTP 410)
    download_revoked = client.get(f"/api/verify/{code}/download")
    assert download_revoked.status_code == 410

    # 7. Public preview of revoked certificate is blocked (HTTP 410)
    preview_revoked = client.get(f"/api/verify/{code}/preview")
    assert preview_revoked.status_code == 410

    # 8. Admin reactivates the certificate
    reactivate_resp = client.post(
        f"/api/batches/{batch_id}/participants/{part_id}/reactivate",
        headers=headers,
    )
    assert reactivate_resp.status_code == 200
    batch_data_after = reactivate_resp.json()
    part_after = next(p for p in batch_data_after["participants"] if p["id"] == part_id)
    assert part_after["is_revoked"] is False
    assert part_after["revocation_reason"] is None
    assert part_after["revoked_at"] is None

    # 9. Public verification is valid again
    verify_after = client.get(f"/api/verify/{code}")
    assert verify_after.status_code == 200
    assert verify_after.json()["verified"] is True
    assert verify_after.json()["is_revoked"] is False
    assert verify_after.json()["has_pdf"] is True

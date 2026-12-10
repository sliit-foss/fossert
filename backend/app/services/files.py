import re
import unicodedata
from pathlib import Path


def safe_filename(value: str, fallback: str = "certificate") -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_value = normalized.encode("ascii", "ignore").decode()
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", ascii_value).strip("-._")
    return (stem[:120] or fallback)


def contained_path(root: Path, *parts: str) -> Path:
    root = root.resolve()
    candidate = root.joinpath(*parts).resolve()
    if root != candidate and root not in candidate.parents:
        raise ValueError("Unsafe path")
    return candidate


DATA_FOLDERS = ("uploads", "generated")


def relocate_data_path(raw_path: str | None, data_dir: Path) -> str | None:
    """Return a stored file path that works on this machine.

    Paths are stored absolute for the machine that wrote them. When that file is not
    here, the part from uploads/ or generated/ onwards is looked up under data_dir, so
    records keep working after the data directory moves to another machine or a bucket.
    The stored value is returned unchanged when the file cannot be found either way.
    """
    if not raw_path:
        return raw_path
    path = Path(raw_path)
    # Paths already under data_dir need no lookup; this keeps the common case free of file-system calls.
    if path.is_relative_to(data_dir.resolve()) or path.exists():
        return raw_path
    parts = path.parts
    for index in range(len(parts) - 1, -1, -1):
        if parts[index] in DATA_FOLDERS:
            try:
                candidate = contained_path(data_dir, *parts[index:])
            except ValueError:
                break
            if candidate.exists():
                return str(candidate)
            break
    return raw_path

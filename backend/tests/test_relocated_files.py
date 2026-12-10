from fastapi.testclient import TestClient
from PIL import Image

from app.config import get_settings
from app.database import SessionLocal
from app.main import app
from app.services.files import relocate_data_path

client = TestClient(app)


def test_stored_paths_are_found_again_under_the_data_directory(tmp_path):
    data_dir = tmp_path / "data"
    (data_dir / "generated" / "batch-1").mkdir(parents=True)
    moved = data_dir / "generated" / "batch-1" / "cert.pdf"
    moved.write_bytes(b"%PDF-")

    stale = "/Users/someone/project/data/generated/batch-1/cert.pdf"
    assert relocate_data_path(stale, data_dir) == str(moved)

    # A file that is nowhere keeps its stored value, and lookups never leave the data directory.
    missing = "/Users/someone/project/data/generated/batch-1/other.pdf"
    assert relocate_data_path(missing, data_dir) == missing
    escape = "/elsewhere/uploads/../../../etc/passwd"
    assert relocate_data_path(escape, data_dir) == escape
    assert relocate_data_path(None, data_dir) is None


def test_preview_reports_a_missing_template_and_works_once_the_file_is_in_place(clean_database, tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    settings.upload_dir.mkdir(parents=True)

    batch_id = client.post("/api/batches", json={"name": "Moved session"}).json()["id"]
    imported = client.post(
        f"/api/batches/{batch_id}/participants/import",
        files={"file": ("p.csv", b"Name,Email\nAda Lovelace,ada@example.edu\n", "text/csv")},
    ).json()
    participant_id = imported["participants"][0]["id"]
    stale = f"/Users/someone/project/data/uploads/{batch_id}-template.png"
    with SessionLocal() as db:
        db.batches.update_one({"_id": batch_id}, {"$set": {"template_path": stale}})

    region = {"participant_id": participant_id, "x": 0.1, "y": 0.4, "w": 0.8, "h": 0.2,
              "font_size": 48, "min_font_size": 12, "auto_fit": True, "vertical_offset": 0}
    missing = client.post(f"/api/batches/{batch_id}/render-preview", json=region)
    assert missing.status_code == 409
    assert "not on this server" in missing.json()["detail"]
    assert client.get(f"/api/batches/{batch_id}/template-file").status_code == 404
    assert client.post(f"/api/batches/{batch_id}/generate").status_code == 409

    Image.new("RGB", (800, 600), "white").save(settings.upload_dir / f"{batch_id}-template.png")
    found = client.post(f"/api/batches/{batch_id}/render-preview", json=region)
    assert found.status_code == 200
    assert found.headers["content-type"] == "image/png"
    assert client.get(f"/api/batches/{batch_id}/template-file").status_code == 200

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.security import SinglePageApp


def test_frontend_is_served_with_page_fallback_but_api_misses_stay_404(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>app</html>")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")

    app = FastAPI()

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    app.mount("/", SinglePageApp(directory=tmp_path, html=True), name="frontend")
    client = TestClient(app)

    assert client.get("/").text == "<html>app</html>"
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/verify").text == "<html>app</html>"
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/missing").status_code == 404
    assert "root:" not in client.get("/..%2f..%2fetc/passwd").text

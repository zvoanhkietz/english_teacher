"""The page is always fresh; hashed build files are kept for a year."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tutor.api.web_files import WebFiles, cache_rule


def test_cache_rules():
    for path in ("/", "/index.html", "/sw.js", "/manifest.webmanifest"):
        assert cache_rule(path) == "no-cache"
    assert cache_rule("/assets/index-3f2a.js").endswith("immutable")
    assert cache_rule("/live2d/mao/mao.model3.json") is None


def test_the_built_app_is_served_with_its_rules(tmp_path: Path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html></html>")
    (tmp_path / "sw.js").write_text("//")
    (tmp_path / "assets" / "a-1.js").write_text("//")
    app = FastAPI()
    app.mount("/", WebFiles(directory=tmp_path, html=True), name="web")
    client = TestClient(app)
    assert client.get("/").headers["cache-control"] == "no-cache"
    assert client.get("/sw.js").headers["cache-control"] == "no-cache"
    assert "immutable" in client.get("/assets/a-1.js").headers["cache-control"]

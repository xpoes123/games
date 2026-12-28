import re
from pathlib import Path

from fastapi.testclient import TestClient

from src.main import app


def test_every_precached_file_is_served():
    # One 404 in the SW precache list fails install and the app never works offline.
    sw = (Path(__file__).parent.parent / "src/offline/static/sw.js").read_text()
    files = re.search(r"FILES = \[(.*?)\]", sw, re.S).group(1)
    c = TestClient(app)
    for f in re.findall(r'"([^"]+)"', files):
        assert c.get(f"/offline/{f.removeprefix('./')}").status_code == 200, f


def test_home_worker_is_served_from_root():
    r = TestClient(app).get("/sw.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]

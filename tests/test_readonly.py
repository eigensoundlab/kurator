"""Read-only library folders: Kurator catalogues, tags (in its catalog), lists and checksums them,
copies out of them - and changes nothing inside: no moves, renames, deletions, sidecars, new files."""

from __future__ import annotations

import os
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from kurator import readonly, tags
from kurator.db import Database
from kurator.scanner import Scanner
from kurator.server import create_app

BASE = "http://127.0.0.1:8765"
H = {"origin": BASE}


def wait(sc, timeout=60):
    t = time.time()
    while time.time() - t < timeout:
        st = sc.status()
        if st["phase"] == "idle" and st["finished"]:
            return
        time.sleep(0.05)
    raise TimeoutError


@pytest.fixture()
def env(tmp_path):
    archive, work = tmp_path / "archive", tmp_path / "work"
    (archive / "2019").mkdir(parents=True)
    work.mkdir()
    for n, c in (("a.png", "red"), ("b.png", "blue")):
        Image.new("RGB", (16, 16), c).save(archive / "2019" / n)
    Image.new("RGB", (16, 16), "green").save(work / "c.png")
    db = Database(str(tmp_path / "data"))
    ra = db.add_root(str(archive), "library")
    db.add_root(str(work), "library")
    sc = Scanner(db, workers=1)
    sc.request_scan()
    wait(sc)
    c = TestClient(create_app(db, sc, 8765), base_url=BASE)
    it = c.get("/api/items").json()
    root_id = ra["id"] if isinstance(ra, dict) else next(r["id"] for r in db.roots() if r["path"] == str(archive))
    assert c.post(f"/api/roots/{root_id}/readonly", json={"on": True}, headers=H).json()["readonly"]
    return c, db, sc, archive, work, dict(zip(it["n"], it["ids"])), root_id, tmp_path


def test_nothing_changes_inside(env):
    c, db, sc, archive, work, ids, root_id, tmp = env
    before = sorted(os.listdir(archive / "2019"))
    assert next(r for r in c.get("/api/state").json()["roots"] if r["id"] == root_id)["readonly"] == 1
    # moving out of it, into it, renaming in it: left out, with the reason
    r = c.post("/api/move", json={"ids": [ids["a.png"]], "dest": str(work)}, headers=H).json()
    assert r["skipped"][0]["reason"] == "read-only folder" and r["moved"] == 0
    r = c.post("/api/move", json={"ids": [ids["c.png"]], "dest": str(archive / "2019")}, headers=H).json()
    assert r["skipped"][0]["reason"] == "read-only folder" and (work / "c.png").exists()
    p = c.post("/api/rename/plan", json={"ids": [ids["a.png"]], "template": "x_{n}"}, headers=H).json()
    assert p["count"] == 0 and p["skipped"][0]["reason"] == "read-only folder"
    # deleting: refused per file
    r = c.post("/api/delete", json={"ids": [ids["a.png"]]}, headers=H).json()
    assert r["failed"][0]["error"] == "read-only folder" and (archive / "2019" / "a.png").exists()
    # no sidecars, no new files or folders
    t = tags.create_tag(db, "Evidence")
    tags.apply(db, [ids["a.png"]], t["id"], "add")                # tags live in Kurator's catalog: fine
    r = c.post("/api/xmp/write", json={"ids": [ids["a.png"]]}, headers=H).json()
    assert r["skipped_readonly"] == 1 and r["written"] == 0
    r = c.post("/api/inventory/export", json={"ids": [ids["a.png"]], "folder": str(archive / "lists")}, headers=H)
    assert r.status_code == 400 and "read-only" in r.json()["detail"]
    assert c.post("/api/fs/mkdir", json={"parent": str(archive), "name": "new"}, headers=H).status_code == 400
    r = c.post("/api/copy", json={"ids": [ids["c.png"]], "dest": str(archive)}, headers=H).json()
    assert r["skipped"][0]["reason"] == "read-only folder"
    assert c.post("/api/resample/plan", json={"ids": [ids["a.png"]], "mode": "percent", "value": 50}, headers=H).json()["count"] == 0
    assert sorted(os.listdir(archive / "2019")) == before and not (archive / "lists").exists()
    # what still works: copying out, lists elsewhere, checksums (kept in the catalog)
    r = c.post("/api/copy", json={"ids": [ids["a.png"]], "dest": str(work)}, headers=H).json()
    assert r["copied"] == 1 and (work / "a.png").exists()
    c.post("/api/inventory/record", json={"ids": [ids["b.png"]]}, headers=H)
    t0 = time.time()
    while c.get("/api/inventory/job").json().get("running") and time.time() - t0 < 30:
        time.sleep(0.05)
    assert c.get("/api/inventory/job").json()["result"]["recorded"] == 1
    # switched off: changes work again
    c.post(f"/api/roots/{root_id}/readonly", json={"on": False}, headers=H)
    r = c.post("/api/move", json={"ids": [ids["b.png"]], "dest": str(work)}, headers=H).json()
    assert r["moved"] == 1 and (work / "b.png").exists()


def test_which():
    class FakeDB:
        class cat:  # noqa: N801
            @staticmethod
            def execute(*_a):
                return [(os.path.abspath("/data/archive"),)]
    db = FakeDB()
    assert readonly.which(db, os.path.abspath("/data/archive/x/y.png"))
    assert readonly.which(db, os.path.abspath("/data/archive"))
    assert readonly.which(db, os.path.abspath("/data/archive2/y.png")) is None
    with pytest.raises(readonly.ReadOnlyError):
        readonly.check(db, [os.path.abspath("/data/archive/new")])

"""Lists of files (CSV / JSON) and SHA-256 checksums: recorded, carried along by Kurator's moves and
renames, verified later (unchanged, changed, missing), and written so `sha256sum -c` checks them."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import shutil
import struct
import subprocess
import time
import wave

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from kurator import fileinfo, inventory, tags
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


def job(c, timeout=60):
    t = time.time()
    while time.time() - t < timeout:
        st = c.get("/api/inventory/job").json()
        if not st.get("running"):
            assert not st.get("error"), st
            return st
        time.sleep(0.05)
    raise TimeoutError


def gps_jpeg(path):
    im = Image.new("RGB", (40, 30), "green")
    ex = Image.Exif()
    ex[0x010F], ex[0x0110] = "Kamera", "K-1"
    ex[0x8825] = {1: "N", 2: (50.0, 5.0, 7.4), 3: "E", 4: (14.0, 25.0, 1.2), 5: 0, 6: 312.5}
    im.save(path, "JPEG", exif=ex)


def tone(path, secs=0.2, sr=48000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"".join(struct.pack("<h", int(5000 * math.sin(2 * math.pi * 440 * i / sr))) for i in range(int(secs * sr))))


@pytest.fixture()
def env(tmp_path):
    lib = tmp_path / "lib"
    (lib / "field" / "day 1").mkdir(parents=True)
    gps_jpeg(lib / "field" / "day 1" / "IMG_20260512_101500.jpg")
    tone(lib / "field" / "day 1" / "blackbird.wav")
    (lib / "field" / "day 1" / "blackbird.wav.xmp").write_text(
        '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description xmlns:exif="http://ns.adobe.com/exif/1.0/" exif:GPSLatitude="49,11.5N" exif:GPSLongitude="16,36.25E" '
        'exif:GPSAltitude="2500/10"/></rdf:RDF></x:xmpmeta>', encoding="utf-8")
    Image.new("RGB", (20, 20), "red").save(lib / "field" / "notes scan.png")
    db = Database(str(tmp_path / "data"))
    db.add_root(str(lib), "library")
    sc = Scanner(db, workers=1)
    sc.request_scan()
    wait(sc)
    c = TestClient(create_app(db, sc, 8765), base_url=BASE)
    it = c.get("/api/items").json()
    return c, db, sc, lib, dict(zip(it["n"], it["ids"])), tmp_path


def test_a_list_of_files(env):
    c, db, sc, lib, ids, tmp = env
    t = tags.create_tag(db, "Birds/Blackbird")
    p = tags.create_tag(db, "Survey 2026", facet="project")
    for tid in (t["id"], p["id"]):
        tags.apply(db, [ids["blackbird.wav"]], tid, "add")
    fileinfo.set_many(db, [ids["blackbird.wav"]], {"source": "Field recording, Brno", "author": "D. Sandner", "licence": "CC BY 4.0"})
    rows = {r["name"]: r for r in inventory.rows(db, list(ids.values()))}
    img, snd = rows["IMG_20260512_101500.jpg"], rows["blackbird.wav"]
    assert img["camera"] == "Kamera K-1" and img["gps_lat"] == pytest.approx(50.0853889) and img["gps_lon"] == pytest.approx(14.4170)
    assert img["gps_alt_m"] == 312.5 and img["width"] == 40
    assert img["date"].startswith("2026-05-12T10:15:00") and img["date_source"] == "FILENAME"
    assert snd["gps_lat"] == pytest.approx(49.1916667) and snd["gps_lon"] == pytest.approx(16.6041667) and snd["gps_alt_m"] == 250
    assert snd["duration_s"] == pytest.approx(0.2, abs=0.01) and snd["sample_rate"] == 48000 and snd["kind"] == "audio"
    assert snd["subjects"] == ["Birds/Blackbird"] and snd["projects"] == ["Survey 2026"]
    assert snd["licence"] == "CC BY 4.0" and snd["licence_url"].startswith("https://creativecommons.org/licenses/by/4.0")
    assert rows["notes scan.png"]["gps_lat"] is None and rows["notes scan.png"]["date_source"].startswith("GUESS")
    # as CSV (Excel opens UTF-8 with its mark) and as JSON, never over another file
    out = tmp / "lists"
    r = c.post("/api/inventory/export", json={"ids": list(ids.values()), "folder": str(out), "name": "Survey: day 1",
                                              "format": "csv", "label": "Survey"}, headers=H)
    assert r.status_code == 200, r.text
    res = job(c)["result"]
    assert res["file"] == str(out / "Survey  day 1.csv") and res["sums"] is None and res["files"] == 3
    raw = open(res["file"], "rb").read()
    assert raw.startswith(b"\xef\xbb\xbf")
    table = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    assert list(table[0]) == inventory.COLUMNS and {row["name"] for row in table} == set(ids)
    row = next(x for x in table if x["name"] == "blackbird.wav")
    assert row["subjects"] == "Birds/Blackbird" and row["sha256"] == "" and row["kurator_id"] == str(ids["blackbird.wav"])
    c.post("/api/inventory/export", json={"ids": [ids["blackbird.wav"]], "folder": str(out), "name": "Survey: day 1", "format": "json"}, headers=H)
    js = json.load(open(job(c)["result"]["file"], encoding="utf-8"))
    assert js["format"] == "kurator-list" and js["files"][0]["subjects"] == ["Birds/Blackbird"] and js["kurator"]
    c.post("/api/inventory/export", json={"ids": [ids["blackbird.wav"]], "folder": str(out), "name": "Survey: day 1", "format": "csv"}, headers=H)
    assert job(c)["result"]["file"] == str(out / "Survey  day 1 (2).csv")
    assert c.post("/api/inventory/export", json={"ids": [], "folder": str(out)}, headers=H).status_code == 400
    assert c.post("/api/inventory/export", json={"ids": [1], "folder": str(out), "format": "xls"}, headers=H).status_code == 400


def test_checksums_recorded_verified_and_checked_without_kurator(env):
    c, db, sc, lib, ids, tmp = env
    every = list(ids.values())
    size = c.post("/api/inventory/size", json={"ids": every}, headers=H).json()
    assert size["files"] == 3 and size["recorded"] == 0 and size["bytes"] > 0
    # a list with checksums records them, and writes a .sha256 file relative to the files' common folder
    r = c.post("/api/inventory/export", json={"ids": every, "folder": str(tmp / "lists"), "name": "field", "format": "csv",
                                              "checksums": True, "sums": True}, headers=H)
    res = job(c)["result"]
    assert res["checksums"] == 3 and res["base"] == str(lib / "field")
    sums = open(res["sums"], encoding="utf-8").read().splitlines()
    assert sorted(ln.split("  ", 1)[1] for ln in sums) == ["day 1/IMG_20260512_101500.jpg", "day 1/blackbird.wav", "notes scan.png"]
    for ln in sums:
        h, rel = ln.split("  ", 1)
        assert h == hashlib.sha256((lib / "field" / rel).read_bytes()).hexdigest()
    if shutil.which("sha256sum"):
        ok = subprocess.run(["sha256sum", "-c", res["sums"]], cwd=res["base"], capture_output=True, text=True)
        assert ok.returncode == 0 and ok.stdout.count(": OK") == 3
    assert c.post("/api/inventory/size", json={"ids": every}, headers=H).json()["recorded"] == 3
    item = c.get(f"/api/items/{ids['blackbird.wav']}").json()
    assert item["checksum"]["sha256"] == hashlib.sha256((lib / "field" / "day 1" / "blackbird.wav").read_bytes()).hexdigest()
    # unchanged files are not read again for the next list
    c.post("/api/inventory/export", json={"ids": every, "folder": str(tmp / "lists"), "name": "again", "checksums": True}, headers=H)
    assert job(c)["result"]["checksums"] == 3

    # Kurator's own moves and renames carry the checksum along
    dest = lib / "archive"
    assert c.post("/api/move", json={"ids": [ids["notes scan.png"]], "dest": str(dest)}, headers=H).status_code == 200
    assert inventory.recorded(db, [str(dest / "notes scan.png")])
    assert not inventory.recorded(db, [str(lib / "field" / "notes scan.png")])

    # then: one file changed, one gone (outside Kurator), one fine
    with open(lib / "field" / "day 1" / "blackbird.wav", "r+b") as f:
        f.seek(100)
        f.write(b"\x7f\x7f")
    os.remove(lib / "field" / "day 1" / "IMG_20260512_101500.jpg")
    c.post("/api/inventory/verify", json={"ids": every}, headers=H)
    v = job(c)["result"]
    assert v["ok"] == 1 and v["changed_n"] == 1 and v["missing_n"] == 1 and v["unrecorded"] == 0
    assert v["changed"][0]["path"] == str(lib / "field" / "day 1" / "blackbird.wav") and v["changed_ids"] == [ids["blackbird.wav"]]
    assert c.get(f"/api/items/{ids['blackbird.wav']}").json()["checksum"]["result"] == "changed"
    # a folder checked after a rescan still knows the file that is gone (it left the catalog)
    sc.request_scan()
    wait(sc)
    c.post("/api/inventory/verify", json={"ids": [], "folders": [str(lib / "field")]}, headers=H)
    v = job(c)["result"]
    assert v["missing_n"] == 1 and v["changed_n"] == 1 and v["ok"] == 0
    # recorded again: the changed file is the new normal
    c.post("/api/inventory/record", json={"ids": [ids["blackbird.wav"]]}, headers=H)
    assert job(c)["result"]["recorded"] == 1
    c.post("/api/inventory/verify", json={"ids": [ids["blackbird.wav"]]}, headers=H)
    assert job(c)["result"]["ok"] == 1


def test_renames_that_swap_names_keep_each_checksum(env):
    c, db, sc, lib, ids, tmp = env
    a, b = lib / "field" / "day 1" / "blackbird.wav", lib / "field" / "notes scan.png"
    inventory.record(db, str(a), "a" * 64, 1, 1)
    inventory.record(db, str(b), "b" * 64, 1, 1)
    with db.write_lock:
        inventory.moved(db, [(str(a), str(b)), (str(b), str(a))])
        db.cat.commit()
    got = inventory.recorded(db, [str(a), str(b)])
    assert got[str(b)]["sha256"] == "a" * 64 and got[str(a)]["sha256"] == "b" * 64


def test_cancel_and_xmp_coordinates():
    assert inventory._xmp_coord("50,5.1234N") == pytest.approx(50.08539)
    assert inventory._xmp_coord("14,25,1.2W") == pytest.approx(-14.41700)
    assert inventory._xmp_coord("-33.5") == -33.5 and inventory._xmp_coord("north") is None
    import threading
    ev = threading.Event()
    ev.set()
    assert inventory.sha256_file(__file__, ev) is None

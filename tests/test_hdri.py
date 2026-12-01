"""The HDR view's data (half floats and statistics) and HDRIs: where the light comes from, spherical
harmonics, chrome and grey balls, the endpoints."""

from __future__ import annotations

import io
import json
import math
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from kurator import hdrdata, processing
from kurator.db import Database
from kurator.scanner import Scanner
from kurator.server import create_app
from tests.test_v15 import _exr, _radiance

BASE = "http://127.0.0.1:8765"


def sky(w=256, sun=(40.0, 30.0)):
    """A 2:1 panorama: a soft blue sky, a darker ground, and a small bright sun at (elevation, azimuth)."""
    h = w // 2
    d, _dw = hdrdata.directions(h, w)
    up = np.clip(d[..., 1], 0, 1)[..., None]
    rgb = np.where(d[..., 1:2] > 0, np.array([0.4, 0.6, 1.0]) * (0.5 + up), np.array([0.2, 0.18, 0.15]))
    el, az = math.radians(sun[0]), math.radians(sun[1])
    s = np.array([math.cos(el) * math.sin(az), math.sin(el), -math.cos(el) * math.cos(az)])
    rgb[(d @ s) > math.cos(math.radians(3))] = 5000.0
    return rgb.astype(np.float32)


def test_light_and_spherical_harmonics():
    rgb = sky()
    lt = hdrdata.light(rgb)
    assert lt["elevation"] == pytest.approx(40, abs=2) and lt["azimuth"] == pytest.approx(30, abs=2)
    assert 0.5 < lt["share"] < 1 and lt["peak"] == 5000
    flat = np.full((64, 128, 3), 2.0, np.float32)                    # the same light from everywhere
    sh = hdrdata.sh9(flat)
    e = hdrdata.irradiance(sh, np.array([[0.0, 1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, -1.0]]))
    assert np.allclose(e, math.pi * 2.0, rtol=0.02)                   # irradiance of a uniform sky: pi * L
    e = hdrdata.irradiance(hdrdata.sh9(rgb), np.array([[0.0, 1.0, 0.0], [0.0, -1.0, 0.0]]))
    assert e[0].mean() > 3 * e[1].mean()                              # more light from above than from the ground
    st = hdrdata.stats(rgb, "colour")
    assert st["brightest"] == pytest.approx(5000) and st["stops"] > 10 and 0 < st["key"] < 2


def test_balls():
    img = hdrdata.balls(sky(), 64)
    assert img.size == (136, 64) and img.mode == "RGBA"
    px = np.asarray(img)
    assert px[32, 32, 3] == 255 and px[0, 0, 3] == 0                  # round, transparent around
    grey = px[:, 72:]
    sun_side = grey[20, 32 + 8 + 20, :3].mean()                       # the grey ball is lit from the sun's side (right, up)
    other = grey[20, 8 + 4, :3].mean()
    assert sun_side > other


def test_hdri_facts_in_the_catalog_and_the_endpoints(tmp_path):
    lib = tmp_path / "lib"
    lib.mkdir()
    rgb = sky()
    (lib / "sky.hdr").write_bytes(_radiance(rgb))
    (lib / "beauty.exr").write_bytes(_exr({c: rgb[:40, :56, k].astype(np.float16) for k, c in enumerate("RGB")}))
    r = processing.process_file(str(lib / "sky.hdr"))
    h = r["meta"]["hdri"]
    assert h["sun"]["elevation"] == pytest.approx(40, abs=3) and h["stops"] > 10
    assert "hdri" not in processing.process_file(str(lib / "beauty.exr"))["meta"]     # not a panorama
    db = Database(str(tmp_path / "data"))
    db.add_root(str(lib), "library")
    sc = Scanner(db, workers=1)
    sc.request_scan()
    t = time.time()
    while not (sc.status()["phase"] == "idle" and sc.status()["finished"]) and time.time() - t < 60:
        time.sleep(0.05)
    c = TestClient(create_app(db, sc, 8765), base_url=BASE)
    it = c.get("/api/items").json()
    ids = dict(zip(it["n"], it["ids"]))
    b = c.get(f"/api/items/{ids['sky.hdr']}/hdr", params={"s": 128}).content
    assert b[:4] == b"KHDR"
    n = int.from_bytes(b[4:8], "little")
    head = json.loads(b[8:8 + n])
    assert head["panorama"] and head["kind"] == "colour" and (head["width"], head["height"]) == (128, 64)
    px = np.frombuffer(b[8 + n:], "<f2").reshape(64, 128, 3)
    assert float(px.max()) > 1000 and head["stats"]["stops"] > 10
    r = c.get(f"/api/items/{ids['sky.hdr']}/balls", params={"s": 64})
    assert r.status_code == 200 and Image.open(io.BytesIO(r.content)).size == (136, 64)
    assert c.get(f"/api/items/{ids['beauty.exr']}/balls").status_code == 415
    assert c.get(f"/api/items/{ids['beauty.exr']}/hdr", params={"page": 5}).status_code == 404


def test_environment_for_the_3d_viewer(tmp_path):
    p = tmp_path / "sky.hdr"
    p.write_bytes(_radiance(sky(1024)))
    b = hdrdata.environment(str(p), 256)
    assert b[:4] == b"KENV"
    n = int.from_bytes(b[4:8], "little")
    head = json.loads(b[8:8 + n])
    assert head["levels"] == [[256, 128], [128, 64], [64, 32], [32, 16], [16, 8], [8, 4]]   # exact halves: mip levels
    assert len(b) - 8 - n == sum(w * h * 6 for w, h in head["levels"])
    assert len(head["sh"]) == 9 and head["mean"] > 0 and head["hdri"]["sun"]["elevation"] == pytest.approx(40, abs=3)
    (tmp_path / "flat.hdr").write_bytes(_radiance(np.ones((40, 56, 3), np.float32)))
    with pytest.raises(hdrdata.HdrDataError):
        hdrdata.environment(str(tmp_path / "flat.hdr"))

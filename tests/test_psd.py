"""Photoshop files: the merged picture read row by row (PSD and PSB, 8 / 16 bit, RGB / CMYK / grey),
files without a merged picture (Photoshop's thumbnail, or a card, until the layers are put together
on request), the layer list, one layer in the viewer, layers as PNG files or one OpenRaster file."""

from __future__ import annotations

import io
import os
import time
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from kurator import processing, psdfile
from kurator.db import Database
from kurator.scanner import Scanner
from kurator.server import create_app

pt = pytest.importorskip("psd_tools")
from psd_tools.api.layers import PixelLayer  # noqa: E402

BASE = "http://127.0.0.1:8765"
H = {"origin": BASE}


def make(path, version=1, mode="RGB", depth=8, hide_sun=False):
    psd = pt.PSDImage.new(mode, (300, 200), color=(255, 255, 255) if mode == "RGB" else 0, depth=depth)
    if version == 2:
        psd._record.header.version = 2               # PSB ("large document format")
    psd.append(PixelLayer.frompil(Image.new("RGBA", (300, 200), (40, 90, 160, 255)), psd, "Sky", 0, 0))
    grp = psd.create_group(name="Props")
    sun = PixelLayer.frompil(Image.new("RGBA", (60, 60), (250, 210, 40, 200)), psd, "Sun: big/bright", 30, 200)
    grp.append(sun)
    if hide_sun:
        sun.visible = False
    psd.save(path)
    return path


def no_merged(src, dst):
    """The file as Photoshop saves it with Maximize Compatibility off: version info says no merged picture."""
    data = bytearray(open(src, "rb").read())
    i = data.find(b"8BIM\x04\x21")
    n = data[i + 6]
    data[i + 6 + 1 + n + (n + 1) % 2 + 4 + 4] = 0
    open(dst, "wb").write(data)
    return dst


@pytest.mark.parametrize("version,mode,depth", [(1, "RGB", 8), (2, "RGB", 8), (1, "RGB", 16), (1, "CMYK", 8), (2, "L", 8)])
def test_merged_picture_matches_psd_tools(tmp_path, version, mode, depth):
    p = make(str(tmp_path / f"art.{'psb' if version == 2 else 'psd'}"), version, mode, depth)
    ref = pt.PSDImage.open(p).topil().convert("RGB")
    mine, size, facts = psdfile.preview(p, None)
    assert size == (300, 200) and facts["format"] == ("PSB" if version == 2 else "PSD") and facts["bits"] == depth
    if mode == "CMYK":
        assert mine.mode == "CMYK"                       # to sRGB with the file's profile in the handler
    assert mine.convert("RGB").getpixel((220, 50)) == ref.getpixel((220, 50))
    small, _, _ = psdfile.preview(p, 50)                 # every n-th row and column for thumbnails
    assert max(small.size) >= 100 and max(small.size) < 300
    r = processing.process_file(p)
    assert "error" not in r and (r["width"], r["height"]) == (300, 200) and r["meta"]["format"] in ("PSD", "PSB")


def test_without_a_merged_picture(tmp_path):
    p = no_merged(make(str(tmp_path / "a.psd")), str(tmp_path / "nomerge.psd"))
    assert psdfile.has_merged(psdfile.sections(p)["resources"]) is False
    r = processing.process_file(p)
    m = r["meta"]
    assert m["placeholder"] and m["merged"] is False and "Build the full picture" in m["preview_note"]
    assert (r["width"], r["height"]) == (300, 200)
    psdfile.BUILT_DIR = str(tmp_path / "built")
    out = psdfile.build(p)
    assert os.path.isfile(out) and Image.open(out).size == (300, 200)
    r = processing.process_file(p)
    assert r["meta"]["merged"] == "built" and not r["meta"].get("placeholder")
    os.utime(p, (time.time() + 5, time.time() + 5))       # the file changed: the built picture no longer counts
    assert processing.process_file(p)["meta"]["merged"] is False


def test_layers(tmp_path):
    p = make(str(tmp_path / "scene.psd"), hide_sun=True)
    info = psdfile.layers(p)
    names = [(x["name"], x["kind"], x["depth"], x["visible"], x["pixels"]) for x in info["layers"]]
    assert names == [("Props", "group", 0, True, False), ("Sun: big/bright", "pixel", 1, False, True), ("Sky", "pixel", 0, True, True)]
    sun = info["layers"][1]
    assert sun["bbox"] == [200, 30, 260, 90] and sun["parent"] == info["layers"][0]["id"]
    pages = psdfile.pages(p)
    assert pages["labels"] == ["All", "Sun: big/bright", "Sky"] and pages["what"] == "layers"
    one = psdfile.render_layer(p, sun["id"], 150)                 # on the canvas, at half size
    assert one.size == (150, 100) and one.getpixel((115, 30))[3] > 150 and one.getpixel((10, 10))[3] == 0
    out = tmp_path / "out"
    trimmed = psdfile.export(p, str(out), "trimmed")["files"]
    assert [os.path.basename(f) for f in trimmed] == ["scene 1 Sky.png", "scene 2 Sun  big bright.png"]   # bottom first
    assert Image.open(trimmed[1]).size == (60, 60)
    canvas = psdfile.export(p, str(out), "canvas", only_visible=True)["files"]
    assert len(canvas) == 1 and Image.open(canvas[0]).size == (300, 200) and canvas[0].endswith("Sky (2).png")
    ora = psdfile.export(p, str(out), "ora")["files"][0]
    with zipfile.ZipFile(ora) as z:
        assert z.namelist()[0] == "mimetype" and z.read("mimetype") == b"image/openraster"
        xml = z.read("stack.xml").decode()
        assert '<stack name="Props"' in xml and 'name="Sun: big/bright" visibility="hidden"' in xml and 'x="200" y="30"' in xml
        assert Image.open(io.BytesIO(z.read("mergedimage.png"))).size == (300, 200)


def test_layers_in_the_app(tmp_path):
    lib = tmp_path / "lib"
    lib.mkdir()
    make(str(lib / "scene.psd"))
    no_merged(str(lib / "scene.psd"), str(lib / "nomerge.psd"))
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
    assert c.get(f"/api/items/{ids['scene.psd']}/layers").json()["count"] == 3
    pg = c.get(f"/api/items/{ids['scene.psd']}/pages").json()
    assert pg["count"] == 3 and pg["what"] == "layers"
    r = c.get(f"/api/items/{ids['scene.psd']}/page/1", params={"s": 200})
    assert r.status_code == 200 and Image.open(io.BytesIO(r.content)).size == (200, 133)
    assert c.get(f"/api/items/{ids['scene.psd']}/page/7").status_code == 404
    r = c.post(f"/api/items/{ids['scene.psd']}/layers/export", json={"folder": str(tmp_path / "layers"), "how": "trimmed"}, headers=H)
    assert r.status_code == 200 and len(r.json()["files"]) == 2
    # the merged picture is put together on request, then the previews are made again
    assert c.get(f"/api/items/{ids['nomerge.psd']}").json()["meta"]["merged"] is False
    assert c.post(f"/api/items/{ids['nomerge.psd']}/psd/build", headers=H).status_code == 200
    t = time.time()
    while c.get("/api/psd/build").json().get("running") and time.time() - t < 30:
        time.sleep(0.05)
    assert c.get("/api/psd/build").json().get("done")
    t = time.time()
    while c.get(f"/api/items/{ids['nomerge.psd']}").json()["meta"].get("merged") != "built" and time.time() - t < 30:
        time.sleep(0.1)
    assert c.get(f"/api/items/{ids['nomerge.psd']}").json()["meta"]["merged"] == "built"


def test_previews_without_psd_tools(tmp_path, monkeypatch):
    p = make(str(tmp_path / "a.psd"))
    def missing():
        raise psdfile.PsdError("layers need psd-tools, which the installer adds (install.bat / install.sh)")
    monkeypatch.setattr(psdfile, "_psd_tools", missing)
    psdfile._cache.clear()
    r = processing.process_file(p)                       # the merged picture is read without psd-tools
    assert "error" not in r and not r["meta"].get("placeholder")
    with pytest.raises(psdfile.PsdError, match="psd-tools"):
        psdfile.layers(p)

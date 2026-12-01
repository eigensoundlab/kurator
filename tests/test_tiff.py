"""TIFF: scientific greys with automatic contrast, float colour, pages and hyperstack labels, pyramids
(reduced copies are used, and are not pages), ImageJ / OME / GeoTIFF facts, big files from disk."""

from __future__ import annotations

import hashlib
import io
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from kurator import inventory, processing, tiff
from kurator.db import Database
from kurator.scanner import Scanner
from kurator.server import create_app

BASE = "http://127.0.0.1:8765"
H = {"origin": BASE}
YY, XX = np.mgrid[0:120, 0:160]


def blob(c=0, z=0):
    return (200 + 3500 * np.exp(-((XX - 60 - 20 * z) ** 2 + (YY - 60) ** 2) / (2 * (15 + 5 * c) ** 2))).astype(np.uint16)


def imagej_stack(path):
    """2 channels x 3 slices of 12-bit data in 16-bit pages, written by Pillow the way ImageJ does."""
    pages = [Image.fromarray(blob(c, z)) for z in range(3) for c in range(2)]
    desc = "ImageJ=1.54f\nimages=6\nchannels=2\nslices=3\nhyperstack=true\nmode=composite\nunit=micron\nspacing=2.0\n"
    pages[0].save(path, save_all=True, append_images=pages[1:], tiffinfo={270: desc, 282: 1 / 0.325, 283: 1 / 0.325, 296: 1})


def test_scientific_greys_are_shown_with_contrast(tmp_path):
    p = tmp_path / "cells.tif"
    imagej_stack(p)
    r = processing.process_file(str(p))
    m = r["meta"]
    assert "error" not in r and (r["width"], r["height"]) == (160, 120) and m["bits"] == 16 and m["pages"] == 6
    assert "frames" not in m                                      # pages, not an animation
    assert m["display"]["contrast"] == "auto" and m["display"]["data"][1] <= 3700
    assert m["science"] == {"format": "ImageJ", "channels": 2, "slices": 3, "images": 6, "pixel_size": "0.325 µm", "z_step": "2 µm"}
    thumb = Image.open(io.BytesIO(r["thumbs"][256]))
    lo, hi = thumb.convert("L").getextrema()
    assert hi > 200 and lo < 30                                   # not the near-black picture a plain /256 gives
    assert tiff.pages(str(p))["labels"] == ["C1 Z1", "C2 Z1", "C1 Z2", "C2 Z2", "C1 Z3", "C2 Z3"]
    # a 16-bit height map that uses its range stays linear
    Image.fromarray((XX * 400).astype(np.uint16)).save(tmp_path / "height.png")
    m = processing.process_file(str(tmp_path / "height.png"))["meta"]
    assert m["bits"] == 16 and "display" not in m


def test_display_rules():
    pic, how = tiff.display(np.linspace(0, 1, 100, dtype=np.float32).reshape(10, 10))
    assert how is None and pic.getextrema() == (0, 255)            # floats in 0..1: as they are
    pic, how = tiff.display(np.linspace(-40, 25, 100, dtype=np.float32).reshape(10, 10))
    assert how["contrast"] == "auto" and pic.mode == "L"           # temperatures: stretched
    pic, how = tiff.display(np.full((4, 4, 3), np.nan, np.float32))
    assert how == {"contrast": "empty"}
    pic, how = tiff.display(np.dstack([np.linspace(0, 6, 64, dtype=np.float32).reshape(8, 8)] * 3))
    assert how["contrast"].startswith("tone-mapped") and pic.mode == "RGB"


def test_float_colour_needs_tifffile_and_says_so(tmp_path, monkeypatch):
    tifffile = pytest.importorskip("tifffile")
    p = tmp_path / "render.tif"
    tifffile.imwrite(p, np.dstack([XX / 40, YY / 40, np.full(XX.shape, 0.5)]).astype(np.float32), compression="zlib", photometric="rgb")
    r = processing.process_file(str(p))
    assert "error" not in r and r["meta"]["sample"] == "float" and r["meta"]["display"]["contrast"].startswith("tone-mapped")
    assert (r["width"], r["height"]) == (160, 120) and not r["meta"].get("placeholder")
    monkeypatch.setattr(tiff, "_tifffile", lambda: None)
    r = processing.process_file(str(p))
    assert r["meta"]["placeholder"] and "tifffile" in r["meta"]["preview_note"]


def test_pyramids_ome_and_geotiff(tmp_path):
    tifffile = pytest.importorskip("tifffile")
    rgb = np.kron(np.dstack([XX % 256, YY % 256, (XX + YY) % 256]).astype(np.uint8), np.ones((10, 10, 1), np.uint8))   # 1600 x 1200
    cog = tmp_path / "ortho.tif"
    with tifffile.TiffWriter(cog) as tw:
        tw.write(rgb, tile=(256, 256), compression="zlib", extratags=[
            (33550, "d", 3, (0.0001, 0.0001, 0.0), True), (33922, "d", 6, (0, 0, 0, 16.6, 49.2, 0), True),
            (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 2, 1025, 0, 1, 1, 2048, 0, 1, 4326), True)])
        tw.write(rgb[::4, ::4], subfiletype=1, tile=(256, 256), compression="zlib")
    pic, full, note = tiff.page_image(str(cog), 0, 256)
    assert full == (1600, 1200) and note["level"] == [400, 300] and pic.size == (400, 300)
    assert tiff.pages(str(cog))["count"] == 1                                    # the overview is not a page
    m = processing.process_file(str(cog), (256,))["meta"]
    assert m["geo"]["crs"] == "EPSG:4326" and m["geo"]["pixel_size"] == "0.0001°"
    assert m["geo"]["lat"] == pytest.approx(49.14) and m["geo"]["lon"] == pytest.approx(16.68)
    assert m["level"] == [400, 300] and m["tiled"] and m["compression"] == "ZIP"

    ome = tmp_path / "slide.ome.tif"
    big = (np.random.default_rng(1).random((1024, 1536)) * 4000).astype(np.uint16)
    with tifffile.TiffWriter(ome) as tw:
        tw.write(big, subifds=1, tile=(256, 256), metadata={"axes": "YX", "PhysicalSizeX": 0.25, "PhysicalSizeXUnit": "µm",
                                                            "Channel": {"Name": ["DAPI"]}})
        tw.write(big[::4, ::4], subfiletype=1, tile=(256, 256))
    r = processing.process_file(str(ome), (256,))
    m = r["meta"]
    assert (r["width"], r["height"]) == (1536, 1024) and m["level"] == [384, 256] and m["display"]["contrast"] == "auto"
    assert m["science"]["format"] == "OME-TIFF" and m["science"]["pixel_size"] == "0.25 µm" and m["science"]["channel_names"] == ["DAPI"]


def test_big_tiffs_are_read_from_disk(tmp_path, monkeypatch):
    p = tmp_path / "scan.tif"
    Image.fromarray(np.dstack([XX % 256, YY % 256, XX % 7 * 30]).astype(np.uint8)).save(p, compression="tiff_lzw")
    monkeypatch.setattr(tiff, "BIG", 1000)                          # "big" for this test
    seen = []
    real = Image.open

    def spy(fp, *a, **k):
        seen.append(fp)
        return real(fp, *a, **k)
    monkeypatch.setattr(Image, "open", spy)
    r = processing.process_file(str(p))
    assert "error" not in r and r["hash"] == hashlib.blake2b(p.read_bytes(), digest_size=16).hexdigest()
    assert seen and isinstance(seen[0], str)                        # opened by path, not from bytes in memory
    assert processing.render_png(str(p))[:8] == b"\x89PNG\r\n\x1a\n"


def test_pages_in_the_viewer_and_lists(tmp_path):
    lib = tmp_path / "lib"
    lib.mkdir()
    imagej_stack(lib / "cells.tif")
    db = Database(str(tmp_path / "data"))
    db.add_root(str(lib), "library")
    sc = Scanner(db, workers=1)
    sc.request_scan()
    t = time.time()
    while not (sc.status()["phase"] == "idle" and sc.status()["finished"]) and time.time() - t < 60:
        time.sleep(0.05)
    c = TestClient(create_app(db, sc, 8765), base_url=BASE)
    fid = c.get("/api/items").json()["ids"][0]
    p = c.get(f"/api/items/{fid}/pages").json()
    assert p["count"] == 6 and p["labels"][3] == "C2 Z2" and p["pages"][0] == [160, 120]
    r = c.get(f"/api/items/{fid}/page/3", params={"s": 400})
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    assert Image.open(io.BytesIO(r.content)).size == (160, 120)
    assert c.get(f"/api/items/{fid}/page/9").status_code == 404
    assert c.get(f"/api/items/{fid}/page/2/info").json() == {"index": 2, "width": 160, "height": 120}
    row = inventory.rows(db, [fid])[0]
    assert row["pixel_size"] == "0.325 µm" and row["pages_or_frames"] == 6 and row["bit_depth"] == 16


def test_big_uncompressed_pages_are_sampled_from_disk(tmp_path, monkeypatch):
    pytest.importorskip("tifffile")
    p = tmp_path / "plain.tif"
    Image.fromarray(np.dstack([XX % 256, YY % 256, np.zeros_like(XX)]).astype(np.uint8)).save(p)   # uncompressed
    monkeypatch.setattr(tiff, "MAP_FROM", 1000)
    called = []
    real = tiff.read_tifffile
    monkeypatch.setattr(tiff, "read_tifffile", lambda *a: called.append(a) or real(*a))
    pic, full, note = tiff.page_image(str(p), 0, 40)
    assert called and full == (160, 120) and pic.size == (80, 60) and pic.getpixel((10, 0))[0] == 20
    Image.new("CMYK", (160, 120), (0, 255, 255, 0)).save(tmp_path / "cmyk.tif")          # CMYK stays with Pillow
    called.clear()
    pic, *_ = tiff.page_image(str(tmp_path / "cmyk.tif"), 0, 40)
    assert not called and pic.mode == "CMYK"

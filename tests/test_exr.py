"""OpenEXR: passes (render passes, AOVs, layers) grouped and shown the way each makes sense, every
compression through OpenEXR in imagecodecs, multi-part files, and what happens without imagecodecs."""

from __future__ import annotations

import io
import struct
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from kurator import exr, processing
from kurator.db import Database
from kurator.handlers import handler_for
from kurator.scanner import Scanner
from kurator.server import create_app
from tests.test_v15 import _exr

BASE = "http://127.0.0.1:8765"
H = {"origin": BASE}
YY, XX = np.mgrid[0:24, 0:32].astype(np.float32)
needs_openexr = pytest.mark.skipif(exr._ic() is None, reason="imagecodecs with OpenEXR (Python 3.12+)")


def render_passes():
    """A render with beauty, a diffuse pass, depth, normals, a Cryptomatte and a mask."""
    f16 = np.float16
    ids = np.where(XX < 16, np.float32(1.5e-3), np.float32(-7.25e7))
    return {"R": (XX / 4).astype(f16), "G": (YY / 12).astype(f16), "B": np.full(XX.shape, 0.2, f16), "A": np.ones(XX.shape, f16),
            "Z": (10 + XX).astype(np.float32),
            "diffuse.R": np.full(XX.shape, 0.5, f16), "diffuse.G": np.full(XX.shape, 0.25, f16), "diffuse.B": np.zeros(XX.shape, f16),
            "N.X": np.full(XX.shape, 1, f16), "N.Y": np.zeros(XX.shape, f16), "N.Z": np.full(XX.shape, -1, f16),
            "CryptoObject00.R": ids, "CryptoObject00.G": np.ones(XX.shape, np.float32),
            "CryptoObject00.B": ids, "CryptoObject00.A": np.zeros(XX.shape, np.float32),
            "mask": (XX > 10).astype(f16)}


def multipart(parts: list[tuple[str, dict[str, np.ndarray]]]) -> bytes:
    """A minimal multi-part scanline OpenEXR (uncompressed), as Nuke or Houdini write render passes."""
    def attr(name, typ, val):
        return name.encode() + b"\0" + typ.encode() + b"\0" + struct.pack("<i", len(val)) + val
    heads, tables = b"", []
    for name, chans in parts:
        names = sorted(chans)
        h, w = next(iter(chans.values())).shape
        chl = b"".join(n.encode() + b"\0" + struct.pack("<iB3xii", 1 if chans[n].dtype == np.float16 else 2, 0, 1, 1) for n in names) + b"\0"
        heads += (attr("channels", "chlist", chl) + attr("chunkCount", "int", struct.pack("<i", h))
                  + attr("compression", "compression", b"\0") + attr("dataWindow", "box2i", struct.pack("<4i", 0, 0, w - 1, h - 1))
                  + attr("displayWindow", "box2i", struct.pack("<4i", 0, 0, w - 1, h - 1)) + attr("lineOrder", "lineOrder", b"\0")
                  + attr("name", "string", name.encode()) + attr("pixelAspectRatio", "float", struct.pack("<f", 1))
                  + attr("screenWindowCenter", "v2f", struct.pack("<2f", 0, 0)) + attr("screenWindowWidth", "float", struct.pack("<f", 1))
                  + attr("type", "string", b"scanlineimage") + b"\0")
        tables.append([(y, b"".join(chans[n][y].tobytes() for n in names)) for y in range(h)])
    head = b"\x76\x2f\x31\x01" + struct.pack("<I", 2 | 0x1000) + heads + b"\0"
    pos = len(head) + 8 * sum(len(t) for t in tables)
    offsets, body = [], b""
    for k, t in enumerate(tables):
        for y, raw in t:
            chunk = struct.pack("<iii", k, y, len(raw)) + raw
            offsets.append(pos + len(body))
            body += chunk
    return head + struct.pack(f"<{len(offsets)}Q", *offsets) + body


def test_passes_are_grouped():
    data = _exr(render_passes())
    got = [(p["label"], p["kind"], p["channels"]) for p in exr.describe(data)]
    assert got == [("RGBA", "colour", ["R", "G", "B", "A"]), ("diffuse", "colour", ["R", "G", "B"]),   # colour first
                   ("Z", "depth", ["Z"]), ("mask", "data", ["mask"]),
                   ("CryptoObject00", "id", ["R", "G", "B", "A"]), ("N", "vector", ["X", "Y", "Z"])]
    loaded = handler_for(".exr").load(data, "shot.exr", None)
    assert loaded.meta["passes"] == 6 and loaded.size == (32, 24) and loaded.image.mode == "RGB"   # opaque: no alpha kept
    assert loaded.image.getpixel((30, 2))[0] > loaded.image.getpixel((1, 2))[0] + 60     # tone-mapped, brighter right


def test_each_pass_is_shown_as_it_makes_sense(tmp_path):
    data = _exr(render_passes(), 3)
    p = tmp_path / "shot.exr"
    p.write_bytes(data)
    pages = exr.pages(str(p))
    assert pages["labels"] == ["RGBA", "diffuse", "Z", "mask", "CryptoObject00", "N"] and pages["what"] == "passes"
    pic = lambda i: Image.open(io.BytesIO(exr.render(str(p), i, 64))).convert("RGB")  # noqa: E731
    depth = pic(2)
    assert depth.getpixel((0, 5))[0] < 25 and depth.getpixel((31, 5))[0] > 230         # near dark, far bright (WebP: roughly)
    normal = pic(5).getpixel((5, 5))
    assert normal[0] > 230 and 110 < normal[1] < 145 and normal[2] < 25                # +X red, 0 grey, -Z dark
    ids = pic(4)
    a, b = ids.getpixel((2, 2)), ids.getpixel((28, 2))
    near = lambda x, y: max(abs(i - j) for i, j in zip(x, y)) <= 10  # noqa: E731
    assert not near(a, b) and near(a, ids.getpixel((10, 20))) and max(a) > 60          # one flat colour per ID
    assert pic(1).getpixel((5, 5))[0] > pic(1).getpixel((5, 5))[2]
    rgb, size, info = exr.floats(str(p), 2, 64)
    assert size == (32, 24) and info["kind"] == "depth" and rgb[0, 0, 0] == 10 and rgb.shape[2] == 3
    with pytest.raises(exr.ExrError):
        exr.render(str(p), 9, 64)


@needs_openexr
@pytest.mark.parametrize("comp", ["piz", "pxr24", "b44", "dwaa", "dwab", "zip"])
def test_every_compression_through_openexr(tmp_path, comp):
    ic = exr._ic()
    rgb = np.dstack([XX / 4, YY / 12, np.full(XX.shape, 0.2)]).astype(np.float16)
    p = tmp_path / f"{comp}.exr"
    p.write_bytes(ic.exr_encode(rgb, compression=comp))
    r = processing.process_file(str(p))
    assert "error" not in r and not r["meta"].get("placeholder") and (r["width"], r["height"]) == (32, 24)
    assert r["meta"]["compression"].upper() == comp.upper() and r["meta"]["brightest"] > 3
    got, _size, _info = exr.floats(str(p), 0, None)
    tol = 0.05 if comp in ("pxr24", "zip", "piz") else 0.6                              # B44 / DWA are lossy
    assert np.abs(got - rgb.astype(np.float32)).max() <= tol


@needs_openexr
def test_multipart_files(tmp_path):
    z = (5 + XX).astype(np.float32)
    data = multipart([("beauty", {"R": np.full(XX.shape, 2, np.float16), "G": np.zeros(XX.shape, np.float16),
                                  "B": np.zeros(XX.shape, np.float16)}),
                      ("depth", {"Z": z}),
                      ("motion", {"motion.u": XX.astype(np.float16), "motion.v": -YY.astype(np.float16)})])
    p = tmp_path / "multi.exr"
    p.write_bytes(data)
    assert [(x["label"], x["kind"]) for x in exr.describe(data)] == [("beauty", "colour"), ("depth", "depth"), ("motion", "vector")]
    r = processing.process_file(str(p))
    assert r["meta"]["parts"] == 3 and r["meta"]["passes"] == 3 and not r["meta"].get("placeholder")
    rgb, _s, info = exr.floats(str(p), 1, None)
    assert info["label"] == "depth" and np.array_equal(rgb[..., 0], z)


def test_without_openexr(tmp_path, monkeypatch):
    monkeypatch.setattr(exr, "_ic", lambda: None)
    lay = {"R": np.ones((8, 8), np.float16), "G": np.ones((8, 8), np.float16), "B": np.ones((8, 8), np.float16)}
    piz = bytearray(_exr(lay))
    piz[piz.index(b"compression\0compression\0") + 28] = 4
    m = handler_for(".exr").load(bytes(piz), "p.exr", None).meta
    assert m["placeholder"] and "PIZ" in m["preview_note"] and "imagecodecs" in m["preview_note"]
    m = handler_for(".exr").load(multipart([("a", {"Y": np.ones((4, 4), np.float16)})]), "m.exr", None).meta
    assert m["placeholder"] and "multi-part" in m["preview_note"]
    deep = bytearray(_exr(lay))
    deep[4:8] = struct.pack("<I", 2 | 0x800)
    assert "deep" in handler_for(".exr").load(bytes(deep), "d.exr", None).meta["preview_note"]
    assert handler_for(".exr").load(_exr(lay), "ok.exr", None).meta.get("placeholder") is None   # own reader still works


def test_passes_in_the_app(tmp_path):
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "shot.exr").write_bytes(_exr(render_passes(), 3))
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
    assert p["count"] == 6 and p["kinds"][2] == "depth"
    r = c.get(f"/api/items/{fid}/page/2", params={"s": 64})
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    assert c.get(f"/api/items/{fid}/page/4/info").json() == {"index": 4, "width": 32, "height": 24}
    assert c.get(f"/api/items/{fid}").json()["meta"]["passes"] == 6

"""Output preview (kurator/output.py, kurator/ghostscript.py): inks from Photoshop spot channels,
TIFFs, CMYK pictures and Ghostscript's separations; spot colours named in PDF and EPS files; the
print simulation; the Ghostscript version rule; the endpoints. Ghostscript itself isn't needed: a
stand-in script answers like it (and a real one, when installed, is tested at the end)."""

from __future__ import annotations

import json
import os
import struct
import sys
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from kurator import ghostscript, output, psdfile
from kurator.db import Database
from kurator.scanner import Scanner
from kurator.server import create_app

BASE = "http://127.0.0.1:8765"
H = {"Origin": BASE}


# ------------------------------------------------------------------ Photoshop files with spot channels
def _resource(rid: int, data: bytes) -> bytes:
    return b"8BIM" + struct.pack(">H", rid) + b"\0\0" + struct.pack(">I", len(data)) + data + b"\0" * (len(data) % 2)


def _names(names) -> bytes:
    out = b""
    for n in names:
        u = (n + "\0").encode("utf-16-be")
        out += struct.pack(">I", len(u) // 2) + u
    return out


def _display(chans) -> bytes:
    """[(space, (v1..v4), solidity 0..100, kind)] -> resource 1077."""
    out = struct.pack(">I", 1)
    for space, vals, opacity, kind in chans:
        out += struct.pack(">H4HHB", space, *vals, opacity, kind)
    return out


def psd(mode: int, colour: list[np.ndarray], extra: list[np.ndarray], names=(), display=(), layers: int = 0) -> bytes:
    """A minimal PSD: channels stored as Photoshop does (CMYK and spot channels: 0 = full ink)."""
    h, w = (colour or extra)[0].shape
    chans = colour + extra
    head = b"8BPS" + struct.pack(">H6xHIIHH", 1, len(chans), h, w, 8, mode)
    res = (_resource(1045, _names(names)) if names else b"") + (_resource(1077, _display(display)) if display else b"")
    lm = b""
    if layers:
        li = struct.pack(">h", layers)                   # just a layer count (negative: merged transparency first)
        lm = struct.pack(">I", 2) + li + b"\0\0"
        lm = struct.pack(">I", len(lm)) + lm
    else:
        lm = struct.pack(">I", 0)
    data = struct.pack(">H", 0) + b"".join(c.astype(np.uint8).tobytes() for c in chans)
    return head + struct.pack(">I", 0) + struct.pack(">I", len(res)) + res + lm + data


def _rect(h, w, box, v=255):
    a = np.zeros((h, w), np.uint8)
    y0, x0, y1, x1 = box
    a[y0:y1, x0:x1] = v
    return a


def test_photoshop_cmyk_with_spot_channels(tmp_path):
    h, w = 40, 60
    cyan = _rect(h, w, (0, 0, 40, 30))
    pantone = _rect(h, w, (10, 20, 30, 50))
    white = _rect(h, w, (0, 0, 40, 60), 200)
    stored = [255 - cyan, np.full((h, w), 255), np.full((h, w), 255), np.full((h, w), 255)]     # Photoshop: inverted
    p = tmp_path / "spots.psd"
    p.write_bytes(psd(4, stored, [255 - pantone, 255 - white, np.full((h, w), 255)],
                      names=["PANTONE 185 C", "White underbase", "Selection"],
                      display=[(2, (65535, 5898, 15729, 65535), 0, 2), (0, (65535, 65535, 65535, 0), 90, 2), (0, (0, 0, 0, 0), 50, 0)]))
    hd = psdfile.sections(str(p))
    extra = psdfile.extra_channels(hd)
    assert [(e["name"], e["kind"]) for e in extra] == [("PANTONE 185 C", "spot"), ("White underbase", "spot"), ("Selection", "alpha")]
    im, size = psdfile.merged(str(p), None, hd)
    assert im.mode == "CMYK" and size == (w, h)                      # a spot channel is not transparency
    r = output.separations(str(p), ".psd")
    assert [i["name"] for i in r["inks"]] == ["Cyan", "Magenta", "Yellow", "Black", "PANTONE 185 C", "White underbase"]
    assert [i["kind"] for i in r["inks"]][4:] == ["spot", "white"] and r["inks"][5]["opacity"] == 0.9
    red = r["inks"][4]["rgb"]
    assert red[0] > 180 and red[1] < 90                              # CMYK 0/91/76/0: a red
    assert (r["planes"][0] == cyan).all() and (r["planes"][4] == pantone).all() and (r["planes"][5] == white).all()
    assert r["inks"][1]["coverage"] == 0 and abs(r["inks"][4]["coverage"] - pantone.mean() / 255) < 1e-3
    pr = output.probe(str(p), ".psd", {}, None)
    assert pr["ok"] and pr["spots"] == ["PANTONE 185 C", "White underbase"]


def test_photoshop_rgb_spots_transparency_and_multichannel(tmp_path):
    h, w = 20, 20
    rgb = [np.full((h, w), 200, np.uint8)] * 3
    alpha = _rect(h, w, (0, 0, 20, 10))
    spot = _rect(h, w, (5, 5, 15, 15))
    p = tmp_path / "rgb.psd"
    p.write_bytes(psd(3, rgb, [alpha, 255 - spot], names=["Gold"], display=[(0, (55000, 45000, 10000, 0), 100, 2)], layers=-1))
    hd = psdfile.sections(str(p))
    assert [e["kind"] for e in psdfile.extra_channels(hd)] == ["transparency", "spot"]
    im, _ = psdfile.merged(str(p), None, hd)
    assert im.mode == "RGBA" and im.getpixel((15, 2))[3] == 0 and im.getpixel((2, 2))[3] == 255
    r = output.separations(str(p), ".psd")
    assert [i["name"] for i in r["inks"]] == ["Gold"] and r["inks"][0]["opacity"] == 1.0 and (r["planes"][0] == spot).all()
    assert not output.probe(str(tmp_path / "rgb.psd"), ".psd", {}, None)["process"]
    plain = tmp_path / "plain.psd"
    plain.write_bytes(psd(3, rgb, []))
    with pytest.raises(output.OutputError):
        output.separations(str(plain), ".psd")
    assert not output.probe(str(plain), ".psd", {}, None)["ok"]
    # multichannel: every channel an ink; the preview mixes them
    m = tmp_path / "multi.psd"
    m.write_bytes(psd(7, [], [255 - _rect(h, w, (0, 0, 20, 10)), 255 - _rect(h, w, (0, 10, 20, 20))], names=["Blue", "Orange"],
                      display=[(0, (0, 0, 65535, 0), 0, 2), (0, (65535, 32768, 0, 0), 0, 2)]))
    im, _ = psdfile.merged(str(m))
    left, right = im.getpixel((2, 10)), im.getpixel((17, 10))
    assert left[2] > 200 and left[0] < 40 and right[0] > 200 and right[2] < 40


def test_tiff_with_photoshop_spot_channels(tmp_path):
    tifffile = pytest.importorskip("tifffile")
    h, w = 16, 24
    cmyk = np.zeros((h, w, 5), np.uint8)
    cmyk[..., 1] = 255                                                # magenta everywhere
    cmyk[4:12, 4:12, 4] = 255                                         # the spot (CMYK TIFF: ink amounts)
    res = _resource(1045, _names(["Varnish gloss"])) + _resource(1077, _display([(0, (60000, 60000, 60000, 0), 0, 2)]))
    p = tmp_path / "spot.tif"
    tifffile.imwrite(p, cmyk, photometric="separated", extrasamples=[0], extratags=[(34377, 1, len(res), res, True)])
    r = output.separations(str(p), ".tif")
    assert [i["name"] for i in r["inks"]] == ["Cyan", "Magenta", "Yellow", "Black", "Varnish gloss"]
    assert r["inks"][4]["kind"] == "technical" and r["planes"][4][8, 8] == 255 and r["planes"][4][0, 0] == 0
    assert output.probe(str(p), ".tif", {"mode": "CMYK"}, None)["spots"] == ["Varnish gloss"]


def test_spot_colours_named_in_pdf_and_eps():
    pdf = (b"%PDF-1.6\n5 0 obj [/Separation /PANTONE#20185#20C /DeviceCMYK << /C0 [0 0 0 0] /C1 [0 0.91 0.76 0] /FunctionType 2 /Domain [0 1] /N 1 >>]\nendobj\n"
           b"6 0 obj [/Separation /Gold /DeviceCMYK 12 0 R]\nendobj\n12 0 obj << /FunctionType 2 /Domain [0 1] /C0 [0 0 0 0] /C1 [0 0.2 0.8 0.3] /N 1 >>\nendobj\n"
           b"7 0 obj [/Separation /Mint [/Lab << /WhitePoint [0.9642 1 0.8249] /Range [-128 127 -128 127] >>] << /C1 [88 -40 10] /FunctionType 2 /N 1 /C0 [100 0 0] /Domain [0 1] >>]\nendobj\n")
    c = output.pdf_spot_colours(pdf)
    assert set(c) == {"PANTONE 185 C", "Gold", "Mint"}
    assert c["PANTONE 185 C"][0] > 180 and c["PANTONE 185 C"][1] < 90
    assert c["Gold"][0] > c["Gold"][2] and c["Mint"][1] > c["Mint"][0]
    eps = "%!PS-Adobe-3.0 EPSF-3.0\n%%DocumentCustomColors: (Spot Blue)\n%%CMYKCustomColor: 1 0.5 0 0 (Spot Blue)\n%%+ 0 0 0 0 (Opaque White)\n%%EndComments\n"
    d = output.dsc_spot_colours(eps)
    assert d["Spot Blue"][2] > d["Spot Blue"][0] and d["Opaque White"] == (255, 255, 255)


def test_the_print_simulation():
    plane = np.full((1, 2, 2), 255, np.uint8)
    cyan = output.process_inks()[0]
    out = output.composite(plane, [cyan])
    assert tuple(out[0, 0]) == pytest.approx((0, 174, 239), abs=2)                 # full cyan on white paper: cyan
    out = output.composite(plane, [cyan], substrate=(20, 20, 20))
    assert out[0, 0].max() < 30                                                    # a transparent ink on black: nothing
    white = output._ink("White", (255, 255, 255), "spot", 0)
    assert white["kind"] == "white" and white["opacity"] == 0.85
    assert output.composite(plane, [white], substrate=(20, 20, 20))[0, 0, 0] > 200       # opaque white covers
    red = output._ink("Red", (220, 20, 20), "spot", 1.0)
    two = np.full((2, 1, 1), 255, np.uint8)
    assert output.composite(two, [red, white], substrate=(0, 0, 0))[0, 0, 1] > 200       # printed last: white on top
    assert output.composite(two, [white, red], substrate=(0, 0, 0))[0, 0, 0] > 200
    under = output.composite(plane, [cyan], substrate=(0, 0, 0), underbase=True)
    assert under[0, 0, 2] > 150                                                    # an underbase makes cyan show on black
    assert output._ink("Die line", (0, 0, 0))["kind"] == "technical"


# ------------------------------------------------------------------ Ghostscript, played by a stand-in
FAKE = r'''#!{python}
import sys, os, json
args = sys.argv[1:]
with open(os.environ["FAKE_GS_LOG"], "a") as f:
    f.write(json.dumps(args) + "\n")
if args == ["--version"]:
    print(os.environ.get("FAKE_GS_VERSION", "10.08.0")); sys.exit(0)
from PIL import Image
out = [a.split("=", 1)[1] for a in args if a.startswith("-sOutputFile=")][0]
dev = [a.split("=", 1)[1] for a in args if a.startswith("-sDEVICE=")][0]
if "-dSAFER" not in args:
    sys.exit(9)
off = "-dOverprint=/disable" in args
if dev == "png16m":
    Image.new("RGB", (40, 30), (200, 30, 30)).save(out); sys.exit(0)
base = out[:-4]
def sep(name, box):
    im = Image.new("L", (40, 30), 255)                    # as on film: black = ink (tiffsep writes min-is-white)
    if box:
        im.paste(0, box)
    im.save(f"{{base}}({{name}}).tif")
Image.new("CMYK", (40, 30)).save(out)
sep("Cyan", (0, 0, 20 if off else 30, 30))                 # overprint off: the spot knocks the cyan out
sep("Magenta", None); sep("Yellow", None); sep("Black", None)
sep("PANTONE 185 C", (20, 0, 40, 30))
sep("Opaque White", None)
print("%%SeparationName: PANTONE 185 C CMYK = [ 0 29812 24897 0 ]")
'''


@pytest.fixture
def fake_gs(tmp_path, monkeypatch):
    if os.name == "nt":
        pytest.skip("the stand-in is a script with a #! line")
    exe = tmp_path / "bin" / "gs"
    exe.parent.mkdir()
    exe.write_text(FAKE.format(python=sys.executable))
    exe.chmod(0o755)
    log = tmp_path / "gs.log"
    monkeypatch.setenv("KURATOR_GHOSTSCRIPT", str(exe))
    monkeypatch.setenv("FAKE_GS_LOG", str(log))
    monkeypatch.setenv("KURATOR_GHOSTSCRIPT_ALLOW_OLD", "0")
    ghostscript._versions.clear()
    yield log
    ghostscript._versions.clear()


def _pdf_with_spot() -> bytes:
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 300] /Contents 4 0 R /Resources << /ColorSpace << /CS0 5 0 R >> "
            b"/ExtGState << /OP << /OP true /op true /OPM 1 >> >> >> >>",
            None,
            b"[/Separation /PANTONE#20185#20C /DeviceCMYK << /FunctionType 2 /Domain [0 1] /C0 [0 0 0 0] /C1 [0 0.91 0.76 0] /N 1 >>]"]
    content = b"1 0 0 0 k 0 0 300 300 re f /OP gs /CS0 cs 1 scn 200 0 200 300 re f"
    objs[3] = b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream"
    out, offs = b"%PDF-1.6\n", []
    for k, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % k + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % x for x in offs)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return out


def test_ghostscript_version_rule(fake_gs, monkeypatch):
    s = ghostscript.status()
    assert s["ok"] and s["version"] == "10.08.0" and not s["old"]
    monkeypatch.setenv("FAKE_GS_VERSION", "10.02.1")
    ghostscript._versions.clear()
    s = ghostscript.status()
    assert s["found"] and s["old"] and not s["ok"] and ghostscript.usable() is None
    assert "older than 10.08.0" in ghostscript.why_not()
    with pytest.raises(ghostscript.GhostscriptError):
        ghostscript.run(["-sDEVICE=png16m"], __file__)
    monkeypatch.setenv("KURATOR_GHOSTSCRIPT_ALLOW_OLD", "1")
    assert ghostscript.status()["ok"]
    monkeypatch.setenv("KURATOR_GHOSTSCRIPT", "off")
    assert not ghostscript.status()["found"]


def test_separations_through_ghostscript(fake_gs, tmp_path):
    p = tmp_path / "spot.pdf"
    p.write_bytes(_pdf_with_spot())
    r = output.separations(str(p), ".pdf")
    assert [i["name"] for i in r["inks"]] == ["Cyan", "Magenta", "Yellow", "Black", "PANTONE 185 C", "Opaque White"]
    assert r["source"] == "ghostscript" and r["planes"].shape == (6, 30, 40)
    assert r["planes"][0][:, :30].min() == 255 and r["planes"][0][:, 30:].max() == 0      # the film inverted back to ink
    spot = r["inks"][4]
    assert spot["rgb"][0] > 180 and spot["rgb"][1] < 90 and "guessed" not in spot          # its colour from the PDF
    assert r["inks"][5]["kind"] == "white" and r["inks"][5].get("empty")
    calls = [json.loads(ln) for ln in fake_gs.read_text().splitlines()]
    run = [c for c in calls if c != ["--version"]][-1]
    assert run[:2] == ["-dSAFER", "-dBATCH"] and "-sDEVICE=tiffsep" in run and "-dUseCropBox" in run and run[-2:] == ["-f", str(p)]
    mask = output.overprint_check(str(p), ".pdf")
    assert mask[:, 20:30].all() and not mask[:, :20].any() and not mask[:, 30:].any()       # cyan under the spot
    img = ghostscript.render(str(p), ".pdf", 0, 400)
    assert img.size == (40, 30)


def test_output_endpoints_and_postscript(fake_gs, tmp_path):
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "spot.pdf").write_bytes(_pdf_with_spot())
    (lib / "doc.ps").write_bytes(b"%!PS-Adobe-3.0\n%%BoundingBox: 0 0 400 300\n%%Pages: 3\n%%EndComments\nshowpage\nshowpage\nshowpage\n")
    Image.new("RGB", (30, 20), (10, 200, 90)).save(lib / "screen.png")
    h, w = 20, 30
    (lib / "spots.psd").write_bytes(psd(4, [np.full((h, w), 255)] * 4, [255 - _rect(h, w, (0, 0, 10, 10))], names=["Gold"],
                                        display=[(0, (55000, 45000, 10000, 0), 0, 2)]))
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
    assert c.get("/api/state").json()["ghostscript"] is True
    assert c.get("/api/settings").json()["ghostscript"]["version"] == "10.08.0"
    pr = c.get(f"/api/items/{ids['spot.pdf']}/output/probe").json()
    assert pr["ok"] and pr["ghostscript"]
    body = c.get(f"/api/items/{ids['spot.pdf']}/output").content
    assert body[:4] == b"KSEP"
    hl = struct.unpack_from("<I", body, 4)[0]
    head = json.loads(body[8:8 + hl])
    assert head["source"] == "ghostscript" and head["overprint_check"] and len(head["inks"]) == 6
    assert len(body) == 8 + hl + 6 * head["width"] * head["height"]
    r = c.get(f"/api/items/{ids['spot.pdf']}/output/overprint")
    assert r.status_code == 200 and 0.2 < float(r.headers["X-Overprint-Share"]) < 0.3
    body = c.get(f"/api/items/{ids['spots.psd']}/output").content
    head = json.loads(body[8:8 + struct.unpack_from("<I", body, 4)[0]])
    assert [i["name"] for i in head["inks"]][-1] == "Gold" and not head["overprint_check"]
    assert c.get(f"/api/items/{ids['spots.psd']}/output/overprint").status_code == 415
    assert not c.get(f"/api/items/{ids['screen.png']}/output/probe").json()["ok"]
    assert c.get(f"/api/items/{ids['screen.png']}/output").status_code == 415
    # PostScript: a preview and pages, through Ghostscript
    d = c.get(f"/api/items/{ids['doc.ps']}").json()
    assert d["meta"]["preview"] == "ghostscript" and d["meta"]["pages"] == 3
    pages = c.get(f"/api/items/{ids['doc.ps']}/pages").json()
    assert pages["count"] == 3 and pages["pages"][0] == [533, 400]
    pg = c.get(f"/api/items/{ids['doc.ps']}/page/2", params={"s": 200})
    assert pg.status_code == 200 and pg.headers["content-type"] == "image/webp"
    assert c.get(f"/api/items/{ids['doc.ps']}/page/5").status_code == 404
    assert c.put("/api/settings", headers=H, json={"gs_allow_old": True}).status_code == 200
    assert os.environ["KURATOR_GHOSTSCRIPT_ALLOW_OLD"] == "1"
    c.put("/api/settings", headers=H, json={"gs_allow_old": False})


# ------------------------------------------------------------------ the real thing, when installed
def test_real_ghostscript_separations(tmp_path, monkeypatch):
    monkeypatch.delenv("KURATOR_GHOSTSCRIPT", raising=False)
    exe = ghostscript.find()                                      # as Kurator finds it: PATH, then Program Files\gs
    if not exe:
        pytest.skip("Ghostscript not found (not on the PATH, not in Program Files\\gs)")
    monkeypatch.setenv("KURATOR_GHOSTSCRIPT", exe)
    monkeypatch.setenv("KURATOR_GHOSTSCRIPT_ALLOW_OLD", "1")       # a test machine's distribution package
    p = tmp_path / "spot.pdf"
    p.write_bytes(_pdf_with_spot())
    r = output.separations(str(p), ".pdf", max_side=400)
    names = [i["name"] for i in r["inks"]]
    assert names[:4] == ["Cyan", "Magenta", "Yellow", "Black"] and "PANTONE 185 C" in names
    k = names.index("PANTONE 185 C")
    h, w = r["planes"].shape[1:]
    cyan, spot = r["planes"][0], r["planes"][k]
    assert cyan[h // 2, int(w * 0.1)] > 200 and cyan[h // 2, int(w * 0.95)] < 20
    assert spot[h // 2, int(w * 0.9)] > 200 and spot[h // 2, int(w * 0.2)] < 20
    assert cyan[h // 2, int(w * 0.62)] > 200                                       # overprinted: cyan stays under the spot
    mask = output.overprint_check(str(p), ".pdf", max_side=400)
    assert mask[h // 2, int(w * 0.62)] and not mask[h // 2, int(w * 0.1)]

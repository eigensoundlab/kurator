"""Output preview: the inks a file prints with - process (cyan, magenta, yellow, black) and spot
colours - one plane each, for the viewer's Output view (separations, overprint, total ink) and its
screen-print simulation (inks in print order, opaque or transparent, on paper or a garment, with a
white underbase).

Where the inks come from:
* Photoshop (PSD / PSB): CMYK channels and spot colour channels with their colour and solidity;
  multichannel files are all spot channels.
* TIFF: CMYK, and the spot channels Photoshop saves in TIFF (needs tifffile).
* Other CMYK pictures: their four inks; RGB pictures as the CMYK proofing profile in Settings
  would separate them.
* PDF, Illustrator, EPS and PostScript: Ghostscript's separations (kurator/ghostscript.py), with
  overprint as it prints and every spot colour; the overprint check renders again with overprint
  off and marks what changes.
"""

from __future__ import annotations

import re
import zlib

import numpy as np
from PIL import Image

MAX_SIDE = 1600
PROCESS = {"Cyan": ((0, 174, 239), (1, 0, 0, 0)), "Magenta": ((236, 0, 140), (0, 1, 0, 0)),
           "Yellow": ((255, 242, 0), (0, 0, 1, 0)), "Black": ((35, 31, 32), (0, 0, 0, 1))}
WHITE = re.compile(r"(?i)(white|wei(ß|ss)|blanc|blanco|bianco|under\s*base|unterdruck)")
VARNISH = re.compile(r"(?i)(varnish|\black\b|vernis|gloss|die ?line|die ?cut|stanz|cut ?contour|\bperf|crease|\brill)")


class OutputError(ValueError):
    pass


def _ink(name: str, rgb, kind: str = "spot", opacity: float = 0.0, **extra) -> dict:
    if kind == "spot" and WHITE.search(name):
        kind, rgb, opacity = "white", (255, 255, 255), max(opacity, 0.85)
    elif kind == "spot" and VARNISH.search(name):
        kind = "technical"                 # varnish, die lines: shown as plates, left out of the print by default
    return {"name": name, "rgb": [int(round(float(c))) for c in rgb], "kind": kind, "opacity": round(float(opacity), 3), **extra}


def process_inks() -> list[dict]:
    return [_ink(n, rgb, "process", cmyk=list(c)) for n, (rgb, c) in PROCESS.items()]


# ------------------------------------------------------------------ colours
def cmyk_rgb(c: float, m: float, y: float, k: float) -> tuple:
    """A spot colour's look from its CMYK equivalent: the process inks multiplied (as they print)."""
    out = np.ones(3)
    for a, (rgb, _) in zip((c, m, y, k), PROCESS.values()):
        out *= 1 - a * (1 - _lin(np.array(rgb, float)))
    return tuple(_srgb(out))


def lab_rgb(L: float, a: float, b: float) -> tuple:
    """CIE L*a*b* (D50, as in PDF and Photoshop) to sRGB."""
    fy = (L + 16) / 116
    fx, fz = fy + a / 500, fy - b / 200

    def f(t):
        return t ** 3 if t ** 3 > 0.008856 else (t - 16 / 116) / 7.787
    X, Y, Z = 0.9642 * f(fx), 1.0 * f(fy), 0.8249 * f(fz)
    M = np.array([[3.1338561, -1.6168667, -0.4906146], [-0.9787684, 1.9161415, 0.0334540], [0.0719453, -0.2289914, 1.4052427]])
    return tuple(_srgb(np.clip(M @ np.array([X, Y, Z]), 0, 1)))


def _lin(c: np.ndarray) -> np.ndarray:
    c = np.asarray(c, float) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _srgb(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0, 1)
    return np.round(255 * np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)).astype(int)


def psd_colour(colour) -> tuple | None:
    """Photoshop's colour structure: RGB / HSB 16-bit, CMYK 16-bit with 0 = 100 % ink, Lab (L 0..10000,
    a, b -12800..12700), grey 0..10000 (ink)."""
    if not colour:
        return None
    space, (v1, v2, v3, v4) = colour
    if space == 0:
        return (v1 / 257, v2 / 257, v3 / 257)
    if space == 1:
        import colorsys
        return tuple(255 * x for x in colorsys.hsv_to_rgb(v1 / 65535, v2 / 65535, v3 / 65535))
    if space == 2:
        return cmyk_rgb(*(1 - v / 65535 for v in (v1, v2, v3, v4)))
    if space == 7:
        s = lambda v: (v - 65536 if v > 32767 else v) / 100  # noqa: E731
        return lab_rgb(v1 / 100, s(v2), s(v3))
    if space == 8:
        g = 255 * (1 - v1 / 10000)
        return (g, g, g)
    return None


def psd_inks(extra: list[dict]) -> tuple[list[dict], list[int]]:
    """Spot colour channels of a Photoshop file: (inks, channel numbers)."""
    inks, idx = [], []
    for e in extra:
        if e["kind"] != "spot":
            continue
        rgb = psd_colour(e.get("colour")) or (128, 128, 128)
        inks.append(_ink(e["name"], rgb, "spot", e.get("solidity", 0.0)))
        idx.append(e["index"])
    return inks, idx


# ------------------------------------------------------------------ the simulation (also for multichannel previews)
def composite(planes: np.ndarray, inks: list[dict], substrate=(255, 255, 255), underbase: bool = False) -> np.ndarray:
    """The inks printed in order on the substrate: each covers what is under it by its amount, as a
    filter (transparent, like process inks) or covering it (opaque, solidity 1). (h, w, 3) uint8."""
    h, w = planes.shape[1:]
    out = np.empty((h, w, 3), np.float32)
    out[:] = _lin(np.array(substrate, float))
    use = [(planes[i], ink) for i, ink in enumerate(inks) if ink.get("kind") != "technical" and ink.get("visible", True)]
    if underbase and use:
        under = np.max(np.stack([p for p, ink in use if ink["kind"] != "white"] or [np.zeros((h, w), np.uint8)]), axis=0)
        use = [(under, {"rgb": (255, 255, 255), "opacity": 0.85})] + use
    for plane, ink in use:
        a = (plane.astype(np.float32) / 255)[..., None]
        col = _lin(np.array(ink["rgb"], float)).astype(np.float32)
        o = float(ink.get("opacity", 0.0))
        out = out * (1 - a) + a * ((1 - o) * out * col + o * col)
    return _srgb(out).astype(np.uint8)


# ------------------------------------------------------------------ spot colours named in PDF / EPS files
_SEP_REF = re.compile(rb"/Separation\s*/([^\s/\[\]<>()]+)\s*(/Device(?:CMYK|RGB|Gray)|\[\s*/Lab\s*(?:<<.*?>>|\d+\s+\d+\s+R)\s*\]|\d+\s+\d+\s+R)"
                      rb"\s*(<<.*?>>|\d+\s+\d+\s+R)", re.S)
_C1 = re.compile(rb"/C1\s*\[\s*([-\d.\s]+)\]")


def _pdf_name(b: bytes) -> str:
    return re.sub(r"#([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), b.decode("latin-1"))


def pdf_spot_colours(data: bytes, budget: int = 64 << 20) -> dict:
    """{spot name: (r, g, b)} from the Separation colour spaces whose tint function is the usual
    exponential one with its full-ink colour (C1) in CMYK, RGB, grey or Lab."""
    blobs = [data]
    for sm in re.finditer(rb"<<([^>]{0,500}?/FlateDecode[^>]{0,500}?)>>\s*stream\r?\n", data, re.S):
        if b"/ObjStm" not in sm.group(1):
            continue
        try:
            raw = zlib.decompressobj().decompress(data[sm.end(): sm.end() + (8 << 20)], 16 << 20)
        except zlib.error:
            continue
        blobs.append(raw)
        budget -= len(raw)
        if budget <= 0:
            break
    objs: dict = {}
    for blob in blobs:
        for m in re.finditer(rb"(\d+)\s+0\s+obj\s*(<<.*?>>)", blob[:64 << 20], re.S):
            objs.setdefault(m.group(1), m.group(2))
    out: dict = {}
    for blob in blobs:
        for m in _SEP_REF.finditer(blob):
            name = _pdf_name(m.group(1))
            if name in out or name in ("All", "None"):
                continue
            space, fn = m.group(2), m.group(3)
            if fn[:2] != b"<<":
                fn = objs.get(fn.split()[0], b"")
            c1 = _C1.search(fn)
            if not c1:
                continue
            v = [float(x) for x in c1.group(1).split()]
            try:
                if space.startswith(b"/DeviceCMYK") and len(v) == 4:
                    out[name] = cmyk_rgb(*v)
                elif space.startswith(b"/DeviceRGB") and len(v) == 3:
                    out[name] = tuple(255 * x for x in v)
                elif space.startswith(b"/DeviceGray") and len(v) == 1:
                    out[name] = (255 * v[0],) * 3
                elif space.startswith(b"[") and len(v) == 3:
                    out[name] = lab_rgb(*v)
            except (ValueError, OverflowError):
                continue
    return out


def dsc_spot_colours(text: str) -> dict:
    """EPS / PostScript comments: %%CMYKCustomColor: c m y k (name) and %%RGBCustomColor: r g b (name)."""
    out: dict = {}
    kind = None
    for ln in text.splitlines():
        if ln.startswith("%%CMYKCustomColor:"):
            kind, ln = "cmyk", ln.split(":", 1)[1]
        elif ln.startswith("%%RGBCustomColor:"):
            kind, ln = "rgb", ln.split(":", 1)[1]
        elif ln.startswith("%%+") and kind:
            ln = ln[3:]
        else:
            kind = None if not ln.startswith("%%+") else kind
            continue
        for m in re.finditer(r"([-\d.]+(?:\s+[-\d.]+){2,3})\s*\(([^)]*)\)", ln):
            v = [float(x) for x in m.group(1).split()]
            if kind == "cmyk" and len(v) == 4:
                out[m.group(2)] = cmyk_rgb(*v)
            elif kind == "rgb" and len(v) == 3:
                out[m.group(2)] = tuple(255 * x for x in v)
    return out


# ------------------------------------------------------------------ the sources
def _psd(path: str, max_side: int, proof: str | None) -> dict:
    from . import psdfile
    hd = psdfile.sections(path)
    extra = psdfile.extra_channels(hd)
    spots, idx = psd_inks(extra)
    mode = hd["mode"]
    inks: list[dict] = []
    which: list[int] = []
    if mode == 4:
        inks, which = process_inks(), [0, 1, 2, 3]
    inks += spots
    which += idx
    res = {"source": "file", "profile": "", "gamut": None}
    if not which and mode not in (3, 1):
        raise OutputError("no inks: this Photoshop file has neither CMYK nor spot colour channels")
    planes = 255 - psdfile.read_channels(path, hd, which, max_side) if which else None
    if mode in (3, 1) and proof:                        # RGB / grey: the process inks as the proofing profile separates it
        from . import printinfo
        pic, _ = psdfile.merged(path, max_side, hd)
        try:
            p = printinfo.separate(pic, hd["resources"].get(1039), proof)
        except ValueError as e:
            raise OutputError(str(e)) from None
        cmyk = np.moveaxis(p["cmyk"], -1, 0)
        if planes is not None and planes.shape[1:] != cmyk.shape[1:]:
            planes = np.stack([np.asarray(Image.fromarray(x).resize((cmyk.shape[2], cmyk.shape[1]), Image.Resampling.BOX)) for x in planes])
        planes = cmyk if planes is None else np.concatenate([cmyk, planes])
        inks = process_inks() + inks
        res.update(source="proof", profile=p["profile"], gamut=p["gamut"])
    if planes is None:
        raise OutputError("no inks: an RGB picture without spot colour channels - choose a CMYK proofing profile in ⚙ Settings to separate it")
    return {**res, "inks": inks, "planes": _fit(planes, max_side)}


def _tiff(path: str, max_side: int) -> dict | None:
    """Photoshop's spot channels in a TIFF (extra samples, named in its image resources); None: no spots."""
    try:
        import tifffile
    except ImportError:
        return None
    with tifffile.TiffFile(path) as tf:
        page = tf.pages[0]
        tags = page.tags
        extra = tags.get(338)
        res = tags.get(34377)
        if not extra or not res:
            return None
        photometric = int(page.photometric)
        if photometric not in (1, 2, 5) or page.bitspersample not in (8, 16):
            return None
        names, info = _tiff_resources(bytes(res.value))
        colours = {1: 1, 2: 3, 5: 4}[photometric]
        a = page.asarray(maxworkers=1)
    if a.ndim == 3 and a.shape[0] == page.samplesperpixel and a.shape[-1] != page.samplesperpixel:
        a = np.moveaxis(a, 0, -1)
    if a.ndim != 3 or a.shape[-1] <= colours:
        return None
    if a.dtype != np.uint8:
        a = (a >> 8).astype(np.uint8)
    step = max(1, max(a.shape[:2]) // max_side)
    a = a[::step, ::step]
    extras = a.shape[-1] - colours
    types = [int(t) for t in np.atleast_1d(extra.value)]
    inks, planes = [], []
    if photometric == 5:
        inks, planes = process_inks(), [a[..., k] for k in range(4)]
    k_user = 0
    for k in range(extras):
        if k < len(types) and types[k] in (1, 2):       # associated / unassociated alpha: transparency
            continue
        di = info[k_user] if k_user < len(info) else None
        name = names[k_user] if k_user < len(names) else f"Channel {k_user + 1}"
        k_user += 1
        if di and di["kind"] != 2:
            continue                                     # a saved selection, not an ink
        rgb = psd_colour((di["space"], di["values"])) if di else None
        plane = a[..., colours + k]
        # Photoshop inverts every channel of a CMYK TIFF (ink amounts, like the colour channels) and
        # none of an RGB or grey one (as shown in the channel: black = ink)
        if photometric != 5:
            plane = 255 - plane
        inks.append(_ink(name, rgb or (128, 128, 128), "spot", min(1.0, (di["opacity"] if di else 0) / 100)))
        planes.append(plane)
    if not planes or all(i["kind"] == "process" for i in inks):
        return None
    return {"source": "file", "profile": "", "gamut": None, "inks": inks, "planes": np.stack(planes)}


def _tiff_resources(d: bytes) -> tuple[list[str], list[dict]]:
    from .psdfile import _display, _pascal_names, _unicode_names
    res: dict = {}
    i = 0
    while i + 12 <= len(d) and d[i:i + 4] == b"8BIM":
        rid = int.from_bytes(d[i + 4:i + 6], "big")
        ln = d[i + 6]
        j = i + 7 + ln + (ln + 1) % 2
        size = int.from_bytes(d[j:j + 4], "big")
        res[rid] = d[j + 4:j + 4 + size]
        i = j + 4 + size + size % 2
    names = _unicode_names(res[1045]) if res.get(1045) else _pascal_names(res.get(1006, b""))
    info = _display(res[1077], True) if res.get(1077) else _display(res.get(1007, b""), False)
    return names, info


def _raster(path: str, max_side: int, proof: str | None) -> dict:
    from . import printinfo
    try:
        r = printinfo.inks(path, proof, max_side)
    except (ValueError, OSError) as e:
        raise OutputError(str(e)) from None
    return {"source": r["source"], "profile": r["profile"], "gamut": r["gamut"], "inks": process_inks(),
            "planes": np.ascontiguousarray(np.moveaxis(r["cmyk"], -1, 0))}


def _ghostscript(path: str, ext: str, page: int, max_side: int) -> dict:
    from . import ghostscript as gs
    try:
        r = gs.separations(path, ext, page, max_side)
    except gs.GhostscriptError as e:
        raise OutputError(str(e)) from None
    known: dict = {}
    try:
        if ext in (".pdf", ".ai"):
            with open(path, "rb") as f:
                known = pdf_spot_colours(f.read(256 << 20))
        else:
            known = dsc_spot_colours(gs._dsc(path, 1 << 20))
    except OSError:
        pass
    norm = lambda n: re.sub(r"[^0-9a-z]", "", n.lower())  # noqa: E731 - file names lose some characters
    known_n = {norm(k): v for k, v in known.items()}
    inks = []
    for name in r["names"]:
        if name in PROCESS:
            inks.append(process_inks()[list(PROCESS).index(name)])
            continue
        rgb = known.get(name) or known_n.get(norm(name)) or (cmyk_rgb(*r["cmyk"][name]) if name in r["cmyk"] else None)
        inks.append(_ink(name, rgb or (128, 128, 128), "spot", 0.0, **({} if rgb else {"guessed": True})))
    return {"source": "ghostscript", "profile": f"Ghostscript {gs.status().get('version') or ''}".strip(), "gamut": None,
            "inks": inks, "planes": r["planes"]}


def _fit(planes: np.ndarray, max_side: int) -> np.ndarray:
    h, w = planes.shape[1:]
    if max(h, w) <= max_side:
        return np.ascontiguousarray(planes)
    s = max_side / max(h, w)
    size = (max(1, round(w * s)), max(1, round(h * s)))
    return np.stack([np.asarray(Image.fromarray(p).resize(size, Image.Resampling.BOX)) for p in planes])


GS_EXTS = (".pdf", ".ai", ".eps", ".epsf", ".ps")


def separations(path: str, ext: str, page: int = 0, max_side: int = MAX_SIDE, proof: str | None = None) -> dict:
    """{'inks': [{'name', 'rgb', 'kind': process | spot | white | technical, 'opacity'}], 'planes':
    (n, h, w) uint8 ink amounts, 'source': file | proof | ghostscript, 'profile', 'gamut'}."""
    ext = ext.lower()
    if ext in (".psd", ".psb"):
        r = _psd(path, max_side, proof)
    elif ext in GS_EXTS:
        r = _ghostscript(path, ext, page, max_side)
    else:
        r = (_tiff(path, max_side) if ext in (".tif", ".tiff") else None) or _raster(path, max_side, proof)
    planes = r["planes"]
    for ink, p in zip(r["inks"], planes):
        ink["coverage"] = round(float(p.mean()) / 255, 4)
        if ink["kind"] != "process" and not p.any():
            ink["empty"] = True
    return r


def overprint_check(path: str, ext: str, page: int = 0, max_side: int = MAX_SIDE) -> np.ndarray:
    """Where overprint changes what prints: the separations with overprint as set in the file against
    all inks knocking out. (h, w) bool."""
    from . import ghostscript as gs
    if ext.lower() not in GS_EXTS:
        raise OutputError("the overprint check is for PDF, Illustrator, EPS and PostScript files")
    try:
        a = gs.separations(path, ext, page, max_side, overprint=True)
        b = gs.separations(path, ext, page, max_side, overprint=False)
    except gs.GhostscriptError as e:
        raise OutputError(str(e)) from None
    ia = {n: i for i, n in enumerate(a["names"])}
    ib = {n: i for i, n in enumerate(b["names"])}
    h, w = a["planes"].shape[1:]
    diff = np.zeros((h, w), bool)
    for n in ia:
        pa = a["planes"][ia[n]].astype(np.int16)
        pb = b["planes"][ib[n]].astype(np.int16) if n in ib and b["planes"].shape[1:] == (h, w) else np.zeros((h, w), np.int16)
        diff |= np.abs(pa - pb) > 12
    return diff


def probe(path: str, ext: str, meta: dict, proof: str | None) -> dict:
    """Cheap: will the Output view have inks for this file, and which spot colours? (No pixels read.)"""
    ext = ext.lower()
    if ext in (".psd", ".psb"):
        from . import psdfile
        try:
            hd = psdfile.sections(path)
        except (OSError, psdfile.PsdError) as e:
            return {"ok": False, "why": str(e)}
        spots = [e["name"] for e in psdfile.extra_channels(hd) if e["kind"] == "spot"]
        ok = hd["mode"] == 4 or bool(spots) or (hd["mode"] in (1, 3) and bool(proof))
        return {"ok": ok, "spots": spots, "process": hd["mode"] == 4,
                **({} if ok else {"why": "an RGB picture without spot colour channels - choose a CMYK proofing profile in ⚙ Settings"})}
    if ext in GS_EXTS:
        from . import ghostscript as gs
        spots = (meta.get("print") or {}).get("spot_colours") or []
        if gs.usable():
            return {"ok": True, "spots": spots, "ghostscript": True}
        return {"ok": False, "spots": spots, "why": f"separations of this file need Ghostscript: {gs.why_not()}", "ghostscript": False}
    cmyk = meta.get("mode") == "CMYK" or (meta.get("colour") or {}).get("mode") == "CMYK"
    spots: list = []
    if ext in (".tif", ".tiff"):
        try:
            from PIL import TiffImagePlugin  # noqa: F401
            with Image.open(path) as im:
                d = im.tag_v2.get(34377)
            if d:
                names, info = _tiff_resources(bytes(d) if not isinstance(d, bytes) else d)
                spots = [n for n, i in zip(names, info) if i["kind"] == 2]
        except (OSError, AttributeError, ValueError):
            pass
    ok = cmyk or bool(spots) or bool(proof)
    return {"ok": ok, "spots": spots, "process": cmyk or bool(proof),
            **({} if ok else {"why": "Output: for CMYK pictures and files with spot colours, or choose a CMYK proofing profile in ⚙ Settings"})}

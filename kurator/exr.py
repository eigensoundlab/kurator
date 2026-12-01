"""OpenEXR beyond the beauty pass: every compression, multi-part files, and the passes inside.

* Kurator's own reader (handlers/hdr.py) reads single-part files with no, RLE, ZIPS or ZIP
  compression, a row/column stride at a time - fast for thumbnails of big files.
* Everything else - PIZ, PXR24, B44, B44A, DWAA, DWAB, multi-part files - goes through the OpenEXR
  library inside imagecodecs (Python 3.12 and newer; the installer adds it).
* **Passes** (render passes, AOVs, layers, views): channels are grouped by part and by the name
  before their last dot - "diffuse.R/G/B" is one colour pass, "Z" is depth, "N.X/Y/Z" a vector,
  "CryptoObject00.R…" an ID matte. The viewer pages through them; each is shown the way it makes
  sense: colour tone-mapped, depth and data with automatic contrast, vectors around grey, IDs as
  flat colours.
"""

from __future__ import annotations

import io
import os
import struct
import threading
from collections import OrderedDict

import numpy as np
from PIL import Image

from .handlers import hdr

MAX_BYTES = 1_500_000_000        # a part is decoded whole through OpenEXR: refuse what would not fit
_RGBA = ("R", "G", "B", "A")
_VECTORS = (("X", "Y", "Z"), ("x", "y", "z"), ("U", "V"), ("u", "v"), ("X", "Y"), ("x", "y"))
_TYPE_BYTES = {0: 4, 1: 2, 2: 4}


class ExrError(ValueError):
    pass


def _ic():
    try:
        import imagecodecs
    except ImportError:
        return None
    return imagecodecs if hasattr(imagecodecs, "exr_decode") else None


def _flags(data: bytes) -> int:
    if data[:4] != b"\x76\x2f\x31\x01":
        raise ExrError("not an OpenEXR file")
    return struct.unpack_from("<I", data, 4)[0]


# ------------------------------------------------------------------ the parts and passes
def parts(data: bytes) -> list[dict]:
    """[{"index", "name", "channels": [names], "size": (w, h), "compression", "own": readable by Kurator's reader}]"""
    flags = _flags(data)
    if flags & 0x800:
        raise ExrError("deep OpenEXR (samples per pixel): no preview")
    if not flags & 0x1000:
        try:
            attrs, _ = hdr._header(data)
            x0, y0, x1, y1 = attrs["window"]
            subs = any(c[2] != 1 or c[3] != 1 for c in attrs["channels"])
            return [{"index": 0, "name": None, "channels": [c[0] for c in attrs["channels"]],
                     "size": (x1 - x0 + 1, y1 - y0 + 1), "compression": hdr.COMPRESSION.get(attrs.get("compression", 0), "?"),
                     "own": attrs.get("compression", 0) in hdr._LINES and not subs
                     and not (attrs["tiled"] and (attrs.get("tiles", (0, 0, 0))[2] & 15) == 2), "subsampled": subs}]
        except hdr.HDRError as e:
            raise ExrError(str(e)) from None
    ic = _ic()
    if ic is None:
        raise ExrError("multi-part OpenEXR: needs imagecodecs with OpenEXR (Python 3.12 or newer; the installer adds it)")
    out = []
    for i in range(256):
        try:
            info = ic.exr_info(data, index=i)
        except Exception:  # noqa: BLE001 - past the last part (or a damaged one)
            break
        shape = info["shape"]
        out.append({"index": i, "name": info.get("name"), "channels": list(info["channels"]),
                    "size": (int(shape[1]), int(shape[0])), "compression": getattr(info.get("compression"), "name", str(info.get("compression"))),
                    "own": False, "subsampled": False})
    if not out:
        raise ExrError("damaged multi-part OpenEXR")
    return out


def _kind(prefix: str, chans: list[str]) -> str:
    last = [c.rsplit(".", 1)[-1] for c in chans]
    low = prefix.lower()
    if "crypto" in low:
        return "id"
    if {"R", "G", "B"} <= set(last):
        return "colour"
    if last == ["Y"]:
        return "luminance"
    if last == ["A"]:
        return "alpha"
    if len(last) == 1 and (last[0] in ("Z", "depth") or "depth" in low or low.endswith("z")):
        return "depth"
    if any(tuple(sorted(last)) == tuple(sorted(v)) for v in _VECTORS):
        return "vector"
    return "data"


def passes(data: bytes) -> list[dict]:
    """The passes of every part, colour first: [{"part", "label", "channels": [full names], "kind", "size"}]."""
    ps = parts(data)
    multi = len(ps) > 1
    out: list[dict] = []
    for p in ps:
        start = len(out)
        groups: dict[str, list[str]] = {}
        for c in p["channels"]:
            prefix = c.rsplit(".", 1)[0] if "." in c else ""
            groups.setdefault(prefix, []).append(c)
        for prefix, chans in groups.items():
            short = {c.rsplit(".", 1)[-1]: c for c in chans}
            base = prefix

            def add(label, cs, kind=None):
                out.append({"part": p["index"], "label": label or "RGBA", "channels": cs, "kind": kind or _kind(prefix, cs),
                            "size": p["size"]})
            rest = list(chans)
            if {"R", "G", "B"} <= set(short) and "crypto" not in prefix.lower():
                cs = [short[k] for k in _RGBA if k in short]
                add(base or ("RGBA" if "A" in short else "RGB"), cs, "colour")
                rest = [c for c in chans if c not in cs]
            elif "crypto" in prefix.lower():           # Cryptomatte: R = the first ID, G its coverage, B / A the next
                add(base, [short[k] for k in _RGBA if k in short] or chans, "id")
                rest = []
            for v in _VECTORS:
                if rest and all(k in {c.rsplit(".", 1)[-1] for c in rest} for k in v) and len(rest) == len(v):
                    add(base, [short[k] for k in v], "vector")
                    rest = []
            for c in rest:
                add(c, [c], _kind(prefix or c, [c]))
        if multi:                                  # parts are named: the part's name, then what is inside it
            mine = out[start:]
            for x in mine:
                inner = x["label"]
                x["label"] = (p["name"] or f"part {p['index'] + 1}") if len(mine) == 1 or inner in ("RGBA", "RGB") \
                    else f"{p['name'] or 'part ' + str(p['index'] + 1)} · {inner}"
    colour = [x for x in out if x["kind"] == "colour"]
    return colour + [x for x in out if x["kind"] != "colour"]


# ------------------------------------------------------------------ reading channels
def _stride(a: np.ndarray, target: int | None) -> np.ndarray:
    if not target:
        return a
    step = max(1, max(a.shape[0], a.shape[1]) // (2 * target))
    return a[::step, ::step] if step > 1 else a


def channels(data: bytes, part: dict, names: list[str], target: int | None) -> dict[str, np.ndarray]:
    """{name: float32 rows x cols} for these channels of a part (every n-th row and column for a target)."""
    if part["own"]:
        got, _facts = hdr.read_exr(data, target)
        return {n: got[n] for n in names}
    ic = _ic()
    if ic is None:
        raise ExrError(f"OpenEXR with {part['compression']} compression: needs imagecodecs with OpenEXR "
                       "(Python 3.12 or newer; the installer adds it)")
    w, h = part["size"]
    if w * h * len(part["channels"]) * 4 > MAX_BYTES:
        raise ExrError(f"too large to preview through OpenEXR ({w} × {h}, {len(part['channels'])} channels)")
    try:
        a = ic.exr_decode(data, index=part["index"])
    except Exception as e:  # noqa: BLE001 - OpenEXR's own message
        raise ExrError(f"OpenEXR could not read this file: {e}") from None
    if a.ndim == 2:
        a = a[..., None]
    stored = part["channels"]
    order = [c for c in _RGBA if c in stored] if set(stored) <= set(_RGBA) else list(stored)   # imagecodecs: RGBA in that order
    if len(order) != a.shape[2]:
        raise ExrError("unexpected channel layout")
    idx = {c: k for k, c in enumerate(order)}
    return {n: _stride(a[..., idx[n]], target).astype(np.float32) for n in names}


# ------------------------------------------------------------------ the viewer's files, decoded once
_files: OrderedDict = OrderedDict()       # (path, size, mtime) -> (parts, passes)
_decoded: OrderedDict = OrderedDict()     # (path, size, mtime, part, target) -> {channel: array}
_lock = threading.Lock()
KEEP_BYTES = 400_000_000


def _key(path: str) -> tuple:
    st = os.stat(path)
    return (path, st.st_size, st.st_mtime_ns)


def _read(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def _file(path: str) -> tuple[list[dict], list[dict]]:
    k = _key(path)
    with _lock:
        if k in _files:
            _files.move_to_end(k)
            return _files[k]
    data = _read(path)
    got = (parts(data), passes(data))
    with _lock:
        _files[k] = got
        while len(_files) > 8:
            _files.popitem(last=False)
    return got


def _channels(path: str, part: dict, target: int | None) -> dict[str, np.ndarray]:
    """Every channel of a part, decoded once for paging through the passes."""
    k = _key(path) + (part["index"], target)
    with _lock:
        if k in _decoded:
            _decoded.move_to_end(k)
            return _decoded[k]
    got = channels(_read(path), part, part["channels"], target)
    size = sum(a.nbytes for a in got.values())
    if size <= KEEP_BYTES:
        with _lock:
            _decoded[k] = got
            while len(_decoded) > 1 and sum(a.nbytes for d in _decoded.values() for a in d.values()) > KEEP_BYTES:
                _decoded.popitem(last=False)
    return got


# ------------------------------------------------------------------ showing a pass
def _id_colours(a: np.ndarray) -> np.ndarray:
    """Cryptomatte IDs (float bits of a hash) as flat colours."""
    h = np.ascontiguousarray(a, dtype=np.float32).view(np.uint32)
    h = (h ^ (h >> 16)) * np.uint32(0x45D9F3B)
    rgb = np.dstack([(h >> s) & 255 for s in (0, 8, 16)]).astype(np.float32)
    rgb = 60 + rgb * (195 / 255)
    rgb[a == 0] = 0
    return rgb.astype(np.uint8)


def show(p: dict, arrays: dict[str, np.ndarray]) -> tuple[Image.Image, dict]:
    """A pass as an 8-bit picture, and how it is shown."""
    from . import tiff
    cs = [arrays[c] for c in p["channels"]]
    kind = p["kind"]
    if kind == "colour":
        rgb = np.dstack(cs[:3])
        img = hdr.tonemap(rgb)
        if len(cs) > 3:
            img.putalpha(Image.fromarray((np.clip(np.nan_to_num(cs[3]), 0, 1) * 255 + 0.5).astype(np.uint8)))
        mx = float(np.nanmax(rgb)) if rgb.size else 0
        return img, {"shown": "tone-mapped", "brightest": round(mx, 2)}
    if kind == "id":
        return Image.fromarray(_id_colours(cs[0]), "RGB"), {"shown": "IDs as flat colours"}
    if kind == "vector":
        v = np.dstack(cs + [np.zeros_like(cs[0])] * (3 - len(cs)))
        m = float(np.nanmax(np.abs(np.nan_to_num(v)))) or 1.0
        rgb = np.clip(0.5 + 0.5 * np.nan_to_num(v) / m, 0, 1)
        return Image.fromarray((rgb * 255 + 0.5).astype(np.uint8), "RGB"), {"shown": f"around grey, ±{tiff._r(m)} as full colour"}
    if kind == "alpha":
        return Image.fromarray((np.clip(np.nan_to_num(cs[0]), 0, 1) * 255 + 0.5).astype(np.uint8), "L"), {"shown": "0 – 1"}
    a = np.where(np.isfinite(cs[0]) & (np.abs(cs[0]) < 1e30), cs[0], np.nan)     # depth backgrounds are often 1e10 or inf
    if kind == "depth" and 0.01 < np.count_nonzero(a) / max(a.size, 1) < 0.99:
        a = np.where(a == 0, np.nan, a)                                           # ... or 0: left out of the range, black
    if kind == "luminance":
        return hdr.tonemap(np.dstack([cs[0]] * 3)).convert("L"), {"shown": "tone-mapped"}
    pic, how = tiff.display(a.astype(np.float32), "stretch")
    note = {"shown": f"automatic contrast: {how['range'][0]} – {how['range'][1]}" if how and how.get("range") else "as it is"}
    if how and how.get("data"):
        note["data"] = how["data"]
    return pic, note


# ------------------------------------------------------------------ for the catalog and the viewer
def thumbnail(data: bytes, target: int | None) -> tuple[np.ndarray | None, Image.Image | None, dict]:
    """(float RGB of the first colour pass, or a picture of the first pass, facts)."""
    ps = parts(data)
    pl = passes(data)
    first = ps[0]
    facts: dict = {"format": "OpenEXR", "compression": first["compression"], "hdr": True,
                   "channels": ", ".join(c for p in ps for c in p["channels"])[:160], "size": first["size"]}
    if len(ps) > 1:
        facts["parts"] = len(ps)
    if len(pl) > 1:
        facts["passes"] = len(pl)
    if not pl:
        raise ExrError("no channels")
    p = pl[0]
    part = ps[p["part"]]
    facts["size"] = part["size"]
    arrays = channels(data, part, p["channels"], target)
    if p["kind"] == "colour":                      # with alpha when the pass has it
        return np.dstack([arrays[c] for c in p["channels"][:4]]), None, facts
    img, note = show(p, arrays)
    facts["shown"] = f"{p['label']}: {note['shown']}"
    return None, img, facts


def _target(part: dict, size: int | None) -> int | None:
    """Sizes rounded to the stride they give, so the viewer's requests share one decoded copy."""
    if not size:
        return None
    w, h = part["size"]
    step = max(1, max(w, h) // (2 * size))
    return None if step == 1 else max(1, max(w, h) // (2 * step))


def pages(path: str) -> dict:
    pl = _file(path)[1]
    return {"count": len(pl), "pages": [list(p["size"]) for p in pl], "labels": [p["label"] for p in pl],
            "kinds": [p["kind"] for p in pl], "channels": [p["channels"] for p in pl], "what": "passes"}


def render(path: str, index: int, size: int) -> bytes:
    size = max(16, min(8000, int(size)))
    ps, pl = _file(path)
    if not 0 <= index < len(pl):
        raise ExrError("no such pass")
    p = pl[index]
    part = ps[p["part"]]
    img, _note = show(p, _channels(path, part, _target(part, size)))
    if max(img.size) > size:
        img.thumbnail((size, size), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "WEBP", quality=90, method=2)
    return buf.getvalue()


def floats(path: str, index: int, size: int) -> tuple[np.ndarray, tuple[int, int], dict]:
    """A pass as float32 rows x cols x 3 (colour, or the channel in all three) for the HDR view."""
    ps, pl = _file(path)
    if not 0 <= index < len(pl):
        raise ExrError("no such pass")
    p = pl[index]
    part = ps[p["part"]]
    arr = _channels(path, part, _target(part, size))
    cs = [arr[c] for c in p["channels"]]
    if p["kind"] == "colour":
        rgb = np.dstack(cs[:3])
    elif p["kind"] == "vector":
        rgb = np.dstack(cs + [np.zeros_like(cs[0])] * (3 - len(cs)))
    else:
        rgb = np.dstack([cs[0]] * 3)
    return rgb, part["size"], {"label": p["label"], "kind": p["kind"], "channels": p["channels"]}


def describe(data: bytes) -> list[dict]:
    """The passes for the side panel (no pixels read)."""
    return [{"label": p["label"], "kind": p["kind"], "channels": [c.rsplit(".", 1)[-1] for c in p["channels"]],
             "size": list(p["size"])} for p in passes(data)]

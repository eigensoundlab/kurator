"""Float pictures for the viewer's HDR view, and what they hold.

The viewer gets an EXR pass or a Radiance HDR as half floats (the browser tone-maps them with the
exposure you choose, draws false colour, reads values under the mouse, and turns 2:1 panoramas
around you), plus statistics: brightest value, the scene's key (log-average luminance, for
automatic exposure), dynamic range in stops, and for data passes the range to show.

Panoramas (2:1, equirectangular HDRIs) also get what matters for lighting with them: where the
brightest light (the sun) is, how much of all the light comes from it, and nine spherical-harmonic
coefficients of the light from every direction (diffuse lighting in the 3D viewer, the grey ball).
"""

from __future__ import annotations

import json
import math
import os

import numpy as np

from . import exr
from .handlers import hdr

LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)
HALF_MAX = 65504.0


class HdrDataError(ValueError):
    pass


def _pool(a: np.ndarray, size: int) -> np.ndarray:
    """Block means so the long side is at most `size`."""
    h, w = a.shape[:2]
    f = math.ceil(max(h, w) / size)
    if f <= 1:
        return a
    h2, w2 = h // f * f, w // f * f
    return a[:h2, :w2].reshape(h2 // f, f, w2 // f, f, *a.shape[2:]).mean(axis=(1, 3))


def floats(path: str, page: int, size: int) -> tuple[np.ndarray, tuple[int, int], dict]:
    """(float32 rows x cols x 3, full size, {"kind", "label"}) of an EXR pass or a Radiance HDR."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".exr":
            rgb, full, info = exr.floats(path, page, max(1, size // 2))
        elif ext == ".hdr":
            if page:
                raise HdrDataError("no such pass")
            with open(path, "rb") as f:
                rgb, facts = hdr.read_hdr(f.read(), max(1, size // 2))
            full, info = facts["size"], {"kind": "colour", "label": "RGB", "channels": ["R", "G", "B"]}
        else:
            raise HdrDataError("not an HDR picture")
    except (exr.ExrError, hdr.HDRError) as e:
        raise HdrDataError(str(e)) from None
    rgb = np.nan_to_num(rgb.astype(np.float32), nan=0.0, posinf=HALF_MAX, neginf=-HALF_MAX)
    return _pool(rgb, size), tuple(full), info


def stats(rgb: np.ndarray, kind: str) -> dict:
    out: dict = {}
    if kind in ("colour", "luminance"):
        lum = rgb[..., :3] @ LUMA
        pos = lum[lum > 0]
        if pos.size:
            lo, hi = np.percentile(pos, [0.1, 99.9])
            out["brightest"] = float(lum.max())
            out["key"] = float(np.exp(np.mean(np.log(pos + 1e-6))))
            out["stops"] = round(float(np.log2(max(hi, 1e-9) / max(lo, 1e-9))), 1)
        out["negative"] = bool((rgb < 0).any())
    elif kind == "vector":
        out["max"] = float(np.abs(rgb).max()) or 1.0
    else:
        v = rgb[..., 0]
        v = v[np.abs(v) < 1e30]
        if kind == "depth" and v.size and 0.01 < np.count_nonzero(v) / v.size < 0.99:
            v = v[v != 0]                                   # an empty background (0) is not part of the range
        lo, hi = np.percentile(v, [0.05, 99.95]) if v.size else (0, 1)
        out["lo"], out["hi"] = float(lo), float(hi if hi > lo else lo + 1)
        out["min"], out["max"] = (float(v.min()), float(v.max())) if v.size else (0.0, 1.0)
    return out


def is_panorama(size: tuple[int, int]) -> bool:
    w, h = size
    return h > 0 and abs(w / h - 2) < 0.02 and w >= 64


# ------------------------------------------------------------------ light in a panorama
def directions(h: int, w: int) -> tuple[np.ndarray, np.ndarray]:
    """Unit directions (rows x cols x 3; y up, -z at the centre) and solid angles of an equirectangular grid."""
    lat = (0.5 - (np.arange(h) + 0.5) / h) * np.pi
    lon = ((np.arange(w) + 0.5) / w - 0.5) * 2 * np.pi
    cl = np.cos(lat)[:, None]
    d = np.dstack([cl * np.sin(lon)[None, :], np.repeat(np.sin(lat)[:, None], w, 1), -cl * np.cos(lon)[None, :]])
    dw = (2 * np.pi / w) * (np.pi / h) * np.repeat(cl, w, 1)
    return d.astype(np.float32), dw.astype(np.float32)


def sh9(rgb: np.ndarray) -> np.ndarray:
    """Nine spherical-harmonic coefficients (x RGB) of the light in an equirectangular panorama."""
    h, w = rgb.shape[:2]
    d, dw = directions(h, w)
    x, y, z = d[..., 0], d[..., 1], d[..., 2]
    basis = [np.full_like(x, 0.282095), 0.488603 * y, 0.488603 * z, 0.488603 * x, 1.092548 * x * y, 1.092548 * y * z,
             0.315392 * (3 * z * z - 1), 1.092548 * x * z, 0.546274 * (x * x - y * y)]
    return np.array([[(rgb[..., c] * b * dw).sum() for c in range(3)] for b in basis], np.float32)


def light(rgb: np.ndarray) -> dict:
    """The brightest light of a panorama: its direction, size and share of all the light."""
    h, w = rgb.shape[:2]
    lum = rgb[..., :3] @ LUMA
    d, dw = directions(h, w)
    power = lum * dw
    total = float(power.sum())
    if total <= 0:
        return {}
    y, x = np.unravel_index(int(np.argmax(lum)), lum.shape)
    peak = float(lum[y, x])
    spot = lum >= peak * 0.25                                           # the sun's disc and its glow
    yy, xx = np.nonzero(spot)
    near = (np.abs(yy - y) < h / 8) & (np.minimum(np.abs(xx - x), w - np.abs(xx - x)) < w / 8)
    share = float(power[yy[near], xx[near]].sum() / total)
    v = d[y, x]
    return {"elevation": round(math.degrees(math.asin(float(np.clip(v[1], -1, 1)))), 1),
            "azimuth": round(math.degrees(math.atan2(float(v[0]), float(-v[2]))), 1),
            "peak": round(peak, 2), "share": round(share, 3), "pixel": [int(x), int(y)]}


# ------------------------------------------------------------------ for the viewer
def pack(path: str, page: int, size: int) -> bytes:
    """'KHDR', u32 header length, JSON header (padded to 4), then half-float RGB rows."""
    rgb, full, info = floats(path, page, size)
    h, w = rgb.shape[:2]
    head = {"width": w, "height": h, "full": list(full), "page": page, **info, "stats": stats(rgb, info["kind"]),
            "panorama": info["kind"] == "colour" and is_panorama(full)}
    raw = json.dumps(head).encode()
    raw += b" " * (-len(raw) % 4)
    body = np.clip(rgb[..., :3], -HALF_MAX, HALF_MAX).astype("<f2").tobytes()
    return b"KHDR" + len(raw).to_bytes(4, "little") + raw + body

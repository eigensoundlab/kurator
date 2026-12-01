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
        if pos.size:                                     # brightest pixel (the sun counts) over the darkest 1 %
            lo, hi = float(np.percentile(pos, 1)), float(pos.max())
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
    wts = power[yy[near], xx[near]][:, None]                          # the middle of the spot, weighted by its light
    v = (d[yy[near], xx[near]] * wts).sum(axis=0)
    v = v / (np.linalg.norm(v) or 1.0)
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


# ------------------------------------------------------------------ chrome and grey balls
def _sample(pano: np.ndarray, d: np.ndarray) -> np.ndarray:
    """Radiance of an equirectangular panorama in directions d (... x 3), bilinear."""
    h, w = pano.shape[:2]
    u = (np.arctan2(d[..., 0], -d[..., 2]) / (2 * np.pi) + 0.5) * w - 0.5
    v = (0.5 - np.arcsin(np.clip(d[..., 1], -1, 1)) / np.pi) * h - 0.5
    x0, y0 = np.floor(u).astype(int), np.clip(np.floor(v).astype(int), 0, h - 1)
    fx, fy = (u - x0)[..., None], np.clip(v - y0, 0, 1)[..., None]
    x1, y1 = (x0 + 1) % w, np.clip(y0 + 1, 0, h - 1)
    x0 %= w
    return ((pano[y0, x0] * (1 - fx) + pano[y0, x1] * fx) * (1 - fy) + (pano[y1, x0] * (1 - fx) + pano[y1, x1] * fx) * fy)


def irradiance(sh: np.ndarray, n: np.ndarray) -> np.ndarray:
    """Irradiance from nine SH coefficients for normals n (... x 3)."""
    x, y, z = n[..., 0], n[..., 1], n[..., 2]
    a = [np.pi, 2 * np.pi / 3, 2 * np.pi / 3, 2 * np.pi / 3, np.pi / 4, np.pi / 4, np.pi / 4, np.pi / 4, np.pi / 4]
    basis = [np.full_like(x, 0.282095), 0.488603 * y, 0.488603 * z, 0.488603 * x, 1.092548 * x * y, 1.092548 * y * z,
             0.315392 * (3 * z * z - 1), 1.092548 * x * z, 0.546274 * (x * x - y * y)]
    return np.maximum(sum(a[k] * basis[k][..., None] * sh[k] for k in range(9)), 0)


def _aces(v: np.ndarray) -> np.ndarray:
    v = np.maximum(v * 0.6, 0)
    v = np.clip((v * (2.51 * v + 0.03)) / (v * (2.43 * v + 0.59) + 0.14), 0, 1)
    return np.where(v <= 0.0031308, 12.92 * v, 1.055 * np.power(v, 1 / 2.4) - 0.055)


def balls(pano: np.ndarray, size: int = 200, yaw: float = 0.0) -> "Image.Image":
    """A chrome ball and an 18 % grey ball lit by the panorama, side by side (RGBA), seen from the
    panorama's centre (turned by `yaw` degrees). The chrome ball shows every direction at once; the
    grey ball shows how soft and from where the light falls."""
    from PIL import Image
    s = size
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
    nx, ny = (xx + 0.5) / s * 2 - 1, 1 - (yy + 0.5) / s * 2
    r2 = nx * nx + ny * ny
    inside = r2 < 1
    nz = np.sqrt(np.clip(1 - r2, 0, 1))
    n = np.dstack([nx, ny, nz])                                  # view space: the camera looks along -z
    c, sn = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    turn = lambda d: np.dstack([d[..., 0] * c - d[..., 2] * sn, d[..., 1], d[..., 0] * sn + d[..., 2] * c])  # noqa: E731
    refl = np.dstack([2 * nz * nx, 2 * nz * ny, 2 * nz * nz - 1])
    pano = pano[..., :3].astype(np.float32)
    lum = pano @ LUMA
    key = float(np.exp(np.mean(np.log(lum[lum > 0] + 1e-6)))) if (lum > 0).any() else 1.0
    chrome = _aces(_sample(pano, turn(refl)) * (0.18 / key))
    grey = irradiance(sh9(_pool(pano, 256)), turn(n)) * (0.18 / np.pi)
    lit = grey[inside] @ LUMA
    gk = 0.6 / float(np.percentile(lit, 95)) if lit.size and np.percentile(lit, 95) > 0 else 1.0
    grey = _aces(grey * gk)
    out = np.zeros((s, 2 * s + s // 8, 4), np.uint8)
    alpha = np.clip((1 - np.sqrt(r2)) * s / 2, 0, 1)               # a soft, anti-aliased rim
    for x0, img in ((0, chrome), (s + s // 8, grey)):
        out[:, x0:x0 + s, :3] = (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)
        out[:, x0:x0 + s, 3] = (alpha * 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def hdri_facts(rgb: np.ndarray) -> dict:
    """For the catalog: the brightest light and the dynamic range of a panorama."""
    st = stats(rgb, "colour")
    out = {"stops": st.get("stops")}
    sun = light(rgb)
    if sun:
        out["sun"] = sun
    return out


# ------------------------------------------------------------------ environments for the 3D viewer
def _blur_wrap(a: np.ndarray) -> np.ndarray:
    """A small blur that wraps around the panorama's sides (rows clamp at the poles)."""
    out = (np.roll(a, 1, axis=1) + 2 * a + np.roll(a, -1, axis=1)) / 4
    up = np.concatenate([out[:1], out[:-1]])
    down = np.concatenate([out[1:], out[-1:]])
    return (up + 2 * out + down) / 4


def environment(path: str, size: int = 512) -> bytes:
    """'KENV', u32 header length, JSON header (levels, sh, mean), then each level as half-float RGB:
    the panorama and ever smaller, softer copies (reflections on rougher surfaces), down to 8 x 4."""
    rgb, full, info = floats(path, 0, size * 2)
    if info["kind"] != "colour" or not is_panorama(full):
        raise HdrDataError("not a 2:1 panorama")
    rgb = np.clip(rgb[..., :3], 0, HALF_MAX)
    w0 = 1 << max(3, min(int(math.log2(max(rgb.shape[1], 8))), int(math.log2(size))))   # a power of two: exact mip levels
    src = _pool(rgb, w0)
    rows = ((np.arange(w0 // 2) + 0.5) * src.shape[0] / (w0 // 2)).astype(int)
    cols = ((np.arange(w0) + 0.5) * src.shape[1] / w0).astype(int)
    level = src[rows][:, cols]
    levels = [level]
    while level.shape[0] > 4:                                         # each level half the last, a little softer
        hh, ww = level.shape[0] // 2, level.shape[1] // 2
        level = _blur_wrap(level.reshape(hh, 2, ww, 2, 3).mean(axis=(1, 3)))
        levels.append(level)
    sh = sh9(_pool(rgb, 256))
    lum = rgb @ LUMA
    _d, dw = directions(*lum.shape)
    mean = float((lum * dw).sum() / dw.sum())
    head = {"levels": [[int(x.shape[1]), int(x.shape[0])] for x in levels], "sh": sh.round(6).tolist(),
            "mean": mean, "full": list(full), "hdri": hdri_facts(rgb)}
    raw = json.dumps(head).encode()
    raw += b" " * (-len(raw) % 4)
    body = b"".join(np.clip(x, 0, HALF_MAX).astype("<f2").tobytes() for x in levels)
    return b"KENV" + len(raw).to_bytes(4, "little") + raw + body

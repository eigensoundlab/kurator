"""Inspect a 3D model for game and production use: UV layout, texel density, scale and mesh problems.

Everything is computed on the full model (all triangles), with numpy:

* **UVs** - UV islands; mirrored (flipped) faces and islands; overlapping UV area (rasterised on a
  grid; stacked or mirrored halves overlap on purpose, so this is reported, not judged); UVs outside
  0-1 (tiling, UDIM tiles); faces with no UV area.
* **Texel density** - texture pixels per unit of surface, per face, with the material's own base
  colour texture size (1024 px when it has none): the median, the spread (10th to 90th percentile)
  and a heat map on the model.
* **Scale** - the bounding box in the file's units (glTF: metres), with a warning when the size is
  far from anything an object usually is.
* **Mesh** - open edges (holes), non-manifold edges, neighbours with opposite winding, degenerate
  faces, vertices at the same place, faces whose stored normals point against their winding.

Per-face flags are also returned for the 3D viewer, which colours the problem faces (exactly: it
draws them again over the model), and per-face texel density for its heat map.
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from . import Mesh

FLIPPED, OVERLAP, DEGENERATE, OPEN, NONMANIFOLD, AGAINST, NOUV, WINDING = 1, 2, 4, 8, 16, 32, 64, 128
FLAG_NAMES = {FLIPPED: "flipped", OVERLAP: "overlap", DEGENERATE: "degenerate", OPEN: "open", NONMANIFOLD: "nonmanifold",
              AGAINST: "against", NOUV: "nouv", WINDING: "winding"}
GRID = 1024                      # the UV overlap grid
BIG = 3_000_000                  # triangles: above this only the cheap checks run


def _components(m: int, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Connected components of m nodes joined by edges a-b (union by pointer jumping, vectorised)."""
    p = np.arange(m)
    if not len(a):
        return p
    for _ in range(200):
        pa, pb = p[a], p[b]
        lo, hi = np.minimum(pa, pb), np.maximum(pa, pb)
        before = p.copy()
        np.minimum.at(p, hi, lo)
        while True:
            q = p[p]
            if np.array_equal(q, p):
                break
            p = q
        if np.array_equal(p, before):
            break
    return p


def _units(mesh: Mesh, ext: str) -> tuple[str, float | None]:
    """(unit name, metres per unit or None)."""
    u = str(mesh.info.get("unit") or "").lower()
    if ext in (".glb", ".gltf", ".blend", ".blend1", ".usdz", ".vox") and not u:
        return "m", 1.0
    table = {"m": 1.0, "meter": 1.0, "metre": 1.0, "cm": 0.01, "centimeter": 0.01, "mm": 0.001, "millimeter": 0.001,
             "inch": 0.0254, "in": 0.0254, "micron": 1e-6, "foot": 0.3048, "ft": 0.3048}
    if u in table:
        return {"meter": "m", "metre": "m", "centimeter": "cm", "millimeter": "mm", "inch": "in", "foot": "ft"}.get(u, u), table[u]
    return (u or "units"), None


def _tex_size(mesh: Mesh, k: int) -> tuple[int, int] | None:
    if not 0 <= k < len(mesh.materials):
        return None
    ref = mesh.materials[k].maps.get("base")
    if ref is None or not ref.found:
        return None
    try:
        if ref.path:
            with Image.open(ref.path) as im:
                return im.size
        import io
        with Image.open(io.BytesIO(ref.data)) as im:
            return im.size
    except Exception:  # noqa: BLE001 - an unreadable texture: no size
        return None


def analyse(mesh: Mesh, ext: str = "") -> tuple[dict, np.ndarray, np.ndarray | None]:
    """(report, per-face flags uint8, per-face texel density float32 or None)."""
    v = mesh.vertices.astype(np.float64)
    f = mesh.faces.astype(np.int64)
    m = len(f)
    flags = np.zeros(m, np.uint8)
    rep: dict = {"triangles": int(m), "vertices": int(len(np.unique(f))) if m else 0}
    if not m:
        return rep, flags, None
    tri = v[f]
    cr = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = 0.5 * np.linalg.norm(cr, axis=1)
    lo, hi = tri.reshape(-1, 3).min(0), tri.reshape(-1, 3).max(0)
    ext_len = float(max((hi - lo).max(), 1e-12))
    unit, per_m = _units(mesh, ext)
    size = (hi - lo).tolist()
    rep["size"] = [round(x, 4) for x in size]
    rep["unit"] = unit
    if per_m:
        big = max(size) * per_m
        rep["size_m"] = round(big, 4)
        if big > 2000:
            rep["scale_note"] = f"{big:,.0f} m across: much larger than most objects - check the export scale"
        elif big < 0.002:
            rep["scale_note"] = f"{big * 1000:.2f} mm across: very small - check the export scale"
    elif max(size) > 1e4 or max(size) < 1e-3:
        rep["scale_note"] = "the file doesn't say its units, and the size is unusual - check the export scale"
    rep["area"] = float(area.sum())

    # ---- mesh
    degen = area <= (ext_len * 1e-7) ** 2
    flags[degen] |= DEGENERATE
    # 20 bits a coordinate (21-bit slots); the odd offset keeps symmetric models off the grid's midpoints,
    # where 1e-17 apart would round apart
    q = np.floor((v - lo) / ext_len * (2 ** 20 - 2) + 0.3183).astype(np.int64)
    key = (q[:, 0] << 42) | (q[:, 1] << 21) | q[:, 2]
    uniq, weld = np.unique(key, return_inverse=True)
    used = np.unique(f)
    rep["duplicate_vertices"] = int(len(used) - len(np.unique(weld[used])))
    fw = weld[f]
    if m <= BIG:
        a = np.concatenate([fw[:, 0], fw[:, 1], fw[:, 2]])
        b = np.concatenate([fw[:, 1], fw[:, 2], fw[:, 0]])
        face_of = np.tile(np.arange(m), 3)
        ok = (a != b) & ~np.tile(degen, 3)                          # degenerate faces: counted on their own, not here
        a, b, face_of = a[ok], b[ok], face_of[ok]
        und = np.minimum(a, b) * (len(uniq) + 1) + np.maximum(a, b)
        dirk = a * (len(uniq) + 1) + b
        _u, inv, cnt = np.unique(und, return_inverse=True, return_counts=True)
        c = cnt[inv]
        flags[face_of[c == 1]] |= OPEN
        flags[face_of[c > 2]] |= NONMANIFOLD
        rep["open_edges"] = int((cnt == 1).sum())
        rep["nonmanifold_edges"] = int((cnt > 2).sum())
        _d, dinv, dcnt = np.unique(dirk[c == 2], return_inverse=True, return_counts=True)
        rep["winding_conflicts"] = int((dcnt > 1).sum())          # the same edge walked the same way by both faces
        flags[face_of[c == 2][dcnt[dinv] > 1]] |= WINDING
        rep["closed"] = rep["open_edges"] == 0 and rep["nonmanifold_edges"] == 0
        parts = _components(m, *_face_pairs(face_of, inv, c))
        rep["parts"] = int(len(np.unique(parts[~degen])))
    if mesh.normals is not None or mesh.corner_normals is not None:
        cn = mesh.corner_normals if mesh.corner_normals is not None else mesh.normals[f]
        fn = cr / np.maximum(np.linalg.norm(cr, axis=1, keepdims=True), 1e-30)
        against = (np.einsum("ij,ij->i", cn.mean(axis=1), fn) < -0.2) & ~degen
        flags[against] |= AGAINST
        rep["normals_against"] = int(against.sum())
    rep["degenerate"] = int(degen.sum())

    # ---- UVs
    rep["uv"] = mesh.has_uv
    density = None
    if mesh.has_uv:
        tuv = mesh.tri_uv(np.arange(m)).astype(np.float64)
        sa = 0.5 * ((tuv[:, 1, 0] - tuv[:, 0, 0]) * (tuv[:, 2, 1] - tuv[:, 0, 1]) - (tuv[:, 2, 0] - tuv[:, 0, 0]) * (tuv[:, 1, 1] - tuv[:, 0, 1]))
        zero = (np.abs(sa) < 1e-12) & ~degen
        flags[zero] |= NOUV
        rep["uv_zero_area"] = int(zero.sum())
        # islands: faces joined by an edge with the same UVs at both ends
        uq = np.round(tuv * 2 ** 20).astype(np.int64)
        corners = np.stack([fw.reshape(-1), uq[..., 0].reshape(-1), uq[..., 1].reshape(-1)], 1)
        _cu, cid = np.unique(corners, axis=0, return_inverse=True)       # a corner: a place and its UV
        cid = cid.reshape(m, 3).astype(np.int64)
        ea = np.concatenate([cid[:, 0], cid[:, 1], cid[:, 2]])
        eb = np.concatenate([cid[:, 1], cid[:, 2], cid[:, 0]])
        ef = np.tile(np.arange(m), 3)
        ek = (np.minimum(ea, eb) * (len(_cu) + 1) + np.maximum(ea, eb)) * 2 + np.tile(sa > 0, 3)   # mirrored halves part
        _ue, einv, ecnt = np.unique(ek, return_inverse=True, return_counts=True)
        isl = _components(m, *_face_pairs(ef, einv, ecnt[einv]))
        ids, isl = np.unique(isl, return_inverse=True)
        rep["islands"] = int(len(ids))
        # mirrored: the islands whose UVs turn the other way than most of the area
        signed = np.bincount(isl, weights=sa * area, minlength=len(ids))
        major = 1 if (np.abs(sa) * area * (sa > 0)).sum() >= (np.abs(sa) * area * (sa < 0)).sum() else -1
        flip_isl = np.sign(signed) == -major
        flip_face = flip_isl[isl] & ~zero & ~degen
        flags[flip_face] |= FLIPPED
        rep["flipped_islands"] = int(flip_isl.sum())
        rep["flipped_faces"] = int(flip_face.sum())
        # outside 0-1: tiling or UDIM tiles
        out = (tuv < -1e-4) | (tuv > 1 + 1e-4)
        rep["uv_outside"] = int(out.any(axis=(1, 2)).sum())
        if rep["uv_outside"]:
            cu = np.floor(tuv.mean(axis=1))
            tiles = {int(1001 + cu[i, 0] + 10 * cu[i, 1]) for i in np.unique(cu, axis=0, return_index=True)[1]
                     if 0 <= cu[i, 0] < 10 and 0 <= cu[i, 1] < 100}
            if tiles and len(tiles) > 1 and all(0 <= t - 1001 < 1000 for t in tiles):
                rep["udim"] = sorted(tiles)[:40]
        # overlapping UV area (per material: each material has its own texture)
        fm = mesh.face_mat if mesh.face_mat is not None else np.full(m, -1)
        over_area, used_area = 0.0, 0.0
        for k in np.unique(fm):
            sel = np.nonzero((fm == k) & ~zero & ~degen)[0]
            if not len(sel):
                continue
            cov, fo = _coverage(tuv[sel])
            used_area += float((cov > 0).sum()) / cov.size
            over_area += float((cov > 1).sum()) / cov.size
            flags[sel[fo]] |= OVERLAP
        rep["uv_overlap"] = round(over_area / used_area, 4) if used_area else 0.0
        rep["uv_used"] = round(used_area, 4) if len(np.unique(fm)) == 1 else None
        # texel density
        sizes = {int(k): _tex_size(mesh, int(k)) for k in np.unique(fm)}
        keys = np.unique(fm)
        pix = np.array([float(np.prod(sizes.get(int(k)) or (1024, 1024))) for k in keys])
        px = pix[np.searchsorted(keys, fm)]
        ok = (area > 0) & ~zero & ~degen
        density = np.zeros(m, np.float32)
        density[ok] = np.sqrt(np.abs(sa[ok]) * px[ok] / area[ok])
        if ok.any():
            d, wts = density[ok].astype(np.float64), area[ok]
            order = np.argsort(d)
            cum = np.cumsum(wts[order]) / wts.sum()
            pct = lambda p: float(d[order][min(len(d) - 1, int(np.searchsorted(cum, p)))])  # noqa: E731
            med = pct(0.5)
            rep["density"] = {"median": med, "p10": pct(0.1), "p90": pct(0.9), "per": unit,
                              "textures": {str(k): list(s) for k, s in sizes.items() if s},
                              "assumed": any(s is None for s in sizes.values())}
            if per_m:
                rep["density"]["per_m"] = med / per_m
    rep["flag_counts"] = {name: int(((flags & bit) > 0).sum()) for bit, name in FLAG_NAMES.items()}
    return rep, flags, density


def _face_pairs(face_of: np.ndarray, inv: np.ndarray, cnt_per_entry: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pairs of faces that share an edge (edges used exactly twice)."""
    two = cnt_per_entry == 2
    fo, iv = face_of[two], inv[two]
    order = np.argsort(iv, kind="stable")
    fo, iv = fo[order], iv[order]
    return fo[0::2], fo[1::2]


def _inside(p: np.ndarray, px: np.ndarray, py: np.ndarray) -> np.ndarray:
    """Which points (px, py: k x n) lie strictly inside triangles p (k x 3 x 2): a point on a shared
    edge belongs to neither, so neighbours never count twice."""
    (ax, ay), (bx, by), (cx, cy) = (p[:, 0, 0, None], p[:, 0, 1, None]), (p[:, 1, 0, None], p[:, 1, 1, None]), (p[:, 2, 0, None], p[:, 2, 1, None])
    d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    d = np.where(np.abs(d) < 1e-15, np.nan, d)
    l1 = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / d
    l2 = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / d
    return (l1 > 1e-9) & (l2 > 1e-9) & (1 - l1 - l2 > 1e-9)


SX, SY = 0.5 + 0.0123, 0.5 + 0.0071     # where in a pixel to test: just off the centre, which straight
                                         # edges of regular layouts (grids, diagonals) run through exactly


def _coverage(tuv: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """How many UV triangles cover each pixel of a grid over the 0-1 square (UVs wrapped), and which
    triangles lie where more than one does. The grid fits the triangles (a typical one covers about
    eight pixels); triangles of about the same size are tested together, the few big ones one by one."""
    uv = tuv - np.floor(tuv.mean(axis=1, keepdims=True))             # each triangle into its own 0-1 tile
    a = 0.5 * np.abs((uv[:, 1, 0] - uv[:, 0, 0]) * (uv[:, 2, 1] - uv[:, 0, 1]) - (uv[:, 2, 0] - uv[:, 0, 0]) * (uv[:, 1, 1] - uv[:, 0, 1]))
    med = float(np.median(a)) if len(a) else 1.0
    g = int(np.clip(math.sqrt(8 / max(med, 1e-12)), 16, 2048))
    p = uv * g
    x0, y0 = np.floor(p[..., 0].min(1)).astype(np.int64), np.floor(p[..., 1].min(1)).astype(np.int64)
    bw = np.ceil(p[..., 0].max(1)).astype(np.int64) - x0
    bh = np.ceil(p[..., 1].max(1)).astype(np.int64) - y0
    cov = np.zeros(g * g, np.int32)
    hits: list[tuple[np.ndarray, np.ndarray]] = []                   # (triangle, cell) pairs
    side = np.maximum(bw, bh)
    lo_k = 0
    for k in (3, 4, 6, 12, 24, 48, 96):                                    # triangles by size, tested together
        idx_all = np.nonzero((side > lo_k) & (side <= k))[0]
        lo_k = k
        dx, dy = np.meshgrid(np.arange(k), np.arange(k))
        dx, dy = dx.reshape(1, -1), dy.reshape(1, -1)
        step = max(1, 3_000_000 // (k * k))
        for start in range(0, len(idx_all), step):
            idx = idx_all[start:start + step]
            cx, cy = x0[idx, None] + dx, y0[idx, None] + dy
            ti, ci = np.nonzero(_inside(p[idx], cx + SX, cy + SY))
            hits.append((idx[ti], np.mod(cy[ti, ci], g) * g + np.mod(cx[ti, ci], g)))
    for i in np.nonzero(side > lo_k)[0][:20_000]:                     # the few big ones
        yy, xx = np.mgrid[y0[i]:y0[i] + bh[i], x0[i]:x0[i] + bw[i]]
        ins = _inside(p[i:i + 1], xx.reshape(1, -1) + SX, yy.reshape(1, -1) + SY)[0]
        cells = np.mod(yy.reshape(-1)[ins], g) * g + np.mod(xx.reshape(-1)[ins], g)
        hits.append((np.full(len(cells), i), cells))
    tri = np.concatenate([h[0] for h in hits]) if hits else np.zeros(0, np.int64)
    cell = np.concatenate([h[1] for h in hits]) if hits else np.zeros(0, np.int64)
    np.add.at(cov, cell, 1)
    touched = np.zeros(len(tuv), bool)
    touched[tri[cov[cell] > 1]] = True
    return cov, np.nonzero(touched)[0]


# ------------------------------------------------------------------ the UV layout as a picture
def uv_picture(mesh: Mesh, flags: np.ndarray, material: int | None, size: int = 1024,
               texture: Image.Image | None = None) -> Image.Image:
    """The UV layout of one material (all when None) over its texture: edges light, mirrored faces
    blue, overlapping faces red, faces with no UV area orange."""
    m = len(mesh.faces)
    fm = mesh.face_mat if mesh.face_mat is not None else np.full(m, -1)
    sel = np.arange(m) if material is None else np.nonzero(fm == material)[0]
    bg = Image.new("RGB", (size, size), (24, 27, 34))
    if texture is not None:
        t = texture.convert("RGB").resize((size, size), Image.Resampling.BILINEAR)
        bg = Image.blend(bg, t, 0.55)
    if not mesh.has_uv or not len(sel):
        return bg
    tuv = mesh.tri_uv(sel).astype(np.float64)
    tuv = tuv - np.floor(tuv.mean(axis=1, keepdims=True))
    pts = np.stack([tuv[..., 0] * size, (1 - tuv[..., 1]) * size], -1)
    fill = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    df = ImageDraw.Draw(fill)
    lines = ImageDraw.Draw(bg, "RGBA")
    fl = flags[sel]
    many = len(sel) > 300_000
    step = max(1, len(sel) // 300_000)
    for k in range(0, len(sel), step):
        tri = [tuple(x) for x in pts[k]]
        col = (255, 70, 70, 120) if fl[k] & OVERLAP else (70, 130, 255, 110) if fl[k] & FLIPPED else (255, 160, 40, 160) if fl[k] & NOUV else None
        if col:
            df.polygon(tri, fill=col)
        if not many:
            lines.polygon(tri, outline=(230, 234, 240, 150))
    bg = bg.convert("RGBA")
    bg.alpha_composite(fill)
    return bg.convert("RGB")


def for_viewer(flags: np.ndarray, density: np.ndarray | None, src: np.ndarray, tris: np.ndarray,
               n: int) -> tuple[np.ndarray, np.ndarray | None]:
    """The flags of the viewer's triangles (see pack.layout), and the texel density at its vertices:
    the mean of the triangles there (those without UVs left out)."""
    vd = None
    if density is not None:
        idx = tris.reshape(-1)
        d = np.repeat(density[src].astype(np.float64), 3)
        ok = d > 0
        s = np.bincount(idx[ok], weights=d[ok], minlength=n)
        c = np.bincount(idx[ok], minlength=n)
        vd = (s / np.maximum(c, 1)).astype(np.float32)
    return flags[src], vd

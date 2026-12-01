"""Inspect for 3D models (kurator/mesh3d/checks.py): UV islands, mirrored and overlapping UVs, texel
density, scale, mesh checks; the per-triangle flags in the viewer's order; the endpoints."""

from __future__ import annotations

import io
import json
import struct
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from kurator.db import Database
from kurator.mesh3d import Material, Mesh, TexRef, checks, read_mesh
from kurator.mesh3d import pack as packmod
from kurator.scanner import Scanner
from kurator.server import create_app

BASE = "http://127.0.0.1:8765"


def sheet(nx, ny, x0=0.0, w=1.0, h=1.0, u0=0.0, uw=1.0, mirror=False, z=0.0):
    """A grid of nx x ny squares (two triangles each) in the XY plane, with UVs from u0 to u0 + uw."""
    X, Y = np.meshgrid(np.linspace(x0, x0 + w, nx + 1), np.linspace(0, h, ny + 1))
    v = np.stack([X.ravel(), Y.ravel(), np.full(X.size, z)], 1)
    U = (X - x0) / w * uw
    uv = np.stack([(u0 + uw - U if mirror else u0 + U).ravel(), (Y / h).ravel()], 1)
    f = []
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            f += [[a, a + 1, a + nx + 2], [a, a + nx + 2, a + nx + 1]]
    return v, np.array(f), uv


def mesh_of(parts, **kw) -> Mesh:
    vs, fs, uvs, mats, off = [], [], [], [], 0
    for k, (v, f, uv) in enumerate(parts):
        vs.append(v); fs.append(f + off); uvs.append(uv); mats.append(np.full(len(f), k)); off += len(v)
    return Mesh(np.vstack(vs).astype(np.float32), np.vstack(fs).astype(np.int32), uv=np.vstack(uvs).astype(np.float32),
                face_mat=np.concatenate(mats).astype(np.int32) if kw.get("materials") else None, **kw)


def sphere(n=40):
    th, ph = np.meshgrid(np.linspace(0, np.pi, n + 1), np.linspace(0, 2 * np.pi, n + 1), indexing="ij")
    v = np.stack([np.sin(th) * np.cos(ph), np.cos(th), np.sin(th) * np.sin(ph)], -1).reshape(-1, 3)
    uv = np.stack([ph / (2 * np.pi), 1 - th / np.pi], -1).reshape(-1, 2)
    f = []
    for i in range(n):
        a = np.arange(n) + i * (n + 1)
        f.append(np.stack([a, a + n + 1, a + 1], 1))
        f.append(np.stack([a + 1, a + n + 1, a + n + 2], 1))
    return Mesh(v.astype(np.float32), np.vstack(f).astype(np.int32), uv=uv.astype(np.float32))


def test_islands_mirrored_and_overlapping_uvs():
    r, flags, _ = checks.analyse(mesh_of([sheet(20, 20)]), ".glb")
    assert (r["islands"], r["flipped_islands"], r["uv_overlap"], r["parts"]) == (1, 0, 0.0, 1)
    assert r["open_edges"] == 80 and not r["closed"] and r["uv_used"] == pytest.approx(1.0, abs=0.02)
    # the right half's UVs mirrored onto the left half's: two islands, one mirrored, all overlapping
    r, flags, _ = checks.analyse(mesh_of([sheet(10, 20, 0, 0.5, u0=0, uw=0.5), sheet(10, 20, 0.5, 0.5, u0=0, uw=0.5, mirror=True)]), ".glb")
    assert (r["islands"], r["flipped_islands"], r["flipped_faces"]) == (2, 1, 400)
    assert r["uv_overlap"] > 0.95 and r["flag_counts"]["overlap"] == 800
    assert set(np.nonzero(flags & checks.FLIPPED)[0]) in (set(range(400)), set(range(400, 800)))
    # two shells with the same UVs (stacked): two parts, overlapping, nothing mirrored
    r, _f, _ = checks.analyse(mesh_of([sheet(30, 30), sheet(30, 30, z=1)]), ".glb")
    assert r["uv_overlap"] == pytest.approx(1.0, abs=0.02) and r["parts"] == 2 and r["flipped_islands"] == 0


def test_closed_sphere_with_a_seam_and_poles():
    r, _f, _ = checks.analyse(sphere(), ".glb")
    assert r["closed"] and r["open_edges"] == 0 and r["parts"] == 1       # the seam's two copies weld
    assert r["degenerate"] == 80                                           # the poles' collapsed triangles
    assert r["islands"] == 1 and r["uv_overlap"] == 0.0 and r["flipped_islands"] == 0


def test_box_with_a_hole_and_a_flipped_face():
    v = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], np.float32)
    quads = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4]]   # +z side (1,3,7,5) missing
    f = []
    for a, b, c, d in quads:
        f += [[a, b, c], [a, c, d]]
    f = np.array(f, np.int32)
    f[2] = f[2][::-1]; f[3] = f[3][::-1]                 # one side turned the other way
    r, flags, _ = checks.analyse(Mesh(v, f), ".stl")
    assert r["open_edges"] == 4 and r["winding_conflicts"] > 0 and not r["closed"]
    assert flags[2] & checks.WINDING and flags[3] & checks.WINDING and r["uv"] is False
    assert "density" not in r and r["unit"] == "units"


def test_degenerate_and_normals_against_the_winding():
    v, f, uv = sheet(2, 2)
    cn = np.zeros((len(f), 3, 3), np.float32)
    cn[..., 2] = 1.0                                     # +z: agrees with the winding (counter-clockwise from +z)
    cn[0, :, 2] = -1.0
    m = Mesh(v.astype(np.float32), f.astype(np.int32), uv=uv.astype(np.float32), corner_normals=cn)
    r, flags, _ = checks.analyse(m, ".fbx")
    assert r["normals_against"] == 1 and flags[0] & checks.AGAINST
    f2 = np.vstack([f, [[0, 0, 1]]]).astype(np.int32)
    r, flags, _ = checks.analyse(Mesh(v.astype(np.float32), f2, uv=uv.astype(np.float32)), ".fbx")
    assert r["degenerate"] == 1 and flags[-1] & checks.DEGENERATE


def test_texel_density_with_the_texture_size_and_units():
    png = io.BytesIO()
    Image.new("RGB", (512, 256)).save(png, "PNG")
    mat = Material("Painted", maps={"base": TexRef("paint.png", data=png.getvalue())})
    v, f, uv = sheet(4, 4, w=2.0, h=2.0)                 # 2 x 2 units, the whole 0-1 square
    m = Mesh(v.astype(np.float32), f.astype(np.int32), uv=uv.astype(np.float32), face_mat=np.zeros(len(f), np.int32),
             materials=[mat], info={"unit": "cm"})
    r, _f, dens = checks.analyse(m, ".fbx")
    d = r["density"]
    assert d["median"] == pytest.approx(np.sqrt(512 * 256) / 2, rel=1e-4)          # px per cm
    assert d["per_m"] == pytest.approx(d["median"] * 100, rel=1e-4) and d["per"] == "cm"
    assert d["textures"] == {"0": [512, 256]} and not d["assumed"]
    assert dens.shape == (len(f),) and r["unit"] == "cm" and r["size_m"] == pytest.approx(0.02)
    assert "scale_note" not in r                          # 2 cm: small, but things are
    big = Mesh(m.vertices * 1e6, m.faces, uv=m.uv, info={"unit": "cm"})
    assert "larger" in checks.analyse(big, ".fbx")[0]["scale_note"]


def test_udim_tiles():
    r, _f, _ = checks.analyse(mesh_of([sheet(4, 4, u0=0.0), sheet(4, 4, x0=2, u0=1.0), sheet(4, 4, x0=4, u0=0.0, z=0)]), ".obj")
    assert r["udim"] == [1001, 1002] and r["uv_outside"] == 32


def test_flags_follow_the_viewers_order(monkeypatch):
    """pack.layout says which original triangle each of the viewer's triangles is: by material, and
    after thinning (only some triangles stay)."""
    a, b = sheet(8, 8), sheet(8, 8, z=2.0)
    m = mesh_of([a, b], materials=[Material("A"), Material("B")])
    m.face_mat = np.tile(np.array([1, 0], np.int32), len(m.faces) // 2)      # interleaved: the viewer sorts them
    r, flags, dens = checks.analyse(m, ".glb")
    src, tris, n = packmod.layout(m)
    body, _ = packmod.pack(m)
    hl = int.from_bytes(body[4:8], "little")
    head = json.loads(body[8:8 + hl])
    assert (len(src), n) == (head["triangles"], head["vertices"])
    assert (m.face_mat[src][:len(src) // 2] == 0).all() and (m.face_mat[src][len(src) // 2:] == 1).all()
    tf, vd = checks.for_viewer(flags, dens, src, tris, n)
    assert len(tf) == head["triangles"] and len(vd) == n
    monkeypatch.setattr(packmod, "VIEW_TRIANGLES", 600)
    big = sphere(30)
    src, tris, n = packmod.layout(big)
    body, _ = packmod.pack(big)
    head = json.loads(body[8:8 + int.from_bytes(body[4:8], "little")])
    assert head["thinned"] and len(src) == head["triangles"] <= 600 and n == head["vertices"]
    assert src.max() < len(big.faces) and len(np.unique(src)) == len(src)


# ------------------------------------------------------------------ the endpoints
def _glb(prims) -> bytes:
    """prims: [(positions, uv, faces, material)]; materials: 0 textured (256 x 256), 1 plain."""
    png = io.BytesIO()
    Image.new("RGB", (256, 256), (40, 160, 90)).save(png, "PNG")
    blob, views, acc, meshes = b"", [], [], []

    def add(data: bytes) -> int:
        nonlocal blob
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)})
        blob += data + b"\0" * (-len(data) % 4)
        return len(views) - 1

    for v, uv, f, mat in prims:
        v = v.astype(np.float32)
        acc.append({"bufferView": add(v.tobytes()), "componentType": 5126, "count": len(v), "type": "VEC3",
                    "min": v.min(0).tolist(), "max": v.max(0).tolist()})
        acc.append({"bufferView": add(np.column_stack([uv[:, 0], 1 - uv[:, 1]]).astype(np.float32).tobytes()),
                    "componentType": 5126, "count": len(uv), "type": "VEC2"})
        acc.append({"bufferView": add(f.astype(np.uint32).tobytes()), "componentType": 5125, "count": f.size, "type": "SCALAR"})
        k = len(acc) - 3
        meshes.append({"attributes": {"POSITION": k, "TEXCOORD_0": k + 1}, "indices": k + 2, "material": mat})
    img = add(png.getvalue())
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
           "meshes": [{"primitives": meshes}],
           "materials": [{"name": "Painted", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}, {"name": "Plain"}],
           "textures": [{"source": 0}], "images": [{"bufferView": img, "mimeType": "image/png"}],
           "accessors": acc, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    body = struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(blob), 0x004E4942) + blob
    return struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body


def _model():
    l_v, l_f, l_uv = sheet(10, 10, 0, 0.5, u0=0, uw=0.5)                    # left half: 0.5 x 1 m
    r_v, r_f, r_uv = sheet(10, 10, 0.5, 0.5, u0=0, uw=0.5, mirror=True)     # right half: mirrored onto it
    a_v = np.vstack([l_v, r_v]); a_uv = np.vstack([l_uv, r_uv]); a_f = np.vstack([l_f, r_f + len(l_v)])
    b_v, b_f, b_uv = sheet(6, 6, w=0.5, h=0.5, z=1.0)                        # 0.5 x 0.5 m, the whole square
    b_f = b_f.copy()
    b_f[7] = b_f[7][::-1]                                                    # one triangle the other way
    return [(a_v, a_uv, a_f, 0), (b_v, b_uv, b_f, 1)]


def test_inspect_endpoints(tmp_path):
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "sheets.glb").write_bytes(_glb(_model()))
    Image.new("RGB", (8, 8)).save(lib / "flat.png")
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
    i = ids["sheets.glb"]
    r = c.get(f"/api/items/{i}/inspect").json()
    # islands: the two halves, the plain sheet, and its one turned triangle (its UVs run the other way too)
    assert r["unit"] == "m" and r["islands"] == 4 and r["flipped_islands"] == 2 and r["winding_conflicts"] > 0
    assert [m["name"] for m in r["materials"]] == ["Painted", "Plain"] and r["materials"][0]["texture"]
    d = r["density"]
    assert d["median"] == pytest.approx(256, rel=0.01) and d["p90"] == pytest.approx(2048, rel=0.01)   # 256 px texture / 1024 assumed
    assert d["textures"] == {"0": [256, 256]} and d["assumed"]
    # per triangle in the viewer's order, density per vertex
    body = c.get(f"/api/mesh/{i}").content
    hl = int.from_bytes(body[4:8], "little")
    mh = json.loads(body[8:8 + hl])
    off = 8 + hl
    pos = np.frombuffer(body, np.float32, mh["vertices"] * 3, off).reshape(-1, 3)
    off += mh["vertices"] * (12 + 4 + (8 if mh["uv"] else 0) + 4)
    idx = np.frombuffer(body, np.uint32, mh["triangles"] * 3, off).reshape(-1, 3)
    k = c.get(f"/api/items/{i}/inspect/vertices").content
    assert k[:4] == b"KINS"
    kl = int.from_bytes(k[4:8], "little")
    kh = json.loads(k[8:8 + kl])
    assert (kh["vertices"], kh["triangles"]) == (mh["vertices"], mh["triangles"]) and kh["density"]
    nt = kh["triangles"]
    tf = np.frombuffer(k, np.uint8, nt, 8 + kl)
    dens = np.frombuffer(k, np.float32, kh["vertices"], 8 + kl + nt + (-nt % 4))
    cen = pos[idx].mean(axis=1)
    sheet_a = cen[:, 2] < 0.5
    assert (tf[sheet_a] & checks.OVERLAP).all() and not (tf[~sheet_a] & checks.OVERLAP).any()
    mirrored = ((tf & checks.FLIPPED) > 0) & sheet_a
    assert mirrored.sum() == 200 and ((cen[mirrored, 0] > 0.5).all() or (cen[mirrored, 0] < 0.5).all())
    wound = np.nonzero(tf & checks.WINDING)[0]
    assert 2 <= len(wound) <= 4 and (~sheet_a[wound]).all()
    assert dens[idx[sheet_a]].mean() == pytest.approx(256, rel=0.01) and dens[idx[~sheet_a]].mean() == pytest.approx(2048, rel=0.01)
    # the UV layout over the texture, overlapping triangles in red
    png = c.get(f"/api/items/{i}/inspect/uv", params={"material": 0, "s": 256})
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    im = np.asarray(Image.open(io.BytesIO(png.content)).convert("RGB")).astype(int)
    assert im.shape == (256, 256, 3)
    red = (im[..., 0] > im[..., 1] + 40) & (im[..., 0] > im[..., 2] + 40)
    assert red[:, :120].mean() > 0.5 and red[:, 136:].mean() < 0.05            # left half of the square only
    assert c.get(f"/api/items/{i}/inspect/uv", params={"material": 1, "s": 128}).status_code == 200
    assert c.get(f"/api/items/{ids['flat.png']}/inspect").status_code == 415
    assert read_mesh(_glb(_model()), "x.glb", full=True).triangles == mh["triangles"]

"""Photoshop files beyond the merged picture: PSB, files saved without a merged picture, and layers.

* **Previews** come from the merged picture Photoshop stores in the file, read row by row (every
  n-th row for a thumbnail), so a several-gigabyte PSB costs little memory. Files saved without one
  ("Maximize Compatibility" off) show Photoshop's own small thumbnail until you ask Kurator to build
  the full picture from the layers (slow - on request only, never live).
* **Layers** (psd-tools, MIT): the list with groups, visibility, opacity, blend mode and size; one
  layer on its own in the viewer; layers saved as PNG files or as one OpenRaster file for Krita,
  GIMP and MyPaint. Files are only read, never changed.
"""

from __future__ import annotations

import io
import os
import re
import struct
import threading
import zipfile
from collections import OrderedDict
from xml.sax.saxutils import quoteattr

import numpy as np
from PIL import Image

EXTS = (".psd", ".psb")
# image resources worth keeping: thumbnail (new / old), version info, resolution, ICC profile, EXIF, XMP,
# and what the extra channels are: names (Pascal, Unicode) and display info (new, old) - spot colours
KEEP = {1036, 1033, 1057, 1005, 1039, 1058, 1060, 1006, 1045, 1077, 1007}
MAX_LAYERS = 2000
PSD_TOOLS_UP_TO = 1 << 30        # psd-tools reads a whole file into memory: previews use it only up to this
_cache: OrderedDict = OrderedDict()          # (path, size, mtime) -> PSDImage, the last two opened
_lock = threading.Lock()


class PsdError(ValueError):
    pass


class NoPicture(PsdError):
    """Neither a merged picture nor a thumbnail: only the layers can make one."""


# ------------------------------------------------------------------ reading the file ourselves
def _read_header(f) -> dict:
    head = f.read(26)
    if len(head) < 26 or head[:4] != b"8BPS":
        raise PsdError("not a Photoshop file")
    version, channels, h, w, depth, mode = struct.unpack(">H6xHIIHH", head[4:])
    if version not in (1, 2):
        raise PsdError("unknown Photoshop file version")
    return {"version": version, "channels": channels, "height": h, "width": w, "depth": depth, "mode": mode}


def sections(path: str) -> dict:
    """Header, image resources {id: bytes} (small ones only), and where the merged picture starts."""
    with open(path, "rb") as f:
        hd = _read_header(f)
        (n,) = struct.unpack(">I", f.read(4))
        f.seek(n, 1)                                       # colour mode data
        (n,) = struct.unpack(">I", f.read(4))
        end = f.tell() + n
        res: dict[int, bytes] = {}
        while f.tell() + 12 <= end:
            if f.read(4) != b"8BIM":
                break
            rid, ln = struct.unpack(">HB", f.read(3))
            f.seek(ln + (ln + 1) % 2, 1)                    # Pascal name, padded to even (with its length byte)
            (size,) = struct.unpack(">I", f.read(4))
            if rid in KEEP and size < 4 << 20:
                res[rid] = f.read(size)
                f.seek(size % 2, 1)
            else:
                f.seek(size + size % 2, 1)
        f.seek(end)
        big = hd["version"] == 2
        (n,) = struct.unpack(">Q" if big else ">I", f.read(8 if big else 4))
        start = f.tell()
        hd["layers"] = 0
        hd["merged_alpha"] = False
        if n >= (10 if big else 6):                         # layer info: its length, then the layer count
            (li,) = struct.unpack(">Q" if big else ">I", f.read(8 if big else 4))
            if li >= 2:
                (cnt,) = struct.unpack(">h", f.read(2))
                hd["layers"] = abs(cnt)                     # negative: the first alpha channel is the merged transparency
                hd["merged_alpha"] = cnt < 0
        f.seek(start + n)                                   # past the layer and mask information
        hd["image_at"] = f.tell()
    hd["resources"] = res
    return hd


def has_merged(resources: dict) -> bool | None:
    """Photoshop's version info says whether the file holds a real merged picture."""
    v = resources.get(1057)
    return bool(v[4]) if v and len(v) > 4 else None


def thumbnail(resources: dict) -> Image.Image | None:
    """The small JPEG thumbnail Photoshop writes (resource 1036, or 1033 with blue and red swapped)."""
    for rid in (1036, 1033):
        d = resources.get(rid)
        if d and len(d) > 28:
            try:
                im = Image.open(io.BytesIO(d[28:]))
                im.load()
                im = im.convert("RGB")
                if rid == 1033:
                    r, g, b = im.split()
                    im = Image.merge("RGB", (b, g, r))
                return im
            except (OSError, ValueError):
                continue
    return None


COLOURS = {1: 1, 2: 1, 3: 3, 4: 4, 7: 0, 8: 1, 9: 3}     # colour channels per mode (multichannel: none)


def _pascal_names(d: bytes) -> list[str]:
    out, i = [], 0
    while i < len(d):
        n = d[i]
        out.append(d[i + 1:i + 1 + n].decode("mac_roman", "replace"))
        i += 1 + n
    return out


def _unicode_names(d: bytes) -> list[str]:
    out, i = [], 0
    while i + 4 <= len(d):
        (n,) = struct.unpack(">I", d[i:i + 4])
        i += 4
        name = d[i:i + 2 * n].decode("utf-16-be", "replace")
        out.append(name.rstrip("\0"))
        i += 2 * n
    return out


def _display(d: bytes, new: bool) -> list[dict]:
    """DisplayInfo: per extra channel its colour (colour space + four 16-bit values), solidity and kind
    (0 alpha, 1 inverted alpha, 2 spot colour). Resource 1077 has a version first and 13 bytes a
    channel; the older 1007 has 14."""
    out = []
    i, step = (4, 13) if new else (0, 14)
    while i + 13 <= len(d):
        space, c1, c2, c3, c4, opacity = struct.unpack(">H4HH", d[i:i + 12])
        out.append({"space": space, "values": (c1, c2, c3, c4), "opacity": opacity, "kind": d[i + 12]})
        i += step
    return out


def extra_channels(hd: dict) -> list[dict]:
    """The channels after the colour ones: [{'index', 'name', 'kind': 'transparency' | 'alpha' |
    'spot', 'colour': (space, values), 'solidity': 0..1}] in file order."""
    res = hd.get("resources", {})
    colours = COLOURS.get(hd["mode"], 3)
    n = hd["channels"] - colours
    if n <= 0:
        return []
    names = _unicode_names(res[1045]) if res.get(1045) else _pascal_names(res.get(1006, b""))
    info = _display(res[1077], True) if res.get(1077) else _display(res.get(1007, b""), False)
    user = max(len(names), len(info))
    out = []
    first = colours
    if hd.get("merged_alpha") or n > user:              # the merged picture's transparency comes first
        out.append({"index": colours, "name": "Transparency", "kind": "transparency"})
        first += 1
    for k in range(hd["channels"] - first):
        di = info[k] if k < len(info) else None
        kind = "spot" if (di and di["kind"] == 2) or hd["mode"] == 7 else "alpha"
        out.append({"index": first + k, "name": names[k] if k < len(names) else f"Channel {k + 1}", "kind": kind,
                    "colour": (di["space"], di["values"]) if di else None,
                    "solidity": min(1.0, (di["opacity"] if di else 100) / 100)})
    return out


def read_channels(path: str, hd: dict, which: list[int], target: int | None = None) -> np.ndarray:
    """Channels of the merged picture as stored (8 bits; 16 are shifted), every n-th row and column
    so they are still at least twice `target`: (len(which), h, w) uint8."""
    w, h, depth, chans = hd["width"], hd["height"], hd["depth"], hd["channels"]
    if depth not in (8, 16):
        raise PsdError(f"{depth}-bit channels: not read here")
    step = max(1, max(w, h) // (2 * target)) if target else 1
    rows = range(0, h, step)
    bps = depth // 8
    out = np.empty((len(which), len(rows), (w + step - 1) // step), np.uint8)
    with open(path, "rb") as f:
        f.seek(hd["image_at"])
        (comp,) = struct.unpack(">H", f.read(2))
        if comp == 1:
            cw = 4 if hd["version"] == 2 else 2
            counts = np.frombuffer(f.read(cw * chans * h), dtype=">u4" if cw == 4 else ">u2").astype(np.int64)
            starts = f.tell() + np.concatenate([[0], np.cumsum(counts)[:-1]])
        elif comp != 0:
            raise PsdError("the merged picture is ZIP-compressed: not read here")
        base = f.tell()
        for j, c in enumerate(which):
            for k, y in enumerate(rows):
                if comp == 1:
                    i = c * h + y
                    f.seek(int(starts[i]))
                    raw = _unpackbits(f.read(int(counts[i])), w * bps)
                else:
                    f.seek(base + (c * h + y) * w * bps)
                    raw = f.read(w * bps)
                a = np.frombuffer(raw, np.uint8 if bps == 1 else ">u2")[::step]
                out[j, k, :] = a if bps == 1 else (a >> 8).astype(np.uint8)
    return out


def _unpackbits(row: bytes, n: int) -> bytes:
    return Image.frombytes("L", (n, 1), row, "packbits", "L").tobytes()


def merged(path: str, target: int | None = None, info: dict | None = None) -> tuple[Image.Image, tuple[int, int]]:
    """The merged picture, every n-th row and column so it is still at least twice `target`
    (all of it without a target). RGB, greyscale, CMYK and multichannel, 8 or 16 bits, raw or RLE.
    Spot colour and alpha channels are not transparency: only the merged transparency is."""
    hd = info or sections(path)
    w, h, depth, mode = hd["width"], hd["height"], hd["depth"], hd["mode"]
    if depth not in (8, 16) or mode not in (1, 3, 4, 7):     # greyscale, RGB, CMYK, multichannel
        raise PsdError(f"merged picture in {depth}-bit colour mode {mode}: not read here")
    extra = extra_channels(hd)
    if mode == 7:                                         # multichannel: every channel an ink - mix them
        from .output import composite, psd_inks
        inks, idx = psd_inks(extra)
        if not inks:
            raise PsdError("a multichannel file without ink channels")
        planes = 255 - read_channels(path, hd, idx, target)
        return Image.fromarray(composite(planes, inks)), (w, h)
    colours = COLOURS[mode]
    alpha = [e["index"] for e in extra if e["kind"] == "transparency"][:1]
    pic = np.moveaxis(read_channels(path, hd, list(range(colours)) + alpha, target), 0, -1)
    if mode == 4:                                       # Photoshop stores CMYK inverted; to sRGB with its profile later
        im = Image.fromarray(np.ascontiguousarray(255 - pic[..., :4]), "CMYK")
    elif mode == 3:
        im = Image.fromarray(np.ascontiguousarray(pic[..., :3]), "RGB")
        if alpha:
            im.putalpha(Image.fromarray(np.ascontiguousarray(pic[..., 3])))
    else:
        im = Image.fromarray(np.ascontiguousarray(pic[..., 0]), "L")
        if alpha:
            im = Image.merge("LA", (im, Image.fromarray(np.ascontiguousarray(pic[..., 1]))))
    return im, (w, h)


def preview(path: str, target: int | None) -> tuple[Image.Image, tuple[int, int], dict]:
    """(picture, document size, facts) for the catalog: the merged picture when the file has one,
    else Photoshop's thumbnail; a picture Kurator built from the layers wins over both."""
    hd = sections(path)
    facts: dict = {"format": "PSB" if hd["version"] == 2 else "PSD", "bits": hd["depth"],
                   "mode": {0: "Bitmap", 1: "Grayscale", 2: "Indexed", 3: "RGB", 4: "CMYK", 7: "Multichannel", 8: "Duotone", 9: "Lab"}.get(hd["mode"], str(hd["mode"]))}
    size = (hd["width"], hd["height"])
    built = built_path(path)
    facts["layers"] = hd["layers"]
    if hd["resources"].get(1039):
        facts["icc"] = hd["resources"][1039]
    if built and os.path.isfile(built):
        with Image.open(built) as im:
            im.load()
        facts["merged"] = "built"
        return im, size, facts
    real = has_merged(hd["resources"])
    if real is not False:
        try:
            im, _ = merged(path, target, hd)
            return im, size, facts
        except PsdError as e:
            why = str(e)
        try:                                     # 32-bit, Lab, indexed, ZIP...: psd-tools reads the merged picture
            if os.path.getsize(path) <= PSD_TOOLS_UP_TO:
                im = _open(path).topil()
                if im is not None:
                    if im.mode not in ("RGB", "RGBA", "L", "LA", "CMYK"):
                        im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
                    return im, size, facts
        except (PsdError, OSError, ValueError):
            pass
        facts["preview_note"] = f"{why} - the preview is Photoshop's thumbnail"
    else:
        facts["merged"] = False
        facts["preview_note"] = ("Photoshop's small thumbnail: the file was saved without a merged picture (Maximize "
                                 "Compatibility off). Build the full picture (under Layers) puts the layers together")
    th = thumbnail(hd["resources"])
    if th is None:
        raise NoPicture("saved without a merged picture or a thumbnail (Maximize Compatibility off). "
                        "Build the full picture (under Layers) puts the layers together")
    facts["preview"] = "thumbnail"
    return th, size, facts


# ------------------------------------------------------------------ pictures built from the layers
BUILT_DIR: str | None = None                  # set by the server: <data>/psd-merged


def built_path(path: str) -> str | None:
    if not BUILT_DIR:
        return None
    try:
        st = os.stat(path)
    except OSError:
        return None
    import hashlib
    key = hashlib.blake2b(f"{os.path.normcase(os.path.abspath(path))}|{st.st_size}|{st.st_mtime_ns}".encode(), digest_size=12).hexdigest()
    return os.path.join(BUILT_DIR, key + ".png")


def build(path: str) -> str:
    """Composite the layers into the merged picture (slow: seconds to minutes) and keep it next to the
    catalog; returns where. The Photoshop file is not changed."""
    out = built_path(path)
    if not out:
        raise PsdError("no place to keep the picture")
    psd = _open(path)
    try:
        im = psd.composite(force=True, ignore_preview=True)
    except MemoryError:
        raise PsdError("not enough memory to put the layers together") from None
    if im is None:
        raise PsdError("no visible layers to put together")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out + ".part"
    im.save(tmp, "PNG", compress_level=1)
    os.replace(tmp, out)
    return out


# ------------------------------------------------------------------ layers (psd-tools)
def _psd_tools():
    try:
        import psd_tools
        return psd_tools
    except ImportError:
        raise PsdError("layers need psd-tools, which the installer adds (install.bat / install.sh)") from None


def _open(path: str):
    pt = _psd_tools()
    st = os.stat(path)
    key = (path, st.st_size, st.st_mtime_ns)
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    try:
        psd = pt.PSDImage.open(path)
    except MemoryError:
        raise PsdError("not enough memory to read the layers of this file") from None
    except Exception as e:  # noqa: BLE001 - psd-tools raises plain exceptions for damaged files
        raise PsdError(f"can't read the layers: {e}") from None
    with _lock:
        _cache[key] = psd
        while len(_cache) > 2:
            _cache.popitem(last=False)
    return psd


def _all(psd) -> list:
    out = []
    for i, layer in enumerate(psd.descendants()):
        if i >= MAX_LAYERS:
            break
        out.append(layer)
    return out


def _blend(layer) -> str:
    b = getattr(layer, "blend_mode", None)
    return getattr(b, "name", str(b or "")).lower().replace("_", " ")


def layers(path: str) -> dict:
    """{"width", "height", "layers": [...] top first, each with "id" (for render / export), name, kind,
    visible, opacity (0-100), blend, bbox, depth, pixels (has its own pixels)}."""
    psd = _open(path)
    every = _all(psd)
    ids = {id(layer): i for i, layer in enumerate(every)}

    def top_first(node):                                   # as in Photoshop's Layers panel: a group above its layers
        for layer in reversed(list(node)):
            if id(layer) in ids:
                yield layer
                if layer.is_group():
                    yield from top_first(layer)
    out = []
    for layer in top_first(psd):
        i = ids[id(layer)]
        depth, p = 0, layer.parent
        while p is not None and p is not psd:
            depth, p = depth + 1, p.parent
        l, t, r, b = layer.bbox if layer.bbox else (0, 0, 0, 0)
        item = {"id": i, "name": layer.name or f"Layer {i + 1}", "kind": layer.kind, "visible": bool(layer.visible),
                "opacity": round(layer.opacity * 100 / 255), "blend": _blend(layer), "bbox": [l, t, r, b], "depth": depth,
                "pixels": bool(not layer.is_group() and layer.has_pixels() and r > l and b > t),
                "parent": ids.get(id(layer.parent)), "clipping": bool(getattr(layer, "clipping", False))}
        if layer.kind == "type":
            try:
                item["text"] = str(layer.text)[:200]
            except Exception:  # noqa: BLE001
                pass
        if layer.has_mask() and layer.mask is not None and not layer.mask.disabled and layer.mask.width and layer.mask.height:
            item["mask"] = True
        out.append(item)
    return {"width": psd.width, "height": psd.height, "count": len(out), "layers": out,
            "truncated": len(every) >= MAX_LAYERS}


def _pixels(layer) -> Image.Image | None:
    """The layer's own pixels at its bounding box, its mask applied (opacity and effects are not)."""
    im = layer.topil()
    if im is None:
        return None
    im = im.convert("RGBA")
    m = layer.mask if layer.has_mask() else None
    if m is not None and not m.disabled and m.width and m.height:
        mi = m.topil()
        if mi is not None:
            full = Image.new("L", im.size, int(m.background_color))
            full.paste(mi.convert("L"), (m.left - layer.left, m.top - layer.top))
            a = np.asarray(im.getchannel("A"), np.uint16) * np.asarray(full, np.uint16) // 255
            im.putalpha(Image.fromarray(a.astype(np.uint8)))
    return im


def pixel_layers(path: str) -> list[dict]:
    return [x for x in layers(path)["layers"] if x["pixels"]]


def render_layer(path: str, layer_id: int, size: int) -> Image.Image:
    """One layer on a transparent canvas the size of the document, its long side at most `size`."""
    psd = _open(path)
    every = _all(psd)
    if not 0 <= layer_id < len(every):
        raise PsdError("no such layer")
    layer = every[layer_id]
    W, H = psd.width, psd.height
    k = min(1.0, size / max(W, H, 1))
    canvas = Image.new("RGBA", (max(1, round(W * k)), max(1, round(H * k))), (0, 0, 0, 0))
    im = _pixels(layer) if not layer.is_group() else None
    if im is not None:
        if k < 1:
            im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.Resampling.LANCZOS)
        canvas.alpha_composite(im, (max(0, round(layer.left * k)), max(0, round(layer.top * k))),
                               (max(0, -round(layer.left * k)), max(0, -round(layer.top * k))))
    return canvas


def _safe(name: str) -> str:
    n = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", name).strip().strip(".")
    return n[:80] or "layer"


def _free(path: str) -> str:
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    k = 2
    while os.path.exists(f"{stem} ({k}){ext}"):
        k += 1
    return f"{stem} ({k}){ext}"


def export(path: str, folder: str, how: str = "trimmed", only_visible: bool = False, ids: list[int] | None = None) -> dict:
    """Layers as files in `folder`: "trimmed" (PNG, each cut to its pixels), "canvas" (PNG, each the
    size of the document, in place) or "ora" (one OpenRaster file with every layer, groups and
    positions). PNGs are numbered from the bottom, so sorting by name gives the stacking order."""
    os.makedirs(folder, exist_ok=True)
    stem = os.path.splitext(os.path.basename(path))[0]
    if how == "ora":
        return {"files": [to_ora(path, folder, only_visible=only_visible)]}
    psd = _open(path)
    every = _all(psd)
    chosen = [x for x in reversed(layers(path)["layers"]) if x["pixels"] and (not only_visible or x["visible"])
              and (ids is None or x["id"] in ids)]               # bottom first
    files, skipped = [], []
    width = len(str(len(chosen)))
    for n, x in enumerate(chosen, 1):
        layer = every[x["id"]]
        im = _pixels(layer)
        if im is None:
            skipped.append(x["name"])
            continue
        if how == "canvas":
            c = Image.new("RGBA", (psd.width, psd.height), (0, 0, 0, 0))
            c.alpha_composite(im, (max(0, layer.left), max(0, layer.top)), (max(0, -layer.left), max(0, -layer.top)))
            im = c
        out = _free(os.path.join(folder, f"{stem} {n:0{width}d} {_safe(x['name'])}.png"))
        im.save(out, "PNG", compress_level=6)
        files.append(out)
    return {"files": files, "skipped": skipped}


# OpenRaster composite-op for Photoshop blend modes (the rest fall back to normal)
_ORA_OPS = {"normal": "svg:src-over", "multiply": "svg:multiply", "screen": "svg:screen", "overlay": "svg:overlay",
            "darken": "svg:darken", "lighten": "svg:lighten", "color dodge": "svg:color-dodge", "color burn": "svg:color-burn",
            "hard light": "svg:hard-light", "soft light": "svg:soft-light", "difference": "svg:difference",
            "exclusion": "svg:exclusion", "hue": "svg:hue", "saturation": "svg:saturation", "color": "svg:color",
            "luminosity": "svg:luminosity", "linear dodge": "svg:plus", "pass through": "svg:src-over"}


def to_ora(path: str, out_dir: str, only_visible: bool = False) -> str:
    """The layers as one OpenRaster file (groups as stacks, positions, opacity, visibility, blend modes)."""
    psd = _open(path)
    stem = os.path.splitext(os.path.basename(path))[0]
    pngs: list[bytes] = []

    def stack(node) -> str:
        parts = []
        for layer in reversed(list(node)):                 # ORA: top first
            if only_visible and not layer.visible:
                continue
            attrs = (f'name={quoteattr(layer.name or "layer")} visibility="{"visible" if layer.visible else "hidden"}" '
                     f'opacity="{layer.opacity / 255:.3f}" composite-op="{_ORA_OPS.get(_blend(layer), "svg:src-over")}"')
            if layer.is_group():
                parts.append(f"<stack {attrs}>{stack(layer)}</stack>")
                continue
            im = _pixels(layer) if layer.has_pixels() else None
            if im is None:
                continue
            buf = io.BytesIO()
            im.save(buf, "PNG", compress_level=1)
            pngs.append(buf.getvalue())
            parts.append(f'<layer {attrs} src="data/layer{len(pngs) - 1}.png" x="{layer.left}" y="{layer.top}"/>')
        return "".join(parts)

    body = stack(psd)
    xml = (f"<?xml version='1.0' encoding='UTF-8'?>\n<image w=\"{psd.width}\" h=\"{psd.height}\" version=\"0.0.5\">"
           f"<stack>{body}</stack></image>\n")
    try:
        whole, _ = merged(path, None) if has_merged(sections(path)["resources"]) is not False else (None, None)
    except PsdError:
        whole = None
    if whole is None:
        whole = Image.new("RGBA", (psd.width, psd.height), (0, 0, 0, 0))
    out = _free(os.path.join(out_dir, f"{stem} layers.ora"))
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "image/openraster", compress_type=zipfile.ZIP_STORED)
        z.writestr("stack.xml", xml, compress_type=zipfile.ZIP_DEFLATED)
        for i, png in enumerate(pngs):
            z.writestr(f"data/layer{i}.png", png, compress_type=zipfile.ZIP_STORED)
        thumb = whole.copy()
        thumb.thumbnail((256, 256))
        for name, im in (("mergedimage.png", whole), ("Thumbnails/thumbnail.png", thumb)):
            buf = io.BytesIO()
            im.save(buf, "PNG", compress_level=1)
            z.writestr(name, buf.getvalue(), compress_type=zipfile.ZIP_STORED)
    return out


# ------------------------------------------------------------------ the viewer's pages: the picture, then each layer
def pages(path: str) -> dict:
    px = pixel_layers(path)
    hd = sections(path)
    size = [hd["width"], hd["height"]]
    return {"count": 1 + len(px), "pages": [size] * (1 + len(px)), "labels": ["All"] + [x["name"] for x in px],
            "layer_ids": [None] + [x["id"] for x in px], "what": "layers"}


def render(path: str, index: int, size: int) -> bytes:
    size = max(16, min(8000, int(size)))
    if index == 0:
        im, _full, _f = preview(path, size)
    else:
        px = pixel_layers(path)
        if not 0 < index <= len(px):
            raise PsdError("no such page")
        im = render_layer(path, px[index - 1]["id"], size)
    if im.mode not in ("RGB", "RGBA", "L"):
        im = im.convert("RGBA" if "A" in im.mode else "RGB")
    if max(im.size) > size:
        im.thumbnail((size, size), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=90, method=2)
    return buf.getvalue()

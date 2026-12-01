"""TIFF beyond a plain picture: pages, pyramids, scientific data and what the file says about itself.

* **Scientific greys** (16- and 32-bit integers, 32-bit floats) are shown with automatic contrast
  when the data uses only part of its range - a 12-bit camera in a 16-bit file, a temperature map in
  floats - the way ImageJ / Fiji opens them. The file itself is never changed.
* **Float RGB** (32-bit HDR renders, scientific colour data) is tone-mapped like EXR; it needs
  tifffile (and imagecodecs for compressed float data), which the installer adds.
* **Pages**: multi-page TIFFs (scans, stacks, hyperstacks) page through in the viewer; reduced-size
  copies stored inside (pyramids of large scans and slides, overviews of Cloud-Optimised GeoTIFFs)
  are used for previews instead of decoding the full picture - and are not pages.
* **Large files** are never read into memory whole; the preview comes from the smallest copy inside
  that is big enough, and only otherwise from the full picture.
* **What the file says**: ImageJ (pixel size, channels, slices, frames), OME-TIFF (pixel size,
  channel names, objective, acquisition date) and GeoTIFF (coordinate system, pixel size, position).
"""

from __future__ import annotations

import io
import math
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

EXTS = (".tif", ".tiff")
BIG = 256 << 20                  # files above this are opened from disk, never read into memory whole
MAX_DECODE = 800_000_000         # pixels: a page without a smaller copy inside is decoded only up to this
MAX_DESC = 1 << 20
MAP_FROM = 40_000_000            # pixels: an uncompressed page this big is sampled from disk (tifffile)

class TiffError(ValueError):
    pass


class _UseTifffile(Exception):
    pass


# ------------------------------------------------------------------ display
def display(a: np.ndarray, kind: str = "auto") -> tuple[Image.Image, dict | None]:
    """An 8-bit picture of scientific data (2-D greys, or H x W x 3/4 colour), and how it was made.
    kind "stretch": always from the lowest to the highest value (EXR depth and data passes).

    Integers that fill most of their range are scaled as they are (a 16-bit height map stays
    linear); narrower data is stretched between its 0.05th and 99.95th percentile. Floats in 0..1
    (or 0..255) are taken as they are; other floats are stretched, colour floats above 1 are
    tone-mapped (HDR)."""
    a = np.asarray(a)
    colour = a.ndim == 3 and a.shape[2] in (3, 4)
    alpha = None
    if colour and a.shape[2] == 4:
        alpha, a = a[..., 3], a[..., :3]
    step = max(1, int(math.sqrt(a.shape[0] * a.shape[1] / 2_000_000)))
    sample = a[::step, ::step].astype(np.float64)
    fin = sample[np.isfinite(sample)]
    if not fin.size:
        out = np.zeros(a.shape[:2] + ((3,) if colour else ()), np.uint8)
        return _img(out, alpha, colour, a.dtype), {"contrast": "empty"}
    lo, hi = (float(x) for x in np.percentile(fin, [0.05, 99.95]))
    mn, mx = float(fin.min()), float(fin.max())
    note: dict | None = None
    if kind == "stretch":                                        # depth, masks, data passes: always lowest - highest
        note = {"contrast": "auto", "range": [_r(lo), _r(hi)], "data": [_r(mn), _r(mx)]}
    elif a.dtype.kind in "ui" and a.dtype.itemsize >= 2:
        full = float(np.iinfo(a.dtype).max) if a.dtype.kind == "u" else float(np.iinfo(a.dtype).max - np.iinfo(a.dtype).min)
        if a.dtype.kind == "u" and mx - mn >= 0.5 * full:
            lo, hi = 0.0, full                                   # uses its range: linear, as it is
        else:
            note = {"contrast": "auto", "range": [_r(lo), _r(hi)], "data": [_r(mn), _r(mx)]}
    elif a.dtype.kind == "f":
        if colour and mn >= 0 and mx > 1.0 + 1e-6 and kind != "data":
            from .handlers.hdr import tonemap
            img = tonemap(np.nan_to_num(a.astype(np.float32)))
            if alpha is not None:
                img.putalpha(Image.fromarray(_scale(alpha, 0, 1 if alpha.dtype.kind == "f" else np.iinfo(alpha.dtype).max)))
            return img, {"contrast": "tone-mapped (HDR)", "data": [_r(mn), _r(mx)]}
        if mn >= -1e-6 and mx <= 1.0 + 1e-6:
            lo, hi = 0.0, 1.0
        elif mn >= 0 and mx <= 255 and mx > 1.0:
            lo, hi = 0.0, 255.0
        else:
            note = {"contrast": "auto", "range": [_r(lo), _r(hi)], "data": [_r(mn), _r(mx)]}
    else:                                                        # 8-bit and smaller: as it is
        lo, hi = 0.0, 255.0 if a.dtype != bool else 1.0
    if hi <= lo:
        hi = lo + 1
    return _img(_scale(a, lo, hi), alpha, colour, a.dtype), note


def _r(x: float):
    return int(x) if float(x).is_integer() and abs(x) < 1e9 else float(f"{x:.4g}")


def _scale(a: np.ndarray, lo: float, hi: float) -> np.ndarray:
    f = (a.astype(np.float32) - np.float32(lo)) * np.float32(255.0 / (hi - lo))
    return np.clip(np.nan_to_num(f, nan=0.0), 0, 255).astype(np.uint8)


def _img(u8: np.ndarray, alpha, colour: bool, dtype) -> Image.Image:
    img = Image.fromarray(u8, "RGB" if colour else "L")
    if alpha is not None:
        top = 1.0 if alpha.dtype.kind == "f" else float(np.iinfo(alpha.dtype).max)
        img.putalpha(Image.fromarray(_scale(alpha, 0, top)))
    return img


def as_array(img: Image.Image) -> np.ndarray | None:
    """Pillow's high-bit modes as numpy arrays (None for ordinary 8-bit pictures)."""
    if img.mode in ("I;16", "I;16L", "I;16N"):
        return np.asarray(img, dtype=np.uint16) if img.mode != "I;16N" else np.asarray(img).astype(np.uint16)
    if img.mode == "I;16B":
        return np.asarray(img).astype(np.uint16)
    if img.mode == "I":
        return np.asarray(img, dtype=np.int32)
    if img.mode == "F":
        return np.asarray(img, dtype=np.float32)
    return None


def reduce(a: np.ndarray, target: int | None) -> np.ndarray:
    """Every n-th pixel, so the result is still at least twice `target` (the thumbnail filter does the rest)."""
    if not target:
        return a
    step = max(1, max(a.shape[0], a.shape[1]) // (2 * target))
    return a[::step, ::step] if step > 1 else a


# ------------------------------------------------------------------ structure
def structure(img) -> list[dict]:
    """The pages of an open Pillow TIFF: [{"ifd", "size", "levels": [(ifd, size), ...]}] - reduced-size
    copies (NewSubfileType bit 0) belong to the page before them."""
    out: list[dict] = []
    n = getattr(img, "n_frames", 1)
    for i in range(n):
        try:
            img.seek(i)
        except EOFError:
            break
        sub = int(img.tag_v2.get(254, 0) or 0)
        size = img.size
        if sub & 1 and out:
            out[-1]["levels"].append((i, size))
        elif sub & 4 and out:                 # a transparency mask: not a page
            continue
        else:
            out.append({"ifd": i, "size": size, "levels": []})
    img.seek(0)
    return out


def best_level(page: dict, target: int | None) -> tuple[int, tuple[int, int]]:
    """The smallest copy of the page at least `target` on its long side (the page itself otherwise)."""
    best = (page["ifd"], page["size"])
    if not target:
        return best
    for ifd, size in sorted(page["levels"], key=lambda x: x[1][0] * x[1][1]):
        if max(size) >= target:
            return ifd, size
    return best


# ------------------------------------------------------------------ what the file says
def _num(v):
    try:
        x = float(v[0] / v[1]) if isinstance(v, tuple) and len(v) == 2 else float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _imagej(desc: str, tags) -> dict | None:
    if not desc.startswith("ImageJ="):
        return None
    kv = dict(line.split("=", 1) for line in desc.splitlines() if "=" in line)
    out: dict = {"format": "ImageJ"}
    for k in ("channels", "slices", "frames", "images"):
        if kv.get(k, "").isdigit() and int(kv[k]) > 1:
            out[k] = int(kv[k])
    unit = kv.get("unit", "").replace("\\u00B5", "µ").replace("micron", "µm").replace("um", "µm") if kv.get("unit") else ""
    xres = _num(tags.get(282))
    if xres and unit and unit not in ("pixel", "inch"):
        out["pixel_size"] = f"{_r(1 / xres)} {unit}"
    if kv.get("spacing") and unit:
        out["z_step"] = f"{_r(float(kv['spacing']))} {unit}"
    if kv.get("finterval"):
        out["interval"] = f"{_r(float(kv['finterval']))} {kv.get('tunit', 's')}"
    return out


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _ome(desc: str) -> tuple[dict | None, float | None]:
    if "<OME" not in desc[:2000] or "<!DOCTYPE" in desc or "<!ENTITY" in desc:
        return None, None
    try:
        root = ET.fromstring(desc.encode("utf-8") if isinstance(desc, str) else desc)
    except ET.ParseError:
        return None, None
    out: dict = {"format": "OME-TIFF"}
    date = None
    for e in root.iter():
        t = _local(e.tag)
        if t == "Pixels" and "dims" not in out:
            a = e.attrib
            dims = {k: int(a.get(f"Size{k}", "1")) for k in "CZT" if a.get(f"Size{k}", "1").isdigit()}
            if any(v > 1 for v in dims.values()):
                out["dims"] = {k: v for k, v in dims.items() if v > 1}
                out["order"] = a.get("DimensionOrder", "XYCZT")
            if a.get("Type"):
                out["data"] = a["Type"]
            if a.get("PhysicalSizeX"):
                out["pixel_size"] = f"{_r(float(a['PhysicalSizeX']))} {a.get('PhysicalSizeXUnit', 'µm')}"
            if a.get("PhysicalSizeZ"):
                out["z_step"] = f"{_r(float(a['PhysicalSizeZ']))} {a.get('PhysicalSizeZUnit', 'µm')}"
            names = [c.attrib.get("Name") or c.attrib.get("Fluor") or "" for c in e if _local(c.tag) == "Channel"]
            if any(names):
                out["channel_names"] = names[:32]
        elif t == "Objective" and "objective" not in out:
            mag, na = e.attrib.get("NominalMagnification"), e.attrib.get("LensNA")
            if mag or na:
                out["objective"] = " ".join(x for x in (f"{_r(float(mag))}×" if mag else "", f"NA {na}" if na else "") if x)
        elif t == "Microscope" and e.attrib.get("Model"):
            out.setdefault("microscope", " ".join(x for x in (e.attrib.get("Manufacturer"), e.attrib.get("Model")) if x))
        elif t == "AcquisitionDate" and e.text and date is None:
            from .dates import parse_iso_datetime
            date = parse_iso_datetime(e.text.strip())
    return out, date


_EPSG_GEO = {4326, 4258, 4269, 4019, 4030}       # latitude / longitude systems on (nearly) the WGS 84 ellipsoid


def _geotiff(tags, size: tuple[int, int]) -> dict | None:
    keys = tags.get(34735)
    if not keys or len(keys) < 4:
        return None
    k = {}
    for i in range(4, min(len(keys), 4 + 4 * int(keys[3])), 4):
        key, loc, count, val = keys[i:i + 4]
        if loc == 0:
            k[int(key)] = int(val)
    out: dict = {"format": "GeoTIFF"}
    epsg = k.get(3072) or k.get(2048)
    if epsg and epsg != 32767:
        out["crs"] = f"EPSG:{epsg}"
    geographic = k.get(1024) == 2 or (epsg in _EPSG_GEO)
    scale, tie = tags.get(33550), tags.get(33922)
    if scale and len(scale) >= 2:
        unit = "°" if geographic else " m" if k.get(3076, 9001) == 9001 else ""
        sx, sy = float(scale[0]), float(scale[1])
        out["pixel_size"] = f"{_r(sx)}{unit}" if abs(sx - sy) < 1e-12 * max(sx, 1) else f"{_r(sx)} × {_r(sy)}{unit}"
        if tie and len(tie) >= 6:
            x0 = float(tie[3]) - float(tie[0]) * sx
            y0 = float(tie[4]) + float(tie[1]) * sy
            cx, cy = x0 + sx * size[0] / 2, y0 - sy * size[1] / 2
            out["centre"] = [_r(cx), _r(cy)]
            if geographic and -180 <= cx <= 360 and -90 <= cy <= 90:
                out["lat"], out["lon"] = round(cy, 7), round(cx - 360 if cx > 180 else cx, 7)
    return out if len(out) > 1 else None


def facts(img) -> tuple[dict, float | None]:
    """What the file says about the picture (for the side panel and lists), and an acquisition date."""
    tags = img.tag_v2
    desc = tags.get(270) or ""
    if isinstance(desc, bytes):
        desc = desc.decode("utf-8", "ignore")
    desc = desc[:MAX_DESC] if isinstance(desc, str) else ""
    if "Ã" in desc or "Â" in desc:        # UTF-8 read as Latin-1 (OME-XML is UTF-8)
        try:
            desc = desc.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    date = None
    sci = _imagej(desc, tags)
    if sci is None:
        sci, date = _ome(desc)
    geo = _geotiff(tags, img.size)
    out = {}
    if sci:
        out["science"] = sci
    if geo:
        out["geo"] = geo
    comp = {1: "none", 5: "LZW", 7: "JPEG", 8: "ZIP", 32946: "ZIP", 32773: "PackBits", 34887: "LERC", 50000: "ZSTD",
            50001: "WebP", 34925: "LZMA", 33003: "JPEG 2000", 33005: "JPEG 2000"}.get(tags.get(259))
    if comp:
        out["compression"] = comp
    if tags.get(322):
        out["tiled"] = True
    fmt = tags.get(339)
    if fmt == 3 or img.mode == "F":
        out["sample"] = "float"
    return out, date


def labels(sci: dict | None, count: int) -> list[str] | None:
    """Short page labels for hyperstacks: "C2 Z5", or the channel's name for C ("DAPI Z5")."""
    if not sci or count < 2:
        return None
    if sci.get("format") == "ImageJ":
        sizes = {"C": sci.get("channels", 1), "Z": sci.get("slices", 1), "T": sci.get("frames", 1)}
        order = "CZT"                                 # ImageJ hyperstacks: channels change fastest
    elif sci.get("format") == "OME-TIFF":
        sizes = {"C": 1, "Z": 1, "T": 1, **(sci.get("dims") or {})}
        order = (sci.get("order") or "XYCZT")[2:]
    else:
        return None
    if math.prod(sizes.values()) != count or set(order) != {"C", "Z", "T"}:
        return None
    names = sci.get("channel_names") or []
    out = []
    for i in range(count):
        rest, at = i, {}
        for k in order:
            at[k], rest = rest % sizes[k], rest // sizes[k]
        bits = []
        for k in "CZT":
            if sizes[k] > 1:
                name = names[at[k]] if k == "C" and at[k] < len(names) else ""
                bits.append(name or f"{k}{at[k] + 1}")
        out.append(" ".join(bits))
    return out


# ------------------------------------------------------------------ reading
def _tifffile():
    try:
        import tifffile
        return tifffile
    except ImportError:
        return None


def _mappable(path: str, ifd: int) -> bool:
    tf = _tifffile()
    if tf is None:
        return False
    try:
        with tf.TiffFile(path) as t:
            return bool(t.pages[ifd].is_memmappable)
    except Exception:  # noqa: BLE001 - then Pillow decodes it
        return False


def read_tifffile(src, page: int, target: int | None) -> tuple[np.ndarray, tuple[int, int], dict]:
    """A page through tifffile (float colour, SubIFD pyramids, compressions Pillow lacks):
    (array reduced for `target`, full size, facts)."""
    tf = _tifffile()
    if tf is None:
        raise TiffError("this TIFF needs tifffile, which the installer adds (install.bat / install.sh)")
    try:
        with tf.TiffFile(io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src) as t:
            series = t.series
            pages = [p for p in t.pages if not (int(getattr(p, "subfiletype", 0) or 0) & 1)]
            if not 0 <= page < len(pages):
                raise TiffError("no such page")
            p = pages[page]
            full = (int(p.imagewidth), int(p.imagelength))
            levels = []
            if page == 0 and series and len(series[0].levels) > 1:       # SubIFD / OME pyramids
                levels = [lv for lv in series[0].levels[1:] if lv.keyframe is not None]
            use = p
            if target:
                for lv in sorted(levels, key=lambda lv: lv.keyframe.imagewidth):
                    k = lv.keyframe
                    if max(int(k.imagewidth), int(k.imagelength)) >= target:
                        use = k
                        break
            arr = None
            if use is p and target and p.is_memmappable:                     # uncompressed: read every n-th row only
                try:
                    mm = tf.memmap(src, page=t.pages.index(p), mode="r") if isinstance(src, str) else None
                    if mm is not None:
                        arr = np.array(reduce(mm, target))
                        del mm
                except Exception:   # noqa: BLE001 - not mappable after all: decode normally
                    arr = None
            if arr is None:
                if use.imagewidth * use.imagelength > MAX_DECODE:
                    raise TiffError(f"too large to preview ({use.imagewidth} × {use.imagelength}) without a smaller copy inside")
                arr = reduce(use.asarray(), target)
            info: dict = {}
            if use is not p:
                info["level"] = [int(use.imagewidth), int(use.imagelength)]
            return arr, full, info
    except KeyError as e:                                                  # a codec tifffile has no decoder for
        what = str(e).strip("\"'")
        raise TiffError(f"{what} - install imagecodecs to preview it") from None
    except TiffError:
        raise
    except Exception as e:  # noqa: BLE001 - tifffile raises plain exceptions for damaged files
        raise TiffError(f"can't read this TIFF: {e}") from None


def _planar(a: np.ndarray) -> np.ndarray:
    """tifffile gives separate planes (3, H, W) for planar files; pictures want (H, W, 3)."""
    if a.ndim == 3 and a.shape[0] in (3, 4) and a.shape[2] not in (3, 4):
        return np.moveaxis(a, 0, -1)
    if a.ndim > 3:                                   # e.g. (1, H, W, 3) or a stack in one page: the first
        while a.ndim > 3 or (a.ndim == 3 and a.shape[2] not in (3, 4) and a.shape[0] not in (3, 4)):
            a = a[0]
        return _planar(a)
    return a


def page_image(src, page: int, target: int | None, img=None) -> tuple[Image.Image, tuple[int, int], dict]:
    """Page `page` as a picture to look at (8-bit, contrast set for scientific data), its full size and notes.

    src: a path or bytes. Pillow first (the copy inside just big enough), tifffile when Pillow can't."""
    note: dict = {}
    own = img is None                    # opened here: closed here too (Windows can't move an open file)
    try:
        if img is None:
            img = Image.open(io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src)
        if img.format != "TIFF":
            raise TiffError("not a TIFF")
        pages = structure(img)
        if not 0 <= page < len(pages):
            raise TiffError("no such page")
        ifd, size = best_level(pages[page], target)
        full = pages[page]["size"]
        img.seek(pages[page]["ifd"])
        if target and img.tag_v2.get(330) and ifd == pages[page]["ifd"] and max(full) > 2 * target and _tifffile():
            raise _UseTifffile                   # a pyramid in SubIFDs (OME-TIFF): tifffile reads the smaller copy
        if (target and ifd == pages[page]["ifd"] and size[0] * size[1] > MAP_FROM and isinstance(src, str)
                and img.mode in ("RGB", "RGBA", "L", "I;16", "I;16B", "I", "F") and _mappable(src, ifd)):
            raise _UseTifffile                   # big and uncompressed: read every n-th row from disk, not all of it
        if ifd != pages[page]["ifd"]:
            note["level"] = list(size)
        if size[0] * size[1] > MAX_DECODE:
            raise OSError("too many pixels for Pillow")
        img.seek(ifd)
        img.load()
        a = as_array(img)
        if a is not None:
            pic, how = display(reduce(a, target))
            if how:
                note["display"] = how
            return pic, full, note
        return (img.copy() if own else img), full, note
    except TiffError:
        raise
    except (_UseTifffile, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        if _tifffile() is None and "too many pixels" not in str(e):
            raise TiffError(f"Pillow can't read this TIFF ({e}); tifffile, which the installer adds, may") from None
        if own and img is not None:
            img.close()
        arr, full, info = read_tifffile(src, page, target)
        pic, how = display(_planar(arr))
        note.update(info)
        if how:
            note["display"] = how
        return pic, full, note
    finally:
        if own and img is not None:
            img.close()


def pages(path: str) -> dict:
    """{"count", "pages": [[w, h]], "labels"} for the viewer (reduced-size copies are not pages)."""
    try:
        with Image.open(path) as img:
            if img.format != "TIFF":
                raise TiffError("not a TIFF")
            st = structure(img)
            sci = facts(img)[0].get("science")
    except (OSError, SyntaxError) as e:
        tf = _tifffile()
        if tf is None:
            raise TiffError(str(e)) from None
        with tf.TiffFile(path) as t:
            ps = [p for p in t.pages if not (int(getattr(p, "subfiletype", 0) or 0) & 1)]
            return {"count": len(ps), "pages": [[int(p.imagewidth), int(p.imagelength)] for p in ps], "labels": None}
    return {"count": len(st), "pages": [list(p["size"]) for p in st], "labels": labels(sci, len(st))}


def render(path: str, index: int, size: int) -> bytes:
    """Page `index` with its long side at most `size` pixels, as WebP."""
    size = max(16, min(8000, int(size)))
    pic, _full, _note = page_image(path, index, size)
    if pic.mode not in ("RGB", "RGBA", "L"):
        pic = pic.convert("RGBA" if "A" in pic.mode else "RGB")
    if max(pic.size) > size:
        pic.thumbnail((size, size), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    pic.save(buf, "WEBP", quality=90, method=2)
    return buf.getvalue()


def info(img) -> tuple[dict, float | None, int]:
    """Facts, acquisition date and page count of an open Pillow TIFF (for the catalog)."""
    meta, date = facts(img)
    n = len(structure(img))
    if n > 1:
        meta["pages"] = n
    return meta, date, n



def load_fallback(src, path: str, target: int | None):
    """A TIFF Pillow cannot open (float colour, unusual compressions): through tifffile, or a card
    that says what is missing."""
    from .handlers import Loaded
    from .handlers.common import placeholder
    meta: dict = {"format": "TIFF"}
    try:
        arr, full, info_ = read_tifffile(src, 0, target)
        arr = _planar(arr)
    except TiffError as e:
        meta.update(placeholder=True, preview_note=str(e))
        return Loaded(placeholder(".tif", "TIFF"), meta, {}, None)
    meta["mode"] = f"{arr.dtype.name}{' ×' + str(arr.shape[2]) if arr.ndim == 3 else ''}"
    meta["bits"] = arr.dtype.itemsize * 8
    if arr.dtype.kind == "f":
        meta["sample"] = "float"
    pic, how = display(arr)
    if how:
        meta["display"] = how
    if info_.get("level"):
        meta["level"] = info_["level"]
    tf = _tifffile()
    try:
        with tf.TiffFile(src if isinstance(src, str) else io.BytesIO(src)) as t:
            n = len([p for p in t.pages if not (int(getattr(p, "subfiletype", 0) or 0) & 1)])
            if n > 1:
                meta["pages"] = n
    except Exception:  # noqa: BLE001 - the page count is a nicety
        pass
    return Loaded(pic, meta, {}, full)

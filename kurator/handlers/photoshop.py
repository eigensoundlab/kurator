"""Photoshop PSD and PSB: the merged picture read row by row (see psdfile.py), Photoshop's thumbnail
for files saved without one, and the layer count, XMP date and colour profile."""

from __future__ import annotations

import io

from PIL import Image

from .. import dates, psdfile
from . import Handler, Loaded, register
from .common import placeholder


def load(data: bytes | None, path: str, target: int | None) -> Loaded:
    found: dict = {}
    try:
        img, size, meta = psdfile.preview(path, target)
    except psdfile.NoPicture as e:
        hd = psdfile.sections(path)
        meta = {"format": "PSB" if hd["version"] == 2 else "PSD", "placeholder": True, "merged": False,
                "preview_note": str(e), "layers": hd["layers"]}
        return Loaded(placeholder("." + path.rsplit(".", 1)[-1].lower(), meta["format"]), meta, found, (hd["width"], hd["height"]))
    except (psdfile.PsdError, OSError, ValueError) as e:      # unusual modes / ZIP: Pillow reads some PSDs
        if path.lower().endswith(".psd"):
            try:
                img = Image.open(io.BytesIO(data) if data is not None else path)
                img.load()
                return Loaded(img, {"format": "PSD", "mode": img.mode, "layers": len(getattr(img, "layers", []) or [])}, found, img.size)
            except Exception:  # noqa: BLE001 - then the card says why
                pass
        meta = {"format": path.rsplit(".", 1)[-1].upper(), "placeholder": True, "preview_note": str(e)}
        return Loaded(placeholder("." + path.rsplit(".", 1)[-1].lower(), meta["format"]), meta, found, None)
    res = psdfile.sections(path)["resources"]
    xmp = res.get(1060)
    if xmp:
        x = xmp.decode("utf-8", "ignore")
        meta["xmp"] = x[:64 * 1024]
        ts = dates.parse_xmp_date(x)
        if ts:
            found["xmp"] = ts
    icc = meta.pop("icc", None)
    if img.mode == "CMYK" or icc:
        from ..printinfo import to_srgb
        if icc:
            img.info["icc_profile"] = icc
            meta["icc_profile"] = True
        try:
            if target and max(img.size) > 2 * target:
                img.thumbnail((2 * target, 2 * target), Image.Resampling.LANCZOS)
            img, meta["colour"] = to_srgb(img)
        except (OSError, ValueError):
            img = img.convert("RGB")
    return Loaded(img, meta, found, size)


register(Handler("image", (".psd", ".psb"), load, group="work", streams=True))

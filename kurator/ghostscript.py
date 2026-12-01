"""Ghostscript, when you installed it (AGPL - never bundled): EPS and PostScript previews, and
separations of PDF, Illustrator, EPS and PostScript files with their spot colours and overprint.

Safety: PostScript is a programming language, and Ghostscript has had sandbox escapes. Kurator
* uses Ghostscript 10.08.0 or newer only (it fixed a -dSAFER escape, CVE-2026-101258); an older one
  only when you say so in Settings (for a Linux package with the fixes backported) - the setting is
  passed to the indexing processes as KURATOR_GHOSTSCRIPT_ALLOW_OLD=1;
* always runs it with -dSAFER (no file access beyond the input and its own output, no commands),
  in a fresh empty folder, without a console window, with a time limit, never through a shell;
* on Linux and macOS also limits its memory.
KURATOR_GHOSTSCRIPT names the executable ("off": never use one).
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
import tempfile
import threading

import numpy as np
from PIL import Image

MIN_VERSION = (10, 8, 0)
MIN_TEXT = "10.08.0"
TIMEOUT = 120.0
MEMORY = 3 << 30                    # bytes, Linux and macOS
MAX_SPOTS = 56
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_versions: dict = {}
_lock = threading.Lock()


class GhostscriptError(RuntimeError):
    pass


def find() -> str | None:
    """The console executable: KURATOR_GHOSTSCRIPT, the PATH, or the usual install folders."""
    env = os.environ.get("KURATOR_GHOSTSCRIPT")
    if env == "off":
        return None
    if env and os.path.isfile(env):
        return env
    for name in (("gswin64c", "gswin32c", "gs") if os.name == "nt" else ("gs",)):
        exe = shutil.which(name)
        if exe:
            return exe
    cands: list[str] = []
    if os.name == "nt":
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
            cands += glob.glob(os.path.join(base, "gs", "gs*", "bin", "gswin64c.exe"))
            cands += glob.glob(os.path.join(base, "gs", "gs*", "bin", "gswin32c.exe"))
    else:
        cands += ["/opt/homebrew/bin/gs", "/usr/local/bin/gs", "/opt/local/bin/gs", "/usr/bin/gs"]
    cands = [c for c in cands if os.path.isfile(c)]

    def folder_version(p: str) -> tuple:                   # C:\Program Files\gs\gs10.08.0\bin: the newest
        m = re.search(r"gs(\d+\.\d+(?:\.\d+)?)", p)
        return _parse(m.group(1)) if m else (0, 0, 0)

    return max(cands, key=folder_version) if cands else None


def _parse(text: str) -> tuple:
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text or "")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)) if m else (0, 0, 0)


def version(exe: str) -> str | None:
    """'10.08.0' (cached per executable and its date)."""
    try:
        key = (exe, os.path.getmtime(exe))
    except OSError:
        return None
    if key not in _versions:
        try:
            r = subprocess.run([exe, "--version"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                               timeout=20, creationflags=_NO_WINDOW, check=False)
            m = re.search(r"\d+\.\d+(?:\.\d+)?", r.stdout.decode("latin-1"))
            _versions[key] = m.group(0) if m else None          # as Ghostscript writes it: 10.08.0
        except (OSError, subprocess.SubprocessError):
            _versions[key] = None
    return _versions[key]


def allow_old() -> bool:
    return os.environ.get("KURATOR_GHOSTSCRIPT_ALLOW_OLD") == "1"


def status() -> dict:
    """{'found', 'path', 'version', 'ok', 'old'} for Settings and the viewer."""
    exe = find()
    if not exe:
        return {"found": False, "ok": False, "minimum": MIN_TEXT}
    v = version(exe)
    old = v is None or _parse(v) < MIN_VERSION
    return {"found": True, "path": exe, "version": v, "old": old, "ok": not old or allow_old(), "minimum": MIN_TEXT,
            "allow_old": allow_old()}


def usable() -> str | None:
    """The executable when it may be used, else None."""
    s = status()
    return s["path"] if s["ok"] else None


def why_not() -> str:
    s = status()
    if not s["found"]:
        return f"install Ghostscript {MIN_TEXT} or newer (ghostscript.com)"
    return (f"Ghostscript {s['version'] or '(unknown version)'} is older than {MIN_TEXT}, which fixes a sandbox escape - "
            "update it, or allow it in ⚙ Settings if your system's package has the fixes")


def _limits():                                       # Linux / macOS: a memory ceiling for the child
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    except (ImportError, ValueError, OSError):
        pass


def run(args: list[str], src: str, timeout: float = TIMEOUT) -> tuple[str, str]:
    """Ghostscript on one file in a new empty folder; returns (folder, what it printed). The caller
    removes the folder."""
    exe = usable()
    if not exe:
        raise GhostscriptError(why_not())
    work = tempfile.mkdtemp(prefix="kurator-gs-")
    cmd = [exe, "-dSAFER", "-dBATCH", "-dNOPAUSE", "-dNOPROMPT", "-dQUIET", "-dNOINTERPOLATE", *args, "-f", os.path.abspath(src)]
    env = {k: v for k, v in os.environ.items() if not k.startswith("GS_")}   # no GS_OPTIONS / GS_LIB from outside
    try:
        r = subprocess.run(cmd, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                           timeout=timeout, creationflags=_NO_WINDOW, env=env, check=False,
                           preexec_fn=_limits if os.name != "nt" else None)  # noqa: PLW1509 - only sets a limit
    except subprocess.TimeoutExpired:
        shutil.rmtree(work, ignore_errors=True)
        raise GhostscriptError("Ghostscript took too long") from None
    except OSError as e:
        shutil.rmtree(work, ignore_errors=True)
        raise GhostscriptError(f"Ghostscript could not start: {e}") from None
    out = r.stdout.decode("utf-8", "replace")
    if r.returncode != 0:
        shutil.rmtree(work, ignore_errors=True)
        last = [ln for ln in out.splitlines() if ln.strip()][-3:]
        raise GhostscriptError("Ghostscript could not read this file" + (f": {' / '.join(last)[:300]}" if last else ""))
    return work, out


# ------------------------------------------------------------------ pages and sizes
def _dsc(path: str, limit: int = 256 * 1024) -> str:
    with open(path, "rb") as f:
        head = f.read(limit)
    if head[:4] == b"\xc5\xd0\xd3\xc6":                 # DOS EPS: the PostScript part
        off, ln = int.from_bytes(head[4:8], "little"), int.from_bytes(head[8:12], "little")
        with open(path, "rb") as f:
            f.seek(off)
            head = f.read(min(ln, limit))
    return head.decode("latin-1", "replace")


def ps_pages(path: str) -> int:
    """Pages of a PostScript file from its DSC comments (1 when it doesn't say)."""
    m = re.search(r"^%%Pages:\s*(\d+)", _dsc(path), re.M)
    if m and int(m.group(1)) > 0:
        return min(int(m.group(1)), 2000)
    with open(path, "rb") as f:                          # count the %%Page: comments in the first 64 MB
        n = len(re.findall(rb"^%%Page:", f.read(64 << 20), re.M))
    return max(1, min(n, 2000))


def page_size(path: str, ext: str, page: int = 0) -> tuple[float, float]:
    """Width, height in points (1/72 in) of what Ghostscript will render."""
    if ext in (".pdf", ".ai"):
        try:
            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(path)
            try:
                b = doc[min(page, len(doc) - 1)].get_cropbox()
                return max(1.0, b[2] - b[0]), max(1.0, b[3] - b[1])
            finally:
                doc.close()
        except Exception:  # noqa: BLE001 - not readable by PDFium: Ghostscript may still manage
            return 612.0, 792.0
    text = _dsc(path)
    m = re.search(r"^%%HiResBoundingBox:\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)", text, re.M) or \
        re.search(r"^%%BoundingBox:\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)", text, re.M)
    if m:
        x0, y0, x1, y1 = (float(v) for v in m.groups())
        if x1 > x0 and y1 > y0:
            return x1 - x0, y1 - y0
    return 595.0, 842.0                                  # A4 when it doesn't say


def _common(path: str, ext: str, page: int, max_side: int) -> tuple[list[str], int]:
    """(the page and file-type arguments, the resolution that makes the longer side max_side)."""
    w, h = page_size(path, ext, page)
    dpi = max(10, min(1200, int(max_side / max(w, h) * 72)))
    args = [f"-dFirstPage={page + 1}", f"-dLastPage={page + 1}"]
    if ext in (".eps", ".epsf"):
        args.append("-dEPSCrop")
    if ext in (".pdf", ".ai"):
        args.append("-dUseCropBox")
    return args, dpi


def render(path: str, ext: str, page: int = 0, max_side: int = 1600, overprint: str = "simulate") -> Image.Image:
    """One page in RGB; overprint 'simulate' shows overprinting inks as they print."""
    args, dpi = _common(path, ext, page, max_side)
    work, _out = run(["-sDEVICE=png16m", f"-r{dpi}", "-dTextAlphaBits=4", "-dGraphicsAlphaBits=4", f"-dOverprint=/{overprint}",
                      *args, "-sOutputFile=page.png"], path)
    try:
        p = os.path.join(work, "page.png")
        if not os.path.isfile(p):
            raise GhostscriptError("Ghostscript drew nothing for this page")
        with Image.open(p) as im:
            im.load()
            return im.convert("RGB")
    finally:
        shutil.rmtree(work, ignore_errors=True)


PROCESS = ("Cyan", "Magenta", "Yellow", "Black")


def separations(path: str, ext: str, page: int = 0, max_side: int = 1600, overprint: bool = True) -> dict:
    """Every ink of a page as its own plane (tiffsep): {'names', 'planes' (n, h, w) uint8 ink amounts,
    'cmyk': {spot name: [c, m, y, k] 0..1 Ghostscript's equivalent}}. With overprint False the inks
    knock each other out (for comparing)."""
    args, dpi = _common(path, ext, page, max_side)
    work, out = run(["-sDEVICE=tiffsep", f"-r{dpi * 2}", "-dDownScaleFactor=2", f"-dMaxSpots={MAX_SPOTS}", "-dPrintSpotCMYK=true",
                     *([] if overprint else ["-dOverprint=/disable"]), *args, "-sOutputFile=sep.tif"], path)
    try:
        found: dict[str, np.ndarray] = {}
        for p in glob.glob(os.path.join(work, "sep*.tif")):
            m = re.fullmatch(r"sep(?:\((.+)\)|\.(.+))\.tif", os.path.basename(p))
            if not m:
                continue                                 # the CMYK composite
            name = m.group(1) or m.group(2)
            with Image.open(p) as im:
                im.load()
                found[name] = 255 - np.asarray(im.convert("L"), np.uint8)     # black on the film = ink
        if not found:
            raise GhostscriptError("Ghostscript made no separations for this page")
        order = [n for n in PROCESS if n in found]
        spots_seen = _spot_order(out, [n for n in found if n not in PROCESS])
        names = order + spots_seen
        shape = found[names[0]].shape
        planes = np.stack([found[n] if found[n].shape == shape else np.zeros(shape, np.uint8) for n in names])
        return {"names": names, "planes": planes, "cmyk": _spot_cmyk(out, spots_seen)}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _spot_order(out: str, spots: list[str]) -> list[str]:
    """Spots in the order Ghostscript reported them (else by name)."""
    def at(n):
        i = out.find(n)
        return (i if i >= 0 else 1 << 30, n)
    return sorted(spots, key=at)


def _spot_cmyk(out: str, spots: list[str]) -> dict:
    """-dPrintSpotCMYK prints each ink's CMYK equivalent (0..32760); the lines' layout varies between
    versions, so: the first four numbers after the name, on its line or the next."""
    res: dict = {}
    lines = out.splitlines()
    for name in spots:
        for i, ln in enumerate(lines):
            if name not in ln:
                continue
            tail = ln.split(name, 1)[1] + " " + (lines[i + 1] if i + 1 < len(lines) else "")
            nums = [int(x) for x in re.findall(r"(?<![\w.])(\d{1,5})(?![\w.])", tail)][:4]
            if len(nums) == 4 and max(nums) <= 32760:
                res[name] = [round(x / 32760, 4) for x in nums]
                break
    return res


# ------------------------------------------------------------------ PostScript pages in the viewer
def pages(path: str) -> dict:
    """{'count', 'pages': [[width, height] at 96 dpi], 'labels': None} of a PostScript file."""
    w, h = page_size(path, ".ps")
    n = ps_pages(path)
    return {"count": n, "pages": [[round(w * 96 / 72), round(h * 96 / 72)]] * n, "labels": None}


def render_page(path: str, index: int, size: int) -> bytes:
    import io
    if not 0 <= index < ps_pages(path):
        raise GhostscriptError("no such page")
    img = render(path, ".ps", index, max(16, min(int(size), 6000)))
    buf = io.BytesIO()
    img.save(buf, "WEBP", quality=90, method=2)
    return buf.getvalue()

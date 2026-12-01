"""Lists of files and their checksums, for research data and archives.

* A list (CSV or JSON) of any view or selection: where each file is, its size and dates (and where the
  date came from), picture and sound facts, GPS position, tags by group, source / author / licence and,
  if asked for, its SHA-256 checksum. Read from the catalog; files are opened only for checksums and
  GPS positions.
* SHA-256 checksums: recorded per file (by path; Kurator's own moves and renames carry them along),
  verified later - unchanged, changed or missing - and written as a .sha256 file that `sha256sum -c`
  (or `shasum -a 256 -c`) checks without Kurator.

Nothing here changes a file in the library: lists and .sha256 files are new files where you choose.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import threading
import time
from datetime import datetime

from . import __version__, fileinfo
from .db import Database

FORMATS = ("csv", "json")
CHUNK = 4 << 20
MAX_PROBLEMS = 500

# The columns of a list, in order (JSON uses the same names; tags are lists there)
COLUMNS = ["path", "folder", "name", "ext", "kind", "size_bytes", "modified", "date", "date_source",
           "width", "height", "pixel_size", "pages_or_frames", "bit_depth", "duration_s", "sample_rate", "channels",
           "loudness_lufs", "peak_dbfs", "tempo_bpm", "key", "camera", "gps_lat", "gps_lon", "gps_alt_m",
           "subjects", "projects", "status", "source_tags", "source", "author", "licence", "licence_url",
           "content_id", "sha256", "sha256_recorded", "kurator_id"]
# where a file's date came from (dates.py), as the badges in Kurator say it - with the detail after it
DATE_SOURCES = {"exif-original": "IN FILE (EXIF)", "xmp": "IN FILE (XMP)", "document": "IN FILE (document)",
                "png": "IN FILE (PNG)", "sidecar": "IN FILE (sidecar)", "exif-modified": "SAVED (EXIF)",
                "filename": "FILENAME", "file-created": "GUESS (created)", "file-modified": "GUESS (modified)",
                "manual": "SET BY HAND"}


class InventoryError(ValueError):
    pass


def _iso(ts) -> str:
    if ts is None:
        return ""
    try:
        return datetime.fromtimestamp(float(ts)).astimezone().isoformat(timespec="seconds")
    except (OverflowError, OSError, ValueError):
        return ""


# ------------------------------------------------------------------ checksums
def sha256_file(path: str, cancel: threading.Event | None = None, progress=None) -> str | None:
    """The file's SHA-256 (hex), or None when cancelled. progress(n): bytes read since the last call."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            if cancel is not None and cancel.is_set():
                return None
            b = f.read(CHUNK)
            if not b:
                break
            h.update(b)
            if progress:
                progress(len(b))
    return h.hexdigest()


def recorded(db: Database, paths: list[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for i in range(0, len(paths), 900):
        part = paths[i:i + 900]
        q = ",".join("?" * len(part))
        for r in db.cat.execute(f"SELECT path, sha256, size, mtime_ns, recorded, verified, result FROM checksums "
                                f"WHERE path IN ({q})", part):
            out[r[0]] = {"sha256": r[1], "size": r[2], "mtime_ns": r[3], "recorded": r[4], "verified": r[5], "result": r[6]}
    return out


def record(db: Database, path: str, sha: str, size: int, mtime_ns: int) -> None:
    with db.write_lock:
        db.cat.execute("INSERT INTO checksums(path, sha256, size, mtime_ns, recorded, verified, result) VALUES (?,?,?,?,?,NULL,NULL) "
                       "ON CONFLICT(path) DO UPDATE SET sha256=excluded.sha256, size=excluded.size, mtime_ns=excluded.mtime_ns, "
                       "recorded=excluded.recorded, verified=NULL, result=NULL", (path, sha, size, mtime_ns, time.time()))
        db.cat.commit()


def moved(db: Database, pairs: list[tuple[str, str]]) -> None:
    """Kurator moved or renamed files (old path, new path): their checksums go along. Caller holds the write lock."""
    pairs = [(o, n) for o, n in pairs if o != n]
    if not pairs:
        return
    c = db.cat
    recs = {}
    for old, _ in pairs:                      # all out first: renames may swap names
        r = c.execute("SELECT sha256, size, mtime_ns, recorded, verified, result FROM checksums WHERE path = ?", (old,)).fetchone()
        if r:
            recs[old] = r
            c.execute("DELETE FROM checksums WHERE path = ?", (old,))
    for old, new in pairs:
        if old in recs:
            c.execute("INSERT OR REPLACE INTO checksums(path, sha256, size, mtime_ns, recorded, verified, result) "
                      "VALUES (?,?,?,?,?,?,?)", (new, *recs[old]))


def for_folder(db: Database, folder: str) -> list[str]:
    """Paths in this folder and below: with a recorded checksum (also files no longer there) and the
    catalog's files without one (they count as not recorded)."""
    f = os.path.normpath(folder)
    pre = f.rstrip("\\/") + os.sep
    out = [r[0] for r in db.cat.execute("SELECT path FROM checksums WHERE path = ? OR substr(path, 1, ?) = ? ORDER BY path",
                                        (f, len(pre), pre))]
    out += [r[0] for r in db.cat.execute("SELECT path FROM files WHERE substr(path, 1, ?) = ? ORDER BY path", (len(pre), pre))]
    return list(dict.fromkeys(out))


# ------------------------------------------------------------------ the list
def _gps_from_exif(path: str) -> tuple[float, float, float | None] | None:
    try:
        from PIL import Image
        with Image.open(path) as im:
            g = im.getexif().get_ifd(0x8825)
    except Exception:  # noqa: BLE001 - a file without a readable position just has none
        return None
    if not g or 2 not in g or 4 not in g:
        return None

    def deg(v) -> float:
        d, m, s = (float(x) for x in v)
        return d + m / 60 + s / 3600
    try:
        lat, lon = deg(g[2]), deg(g[4])
        if str(g.get(1, "N")).upper().startswith("S"):
            lat = -lat
        if str(g.get(3, "E")).upper().startswith("W"):
            lon = -lon
        alt = float(g[6]) * (-1 if g.get(5) in (1, b"\x01") else 1) if 6 in g else None
        return round(lat, 7), round(lon, 7), (round(alt, 1) if alt is not None else None)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


_XMP_GPS = re.compile(r'exif:GPS(Latitude|Longitude|Altitude)\s*=\s*"([^"]+)"|<exif:GPS(Latitude|Longitude|Altitude)>([^<]+)<')


def _xmp_coord(v: str) -> float | None:
    """XMP GPS: "50,5.1234N" (degrees, decimal minutes, direction), "50,5,7.4N", or a plain number."""
    v = v.strip()
    m = re.fullmatch(r"(\d+(?:\.\d+)?),(\d+(?:\.\d+)?)(?:,(\d+(?:\.\d+)?))?([NSEW])", v, re.I)
    if m:
        x = float(m.group(1)) + float(m.group(2)) / 60 + (float(m.group(3)) / 3600 if m.group(3) else 0)
        return -x if m.group(4).upper() in "SW" else x
    try:
        return float(v)
    except ValueError:
        return None


def _gps_from_sidecar(path: str) -> tuple[float, float, float | None] | None:
    side = path + ".xmp"
    if not os.path.isfile(side) or os.path.getsize(side) > 1 << 20:
        return None
    try:
        with open(side, encoding="utf-8", errors="ignore") as f:
            text = f.read()
    except OSError:
        return None
    got: dict[str, str] = {}
    for m in _XMP_GPS.finditer(text):
        k, v = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        got.setdefault(k, v)
    lat, lon = _xmp_coord(got.get("Latitude", "")), _xmp_coord(got.get("Longitude", ""))
    if lat is None or lon is None:
        return None
    alt = None
    if "Altitude" in got:
        try:
            a = got["Altitude"].split("/")
            alt = float(a[0]) / (float(a[1]) if len(a) > 1 else 1)
        except (ValueError, ZeroDivisionError):
            alt = None
    return round(lat, 7), round(lon, 7), (round(alt, 1) if alt is not None else None)


def _tags_by_group(db: Database, ids: list[int]) -> dict[int, dict[str, list[str]]]:
    out: dict[int, dict[str, list[str]]] = {}
    for i in range(0, len(ids), 900):
        part = ids[i:i + 900]
        q = ",".join("?" * len(part))
        for fid, facet, name in db.cat.execute(
                f"SELECT ft.file_id, t.facet, t.name FROM file_tags ft JOIN tags t ON t.id = ft.tag_id "
                f"WHERE ft.file_id IN ({q}) ORDER BY t.name COLLATE NOCASE", part):
            out.setdefault(fid, {}).setdefault(facet or "subject", []).append(name)
    return out


def rows(db: Database, ids: list[int], gps: bool = True) -> list[dict]:
    """One row per file (catalog order of `ids`), without checksums."""
    ids = list(dict.fromkeys(int(i) for i in ids))
    by_id: dict[int, tuple] = {}
    for i in range(0, len(ids), 900):
        part = ids[i:i + 900]
        q = ",".join("?" * len(part))
        for r in db.cat.execute(f"SELECT id, path, dir, name, ext, kind, size, mtime_ns, hash, width, height, date_ts, "
                                f"date_source, meta FROM files WHERE id IN ({q})", part):
            by_id[r[0]] = r
    info = fileinfo.get_many(db, ids)
    tags = _tags_by_group(db, ids)
    out = []
    for fid in ids:
        r = by_id.get(fid)
        if r is None:
            continue
        _, path, folder, name, ext, kind, size, mtime_ns, chash, w, h, date_ts, date_src, meta_s = r
        try:
            meta = json.loads(meta_s or "{}")
        except ValueError:
            meta = {}
        exif = meta.get("exif") or {}
        camera = " ".join(str(exif.get(k, "")).strip() for k in ("Make", "Model") if exif.get(k)).strip()
        pos = None
        geo = meta.get("geo") or {}
        if gps and kind in ("image", "audio", "video"):
            pos = (_gps_from_exif(path) if exif.get("GPS") else None) or _gps_from_sidecar(path)
        if pos is None and geo.get("lat") is not None:          # a GeoTIFF in latitude / longitude: its centre
            pos = (geo["lat"], geo["lon"], None)
        tg = tags.get(fid, {})
        fi = info.get(fid) or {}
        out.append({
            "path": path, "folder": folder, "name": name, "ext": ext.lstrip("."), "kind": kind, "size_bytes": size,
            "modified": _iso(mtime_ns / 1e9 if mtime_ns else None), "date": _iso(date_ts),
            "date_source": DATE_SOURCES.get(date_src or "", date_src or ""),
            "width": w, "height": h, "pixel_size": (meta.get("science") or {}).get("pixel_size") or geo.get("pixel_size"),
            "pages_or_frames": meta.get("pages") or meta.get("frames"),
            "bit_depth": meta.get("bits") or meta.get("bitdepth"), "duration_s": meta.get("duration"),
            "sample_rate": meta.get("samplerate"), "channels": meta.get("channels"),
            "loudness_lufs": meta.get("lufs"), "peak_dbfs": meta.get("peak_dbfs"), "tempo_bpm": meta.get("bpm"),
            "key": meta.get("key"), "camera": camera,
            "gps_lat": pos[0] if pos else None, "gps_lon": pos[1] if pos else None, "gps_alt_m": pos[2] if pos else None,
            "subjects": tg.get("subject", []), "projects": tg.get("project", []), "status": tg.get("status", []),
            "source_tags": tg.get("source", []), "source": fi.get("source") or "", "author": fi.get("author") or "",
            "licence": fi.get("licence") or "", "licence_url": fileinfo.licence_url(fi.get("licence")) or "",
            "content_id": chash or "", "sha256": "", "sha256_recorded": "", "kurator_id": fid,
            "_mtime_ns": mtime_ns,
        })
    return out


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, list):
        return "; ".join(str(x) for x in v)
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def to_csv(items: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(COLUMNS)
    for it in items:
        w.writerow([_cell(it.get(c)) for c in COLUMNS])
    return buf.getvalue()


def to_json(items: list[dict], about: dict) -> str:
    files = [{c: it.get(c) for c in COLUMNS} for it in items]
    return json.dumps({"format": "kurator-list", "version": 1, **about, "files": files}, ensure_ascii=False, indent=1)


def common_folder(paths: list[str]) -> str:
    try:
        return os.path.commonpath([os.path.dirname(p) for p in paths]) if paths else ""
    except ValueError:                       # different drives
        return ""


def to_sha256sums(items: list[dict], base: str) -> str:
    """`sha256sum -c` format: hash, two spaces, the path relative to `base` (with /)."""
    lines = []
    for it in items:
        if not it.get("sha256"):
            continue
        p = os.path.relpath(it["path"], base) if base else it["path"]
        lines.append(f"{it['sha256']}  {p.replace(os.sep, '/')}")
    return "\n".join(lines) + ("\n" if lines else "")


def _free(path: str) -> str:
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    k = 2
    while os.path.exists(f"{stem} ({k}){ext}"):
        k += 1
    return f"{stem} ({k}){ext}"


def _safe_name(name: str) -> str:
    n = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(name or "")).strip().strip(".")
    return n[:120] or "Kurator list"


# ------------------------------------------------------------------ the job
class InventoryJob:
    """Lists, recording and verifying in the background; the dialog shows progress and can cancel."""

    def __init__(self, db: Database, guard=None):
        self.db = db
        self.guard = guard                    # (folder) -> None or raises: may new files go there (read-only folders)
        self.state: dict = {"running": False}
        self._lock = threading.Lock()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def _begin(self, mode: str, total: int, total_bytes: int) -> None:
        with self._lock:
            if self.state.get("running"):
                raise InventoryError("A list or a check is running already")
            self._cancel.clear()
            self.state = {"running": True, "mode": mode, "done": 0, "total": total, "bytes": 0, "bytes_total": total_bytes,
                          "current": "", "result": None, "error": None, "started": time.time()}

    def _tick(self, n: int) -> None:
        self.state["bytes"] += n

    def _sha(self, path: str, size: int, mtime_ns: int, reuse: dict | None) -> tuple[str | None, bool]:
        """(SHA-256, was it recorded before and still valid). Reads the file unless a record matches."""
        if reuse and reuse.get("size") == size and reuse.get("mtime_ns") == mtime_ns:
            self.state["bytes"] += size or 0
            return reuse["sha256"], True
        self.state["current"] = os.path.basename(path)
        return sha256_file(path, self._cancel, self._tick), False

    # -- export a list
    def export(self, ids: list[int], folder: str, name: str, fmt: str, checksums: bool, sums_file: bool,
               keep: bool, about: dict) -> dict:
        if fmt not in FORMATS:
            raise InventoryError("Choose CSV or JSON")
        folder = os.path.normpath(os.path.abspath(os.path.expanduser(str(folder or "").strip().strip('"'))))
        if not str(folder or "").strip():
            raise InventoryError("Choose a folder for the list")
        if self.guard:
            self.guard(folder)
        items = rows(self.db, ids)
        if not items:
            raise InventoryError("Nothing to list")
        total_bytes = sum(int(it["size_bytes"] or 0) for it in items) if checksums else 0
        self._begin("export", len(items), total_bytes)
        threading.Thread(target=self._export, args=(items, folder, _safe_name(name), fmt, checksums, sums_file, keep, about),
                         name="kurator-list", daemon=True).start()
        return dict(self.state)

    def _export(self, items, folder, name, fmt, checksums, sums_file, keep, about) -> None:
        st = self.state
        errors: list[dict] = []
        try:
            if checksums:
                prev = recorded(self.db, [it["path"] for it in items])
                for it in items:
                    if self._cancel.is_set():
                        break
                    rec = prev.get(it["path"])
                    try:
                        st_ = os.stat(it["path"])
                        sha, reused = self._sha(it["path"], st_.st_size, st_.st_mtime_ns, rec)
                        if sha is None:
                            break
                        it["sha256"] = sha
                        it["sha256_recorded"] = _iso(rec["recorded"]) if reused and rec else _iso(time.time())
                        if keep and not reused:
                            record(self.db, it["path"], sha, st_.st_size, st_.st_mtime_ns)
                    except OSError as e:
                        errors.append({"path": it["path"], "error": e.strerror or str(e)})
                    st["done"] += 1
            if self._cancel.is_set():
                st["result"] = {"cancelled": True}
                return
            os.makedirs(folder, exist_ok=True)
            about = {"kurator": __version__, "exported": _iso(time.time()), **about}
            text = to_csv(items) if fmt == "csv" else to_json(items, about)
            out = _free(os.path.join(folder, f"{name}.{fmt}"))
            tmp = out + ".part"
            with open(tmp, "w", encoding="utf-8-sig" if fmt == "csv" else "utf-8", newline="") as f:
                f.write(text)
            os.replace(tmp, out)
            sums = None
            base = common_folder([it["path"] for it in items])
            if checksums and sums_file:
                sums = _free(os.path.splitext(out)[0] + ".sha256")
                with open(sums, "w", encoding="utf-8", newline="\n") as f:
                    f.write(to_sha256sums(items, base))
            st["done"] = st["total"]
            st["result"] = {"file": out, "sums": sums, "base": base, "files": len(items), "errors": errors[:MAX_PROBLEMS],
                            "checksums": sum(1 for it in items if it["sha256"])}
        except Exception as e:  # noqa: BLE001 - the dialog shows it
            st["error"] = str(e)
        finally:
            st["running"] = False

    # -- record checksums
    def record_all(self, ids: list[int]) -> dict:
        items = rows(self.db, ids, gps=False)
        if not items:
            raise InventoryError("Nothing to record")
        self._begin("record", len(items), sum(int(it["size_bytes"] or 0) for it in items))
        threading.Thread(target=self._record, args=(items,), name="kurator-checksums", daemon=True).start()
        return dict(self.state)

    def _record(self, items) -> None:
        st = self.state
        errors, n = [], 0
        try:
            for it in items:
                if self._cancel.is_set():
                    break
                try:
                    s = os.stat(it["path"])
                    st["current"] = it["name"]
                    sha = sha256_file(it["path"], self._cancel, self._tick)
                    if sha is None:
                        break
                    record(self.db, it["path"], sha, s.st_size, s.st_mtime_ns)
                    n += 1
                except OSError as e:
                    errors.append({"path": it["path"], "error": e.strerror or str(e)})
                st["done"] += 1
            st["result"] = {"recorded": n, "errors": errors[:MAX_PROBLEMS], "cancelled": self._cancel.is_set()}
        except Exception as e:  # noqa: BLE001
            st["error"] = str(e)
        finally:
            st["running"] = False

    def _ids_of(self, paths: list[str]) -> list[int]:
        out = []
        for i in range(0, len(paths), 900):
            part = paths[i:i + 900]
            out += [r[0] for r in self.db.cat.execute(f"SELECT id FROM files WHERE path IN ({','.join('?' * len(part))})", part)]
        return out

    # -- verify
    def verify(self, ids: list[int], folders: list[str] | None = None) -> dict:
        """Check files against their recorded checksums: those of `ids`, and every record in `folders`
        (also files that are gone)."""
        paths = [it["path"] for it in rows(self.db, ids, gps=False)] if ids else []
        for f in folders or []:
            paths += for_folder(self.db, f)
        paths = list(dict.fromkeys(paths))
        recs = recorded(self.db, paths)
        if not paths:
            raise InventoryError("Nothing to check")
        total = sum(int(r["size"] or 0) for r in recs.values())
        self._begin("verify", len(paths), total)
        threading.Thread(target=self._verify, args=(paths, recs), name="kurator-verify", daemon=True).start()
        return dict(self.state)

    def _verify(self, paths, recs) -> None:
        st = self.state
        res = {"ok": 0, "changed": [], "missing": [], "unrecorded": 0, "unrecorded_paths": [], "errors": [],
               "changed_n": 0, "missing_n": 0}
        now = time.time()
        try:
            for p in paths:
                if self._cancel.is_set():
                    break
                rec = recs.get(p)
                st["done"] += 1
                if rec is None:
                    res["unrecorded"] += 1
                    if len(res["unrecorded_paths"]) < MAX_PROBLEMS:
                        res["unrecorded_paths"].append(p)
                    continue
                result = "ok"
                if not os.path.isfile(p):
                    result = "missing"
                    self._tick(rec["size"] or 0)
                else:
                    try:
                        st["current"] = os.path.basename(p)
                        sha = sha256_file(p, self._cancel, self._tick)
                        if sha is None:
                            break
                        if sha != rec["sha256"]:
                            result = "changed"
                    except OSError as e:
                        res["errors"].append({"path": p, "error": e.strerror or str(e)})
                        continue
                if result == "ok":
                    res["ok"] += 1
                else:
                    res[result + "_n"] += 1
                    if len(res[result]) < MAX_PROBLEMS:
                        res[result].append({"path": p, "recorded": _iso(rec["recorded"])})
                with self.db.write_lock:
                    self.db.cat.execute("UPDATE checksums SET verified = ?, result = ? WHERE path = ?", (now, result, p))
                    self.db.cat.commit()
            res["cancelled"] = self._cancel.is_set()
            # the catalog ids of the changed files: the dialog can select them
            res["changed_ids"] = self._ids_of([c["path"] for c in res["changed"]])
            res["unrecorded_ids"] = self._ids_of(res["unrecorded_paths"])
            st["result"] = res
        except Exception as e:  # noqa: BLE001
            st["error"] = str(e)
        finally:
            st["running"] = False


def about_file(db: Database, path: str) -> dict | None:
    """The checksum record of one file, for its side panel."""
    r = recorded(db, [path]).get(path)
    if not r:
        return None
    return {"sha256": r["sha256"], "recorded": _iso(r["recorded"]), "verified": _iso(r["verified"]), "result": r["result"]}

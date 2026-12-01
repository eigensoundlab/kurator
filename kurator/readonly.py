"""Read-only library folders: archives, research data, a delivered or finished project.

Kurator still catalogues, previews, tags (in its own catalog), searches, lists and checksums the
files of a read-only folder - it only changes nothing inside it: no moving, renaming or deleting,
no XMP sidecars, no new files or folders (copies, exports, lists, resampled pictures, layers,
received recordings). Files can still be copied *out* of it. Switched on and off per library folder
(right-click it in the sidebar).
"""

from __future__ import annotations

import os

from .db import Database


class ReadOnlyError(PermissionError):
    pass


def roots(db: Database) -> list[str]:
    return [r[0] for r in db.cat.execute("SELECT path FROM roots WHERE readonly = 1")]


def _norm(p: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))


def which(db: Database, path: str, ro: list[str] | None = None) -> str | None:
    """The read-only library folder holding `path` (or None)."""
    if not path:
        return None
    p = _norm(path)
    for r in roots(db) if ro is None else ro:
        n = _norm(r)
        if p == n or p.startswith(n.rstrip("\\/") + os.sep):
            return r
    return None


def message(root: str) -> str:
    return (f"{root} is read-only in Kurator - nothing in it is changed. "
            "To change files there, turn Read-only off in the folder's right-click menu.")


def check(db: Database, paths, what: str = "") -> None:
    """Raise ReadOnlyError when any of the paths is in a read-only folder."""
    ro = roots(db)
    if not ro:
        return
    for p in paths:
        r = which(db, p, ro)
        if r:
            raise ReadOnlyError(message(r) if not what else f"Can't {what}: {message(r)}")


def check_ids(db: Database, ids, what: str = "") -> None:
    ro = roots(db)
    if not ro:
        return
    ids = [int(i) for i in ids]
    for i in range(0, len(ids), 900):
        part = ids[i:i + 900]
        for (p,) in db.cat.execute(f"SELECT path FROM files WHERE id IN ({','.join('?' * len(part))})", part):
            r = which(db, p, ro)
            if r:
                raise ReadOnlyError(message(r) if not what else f"Can't {what}: {message(r)}")


def split_paths(db: Database, paths: list[str]) -> tuple[list[str], list[str]]:
    """(paths Kurator may change, paths in read-only folders)."""
    ro = roots(db)
    if not ro:
        return list(paths), []
    ok, no = [], []
    for p in paths:
        (no if which(db, p, ro) else ok).append(p)
    return ok, no


def set_readonly(db: Database, root_id: int, on: bool) -> None:
    with db.write_lock:
        if db.cat.execute("UPDATE roots SET readonly = ? WHERE id = ?", (1 if on else 0, int(root_id))).rowcount == 0:
            raise ValueError("no such library folder")
        db.cat.commit()

"""Background indexing: walk library folders, then process new/changed files in parallel."""

from __future__ import annotations

import multiprocessing as mp
import os
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, ThreadPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool

from . import dates, projectdirs, psdfile
from .db import Database
from .handlers import handler_for
from .processing import GRID_SIZE, heavy_jobs, process_file, set_heavy_limit


def _init_worker(sem=None, psd_built: str | None = None) -> None:
    import signal
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    set_heavy_limit(sem)
    if psd_built:                      # pictures built from Photoshop layers on request (psdfile.build)
        from . import psdfile
        psdfile.BUILT_DIR = psd_built

SKIP_DIRS = {"$recycle.bin", "system volume information", "__pycache__", "node_modules", ".git", ".svn"}
BATCH = 500


def _norm(p: str) -> str:
    return os.path.normpath(os.path.abspath(p))


def _excluded(root: str, folder: str) -> bool:
    """Is `folder` inside a folder the full scan skips (hidden, generated, a virtual environment)?"""
    if folder == root or not folder.startswith(root.rstrip(os.sep) + os.sep):
        return False
    parts = folder[len(root.rstrip(os.sep)) + 1:].split(os.sep)
    cur = root
    for name in parts:
        low = name.lower()
        if low.startswith(".") or low in SKIP_DIRS:
            return True
        try:
            names = os.listdir(cur)
        except OSError:
            return False
        if low in projectdirs.skip_children(names):
            return True
        cur = os.path.join(cur, name)
        try:
            if projectdirs.skip_folder(os.listdir(cur)):
                return True
        except OSError:
            return False
    return False


class Scanner:
    def __init__(self, db: Database, workers: int | None = None):
        self.db = db
        psdfile.BUILT_DIR = os.path.join(db.data_dir, "psd-merged")
        self.workers = workers or max(1, (os.cpu_count() or 2) - 1)
        self._thread: threading.Thread | None = None
        self._again = threading.Event()          # a full rescan was requested while running
        self._pending_again = threading.Event()  # new pending files (from the watcher) while running
        self._stop = threading.Event()
        self._lock = threading.Lock()
        # Held while walking a folder and while Kurator moves files, so they never interleave.
        self.fs_lock = threading.RLock()
        self._last_scan_id = 0
        # Called with the .zip files and session lists a walk comes across (recording sessions, see
        # sessions.py); must not block.
        self.on_zips = None
        self.state = {"phase": "idle", "found": 0, "pending": 0, "processed": 0, "errors": 0,
                      "rate": 0.0, "started": None, "finished": None, "version": 0}

    # -- public ------------------------------------------------------------
    def request_scan(self) -> None:
        """Full rescan: walk every root (cheap for unchanged files) and process what's new/changed."""
        self._start(full=True)

    def request_process(self) -> None:
        """Only process files already marked pending (used by the folder watcher)."""
        self._start(full=False)

    def _start(self, full: bool) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                (self._again if full else self._pending_again).set()
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, args=(full,), name="kurator-scan", daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 10) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=timeout)

    def status(self) -> dict:
        return dict(self.state)

    # -- internals ---------------------------------------------------------
    def _set(self, **kw) -> None:
        self.state.update(kw)

    def _bump(self) -> None:
        self.state["version"] += 1

    def _run(self, full: bool = True) -> None:
        try:
            while True:
                full = full or self._again.is_set()
                self._again.clear()
                self._pending_again.clear()
                self._set(processed=0, errors=0, rate=0.0, started=time.time(), finished=None)
                if full:
                    self._set(phase="walking", found=0)
                    for root in self.db.roots():
                        if self._stop.is_set():
                            return
                        if not os.path.isdir(root["path"]):
                            continue  # disk unplugged / folder gone: keep the catalog as it is
                        self._walk_root(root["id"], root["path"], recursive=root["kind"] == "library")
                    self._bump()
                self._process_pending()
                self._set(phase="idle", finished=time.time())
                self._bump()
                if self._stop.is_set() or not (self._again.is_set() or self._pending_again.is_set()):
                    break
                full = False
        except Exception as e:  # keep the app alive, surface the error
            self._set(phase="error", error=f"{type(e).__name__}: {e}")

    def walk_root(self, root_id: int, root: str, recursive: bool = True) -> None:
        """Public: bring the catalog of one root in sync with the disk (fast, no decoding)."""
        self._walk_root(root_id, root, recursive)
        self._bump()

    def _walk_root(self, root_id: int, root: str, recursive: bool = True) -> None:
        with self.fs_lock:
            self._walk_scope(root_id, _norm(root), recursive)

    def walk_folder(self, root_id: int, folder: str, recursive: bool) -> None:
        """Sync just one folder (or one subtree) of a root - used for live updates."""
        row = self.db.cat.execute("SELECT path FROM roots WHERE id = ?", (root_id,)).fetchone()
        if row and _excluded(_norm(row[0]), _norm(folder)):
            return   # e.g. Unity rewriting its Library/ folder: never indexed, so nothing to sync
        with self.fs_lock:
            self._walk_scope(root_id, _norm(folder), recursive)
        self._bump()

    @staticmethod
    def _scope_sql(top: str, recursive: bool) -> tuple[str, tuple]:
        if not recursive:
            return "dir = ?", (top,)
        base = top.rstrip(os.sep)
        return "(dir = ? OR (dir >= ? AND dir < ?))", (top, base + os.sep, base + chr(ord(os.sep) + 1))

    def _walk_scope(self, root_id: int, top: str, recursive: bool) -> None:
        """Compare one folder (and optionally everything below it) with the catalog.
        Unchanged files (same size + modification time) cost one stat call and nothing else."""
        db, cat = self.db, self.db.cat
        root = top
        # Unique, increasing marker for "seen in this walk" (two walks may start in the same ms).
        scan_id = max(int(time.time() * 1000) & 0x7FFFFFFF, self._last_scan_id + 1)
        self._last_scan_id = scan_id
        scope, scope_args = self._scope_sql(top, recursive)
        existing = {r[0]: (r[1], r[2]) for r in cat.execute(
            f"SELECT path, size, mtime_ns FROM files WHERE root_id = ? AND {scope}", (root_id, *scope_args))}
        data_dir = _norm(db.data_dir)
        new_rows, changed_rows, seen, zips = [], [], [], []

        def flush():
            if not (new_rows or changed_rows or seen):
                return
            with db.write_lock:
                cat.execute("BEGIN")
                cat.executemany(
                    "INSERT OR IGNORE INTO files(root_id, path, dir, name, ext, kind, size, mtime_ns, "
                    "date_ts, date_source, status, seen) VALUES (?,?,?,?,?,?,?,?,?,?,0,?)", new_rows)
                cat.executemany(
                    "UPDATE files SET size=?, mtime_ns=?, status=0, seen=? WHERE path=?", changed_rows)
                cat.executemany("UPDATE files SET seen=? WHERE path=?", [(scan_id, p) for p in seen])
                cat.execute("COMMIT")
            new_rows.clear(); changed_rows.clear(); seen.clear()
            self._bump()

        stack = [root]
        while stack:
            if self._stop.is_set():
                return
            d = stack.pop()
            try:
                with os.scandir(d) as it:
                    entries = list(it)
            except OSError:
                continue
            names = [e.name for e in entries]
            if projectdirs.skip_folder(names):
                continue
            generated = projectdirs.skip_children(names)   # Unity Library/, build output next to a .sln...
            for e in entries:
                try:
                    if e.is_dir(follow_symlinks=False):
                        if not recursive:
                            continue
                        low = e.name.lower()
                        if low.startswith(".") or low in SKIP_DIRS or low in generated or _norm(e.path) == data_dir:
                            continue
                        stack.append(e.path)
                        continue
                    if not e.is_file(follow_symlinks=False):
                        continue
                    ext = os.path.splitext(e.name)[1].lower()
                    h = handler_for(ext)
                    if h is None:
                        # a zip may be a recording session; a session list beside its files, a backup (sessions.py)
                        if self.on_zips is not None and (ext == ".zip" or e.name.lower() in ("kurator-session.json", "ballistic-session.json")):
                            zips.append(e.path)
                        continue
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                path = _norm(e.path)
                self.state["found"] += 1
                prev = existing.get(path)
                if prev is None:
                    ts, src = dates.resolve_date({}, e.name, st)
                    new_rows.append((root_id, path, os.path.dirname(path), e.name, ext, h.kind,
                                     st.st_size, st.st_mtime_ns, ts, src, scan_id))
                elif prev != (st.st_size, st.st_mtime_ns):
                    changed_rows.append((st.st_size, st.st_mtime_ns, scan_id, path))
                else:
                    seen.append(path)
                if len(new_rows) + len(changed_rows) + len(seen) >= BATCH * 4:
                    flush()
        flush()
        if self._stop.is_set():
            return
        if zips and self.on_zips is not None:
            try:
                self.on_zips(zips)
            except Exception:  # noqa: BLE001 - a session that cannot be looked at must not stop a walk
                pass
        # Files that disappeared leave the catalog. Their tags are parked by content hash and come
        # back automatically if the file shows up elsewhere (moved/renamed outside Kurator).
        fscope = scope.replace("dir", "f.dir")
        with db.write_lock:
            cat.execute("BEGIN")
            db._orphan_tags_where(cat, f"f.root_id = ? AND f.seen != ? AND {fscope}", (root_id, scan_id, *scope_args))
            cat.execute(f"DELETE FROM files WHERE root_id = ? AND seen != ? AND {scope}", (root_id, scan_id, *scope_args))
            cat.execute("COMMIT")

    def _process_pending(self) -> None:
        cat = self.db.cat
        with self.db.write_lock:   # out of memory or a crashed worker: worth another try
            cat.execute("UPDATE files SET status = 0 WHERE status = 2 AND (error LIKE 'MemoryError%' OR error LIKE 'worker:%')")
            cat.commit()
        todo = [r[0] for r in cat.execute("SELECT path FROM files WHERE status = 0 ORDER BY dir, name")]
        self._set(phase="processing", pending=len(todo), processed=0)
        if not todo:
            return
        self._t0 = time.time()
        remaining = list(todo)
        try:
            # Processes: true parallelism for decoding/encoding. "spawn" behaves the same on every OS.
            # Workers ignore Ctrl+C: the console sends it to every process, and quitting is the
            # parent's job (it cancels the queue instead of letting the pool break mid-file).
            ctx = mp.get_context("spawn")
            pool = ProcessPoolExecutor(max_workers=self.workers, mp_context=ctx,
                                       initializer=_init_worker, initargs=(ctx.Semaphore(heavy_jobs(self.workers)), psdfile.BUILT_DIR))
            try:
                remaining = self._run_pool(pool, remaining)
            finally:
                pool.shutdown(wait=True, cancel_futures=True)  # only files already being decoded finish
        except (BrokenProcessPool, OSError) as e:
            if self._stop.is_set():
                return
            # e.g. a worker killed by the OS on a gigantic file, or process creation not allowed.
            self._set(warning=f"process pool failed ({type(e).__name__}); continuing in threads")
            remaining = getattr(self, "_leftover", remaining)
            pool = ThreadPoolExecutor(max_workers=self.workers)
            set_heavy_limit(threading.Semaphore(heavy_jobs(self.workers)))
            try:
                self._run_pool(pool, remaining)
            finally:
                pool.shutdown(wait=True, cancel_futures=True)  # only files already being decoded finish

    def _run_pool(self, pool, paths: list[str]) -> list[str]:
        """Process paths; returns the ones not finished (empty unless stopped)."""
        pending = list(reversed(paths))
        in_flight: dict = {}
        started: dict = {}   # future -> when it was first seen being worked on
        batch: list[dict] = []
        last_flush = time.time()

        def flush():
            nonlocal last_flush
            if batch:
                self.db.store_results(batch)
                batch.clear()
            last_flush = time.time()
            self._set(rate=round(self.state["processed"] / max(time.time() - self._t0, 1e-6), 1))
            self._bump()

        try:
            while pending or in_flight:
                if self._stop.is_set():
                    break
                while pending and len(in_flight) < self.workers * 4:
                    p = pending.pop()
                    in_flight[pool.submit(process_file, p, (GRID_SIZE,))] = p
                done, _ = wait(list(in_flight), timeout=0.5, return_when=FIRST_COMPLETED)
                self._note_slow(in_flight, started)
                for f in done:
                    p = in_flight.pop(f)
                    started.pop(f, None)
                    try:
                        r = f.result()
                    except BrokenProcessPool:
                        pending.append(p)
                        raise
                    except Exception as e:
                        r = {"path": p, "error": f"worker: {type(e).__name__}: {e}"}
                    if "error" in r:
                        self.state["errors"] += 1
                    batch.append(r)
                    self.state["processed"] += 1
                if len(batch) >= 200 or (batch and time.time() - last_flush > 1.0):
                    flush()
        except BrokenProcessPool:
            flush()
            # put back everything that didn't finish and let the caller fall back
            self._leftover = pending + list(in_flight.values())
            raise BrokenProcessPool(f"{len(self._leftover)} files left") from None
        flush()
        self._set(slow=None)
        return pending + list(in_flight.values())

    def _note_slow(self, in_flight: dict, started: dict) -> None:
        """The file that has taken longest so far, once it takes a while: the status line names it
        (a big video or model can keep the count still for minutes)."""
        now = time.time()
        for f in in_flight:
            if f not in started and f.running():
                started[f] = now
        worst = min(((t, f) for f, t in started.items() if f in in_flight), default=None, key=lambda x: x[0])
        if worst and now - worst[0] >= 10:
            self._set(slow={"name": os.path.basename(in_flight[worst[1]]), "secs": int(now - worst[0])})
        elif self.state.get("slow"):
            self._set(slow=None)

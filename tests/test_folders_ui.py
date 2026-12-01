"""Drive names in the folder browser, and the notice when Kurator's files were updated while it ran."""

from __future__ import annotations

import os
import re

import pytest

from kurator import __version__, fileops, updates


def test_drive_labels_as_explorer_shows_them():
    assert fileops.drive_label(3, "S980Pro2Tb", "G:") == "S980Pro2Tb (G:)"
    assert fileops.drive_label(3, "", "C:") == "Local disk (C:)"
    assert fileops.drive_label(2, "", "E:") == "USB drive (E:)"
    assert fileops.drive_label(4, "", "Z:", "\\\\nas\\art") == "art (\\\\nas) (Z:)"
    assert fileops.drive_label(4, "Archive", "Z:", "\\\\nas\\art") == "Archive (Z:)"


def test_empty_drives_are_left_out():
    drives = ["C:\\", "E:\\", "Z:\\"]
    got = fileops.named_drives(drives, {"C:\\": "Local disk (C:)", "E:\\": None})     # Z: didn't answer in time
    assert got == [{"name": "Local disk (C:)", "path": "C:\\"}, {"name": "Z:\\", "path": "Z:\\"}]


def test_places_name_every_drive():
    p = fileops.places()
    assert p["drives"] and all(d["name"] for d in p["drives"])
    if os.name == "nt":                                      # the real thing on Windows
        assert all(re.search(r"\([A-Z]:\)$", d["name"]) for d in p["drives"])
    else:
        assert all(d["name"] == (os.path.basename(d["path"]) or d["path"]) for d in p["drives"])


def test_files_on_disk_newer_than_the_running_kurator(monkeypatch):
    assert updates.on_disk() is None                         # the files are this version
    monkeypatch.setattr(updates, "__version__", "0.0.1")      # as if the files were updated while it ran
    assert updates.on_disk() == __version__


@pytest.mark.skipif(os.name != "nt", reason="Windows drive letters")
def test_drive_names_do_not_wait_forever():
    import time
    t = time.time()
    fileops._drive_cache.clear()
    fileops.drive_names(os.listdrives() if hasattr(os, "listdrives") else ["C:\\"], timeout=1.5)
    assert time.time() - t < 3


def test_a_disc_put_in_shows_up(monkeypatch):
    """The Windows calls, played by a stand-in: an empty CD drive is left out and re-checked after a
    few seconds; names are remembered for a minute."""
    import ctypes
    discs = {"E:\\": None}
    calls = []

    class K32:
        def SetThreadErrorMode(self, mode, old):
            return 0

        def GetDriveTypeW(self, p):
            return 5 if p.value.startswith("E") else 3

        def GetVolumeInformationW(self, p, buf, n, *rest):
            calls.append(p.value)
            label = discs.get(p.value, "Work") if p.value.startswith("E") else ""
            if label is None:
                return 0
            buf.value = label
            return 1

    class WinDLL:
        kernel32 = K32()
        mpr = None

    monkeypatch.setattr(ctypes, "windll", WinDLL(), raising=False)
    clock = [1000.0]
    monkeypatch.setattr(fileops.time, "time", lambda: clock[0])
    fileops._drive_cache.clear()
    drives = ["C:\\", "E:\\"]
    assert fileops.named_drives(drives, fileops.drive_names(drives)) == [{"name": "Local disk (C:)", "path": "C:\\"}]
    discs["E:\\"] = "HOLIDAY_2026"                            # a disc goes in
    clock[0] += 1
    assert len(fileops.named_drives(drives, fileops.drive_names(drives))) == 1     # a second later: still remembered empty
    clock[0] += 4
    calls.clear()
    got = fileops.named_drives(drives, fileops.drive_names(drives))
    assert got[1] == {"name": "HOLIDAY_2026 (E:)", "path": "E:\\"} and calls == ["E:\\"]       # C: from memory
    fileops._drive_cache.clear()

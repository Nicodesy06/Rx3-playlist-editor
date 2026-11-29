"""The console engine (native/libmgr, C) against the Python reference.

Built for the host with AddressSanitizer/UBSan; the same source is compiled
for ARMv7 by `make -C native/libmgr arm` and by the toolkit build."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import real_exports
from rx3lm.console import apply_console, pending_groups, write_quick
from rx3lm.fixtures import write_stick
from rx3lm.library import Library
from rx3lm.pdb import PdbEditor
from rx3lm.storage import Stick

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "build" / "native" / "lm_probe"


@pytest.fixture(scope="session")
def probe():
    if not shutil.which("cc") and not shutil.which("gcc"):
        pytest.skip("no C compiler")
    subprocess.run(["make", "-s", "-C", str(ROOT / "native" / "libmgr"), "host"], check=True)
    return PROBE


def run(probe, root, quick, *cmds):
    out = subprocess.run([str(probe), str(root), str(quick), *cmds], capture_output=True,
                         text=True, check=True).stdout
    return json.loads(out)


def py_members(root, playlist_ids):
    lib = Stick(root).session().lib
    return {pid: sorted(set(lib.playlist_track_ids(pid))) for pid in playlist_ids}


def names(root):
    lib = Stick(root).session().lib
    return {n.name: n.id for n in lib.walk()}, lib


def test_engine_reads_like_python(stick, probe):
    write_quick(Stick(stick), ["INBOX", "WARM UP", "PEAK TIME", "MAYBE", "Closing ☾"])
    st = run(probe, stick, 6)
    assert st["tracks"] == 200
    p, lib = names(stick)
    assert [q["caption"] for q in st["quick"]] == ["INBOX", "WARM UP", "PEAK TIME", "MAYBE", "CLOSING"]
    want = py_members(stick, [q["playlist_id"] for q in st["quick"]])
    assert {q["playlist_id"]: q["members"] for q in st["quick"]} == want


def test_default_quick_follows_tree_order(stick, probe):
    st = run(probe, stick, 3)
    _, lib = names(stick)
    first = [n.id for n in lib.walk() if not n.is_folder][:3]
    assert [q["playlist_id"] for q in st["quick"]] == first


def test_track_lookup_by_loaded_path(stick, probe):
    _, lib = names(stick)
    t = lib.tracks()[7]
    uni = next(x for x in lib.tracks().values() if "Ølstrøm" in x.file_path)
    st = run(probe, stick, 1, f"lookup:/mnt/usb1{t.file_path}", f"lookup:{t.file_path}",
             f"lookup:/media/sda1{uni.file_path}", "lookup:/mnt/usb1/Contents/nope.mp3")
    assert st["results"] == [7, 7, uni.id, 0]


def test_taps_journal_and_desktop_apply(stick, probe):
    write_quick(Stick(stick), ["INBOX", "WARM UP", "PEAK TIME", "MAYBE"])
    p, lib = names(stick)
    t5 = "/mnt/usb1" + lib.tracks()[5].file_path
    t6 = "/mnt/usb1" + lib.tracks()[6].file_path
    t150 = "/mnt/usb1" + lib.tracks()[150].file_path
    st = run(probe, stick, 4,
             f"tap:{t5}:1:1",      # move 5: +WARM UP -INBOX
             f"tap:{t6}:2:0",      # copy 6 to PEAK TIME
             f"tap:{t150}:2:0",    # 150 already in PEAK TIME: lit -> remove
             f"tap:{t6}:3:1",      # move 6 to MAYBE: removes INBOX and PEAK TIME
             "undo",               # ...undo that
             f"tap:{t5}:3:0")      # copy 5 to MAYBE
    assert st["results"] == [2, 1, 1, 3, 1, 1]
    engine = {q["playlist_id"]: q["members"] for q in st["quick"]}
    groups = pending_groups(Stick(stick))
    assert len(groups) == 4        # the undone group is excluded
    rep = apply_console(Stick(stick))
    assert rep.operations == 5 and not rep.skipped
    assert py_members(stick, list(engine)) == engine
    # order: appended entries go to the end, like any Add
    assert Library(PdbEditor(Stick(stick).read())).playlist_track_ids(p["WARM UP"])[-1] == 5
    assert apply_console(Stick(stick)).operations == 0       # idempotent
    # the engine reloaded from the new export agrees with its own previous state
    assert {q["playlist_id"]: q["members"] for q in run(probe, stick, 4)["quick"]} == engine


def test_journal_lines_are_valid_and_unicode_safe(stick, probe):
    _, lib = names(stick)
    write_quick(Stick(stick), ["Closing ☾"])
    uni = next(x for x in lib.tracks().values() if "Ølstrøm" in x.file_path or "東京" in x.file_path)
    run(probe, stick, 1, f"tap:/mnt/usb1{uni.file_path}:0:0")
    lines = (stick / "RX3LM" / "console.jsonl").read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[-1])
    assert rec["track_path"] == uni.file_path and rec["playlist_path"] == "ARCHIVE/2025 · Ålesund/Closing ☾"
    assert rec["type"] == "add" and rec["track_id"] == uni.id


def test_console_edits_survive_reexport(stick, probe):
    """Ids reassigned by a re-export: apply resolves by path instead."""
    from rx3lm.fixtures import desktop_from_stick, export_from_desktop
    from rx3lm.sync.desktop import ROOT as DROOT, Action
    write_quick(Stick(stick), ["WARM UP"])
    _, lib = names(stick)
    run(probe, stick, 1, f"tap:/x{lib.tracks()[3].file_path}:0:0")
    pdb = stick / "PIONEER/rekordbox/export.pdb"
    desk = desktop_from_stick(pdb.read_bytes())
    desk.apply([Action("create", "new:1", name="AAA", parent=DROOT, tracks=[])])
    pdb.write_bytes(export_from_desktop(desk, pdb.read_bytes()))
    rep = apply_console(Stick(stick))
    assert rep.operations == 1 and not rep.skipped
    p2, lib2 = names(stick)
    assert 3 in lib2.playlist_track_ids(p2["WARM UP"])


def test_missing_state_dir_reports_error_not_crash(tmp_path, probe, library_bytes):
    root = write_stick(tmp_path / "u", library_bytes)
    lib = Library(PdbEditor(library_bytes))           # no Stick(): it would create RX3LM/
    st = run(probe, root, 2, f"tap:{lib.tracks()[1].file_path}:1:0")
    assert not (root / "RX3LM").exists()
    assert st["results"] == [-2]                     # journal could not be written
    q = st["quick"][1]                               # and the virtual state was rolled back
    assert q["members"] == sorted(set(lib.playlist_track_ids(q["playlist_id"])))


@pytest.mark.parametrize("path", real_exports() or [None])
def test_engine_on_real_exports(path, probe, tmp_path):
    if path is None:
        pytest.skip("no real exports configured")
    root = write_stick(tmp_path / "r", path.read_bytes())
    st = run(probe, root, 6)
    lib = Library(PdbEditor(path.read_bytes()))
    assert st["tracks"] == len(lib.tracks())
    for q in st["quick"]:
        assert q["members"] == sorted(set(lib.playlist_track_ids(q["playlist_id"])))

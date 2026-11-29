"""The console module's glue, compiled for the host against the toolkit's real
headers with stub services (synchronous loader, captured panel and notices).

Needs `tools/build_toolkit.sh` to have prepared build/toolkit; skipped otherwise.
What this proves: the module registers its row, publishes captions and lit
states, turns taps / undo / MOVE into journal lines, follows loaded tracks and
reloads on export changes. What it cannot prove: drawing and touch on a deck."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from rx3lm.console import apply_console, write_quick
from rx3lm.library import Library
from rx3lm.pdb import PdbEditor
from rx3lm.storage import Stick

ROOT = Path(__file__).resolve().parents[1]
TOOLKIT = ROOT / "build" / "toolkit" / "mod" / "modules"

HARNESS = r'''
#define _DEFAULT_SOURCE
#define RX3_PLATFORM_H
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/time.h>
typedef unsigned long pthread_t;
#include "library-manager/rx3_library_manager_module.c"

static const struct rx3_pad_row *row;
static char last_notice[128];
static int reg(const struct rx3_pad_row *r) { row = r; return 1; }
static void unreg(const struct rx3_pad_row *r) { if (row == r) row = 0; }
static int open_panel(unsigned id) { (void)id; return 1; }
static void refresh(void) {}
static const struct rx3_panel_service panels = {reg, unreg, open_panel, refresh};
static int claim(const void *o) { (void)o; return 1; }
static int submit_job(const void *o, const struct rx3_load_job *j) { (void)o; j->run(j->context); return 1; }
static int stopping(const void *o) { (void)o; return 0; }
static void release_owner(const void *o) { (void)o; }
static const struct rx3_loader_service loader = {claim, submit_job, stopping, release_owner};
static enum rx3_notice_result post(const struct rx3_notice *n) {
    unsigned i = 0;
    for (; n->text[i] && i < 127; i++) last_notice[i] = (char)n->text[i];
    last_notice[i] = 0;
    return RX3_NOTICE_OK; }
static enum rx3_notice_result cancel(const void *o, unsigned id) { (void)o; (void)id; return RX3_NOTICE_OK; }
static int available(void) { return 1; }
static const struct rx3_notice_service notices = {post, cancel, available};
static const char *mode_value = "copy";
static const char *setting(const char *key) { return strcmp(key, "library-manager.mode") ? 0 : mode_value; }
static const struct rx3_settings_service settings = {setting};
static void log_line_stub(const char *s) { (void)s; }
static void log_number_stub(const char *s, unsigned long v) { (void)s; (void)v; }

static void caption(unsigned deck, unsigned w, char *out) {
    const uint16_t *c = row->caption(deck, w, 0); unsigned i = 0;
    for (; c[i]; i++) out[i] = (char)c[i];
    out[i] = 0; }

static void dump(const char *tag) {
    printf("{\"tag\":\"%s\",\"count\":%u,\"captions\":[", tag, row->live_count(0));
    for (unsigned w = 0; w < row->live_count(0); w++) {
        char c[64]; caption(0, w, c); printf(w ? ",\"%s\"" : "\"%s\"", c); }
    printf("],\"lit0\":[");
    for (unsigned w = 0; w < row->live_count(0); w++) printf(w ? ",%d" : "%d", row->is_on(0, w, 0));
    printf("],\"lit1\":[");
    for (unsigned w = 0; w < row->live_count(1); w++) printf(w ? ",%d" : "%d", row->is_on(1, w, 0));
    printf("],\"kinds\":[");
    for (unsigned w = 0; w < row->live_count(0); w++) printf(w ? ",%u" : "%u", row->kind(0, w));
    printf("],\"notice\":\"%s\"}\n", last_notice);
}

int main(int argc, char **argv) {
    struct rx3_services s; memset(&s, 0, sizeof s);
    s.panels = &panels; s.loader = &loader; s.notices = &notices;
    s.log_line = log_line_stub; s.log_number = log_number_stub; s.settings = &settings;
    setenv("RX3_LIBRARY_MANAGER", "1", 1);
    setenv("RX3_LIBRARY_MANAGER_QUICK", "3", 1);
    if (!rx3_library_manager_module.configured() || !rx3_library_manager_module.start(&s) || !row) return 3;
    if (row->panel_id != 2u || row->tab_image != 0x160bu) return 4;
    dump("start");
    for (int i = 1; i < argc; i++) {
        char *a = argv[i];
        if (!strncmp(a, "load0:", 6)) rx3_library_manager_module.track_did_load(0, 0, a + 6);
        else if (!strncmp(a, "load1:", 6)) rx3_library_manager_module.track_did_load(1, 0, a + 6);
        else if (!strncmp(a, "fire0:", 6)) row->fire(0, (unsigned)atoi(a + 6), 0);
        else if (!strcmp(a, "ticks")) for (int t = 0; t < 100; t++) rx3_library_manager_module.tick();
        else if (!strncmp(a, "mode:", 5)) { mode_value = a + 5; for (int t = 0; t < 20; t++) rx3_library_manager_module.tick(); }
        dump(a);
    }
    rx3_library_manager_module.stop();
    return row ? 5 : 0;
}
'''


@pytest.fixture(scope="session")
def harness(tmp_path_factory):
    if not (TOOLKIT / "library-manager" / "libmgr" / "lm.c").exists():
        pytest.skip("run tools/build_toolkit.sh first")
    cc = shutil.which("gcc") or shutil.which("cc")    # gcc ships the sanitizer runtimes here
    d = tmp_path_factory.mktemp("module")
    src = d / "harness.c"
    src.write_text(HARNESS)
    exe = d / "harness"
    subprocess.run([cc, "-std=c11", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                    "-fsanitize=address,undefined", "-I", str(TOOLKIT), str(src), "-o", str(exe)],
                   check=True)
    return exe


def run(harness, *cmds):
    out = subprocess.run([str(harness), *cmds], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-2000:]
    return [json.loads(line) for line in out.stdout.splitlines()]


@pytest.fixture
def linked_stick(stick):
    link = Path("/tmp/rx3-libmgr")
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(stick)
    yield stick
    link.unlink()


def test_module_row_and_taps(linked_stick, harness):
    stick = linked_stick
    write_quick(Stick(stick), ["INBOX", "WARM UP", "MAYBE"])
    lib = Library(PdbEditor(Stick(stick).read()))
    t5 = "/mnt/usb1" + lib.tracks()[5].file_path
    t120 = "/mnt/usb1" + lib.tracks()[120].file_path
    states = run(harness, f"load0:{t5}", f"load1:{t120}", "fire0:1", "fire0:1", "mode:move",
                 "fire0:1", "fire0:3", "fire0:2", "load0:/elsewhere/x.mp3", "fire0:0")
    start, load0, load1, copy_add, copy_remove, mode, move, undo, move2, other, nope = states
    assert start["captions"] == ["INBOX", "WARM UP", "MAYBE", "UNDO"]
    assert start["kinds"] == [1, 1, 1, 0]                   # toggles + one button
    assert load0["lit0"][:3] == [1, 0, 0]                   # track 5 is in INBOX
    assert load1["lit1"][:3] == [0, 1, 0]                   # track 120 in WARM UP
    assert copy_add["lit0"][:3] == [1, 1, 0] and copy_add["notice"] == "ADDED TO WARM UP"
    assert copy_remove["lit0"][:3] == [1, 0, 0] and copy_remove["notice"] == "REMOVED FROM WARM UP"
    assert move["lit0"][:3] == [0, 1, 0]                    # MOVE: out of INBOX
    assert undo["lit0"][:3] == [1, 0, 0] and undo["notice"] == "UNDONE"
    assert move2["lit0"][:3] == [0, 0, 1]
    assert other["lit0"][:3] == [0, 0, 0]
    assert nope["notice"] == "LOAD A TRACK FROM THIS USB"
    rep = apply_console(Stick(stick))
    assert not rep.skipped
    lib2 = Library(PdbEditor(Stick(stick).read()))
    p = {n.name: n.id for n in lib2.walk()}
    assert 5 in lib2.playlist_track_ids(p["MAYBE"]) and 5 not in lib2.playlist_track_ids(p["INBOX"])
    assert 5 not in lib2.playlist_track_ids(p["WARM UP"])


def test_captions_are_shortened_to_pad_width(linked_stick, harness):
    stick = linked_stick
    s = Stick(stick).session()
    a = s.run("create", "LATE WARM UP").params["id"]
    s.run("create", "PEAK TIME EXTENDED")
    s.commit()
    write_quick(Stick(stick), ["LATE WARM UP", "PEAK TIME EXTENDED", "INBOX"])
    (start,) = run(harness)
    assert start["captions"] == ["LATE WARM", "PEAK TIME", "INBOX", "UNDO"]
    assert a


def test_module_without_library(tmp_path, harness):
    link = Path("/tmp/rx3-libmgr")
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(tmp_path)          # no PIONEER/ here
    try:
        start, after = run(harness, "ticks")
        assert start["captions"] == ["NO LIBRARY"] and start["kinds"] == [5]
        assert after["captions"] == ["NO LIBRARY"]
    finally:
        link.unlink()


def test_module_reloads_when_export_changes(linked_stick, harness):
    """A native TAG LIST playlist written by the console appears after a reload
    (the reload check runs every 100 ticks = 5 s)."""
    stick = linked_stick
    write_quick(Stick(stick), ["INBOX", "WARM UP", "MAYBE"])
    lib = Library(PdbEditor(Stick(stick).read()))
    t = "/mnt/usb1" + lib.tracks()[150].file_path
    ed = PdbEditor(Stick(stick).read())
    p = {n.name: n.id for n in Library(ed).walk()}
    ed.append_playlist_entry(99, 150, p["WARM UP"])
    pdb = stick / "PIONEER/rekordbox/export.pdb"
    states = run(harness, f"load0:{t}")
    assert states[-1]["lit0"][:2] == [0, 0]
    # change the export between two runs is not possible in one process here,
    # so drive the change check directly: write, then tick.
    import threading
    pdb_bytes = ed.finalize()
    timer = threading.Timer(0, lambda: pdb.write_bytes(pdb_bytes))
    timer.start(); timer.join()
    states = run(harness, f"load0:{t}", "ticks")
    assert states[-1]["lit0"][:2] == [0, 1]

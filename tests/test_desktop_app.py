"""End-to-end: the desktop app's real server and UI in Chromium, on a fake
drive, with a dummy key (the image it writes would not run on a console)."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from rx3lm.fixtures import desktop_from_stick, make_acceptance_stick
from rx3lm.sync.rbxml import build_xml

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "build/toolkit/build/librx3_core.so"


def test_desktop_app_end_to_end(tmp_path):
    has_playwright = shutil.which("node") and subprocess.run(
        ["node", "-e", "require('playwright')"], cwd="/tmp", capture_output=True).returncode == 0
    if not (HOOK.is_file() or os.environ.get("RX3LM_APP_BINARY")) or not has_playwright:
        pytest.skip("needs tools/build_toolkit.sh output and node + playwright")
    try:
        import pycdlib, cryptography  # noqa: F401
    except ImportError:
        pytest.skip("pycdlib/cryptography missing")
    drives = tmp_path / "drives"
    usb = make_acceptance_stick(drives / "DJ USB")
    home = tmp_path / "home"
    (home / "Desktop").mkdir(parents=True)
    desk = desktop_from_stick((usb / "PIONEER/rekordbox/export.pdb").read_bytes())
    nodes, tracks = desk.nodes(), desk.tracks()
    (home / "Desktop" / "collection.xml").write_bytes(build_xml(
        [((n.name,), n.tracks) for n in nodes.values() if not n.is_folder], tracks,
        folder="SETS", include_all_tracks=True))
    key = tmp_path / "dummy.key"
    key.write_text("x" * 40)
    shots = tmp_path / "shots"
    shots.mkdir()
    env = dict(os.environ, RX3LM_DRIVE_ROOTS=str(drives), RX3LM_TEST_KEY=str(key), HOME=str(home))
    binary = os.environ.get("RX3LM_APP_BINARY")   # test the packaged app instead of the sources
    if binary:
        cmd = [binary, "--headless", "--print-url"]
    else:
        env.update(RX3LM_TOOLKIT=str(ROOT / "build/toolkit"), PYTHONPATH=str(ROOT / "src"))
        cmd = [sys.executable, "-m", "rx3lm.desktop.server", "--headless", "--print-url"]
    server = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, text=True)
    try:
        url = server.stdout.readline().strip()
        ui = subprocess.Popen(["node", str(ROOT / "tests/desktop_e2e.js"), url, str(shots)],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                              cwd="/tmp")
        line = ui.stdout.readline()
        assert "READY_FOR_TAPS" in line, line + ui.stdout.read()
        assert (usb / "autoexec.bin").is_file()
        assert (usb / "RX3LM/quick.txt").read_text().splitlines()[1:] == ["SETS/INBOX", "SETS/WARM UP", "SETS/PEAK TIME"]
        # Two taps on the console: track 5 to WARM UP (MOVE: out of INBOX).
        lines = [
            {"v": 1, "source": "console", "op_id": "c1.0", "group": "c1", "type": "add", "track_id": 5,
             "track_path": "", "playlist_id": 6, "playlist_path": "SETS/WARM UP"},
            {"v": 1, "source": "console", "op_id": "c1.1", "group": "c1", "type": "remove", "track_id": 5,
             "track_path": "", "playlist_id": 5, "playlist_path": "SETS/INBOX"},
        ]
        (usb / "RX3LM/console.jsonl").write_text("".join(json.dumps(l) + "\n" for l in lines))
        out, _ = ui.communicate("go\n", timeout=120)
        assert "RESULT " in out, out
        res = json.loads(out.split("RESULT ", 1)[1])
        assert "200 tracce" in res["summary"] and "Mod installato" in res["after"]
        assert res["preview"] == ["INBOX", "WARM UP", "PEAK TIME", "UNDO"]
        assert "collection.xml" in res["xml"]
        assert any("INBOX" in r for r in res["plan"]) and any("WARM UP" in r for r in res["plan"])
        assert Path(res["import"]).is_file()
        assert not (usb / "autoexec.bin").exists()
        assert res["overflow"] <= 820 and res["errors"] == []
    finally:
        server.terminate()
        for f in shots.glob("*.png"):
            shutil.copy(f, ROOT / "build" / f"desktop-{f.name}")

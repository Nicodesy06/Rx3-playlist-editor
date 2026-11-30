#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Put the Library Manager mod on a rekordbox USB drive, or take it off.

    python3 tools/install_to_usb.py /Volumes/USB --firmware 1.19 --playlists INBOX "WARM UP" "PEAK TIME"
    python3 tools/install_to_usb.py /Volumes/USB --remove

Installing writes two files at the root of the drive (autoexec.bin and
rx3-mod-manifest.json) and the RX3LM/ folder. Nothing is ever written to the
player: power off, pull the drive, power on, and the player is stock.

The image the player accepts must be encrypted with the key held by the
player. That key ships inside the GPL source package Pioneer DJ publishes; the
XDJ-RX3 Toolkit can fetch that package (about 250 MB) from Pioneer's site,
verify it against known fingerprints, keep only the key on THIS computer and
delete the rest. This script asks before doing so, or uses --key.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TOOLKIT = REPO / "build" / "toolkit"
sys.path.insert(0, str(REPO / "src"))


def ensure_toolkit() -> None:
    if (TOOLKIT / "mod/modules/library-manager/rx3_library_manager_module.c").exists():
        return
    print("Preparing the XDJ-RX3 Toolkit with Library Manager (first run, a few minutes)...")
    env = dict(os.environ, RX3LM_SKIP_TOOLKIT_TESTS="1")
    subprocess.run(["sh", str(REPO / "tools/build_toolkit.sh"), str(TOOLKIT)], check=True, env=env)


def obtain_key(assume_yes: bool) -> Path:
    sys.path.insert(0, str(TOOLKIT))
    from app.firmware import key_source  # noqa: E402
    kept = key_source.stored()
    if kept:
        return kept
    source = key_source.load_source()
    print(
        "\nThe player only runs a mod encrypted with its own key. That key is inside the\n"
        "XDJ-RX3 GPL source package published by Pioneer DJ:\n"
        f"  {source.page}\n"
        f"About {key_source.total_size(source) // 1_000_000} MB will be downloaded from Pioneer's servers,\n"
        "checked against known fingerprints, and only the key will be kept on this computer in\n"
        f"  {key_source.directory()}\n"
        "Read the package's licence terms on that page before continuing.")
    if not assume_yes:
        answer = input("Download and keep the key? Type 'yes' to continue: ").strip().lower()
        if answer != "yes":
            raise SystemExit("Cancelled. Nothing was downloaded.")

    def progress(done: int, total: int, index: int) -> None:
        if total:
            print(f"\r  part {index + 1}: {done * 100 // total:3d}%", end="", flush=True)

    path = key_source.obtain(progress=progress)
    print(f"\nKey kept in {path}")
    return path


def install(a) -> int:
    usb = Path(a.usb).resolve()
    pdb = usb / "PIONEER" / "rekordbox" / "export.pdb"
    if not pdb.is_file():
        raise SystemExit(f"{usb} has no rekordbox Device Library (PIONEER/rekordbox/export.pdb). "
                         "Export your playlists to this drive from rekordbox first.")
    from rx3lm.pdb.validate import validate
    rep = validate(pdb.read_bytes())
    if not rep.ok:
        raise SystemExit("The drive's export.pdb does not pass validation; export again from rekordbox.\n" + str(rep))
    ensure_toolkit()
    key = Path(a.key) if a.key else obtain_key(a.yes)
    sys.path.insert(0, str(TOOLKIT))
    from app.runtime.build import build_runtime  # noqa: E402
    modules = ["library-manager", *a.also]
    print(f"Building the mod for firmware {a.firmware}: {', '.join(modules)}")
    result = build_runtime(a.firmware, modules, key, usb, root=TOOLKIT, progress=print)
    print(f"Written {result.output} ({result.size:,} bytes)")
    from rx3lm.console import ensure_state_dir, write_quick
    from rx3lm.storage import Stick
    ensure_state_dir(usb)
    if a.playlists:
        chosen = write_quick(Stick(usb), a.playlists)
        print("LIBRARY tab playlists: " + ", ".join(chosen))
    print("\nDone. Eject the drive. On the RX3: power on WITHOUT the drive, wait for the\n"
          "screen, then insert it. The screen pauses for a few seconds, then KEY | LIBRARY appears.")
    return 0


def remove(a) -> int:
    usb = Path(a.usb).resolve()
    removed = []
    for name in ("autoexec.bin", "rx3-mod-manifest.json"):
        f = usb / name
        if f.exists():
            f.unlink()
            removed.append(name)
    print("Removed: " + (", ".join(removed) or "nothing (no mod on this drive)"))
    pending = usb / "RX3LM" / "console.jsonl"
    if pending.exists():
        sys.path.insert(0, str(REPO / "src"))
        from rx3lm.console import pending_groups
        from rx3lm.storage import Stick
        n = len(pending_groups(Stick(usb)))
        if n:
            print(f"Note: {n} edit(s) made on the console are not yet in rekordbox. Run "
                  f"'rx3lm {usb} sync ...' before deleting the RX3LM folder.")
    print("The drive is an ordinary rekordbox drive again (RX3LM/ can stay or be deleted after syncing).")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("usb", help="root of the USB drive (the folder that contains PIONEER/)")
    p.add_argument("--firmware", choices=["1.19", "1.20"], help="your RX3 version: MENU (UTILITY) > VERSION No.")
    p.add_argument("--playlists", nargs="+", help="2 to 5 playlists for the LIBRARY tab (name or FOLDER/NAME)")
    p.add_argument("--also", nargs="*", default=[], help="other toolkit modules, e.g. keyshift beatjump-32bars")
    p.add_argument("--key", help="use this key file instead of fetching it")
    p.add_argument("--yes", action="store_true", help="accept the key download without asking")
    p.add_argument("--remove", action="store_true", help="take the mod off the drive")
    a = p.parse_args()
    if a.remove:
        return remove(a)
    if not a.firmware:
        p.error("--firmware is required (1.19 or 1.20): check MENU (UTILITY) > VERSION No. on the RX3")
    return install(a)


if __name__ == "__main__":
    raise SystemExit(main())

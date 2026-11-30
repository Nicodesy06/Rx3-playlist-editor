"""Find mounted drives that carry a rekordbox Device Library."""
from __future__ import annotations

import getpass
import os
import shutil
import string
import sys
from pathlib import Path

PDB = Path("PIONEER") / "rekordbox" / "export.pdb"


def candidate_roots() -> list[Path]:
    override = os.environ.get("RX3LM_DRIVE_ROOTS")
    if override:   # folders that hold mounted drives (tests, unusual setups)
        out = []
        for base in (Path(p) for p in override.split(os.pathsep) if p):
            out.append(base)
            if base.is_dir():
                out += sorted(c for c in base.iterdir() if c.is_dir())
        return out
    if sys.platform == "win32":
        return [Path(f"{letter}:\\") for letter in string.ascii_uppercase if letter not in "AB"]
    if sys.platform == "darwin":
        base = Path("/Volumes")
        return sorted(p for p in base.iterdir()) if base.is_dir() else []
    user = getpass.getuser()
    roots: list[Path] = []
    for base in (Path("/media") / user, Path("/run/media") / user, Path("/media"), Path("/mnt")):
        if base.is_dir():
            roots += sorted(p for p in base.iterdir() if p.is_dir())
    return roots


def find_drives() -> list[dict]:
    seen, out = set(), []
    for root in candidate_roots():
        try:
            if not (root / PDB).is_file():
                continue
            real = root.resolve()
        except OSError:
            continue
        if real in seen:
            continue
        seen.add(real)
        try:
            free = shutil.disk_usage(root).free
        except OSError:
            free = 0
        name = root.name or str(root)
        out.append({"path": str(root), "name": name.rstrip(":\\") or str(root), "free": free})
    return out

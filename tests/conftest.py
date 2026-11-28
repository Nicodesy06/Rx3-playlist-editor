"""Shared fixtures.

Optional oracles (tests skip when absent):

  RX3LM_ORACLE_PYPDB    path to fragmede/rekordbox-pdb ``src`` directory
  RX3LM_REKORDCRATE     path to a built ``rekordcrate`` CLI binary
  RX3LM_REAL_EXPORTS    directory searched recursively for real ``export.pdb``
                        files (e.g. checkouts of rekordbox-pdb / rekordcrate test data)

``tools/fetch_oracles.sh`` sets these up in a scratch directory.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

from rx3lm.fixtures import build_library, write_stick


@pytest.fixture
def stick(tmp_path) -> Path:
    return write_stick(tmp_path / "usb", build_library(200))


@pytest.fixture(scope="session")
def library_bytes() -> bytes:
    return build_library(200)


@pytest.fixture(scope="session")
def pypdb():
    src = os.environ.get("RX3LM_ORACLE_PYPDB")
    if not src or not Path(src).is_dir():
        pytest.skip("fragmede/rekordbox-pdb oracle not configured")
    sys.path.insert(0, src)
    import rekordbox_pdb  # noqa: F401
    return rekordbox_pdb


@pytest.fixture(scope="session")
def rekordcrate():
    exe = os.environ.get("RX3LM_REKORDCRATE") or shutil.which("rekordcrate")
    if not exe or not Path(exe).exists():
        pytest.skip("rekordcrate oracle not configured")
    return exe


def real_exports() -> list[Path]:
    root = os.environ.get("RX3LM_REAL_EXPORTS")
    if not root:
        return []
    return sorted(p for p in Path(root).rglob("*.pdb")
                  if p.name.endswith("export.pdb") and "Ext" not in p.name)

"""Where things are, in a checkout and inside the packaged app (PyInstaller)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

FROZEN = hasattr(sys, "_MEIPASS")
BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3]))
REPO = Path(__file__).resolve().parents[3]


def ui_dir() -> Path:
    return BUNDLE / "ui" if FROZEN else Path(__file__).with_name("ui")


def toolkit_root() -> Path:
    """Folder holding mod/ and prebuilt/ (the toolkit's resources layout)."""
    if os.environ.get("RX3LM_TOOLKIT"):
        return Path(os.environ["RX3LM_TOOLKIT"])
    return BUNDLE / "resources" if FROZEN else REPO / "build" / "toolkit"


def toolkit_code() -> Path:
    """Folder that contains the toolkit's `app` Python package."""
    return BUNDLE if FROZEN else toolkit_root()


def prebuilt_hook() -> Path | None:
    for candidate in (toolkit_root() / "prebuilt" / "librx3_core.so",
                      toolkit_root() / "build" / "librx3_core.so"):
        if candidate.is_file():
            return candidate
    return None


def use_toolkit() -> None:
    code = str(toolkit_code())
    if code not in sys.path:
        sys.path.insert(0, code)

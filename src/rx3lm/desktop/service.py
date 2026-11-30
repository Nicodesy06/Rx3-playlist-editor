"""Everything the desktop app can do, as plain functions returning JSON-able dicts.

Same engine as the command line: nothing here has its own rules about the
database, the mod or rekordbox.
"""
from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

from ..console import apply_console, pending_groups, read_quick, write_quick
from ..library import LibraryError
from ..pdb.validate import validate
from ..storage import Stick, StorageError
from . import paths

Progress = Callable[[float, str], None]
MOD_FILES = ("autoexec.bin", "rx3-mod-manifest.json")


class ServiceError(Exception):
    """Shown to the user as is: say what happened and what to do."""


def _stick(path: str) -> Stick:
    try:
        return Stick(path)
    except StorageError:
        raise ServiceError("Su questa chiavetta non c'è una libreria rekordbox. "
                           "Esporta le playlist da rekordbox e riprova.") from None


def drive_info(path: str) -> dict:
    st = _stick(path)
    lib = st.session().lib
    tracks = lib.tracks()
    playlists = [{"id": n.id, "name": n.name, "path": "/".join(lib.path(n.id)),
                  "count": len(lib.entries(n.id))}
                 for n in lib.walk() if not n.is_folder]
    pending = []
    for _group, ops in pending_groups(st):
        for r in ops:
            t = tracks.get(r.get("track_id"))
            pending.append({"type": r["type"], "track": t.title if t else r.get("track_path"),
                            "playlist": r.get("playlist_path")})
    manifest = Path(path) / "rx3-mod-manifest.json"
    mod = {"installed": (Path(path) / "autoexec.bin").is_file()}
    if manifest.is_file():
        try:
            data = json.loads(manifest.read_text())
            mod.update(firmware=data.get("firmware"), modules=data.get("modules", []))
        except ValueError:
            pass
    return {"path": path, "name": Path(path).name or path, "tracks": len(tracks),
            "playlists": playlists, "quick": read_quick(st), "mod": mod,
            "pending": pending, "readonly": st.readonly_reason}


# -- key ---------------------------------------------------------------------------

def key_status() -> dict:
    if os.environ.get("RX3LM_TEST_KEY"):
        return {"present": True}
    paths.use_toolkit()
    from app.firmware import key_source  # type: ignore
    source = key_source.load_source()
    return {"present": key_source.stored() is not None, "page": source.page,
            "size_mb": key_source.total_size(source) // 1_000_000,
            "folder": str(key_source.directory())}


def download_key(progress: Progress) -> dict:
    paths.use_toolkit()
    from app.firmware import key_source  # type: ignore
    total = key_source.total_size()
    done_parts: dict[int, int] = {}

    def report(done: int, size: int, index: int) -> None:
        done_parts[index] = done
        progress(min(0.99, sum(done_parts.values()) / max(total, 1)),
                 f"Download dal sito Pioneer DJ… {sum(done_parts.values()) // 1_000_000} / {total // 1_000_000} MB")

    path = key_source.obtain(progress=report)
    progress(1.0, "Chiave verificata e salvata")
    return {"key": str(path)}


def _key_path() -> Path:
    if os.environ.get("RX3LM_TEST_KEY"):
        return Path(os.environ["RX3LM_TEST_KEY"])
    paths.use_toolkit()
    from app.firmware import key_source  # type: ignore
    kept = key_source.stored()
    if not kept:
        raise ServiceError("Manca la chiave della console: accetta il download e riprova.")
    return kept


# -- install / remove ------------------------------------------------------------------

def install(path: str, firmware: str, playlists: list[str], keyshift: bool,
            progress: Progress) -> dict:
    if firmware not in ("1.19", "1.20"):
        raise ServiceError("Scegli la versione firmware della tua RX3 (1.19 o 1.20).")
    if not 2 <= len(playlists) <= 5:
        raise ServiceError("Scegli da 2 a 5 playlist per la scheda LIBRARY.")
    root = Path(path)
    progress(0.05, "Controllo della libreria sulla chiavetta…")
    rep = validate((root / "PIONEER/rekordbox/export.pdb").read_bytes())
    if not rep.ok:
        raise ServiceError("La libreria della chiavetta non supera i controlli. Esporta di nuovo da rekordbox.")
    hook = paths.prebuilt_hook()
    if hook is None:
        raise ServiceError("Questa copia dell'app non contiene il modulo per la console. Scarica la versione completa.")
    key = _key_path()
    progress(0.2, "Preparazione del mod…")
    paths.use_toolkit()
    from app.runtime.build import build_runtime  # type: ignore
    modules = ["library-manager"] + (["keyshift"] if keyshift else [])
    steps = iter([0.3, 0.45, 0.6, 0.7, 0.8, 0.85, 0.9])

    def note(message) -> None:
        progress(next(steps, 0.9), "Scrittura del mod sulla chiavetta…")

    result = build_runtime(firmware, modules, key, root, root=paths.toolkit_root(),
                           prebuilt_hook=hook, progress=note)
    progress(0.95, "Salvataggio delle playlist della scheda…")
    st = _stick(path)
    chosen = write_quick(st, playlists)
    progress(1.0, "Fatto")
    return {"bytes": result.size, "playlists": chosen, "modules": modules}


def remove(path: str) -> dict:
    removed = []
    for name in MOD_FILES:
        f = Path(path) / name
        if f.exists():
            f.unlink()
            removed.append(name)
    pending = len(pending_groups(_stick(path)))
    return {"removed": removed, "pending": pending}


def set_quick(path: str, playlists: list[str]) -> dict:
    try:
        return {"playlists": write_quick(_stick(path), playlists)}
    except LibraryError as exc:
        raise ServiceError(str(exc)) from None


# -- rekordbox sync -------------------------------------------------------------------

def find_collection_xml(limit: int = 6) -> list[dict]:
    home = Path.home()
    places = [home / "Desktop", home / "Documents", home / "Downloads", home / "Music", home]
    found: dict[Path, float] = {}
    for base in places:
        if not base.is_dir():
            continue
        try:
            candidates = list(base.glob("*.xml")) + list(base.glob("*/*.xml"))
        except OSError:
            continue
        for f in candidates:
            try:
                with open(f, "rb") as fh:
                    head = fh.read(4096)
                if b"<DJ_PLAYLISTS" in head and not f.name.startswith("RX3 import"):
                    found[f] = f.stat().st_mtime
            except OSError:
                continue
    ranked = sorted(found.items(), key=lambda kv: -kv[1])[:limit]
    return [{"path": str(f), "name": f.name, "folder": str(f.parent),
             "age": _age(m)} for f, m in ranked]


def _age(mtime: float) -> str:
    minutes = int((time.time() - mtime) // 60)
    if minutes < 60:
        return f"{minutes} min fa"
    if minutes < 48 * 60:
        return f"{minutes // 60} ore fa"
    return datetime.datetime.fromtimestamp(mtime).strftime("%d/%m/%Y")


def _desktop(xml: str):
    from ..sync.xmldesktop import XmlDesktop
    if not xml or not Path(xml).is_file():
        raise ServiceError("Scegli il file XML esportato da rekordbox (File → Export Collection in xml format).")
    try:
        return XmlDesktop(xml)
    except Exception:  # noqa: BLE001 - any parse error means "not a rekordbox XML"
        raise ServiceError("Questo file non sembra un'esportazione XML di rekordbox.") from None


def _plan_dict(plan, applied: int) -> dict:
    labels = {}
    return {
        "applied_console_edits": applied,
        "actions": [{"kind": a.kind, "name": a.name or a.target,
                     "tracks": None if a.tracks is None else len(a.tracks), "note": a.note}
                    for a in plan.actions],
        "conflicts": [{"id": i, "message": m} for i, m in plan.conflict_items],
        "unmatched": plan.unmatched_tracks[:50],
        "ambiguous": plan.ambiguous_tracks[:50],
        "labels": labels,
    }


def sync_plan(path: str, xml: str, resolutions: dict | None = None) -> dict:
    from ..sync import bridge
    st = _stick(path)
    applied = apply_console(st).operations if pending_groups(st) else 0
    desk = _desktop(xml)
    plan = bridge.prepare(_stick(path), desk, {int(k): v for k, v in (resolutions or {}).items()})
    return _plan_dict(plan, applied)


def sync_apply(path: str, xml: str, resolutions: dict | None = None) -> dict:
    from ..sync import bridge
    st = _stick(path)
    if pending_groups(st):
        apply_console(st)
    desk = _desktop(xml)
    plan = bridge.prepare(_stick(path), desk, {int(k): v for k, v in (resolutions or {}).items()})
    if not plan.clean:
        raise ServiceError("Ci sono ancora conflitti da risolvere.")
    if not plan.actions:
        return {"nothing": True}
    bridge.apply(_stick(path), desk, plan)
    out = Path(xml).with_name(f"RX3 import {datetime.datetime.now():%Y-%m-%d %H%M}.xml")
    out.write_bytes(desk.pending_xml)
    return {"import_xml": str(out), "manual_steps": desk.manual_items, "actions": len(plan.actions)}


def reveal(path: str) -> None:
    p = Path(path)
    if sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(p)])
    elif sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p.parent if p.is_file() else p)])

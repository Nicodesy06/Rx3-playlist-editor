"""Edits made on the console (RX3LM/console.jsonl) and quick destinations.

The console module never writes export.pdb: it appends intent records. This
module folds them (honouring undo), resolves each track and playlist robustly
(by id when the stored path still matches, else by path — survives a
re-export), and applies them through the normal crash-safe ``Session``.

Applied group ids are remembered in RX3LM/console-applied.json, so applying
twice changes nothing.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .library import Library, LibraryError
from .storage import Stick, _write_durable

CONSOLE_FILE = "console.jsonl"
APPLIED_FILE = "console-applied.json"
QUICK_FILE = "quick.txt"
MAX_QUICK = 6


@dataclass
class ApplyReport:
    applied_groups: list[str] = field(default_factory=list)
    operations: int = 0
    skipped: list[str] = field(default_factory=list)
    op_ids: list[str] = field(default_factory=list)


def read_console(stick: Stick) -> list[dict]:
    path = stick.state / CONSOLE_FILE
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue  # torn last line after a power cut
        if rec.get("v") == 1 and "group" in rec:
            out.append(rec)
    return out


def pending_groups(stick: Stick) -> list[tuple[str, list[dict]]]:
    """Groups not yet applied and not undone, in console order."""
    records = read_console(stick)
    undone = {r["undo_of"] for r in records if r.get("type") == "undo"}
    applied = set(_applied(stick))
    groups: dict[str, list[dict]] = {}
    order: list[str] = []
    for r in records:
        if r.get("type") not in ("add", "remove"):
            continue
        g = r["group"]
        if g not in groups:
            groups[g] = []
            order.append(g)
        groups[g].append(r)
    return [(g, groups[g]) for g in order if g not in undone and g not in applied]


def _applied(stick: Stick) -> list[str]:
    f = stick.state / APPLIED_FILE
    return json.loads(f.read_text())["groups"] if f.exists() else []


def _resolve_track(lib: Library, rec: dict) -> int | None:
    tracks = lib.tracks()
    t = tracks.get(rec.get("track_id"))
    if t is not None and (not rec.get("track_path") or t.file_path == rec["track_path"]):
        return t.id
    for t in tracks.values():
        if t.file_path == rec.get("track_path"):
            return t.id
    return None


def _resolve_playlist(lib: Library, rec: dict) -> int | None:
    nodes = lib.nodes()
    n = nodes.get(rec.get("playlist_id"))
    want = rec.get("playlist_path")
    if n is not None and not n.is_folder and (not want or "/".join(lib.path(n.id)) == want):
        return n.id
    for n in lib.walk():
        if not n.is_folder and "/".join(lib.path(n.id)) == want:
            return n.id
    return None


def apply_console(stick: Stick, *, dry_run: bool = False) -> ApplyReport:
    report = ApplyReport()
    groups = pending_groups(stick)
    if not groups:
        return report
    s = stick.session()
    for gid, ops in groups:
        for rec in ops:
            tid, pid = _resolve_track(s.lib, rec), _resolve_playlist(s.lib, rec)
            label = f"{rec['type']} {rec.get('track_path')} -> {rec.get('playlist_path')}"
            if tid is None or pid is None:
                report.skipped.append(f"{label}: not found on this export")
                continue
            present = tid in s.lib.playlist_track_ids(pid)
            try:
                if rec["type"] == "add" and not present:
                    s.run("add_tracks", pid, [tid])
                elif rec["type"] == "remove" and present:
                    s.run("remove_tracks", pid, [tid])
                else:
                    continue  # already in the wanted state
            except LibraryError as exc:
                report.skipped.append(f"{label}: {exc}")
                continue
            report.operations += 1
        report.applied_groups.append(gid)
    if dry_run:
        return report
    if s.ops:
        report.op_ids = s.commit()
    done = _applied(stick) + report.applied_groups
    _write_durable(stick.state / APPLIED_FILE, json.dumps({"groups": done}).encode())
    return report


# -- quick destinations ---------------------------------------------------------

def read_quick(stick: Stick) -> list[str]:
    f = stick.state / QUICK_FILE
    if not f.exists():
        return []
    return [line.strip() for line in f.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]


def write_quick(stick: Stick, paths: list[str]) -> list[str]:
    if not 1 <= len(paths) <= MAX_QUICK:
        raise LibraryError(f"choose between 1 and {MAX_QUICK} destinations")
    lib = stick.session().lib
    known = {"/".join(lib.path(n.id)): n for n in lib.walk() if not n.is_folder}
    by_name: dict[str, list[str]] = {}
    for p, n in known.items():
        by_name.setdefault(n.name, []).append(p)
    resolved = []
    for p in paths:
        if p in known:
            resolved.append(p)
        elif len(by_name.get(p, [])) == 1:
            resolved.append(by_name[p][0])
        else:
            raise LibraryError(f"playlist '{p}' not found or ambiguous; use its full path")
    stick.state.mkdir(exist_ok=True)
    body = "# RX3 Library Manager quick destinations, one playlist path per line\n"
    _write_durable(stick.state / QUICK_FILE, (body + "\n".join(resolved) + "\n").encode())
    return resolved


def ensure_state_dir(root: str | Path) -> None:
    (Path(root) / "RX3LM").mkdir(exist_ok=True)

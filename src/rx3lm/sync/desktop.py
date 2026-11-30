"""Desktop-side model, track matching and the sync planner.

The planner turns (baseline, current stick, desktop Collection) into a list of
minimal actions on the desktop Collection plus a list of conflicts that need an
explicit user decision. It never proposes importing audio, never touches
tracks, never deletes a desktop playlist that was edited on the desktop.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from .merge import merge_tracks
from .snapshot import Snapshot, SnapTrack, usb_changes


@dataclass
class DesktopTrack:
    id: str
    path: str          # absolute path on the computer
    title: str
    artist: str
    file_size: int
    duration: int

    @property
    def filename(self) -> str:
        return self.path.replace("\\", "/").rsplit("/", 1)[-1]


@dataclass
class DesktopNode:
    id: str
    parent_id: str     # "root" for top level
    name: str
    is_folder: bool
    tracks: list[str] = field(default_factory=list)  # desktop track ids


class DesktopLibrary(Protocol):
    def tracks(self) -> dict[str, DesktopTrack]: ...
    def nodes(self) -> dict[str, DesktopNode]: ...
    def apply(self, actions: list["Action"]) -> dict[str, str]: ...


ROOT = "root"


@dataclass
class Action:
    kind: str                      # create | delete | rename | move | set_tracks
    target: str                    # desktop node id, or "new:<usb id>"
    name: str | None = None
    parent: str | None = None
    is_folder: bool = False
    tracks: list[str] | None = None
    note: str = ""


@dataclass
class SyncPlan:
    actions: list[Action] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    unmatched_tracks: list[str] = field(default_factory=list)
    ambiguous_tracks: list[str] = field(default_factory=list)
    mapping: dict[int, str] = field(default_factory=dict)  # usb node id -> desktop id
    conflict_items: list[tuple[int, str]] = field(default_factory=list)  # (usb id, message)

    def conflict(self, usb_id: int, message: str) -> None:
        self.conflicts.append(message)
        self.conflict_items.append((usb_id, message))

    @property
    def clean(self) -> bool:
        return not self.conflicts

    def summary(self) -> str:
        lines = [f"{len(self.actions)} action(s), {len(self.conflicts)} conflict(s), "
                 f"{len(self.unmatched_tracks)} unmatched track(s)"]
        for a in self.actions:
            extra = f" ({len(a.tracks)} tracks)" if a.tracks is not None else ""
            lines.append(f"  {a.kind:10s} {a.name or a.target}{extra} {a.note}".rstrip())
        for c in self.conflicts:
            lines.append(f"  CONFLICT: {c}")
        for t in self.unmatched_tracks[:20]:
            lines.append(f"  unmatched: {t}")
        return "\n".join(lines)


# -- track matching -------------------------------------------------------------

def match_tracks(usb: dict[int, SnapTrack], desk: dict[str, DesktopTrack]):
    """Map USB file_path -> desktop track id.

    1. file name + file size (exact)
    2. title + artist + duration (+-1 s)
    Ambiguous candidates are reported, never guessed.
    """
    by_name_size: dict[tuple[str, int], list[str]] = {}
    by_meta: dict[tuple[str, str], list[DesktopTrack]] = {}
    for t in desk.values():
        by_name_size.setdefault((t.filename.casefold(), t.file_size), []).append(t.id)
        by_meta.setdefault((t.title.casefold(), t.artist.casefold()), []).append(t)
    mapping, unmatched, ambiguous = {}, [], []
    for t in usb.values():
        cands = by_name_size.get((t.filename.casefold(), t.file_size), [])
        if len(cands) == 1:
            mapping[t.file_path] = cands[0]
            continue
        if len(cands) > 1:
            ambiguous.append(t.file_path)
            continue
        meta = [d for d in by_meta.get((t.title.casefold(), t.artist.casefold()), [])
                if abs(d.duration - t.duration) <= 1]
        if len(meta) == 1:
            mapping[t.file_path] = meta[0].id
        elif meta:
            ambiguous.append(t.file_path)
        else:
            unmatched.append(t.file_path)
    return mapping, unmatched, ambiguous


def desktop_path(nodes: dict[str, DesktopNode], nid: str) -> tuple[str, ...]:
    out, cur = [], nodes.get(nid)
    while cur is not None:
        out.append(cur.name)
        cur = nodes.get(cur.parent_id)
    return tuple(reversed(out))


# -- planner -----------------------------------------------------------------------

def plan_sync(base: Snapshot, current: Snapshot, desktop: DesktopLibrary,
              *, saved_mapping: dict[int, str] | None = None,
              resolutions: dict[int, str] | None = None) -> SyncPlan:
    """Compute desktop actions. ``resolutions`` maps usb node id to one of
    'console' (stick wins), 'desktop' (desktop wins) or 'skip'."""
    resolutions = resolutions or {}
    plan = SyncPlan()
    dnodes = desktop.nodes()
    dtracks = desktop.tracks()
    all_usb = {**base.tracks, **current.tracks}
    tmap, plan.unmatched_tracks, plan.ambiguous_tracks = match_tracks(all_usb, dtracks)
    rev = {}
    for k, v in tmap.items():
        rev.setdefault(v, k)

    def to_desktop(keys: list[str]) -> list[str]:
        return [tmap[k] for k in keys if k in tmap]

    def to_keys(dids: list[str]) -> list[str]:
        return [rev.get(d, f"desktop:{d}") for d in dids]

    def from_keys(keys: list[str]) -> list[str]:
        return [k.split(":", 1)[1] if k.startswith("desktop:") else tmap[k]
                for k in keys if k.startswith("desktop:") or k in tmap]

    # Map baseline nodes to desktop nodes by full path + kind.
    by_path: dict[tuple[tuple[str, ...], bool], list[str]] = {}
    for nid in dnodes:
        by_path.setdefault((desktop_path(dnodes, nid), dnodes[nid].is_folder), []).append(nid)
    mapping: dict[int, str] = dict(saved_mapping or {})
    for nid, node in base.nodes.items():
        if nid in mapping and mapping[nid] in dnodes:
            continue
        cands = by_path.get((base.path(nid), node.is_folder), [])
        if len(cands) == 1:
            mapping[nid] = cands[0]
        elif len(cands) > 1:
            plan.conflict(nid, f"'{'/'.join(base.path(nid))}' exists {len(cands)} times on the desktop")
    plan.mapping = mapping

    def parent_target(usb_parent: int) -> str | None:
        if usb_parent == 0:
            return ROOT
        if usb_parent in mapping:
            return mapping[usb_parent]
        if usb_parent in current.nodes and usb_parent not in base.nodes:
            return f"new:{usb_parent}"
        return None

    changes = usb_changes(base, current)
    # Parents before children for creations; children before parents for deletions.
    creations = sorted((c for c in changes if c.kind == "created"), key=lambda c: len(c.new_path))
    deletions = sorted((c for c in changes if c.kind == "deleted"), key=lambda c: -len(c.base_path))
    modifications = [c for c in changes if c.kind == "modified"]

    for c in creations:
        label = "/".join(c.new_path)
        if resolutions.get(c.usb_id) == "skip":
            continue
        route = resolutions.get(c.usb_id, "")
        if route.startswith("into:") and not c.is_folder:
            # Route D: a console-made playlist (e.g. native "TAG LIST 003")
            # is poured into an existing desktop playlist instead of created.
            into = route.split(":", 1)[1]
            if into not in dnodes:
                # Accept a playlist name or FOLDER/NAME path instead of an internal id.
                hits = [k for k, n in dnodes.items() if not n.is_folder and
                        (n.name == into or "/".join(desktop_path(dnodes, k)) == into)]
                into = hits[0] if len(hits) == 1 else into
            if into not in dnodes or dnodes[into].is_folder:
                plan.conflict(c.usb_id, f"'{label}': routing target {into} is not a desktop playlist")
                continue
            merged = merge_tracks([], c.new_tracks, to_keys(dnodes[into].tracks))
            plan.actions.append(Action("set_tracks", into, name="/".join(desktop_path(dnodes, into)),
                                       tracks=from_keys(merged.tracks),
                                       note=f"routed from console '{label}'"))
            mapping[c.usb_id] = into
            continue
        parent = parent_target(current.nodes[c.usb_id].parent_id)
        if parent is None:
            plan.conflict(c.usb_id, f"cannot place new '{label}': its folder is missing on the desktop")
            continue
        existing = by_path.get((c.new_path, c.is_folder), [])
        if existing and not c.is_folder and resolutions.get(c.usb_id) != "console":
            plan.conflict(c.usb_id, f"new console playlist '{label}' already exists on the desktop "
                                  f"(choose 'console' to merge into it, or 'skip')")
            continue
        if existing and c.is_folder:
            mapping[c.usb_id] = existing[0]
            continue
        if existing:
            mapping[c.usb_id] = existing[0]
            merged = merge_tracks([], c.new_tracks, to_keys(dnodes[existing[0]].tracks))
            plan.actions.append(Action("set_tracks", existing[0], name=label,
                                       tracks=from_keys(merged.tracks), note="merge into existing"))
            continue
        plan.actions.append(Action("create", f"new:{c.usb_id}", name=c.new_path[-1], parent=parent,
                                   is_folder=c.is_folder,
                                   tracks=None if c.is_folder else to_desktop(c.new_tracks)))

    for c in modifications:
        label = "/".join(c.base_path)
        res = resolutions.get(c.usb_id)
        if res == "skip":
            continue
        did = mapping.get(c.usb_id)
        if did is None or did not in dnodes:
            if res == "console":
                parent = parent_target(current.nodes[c.usb_id].parent_id)
                plan.actions.append(Action("create", f"new:{c.usb_id}", name=c.new_path[-1],
                                           parent=parent or ROOT, is_folder=c.is_folder,
                                           tracks=None if c.is_folder else to_desktop(c.new_tracks),
                                           note="recreated (was deleted on desktop)"))
            else:
                plan.conflict(c.usb_id, f"'{label}' was edited on the console but no longer exists "
                                      f"on the desktop (choose 'console' to recreate, or 'skip')")
            continue
        dnode = dnodes[did]
        if c.renamed and dnode.name != c.new_path[-1]:
            if dnode.name == c.base_path[-1] or res == "console":
                plan.actions.append(Action("rename", did, name=c.new_path[-1]))
            elif res != "desktop":
                plan.conflict(c.usb_id, f"'{label}' renamed to '{c.new_path[-1]}' on the console and "
                                      f"to '{dnode.name}' on the desktop")
        if c.moved:
            new_parent = parent_target(current.nodes[c.usb_id].parent_id)
            base_parent = parent_target(base.nodes[c.usb_id].parent_id)
            if new_parent and new_parent != dnode.parent_id:
                if dnode.parent_id == base_parent or res == "console":
                    plan.actions.append(Action("move", did, parent=new_parent))
                elif res != "desktop":
                    plan.conflict(c.usb_id, f"'{label}' moved to different folders on each side")
        if c.membership_changed and not c.is_folder:
            theirs = to_keys(dnode.tracks)
            pref = {"console": "ours", "desktop": "theirs"}.get(res or "")
            m = merge_tracks(c.base_tracks, c.new_tracks, theirs, order_preference=pref)
            if m.conflicts:
                for x in m.conflicts:
                    plan.conflict(c.usb_id, f"'{label}': {x}")
                continue
            final = from_keys(m.tracks)
            if final != dnode.tracks:
                plan.actions.append(Action("set_tracks", did, name=label, tracks=final,
                                           note=f"+{len(m.added_ours)} -{len(m.removed_ours)} from console"))

    deleted: set[str] = set()
    for c in deletions:
        label = "/".join(c.base_path)
        res = resolutions.get(c.usb_id)
        did = mapping.get(c.usb_id)
        if res == "skip" or did is None or did not in dnodes:
            continue  # already gone on the desktop: nothing to do
        dnode = dnodes[did]
        if c.is_folder:
            kids = {n.id for n in dnodes.values() if n.parent_id == did}
            if kids - deleted:
                plan.conflict(c.usb_id, f"folder '{label}' was deleted on the console but still "
                                      f"holds desktop content; delete it manually if wanted")
                continue
            plan.actions.append(Action("delete", did, name=label))
            deleted.add(did)
            continue
        if to_keys(dnode.tracks) == c.base_tracks or res == "console":
            plan.actions.append(Action("delete", did, name=label))
            deleted.add(did)
        elif res != "desktop":
            plan.conflict(c.usb_id, f"'{label}' was deleted on the console but changed on the desktop")
    return plan


# -- reference in-memory desktop (tests, dry runs) ------------------------------------

class MemoryDesktop:
    def __init__(self, tracks: list[DesktopTrack], nodes: list[DesktopNode]):
        self._tracks = {t.id: t for t in tracks}
        self._nodes = {n.id: n for n in nodes}
        self._next = 1

    def tracks(self) -> dict[str, DesktopTrack]:
        return dict(self._tracks)

    def nodes(self) -> dict[str, DesktopNode]:
        return {k: DesktopNode(v.id, v.parent_id, v.name, v.is_folder, list(v.tracks))
                for k, v in self._nodes.items()}

    def apply(self, actions: list[Action]) -> dict[str, str]:
        created: dict[str, str] = {}
        for a in actions:
            target = created.get(a.target, a.target)
            if a.kind == "create":
                nid = f"d{1000 + self._next}"
                self._next += 1
                parent = created.get(a.parent, a.parent)
                self._nodes[nid] = DesktopNode(nid, parent, a.name, a.is_folder, list(a.tracks or []))
                created[a.target] = nid
            elif a.kind == "delete":
                doomed = [target]
                while doomed:
                    cur = doomed.pop()
                    doomed += [n.id for n in self._nodes.values() if n.parent_id == cur]
                    self._nodes.pop(cur, None)
            elif a.kind == "rename":
                self._nodes[target].name = a.name
            elif a.kind == "move":
                self._nodes[target].parent_id = created.get(a.parent, a.parent)
            elif a.kind == "set_tracks":
                self._nodes[target].tracks = list(a.tracks)
            else:
                raise ValueError(a.kind)
        return created

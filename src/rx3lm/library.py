"""High-level playlist operations over one export.pdb edit session.

Every public operation:

* validates its arguments against the current state BEFORE touching bytes;
* touches only the playlist tree (table 7) and playlist entries (table 8);
* returns an ``Op`` record carrying both the intent and the exact data
  needed to invert it (for undo and for the desktop sync journal).

Nothing here does I/O. ``rx3lm.storage.Session`` commits the result.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Iterable

from .pdb.editor import PdbEditor
from .pdb.reader import PlaylistEntry, PlaylistNode, Table, Track


class LibraryError(Exception):
    """Refused operation; the database is untouched."""


@dataclass
class Op:
    type: str
    params: dict
    inverse: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"type": self.type, "params": self.params, "inverse": self.inverse}


class Library:
    def __init__(self, editor: PdbEditor):
        self.ed = editor

    # -- queries -------------------------------------------------------------

    @property
    def r(self):
        return self.ed.reader

    def tracks(self) -> dict[int, Track]:
        return {t.id: t for t in self.r.tracks()}

    def nodes(self) -> dict[int, PlaylistNode]:
        return {n.id: n for n in self.r.playlist_tree()}

    def children(self, parent_id: int) -> list[PlaylistNode]:
        return sorted((n for n in self.r.playlist_tree() if n.parent_id == parent_id),
                      key=lambda n: (n.sort_order, n.id))

    def entries(self, playlist_id: int) -> list[PlaylistEntry]:
        return sorted((e for e in self.r.playlist_entries() if e.playlist_id == playlist_id),
                      key=lambda e: e.entry_index)

    def playlist_track_ids(self, playlist_id: int) -> list[int]:
        return [e.track_id for e in self.entries(playlist_id)]

    def path(self, node_id: int) -> list[str]:
        nodes, out = self.nodes(), []
        cur = nodes.get(node_id)
        while cur is not None:
            out.append(cur.name)
            cur = nodes.get(cur.parent_id) if cur.parent_id else None
        return list(reversed(out))

    def containing_playlists(self, track_id: int) -> list[int]:
        """Playlist ids (in tree order) that contain ``track_id``."""
        found = {e.playlist_id for e in self.r.playlist_entries() if e.track_id == track_id}
        return [n.id for n in self.walk() if n.id in found]

    def walk(self, parent_id: int = 0) -> list[PlaylistNode]:
        out = []
        for n in self.children(parent_id):
            out.append(n)
            if n.is_folder:
                out.extend(self.walk(n.id))
        return out

    def find(self, query: str) -> list[PlaylistNode]:
        q = query.casefold()
        return [n for n in self.walk() if not n.is_folder and q in n.name.casefold()]

    # -- guards ---------------------------------------------------------------

    def _playlist(self, pid: int) -> PlaylistNode:
        node = self.nodes().get(pid)
        if node is None:
            raise LibraryError(f"playlist {pid} does not exist")
        if node.is_folder:
            raise LibraryError(f"'{node.name}' is a folder, not a playlist")
        return node

    def _folder_or_root(self, fid: int) -> None:
        if fid == 0:
            return
        node = self.nodes().get(fid)
        if node is None or not node.is_folder:
            raise LibraryError(f"folder {fid} does not exist")

    def _tracks_exist(self, track_ids: Iterable[int]) -> None:
        known = self.tracks()
        missing = [t for t in track_ids if t not in known]
        if missing:
            raise LibraryError(f"unknown track id(s): {missing}")

    @staticmethod
    def _check_name(name: str) -> str:
        name = name.strip()
        if not name:
            raise LibraryError("name must not be empty")
        if len(name) > 255:
            raise LibraryError("name too long (max 255 characters)")
        if any(ord(c) < 0x20 for c in name):
            raise LibraryError("name contains control characters")
        return name

    # -- membership -------------------------------------------------------------

    def add_tracks(self, playlist_id: int, track_ids: list[int], *,
                   allow_duplicates: bool = False) -> Op:
        self._playlist(playlist_id)
        self._tracks_exist(track_ids)
        current = self.entries(playlist_id)
        present = {e.track_id for e in current}
        next_idx = max((e.entry_index for e in current), default=0) + 1
        added, skipped = [], []
        for tid in track_ids:
            if tid in present and not allow_duplicates:
                skipped.append(tid)
                continue
            self.ed.append_playlist_entry(next_idx, tid, playlist_id)
            added.append([next_idx, tid])
            present.add(tid)
            next_idx += 1
        return Op("add", {"playlist": playlist_id, "tracks": track_ids,
                          "skipped_duplicates": skipped},
                  {"remove_entries": [{"playlist": playlist_id, "entry_index": i,
                                       "track": t} for i, t in added]})

    def remove_tracks(self, playlist_id: int, track_ids: list[int]) -> Op:
        """Remove every occurrence of the given tracks from ONE playlist."""
        self._playlist(playlist_id)
        wanted = set(track_ids)
        victims = [e for e in self.entries(playlist_id) if e.track_id in wanted]
        missing = wanted - {e.track_id for e in victims}
        if missing:
            raise LibraryError(f"track(s) {sorted(missing)} not in playlist {playlist_id}")
        for e in victims:
            self.ed.delete_row(e.ref)
        return Op("remove", {"playlist": playlist_id, "tracks": track_ids},
                  {"restore_entries": [{"playlist": playlist_id,
                                        "entry_index": e.entry_index,
                                        "track": e.track_id} for e in victims]})

    def move_tracks(self, src: int, dst: int, track_ids: list[int]) -> Op:
        """Add to ``dst`` then remove from ``src`` — one transaction."""
        if src == dst:
            raise LibraryError("source and destination are the same playlist")
        self._playlist(src)
        self._playlist(dst)
        src_tracks = set(self.playlist_track_ids(src))
        missing = [t for t in track_ids if t not in src_tracks]
        if missing:
            raise LibraryError(f"track(s) {missing} not in source playlist {src}")
        add = self.add_tracks(dst, track_ids)
        rem = self.remove_tracks(src, track_ids)
        return Op("move", {"src": src, "dst": dst, "tracks": track_ids,
                           "already_in_destination": add.params["skipped_duplicates"]},
                  {**add.inverse, **rem.inverse})

    def reorder(self, playlist_id: int, new_order: list[int]) -> Op:
        """Rewrite entry order. ``new_order`` lists the CURRENT entry indexes
        in their new sequence; entries are renumbered 1..n in place."""
        self._playlist(playlist_id)
        entries = self.entries(playlist_id)
        by_idx = {e.entry_index: e for e in entries}
        if sorted(new_order) != sorted(by_idx):
            raise LibraryError("new order must be a permutation of current entries")
        before = [[e.entry_index, e.track_id] for e in entries]
        # Two-phase renumber avoids transient duplicate indexes being visible
        # to a validator; both phases live in the same transaction anyway.
        offset = 0x40000000
        for pos, idx in enumerate(new_order, start=1):
            self.ed.patch_u32(by_idx[idx].ref, 0, offset + pos)
        for e in self.entries(playlist_id):
            self.ed.patch_u32(e.ref, 0, e.entry_index - offset)
        return Op("reorder", {"playlist": playlist_id, "order": new_order},
                  {"set_indexes": {"playlist": playlist_id, "entries": before}})

    def move_track_position(self, playlist_id: int, from_pos: int, to_pos: int) -> Op:
        order = [e.entry_index for e in self.entries(playlist_id)]
        if not (1 <= from_pos <= len(order) and 1 <= to_pos <= len(order)):
            raise LibraryError("position out of range")
        idx = order.pop(from_pos - 1)
        order.insert(to_pos - 1, idx)
        return self.reorder(playlist_id, order)

    # -- tree -------------------------------------------------------------------

    def _next_node_id(self) -> int:
        live = [n.id for n in self.r.playlist_tree()]
        # Never reuse an id of a deleted row on this stick: keeps journal
        # references unambiguous.
        dead = []
        for ref in self.r.row_refs(Table.PLAYLIST_TREE, include_deleted=True):
            dead.append(struct.unpack_from("<I", self.ed.buf, ref.offset + 12)[0])
        return max(live + dead, default=0) + 1

    def create(self, name: str, parent_id: int = 0, *, folder: bool = False) -> Op:
        name = self._check_name(name)
        self._folder_or_root(parent_id)
        if any(n.name == name and n.is_folder == folder for n in self.children(parent_id)):
            raise LibraryError(f"'{name}' already exists in this folder")
        nid = self._next_node_id()
        order = max((n.sort_order for n in self.children(parent_id)), default=-1) + 1
        self.ed.append_playlist_node(nid, parent_id, order, folder, name)
        return Op("create", {"id": nid, "name": name, "parent": parent_id,
                             "folder": folder, "sort_order": order},
                  {"delete_node": nid})

    def rename(self, node_id: int, name: str) -> Op:
        name = self._check_name(name)
        node = self.nodes().get(node_id)
        if node is None:
            raise LibraryError(f"node {node_id} does not exist")
        if name == node.name:
            raise LibraryError("name unchanged")
        if any(n.name == name and n.is_folder == node.is_folder and n.id != node_id
               for n in self.children(node.parent_id)):
            raise LibraryError(f"'{name}' already exists in this folder")
        # Variable-size update = delete + append, same id (rekordbox semantics).
        self.ed.delete_row(node.ref)
        self.ed.append_playlist_node(node.id, node.parent_id, node.sort_order,
                                     node.is_folder, name)
        return Op("rename", {"id": node_id, "name": name},
                  {"rename": {"id": node_id, "name": node.name}})

    def delete(self, node_id: int, *, recursive: bool = False) -> Op:
        """Delete a playlist (entries go with it) or a folder. Tracks and
        audio files are never touched."""
        nodes = self.nodes()
        node = nodes.get(node_id)
        if node is None:
            raise LibraryError(f"node {node_id} does not exist")
        doomed = [node]
        if node.is_folder:
            sub = self.walk(node_id)
            if sub and not recursive:
                raise LibraryError(f"folder '{node.name}' is not empty")
            doomed += sub
        snapshot = []
        for n in doomed:
            ents = self.entries(n.id) if not n.is_folder else []
            snapshot.append({"id": n.id, "parent": n.parent_id, "sort_order": n.sort_order,
                             "folder": n.is_folder, "name": n.name,
                             "entries": [[e.entry_index, e.track_id] for e in ents]})
            for e in ents:
                self.ed.delete_row(e.ref)
            self.ed.delete_row(n.ref)
        return Op("delete", {"id": node_id, "recursive": recursive},
                  {"recreate": snapshot})

    def move_node(self, node_id: int, new_parent: int, position: int | None = None) -> Op:
        node = self.nodes().get(node_id)
        if node is None:
            raise LibraryError(f"node {node_id} does not exist")
        self._folder_or_root(new_parent)
        if node.is_folder and (new_parent == node_id or
                               any(n.id == new_parent for n in self.walk(node_id))):
            raise LibraryError("cannot move a folder into itself")
        siblings = [n for n in self.children(new_parent) if n.id != node_id]
        if position is None:
            position = len(siblings)
        position = max(0, min(position, len(siblings)))
        siblings.insert(position, node)
        before = {"parent": node.parent_id,
                  "orders": {n.id: n.sort_order for n in self.children(node.parent_id)}}
        before["orders"].update({n.id: n.sort_order for n in self.children(new_parent)})
        if node.parent_id != new_parent:
            self.ed.patch_u32(node.ref, 0, new_parent)
        current = self.nodes()
        for order, sib in enumerate(siblings):
            if current[sib.id].sort_order != order:
                self.ed.patch_u32(current[sib.id].ref, 8, order)
        return Op("move_node", {"id": node_id, "parent": new_parent, "position": position},
                  {"restore_tree": {"id": node_id, **{"parent": before["parent"]},
                                    "orders": {str(k): v for k, v in before["orders"].items()}}})

    # -- undo -------------------------------------------------------------------

    def apply_inverse(self, inverse: dict) -> Op:
        """Apply the inverse recorded in an earlier ``Op``."""
        if "remove_entries" in inverse or "restore_entries" in inverse:
            for item in inverse.get("remove_entries", []):
                match = [e for e in self.entries(item["playlist"])
                         if e.entry_index == item["entry_index"] and e.track_id == item["track"]]
                if not match:
                    raise LibraryError("cannot undo: entry changed since")
                self.ed.delete_row(match[0].ref)
            for item in inverse.get("restore_entries", []):
                self._playlist(item["playlist"])
                if any(e.entry_index == item["entry_index"] for e in self.entries(item["playlist"])):
                    raise LibraryError("cannot undo: entry slot reused since")
                self.ed.append_playlist_entry(item["entry_index"], item["track"], item["playlist"])
            return Op("undo", {}, {})
        if "set_indexes" in inverse:
            spec = inverse["set_indexes"]
            want = {t: i for i, t in spec["entries"]}
            ents = self.entries(spec["playlist"])
            if sorted(e.track_id for e in ents) != sorted(want):
                raise LibraryError("cannot undo: playlist changed since")
            order = sorted(ents, key=lambda e: want[e.track_id])
            self.reorder(spec["playlist"], [e.entry_index for e in order])
            return Op("undo", {}, {})
        if "delete_node" in inverse:
            nid = inverse["delete_node"]
            if self.entries(nid) or self.children(nid):
                raise LibraryError("cannot undo create: playlist is no longer empty")
            self.ed.delete_row(self.nodes()[nid].ref)
            return Op("undo", {}, {})
        if "rename" in inverse:
            self.rename(inverse["rename"]["id"], inverse["rename"]["name"])
            return Op("undo", {}, {})
        if "recreate" in inverse:
            existing = self.nodes()
            for n in inverse["recreate"]:
                if n["id"] in existing:
                    raise LibraryError("cannot undo delete: id in use")
            for n in inverse["recreate"]:
                self.ed.append_playlist_node(n["id"], n["parent"], n["sort_order"],
                                             n["folder"], n["name"])
                for idx, tid in n["entries"]:
                    self.ed.append_playlist_entry(idx, tid, n["id"])
            return Op("undo", {}, {})
        if "restore_tree" in inverse:
            spec = inverse["restore_tree"]
            node = self.nodes()[spec["id"]]
            if node.parent_id != spec["parent"]:
                self.ed.patch_u32(node.ref, 0, spec["parent"])
            current = self.nodes()
            for sid, order in spec["orders"].items():
                n = current.get(int(sid))
                if n and n.sort_order != order:
                    self.ed.patch_u32(n.ref, 8, order)
            return Op("undo", {}, {})
        raise LibraryError(f"unknown inverse: {sorted(inverse)}")

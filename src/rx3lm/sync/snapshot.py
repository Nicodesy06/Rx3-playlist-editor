"""Logical snapshots of a Device Library and the USB-side changeset.

The changeset is computed as a *state diff* between the baseline (the pristine
export kept by ``storage``) and the current export.pdb. That captures edits
made by this tool AND playlists created natively by the RX3 (Tag List ->
CREATE PLAYLIST), which never pass through our journal. The journal remains
the audit trail and the idempotency key store.

Track identity on the stick is the USB ``file_path`` (stable for a given
export); playlist identity is the playlist-tree id, which this tool never
reassigns (rekordbox may on re-export, which is why a re-export starts a new
baseline).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..pdb.reader import PdbReader


@dataclass
class SnapTrack:
    id: int
    file_path: str
    filename: str
    title: str
    artist: str
    file_size: int
    duration: int


@dataclass
class SnapNode:
    id: int
    parent_id: int
    name: str
    is_folder: bool
    sort_order: int
    tracks: list[str] = field(default_factory=list)  # USB file paths, in order


@dataclass
class Snapshot:
    tracks: dict[int, SnapTrack]
    nodes: dict[int, SnapNode]

    def path(self, node_id: int) -> tuple[str, ...]:
        out, cur = [], self.nodes.get(node_id)
        while cur is not None:
            out.append(cur.name)
            cur = self.nodes.get(cur.parent_id) if cur.parent_id else None
        return tuple(reversed(out))

    def to_dict(self) -> dict:
        return {"playlists": [{"id": n.id, "path": list(self.path(n.id)), "folder": n.is_folder,
                               "tracks": n.tracks} for n in self.nodes.values()]}


def snapshot(data: bytes) -> Snapshot:
    r = PdbReader(data)
    artists = {a.id: a.name for a in r.artists()}
    tracks = {t.id: SnapTrack(t.id, t.file_path, t.filename, t.title,
                              artists.get(t.artist_id, ""), t.file_size, t.duration)
              for t in r.tracks()}
    nodes = {n.id: SnapNode(n.id, n.parent_id, n.name, n.is_folder, n.sort_order)
             for n in r.playlist_tree()}
    for e in sorted(r.playlist_entries(), key=lambda e: (e.playlist_id, e.entry_index)):
        if e.playlist_id in nodes and e.track_id in tracks:
            nodes[e.playlist_id].tracks.append(tracks[e.track_id].file_path)
    return Snapshot(tracks, nodes)


@dataclass
class PlaylistChange:
    usb_id: int
    kind: str                     # created | deleted | modified
    base_path: tuple[str, ...] | None
    new_path: tuple[str, ...] | None
    is_folder: bool
    base_tracks: list[str]
    new_tracks: list[str]

    @property
    def renamed(self) -> bool:
        return (self.kind == "modified" and self.base_path is not None and
                self.new_path is not None and self.base_path[-1] != self.new_path[-1])

    @property
    def moved(self) -> bool:
        return (self.kind == "modified" and self.base_path is not None and
                self.new_path is not None and self.base_path[:-1] != self.new_path[:-1])

    @property
    def membership_changed(self) -> bool:
        return self.base_tracks != self.new_tracks


def usb_changes(base: Snapshot, current: Snapshot) -> list[PlaylistChange]:
    out = []
    for nid in sorted(set(base.nodes) | set(current.nodes)):
        b, c = base.nodes.get(nid), current.nodes.get(nid)
        if b and not c:
            out.append(PlaylistChange(nid, "deleted", base.path(nid), None, b.is_folder,
                                      b.tracks, []))
        elif c and not b:
            out.append(PlaylistChange(nid, "created", None, current.path(nid), c.is_folder,
                                      [], c.tracks))
        else:
            if base.path(nid) != current.path(nid) or b.tracks != c.tracks:
                out.append(PlaylistChange(nid, "modified", base.path(nid), current.path(nid),
                                          c.is_folder, b.tracks, c.tracks))
    return out

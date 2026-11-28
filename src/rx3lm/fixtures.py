"""Generate non-proprietary test sticks (synthetic tracks, no audio content).

``make_acceptance_stick`` builds the library required by the project's
acceptance test: INBOX 100, WARM UP 30, PEAK TIME 30, MAYBE 10, plus nested
folders, Unicode names and tracks sharing identical titles.
"""

from __future__ import annotations

import random
from pathlib import Path

from .pdb.blank import build_empty_pdb
from .pdb.editor import PdbEditor
from .pdb.tracks import append_artist, append_track

ARTISTS = ["Kollektiv Nord", "Señora Groove", "Ølstrøm", "東京 Deep", "DJ Same", "Mira K"]


def build_library(n_tracks: int = 200, playlists: dict[str, list[int]] | None = None,
                  *, seed: int = 7, folders: bool = True) -> bytes:
    rnd = random.Random(seed)
    ed = PdbEditor(build_empty_pdb())
    for i, name in enumerate(ARTISTS, start=1):
        append_artist(ed, i, name)
    for tid in range(1, n_tracks + 1):
        artist = rnd.randint(1, len(ARTISTS))
        # Every 25th track shares a title with another one ("identical names").
        title = "Untitled Groove" if tid % 25 == 0 else f"Track {tid:04d}"
        if tid % 40 == 0:
            title = f"Café Ñoño {tid}"
        append_track(ed, track_id=tid, title=title, artist_id=artist,
                     file_path=f"/Contents/{ARTISTS[artist - 1]}/Album/{tid:05d} {title}.mp3",
                     tempo=rnd.randint(11800, 13200), duration=rnd.randint(240, 480),
                     file_size=rnd.randint(6_000_000, 18_000_000),
                     analyze_path=f"/PIONEER/USBANLZ/P{tid:03d}/0000{tid:04X}/ANLZ0000.DAT")
    if playlists is None:
        playlists = acceptance_playlists()
    nid = 1
    parent = 0
    if folders:
        ed.append_playlist_node(nid, 0, 0, True, "SETS")
        parent = nid
        nid += 1
        ed.append_playlist_node(nid, 0, 1, True, "ARCHIVE")
        ed.append_playlist_node(nid + 1, nid, 0, True, "2025 · Ålesund")
        ed.append_playlist_node(nid + 2, nid + 1, 0, False, "Closing ☾")
        nid += 3
    for order, (name, tids) in enumerate(playlists.items()):
        ed.append_playlist_node(nid, parent, order, False, name)
        for idx, tid in enumerate(tids, start=1):
            ed.append_playlist_entry(idx, tid, nid)
        nid += 1
    return ed.finalize()


def acceptance_playlists() -> dict[str, list[int]]:
    return {
        "INBOX": list(range(1, 101)),
        "WARM UP": list(range(101, 131)),
        "PEAK TIME": list(range(131, 161)),
        "MAYBE": list(range(161, 171)),
    }


def write_stick(root: str | Path, pdb: bytes) -> Path:
    root = Path(root)
    target = root / "PIONEER" / "rekordbox"
    target.mkdir(parents=True, exist_ok=True)
    (target / "export.pdb").write_bytes(pdb)
    return root


def make_acceptance_stick(root: str | Path, n_tracks: int = 200) -> Path:
    return write_stick(root, build_library(n_tracks))


# -- desktop simulation (laboratory only) ---------------------------------------

def desktop_from_stick(pdb: bytes):
    """A MemoryDesktop mirroring what rekordbox's Collection looked like when
    it exported ``pdb`` (desktop ids differ from USB ids on purpose)."""
    from .sync.desktop import ROOT, DesktopNode, DesktopTrack, MemoryDesktop
    from .sync.snapshot import snapshot

    snap = snapshot(pdb)
    tracks = [DesktopTrack(f"c{t.id * 7}", f"/Users/dj/Music{t.file_path[len('/Contents'):]}",
                           t.title, t.artist, t.file_size, t.duration)
              for t in snap.tracks.values()]
    tid = {t.id: f"c{t.id * 7}" for t in snap.tracks.values()}
    by_path = {t.file_path: tid[t.id] for t in snap.tracks.values()}
    nodes = []
    for n in snap.nodes.values():
        parent = ROOT if n.parent_id == 0 else f"p{n.parent_id * 11}"
        nodes.append(DesktopNode(f"p{n.id * 11}", parent, n.name, n.is_folder,
                                 [by_path[k] for k in n.tracks]))
    return MemoryDesktop(tracks, nodes)


def export_from_desktop(desktop, usb_tracks_pdb: bytes) -> bytes:
    """Simulate a rekordbox re-export of the desktop Collection's playlists
    onto the stick. Track rows are rebuilt from the previous export (same audio
    on the stick); playlist ids are REASSIGNED in tree order, like rekordbox."""
    from .pdb.reader import PdbReader
    from .sync.desktop import ROOT

    r = PdbReader(usb_tracks_pdb)
    artists = {a.id: a.name for a in r.artists()}
    ed = PdbEditor(build_empty_pdb())
    for aid, name in artists.items():
        append_artist(ed, aid, name)
    old = r.tracks()
    for t in old:
        append_track(ed, track_id=t.id, title=t.title, artist_id=t.artist_id,
                     file_path=t.file_path, tempo=t.tempo, duration=t.duration,
                     file_size=t.file_size, analyze_path=t.analyze_path)
    by_fn = {(t.filename.casefold(), t.file_size): t.id for t in old}
    dtracks = desktop.tracks()
    nodes = desktop.nodes()
    next_id = [1]

    def emit(parent_desktop: str, parent_usb: int):
        kids = [n for n in nodes.values() if n.parent_id == parent_desktop]
        for order, n in enumerate(kids):
            nid = next_id[0]
            next_id[0] += 1
            ed.append_playlist_node(nid, parent_usb, order, n.is_folder, n.name)
            if n.is_folder:
                emit(n.id, nid)
            else:
                for idx, did in enumerate(n.tracks, start=1):
                    d = dtracks[did]
                    ed.append_playlist_entry(idx, by_fn[(d.filename.casefold(), d.file_size)], nid)

    emit(ROOT, 0)
    return ed.finalize()

"""Cross-checks against independent implementations and real rekordbox files.

* fragmede/rekordbox-pdb (Python, MIT) must read our edited files identically.
* rekordcrate (Rust, MPL-2.0) must list the same playlist tree.
* Real rekordbox exports (from those projects' test data) are edited with every
  operation and must stay valid and readable by both oracles.
"""

import shutil
import subprocess

import pytest

from conftest import real_exports
from rx3lm.library import Library
from rx3lm.pdb import PdbEditor, PdbReader, validate


def edited(data: bytes) -> bytes:
    L = Library(PdbEditor(data))
    tracks = sorted(L.tracks())
    if not tracks:
        new = L.create("RX3 EMPTY ☆").params["id"]
        L.rename(new, "RX3 EMPTY ★")
        return L.ed.finalize()
    a = L.create("RX3 A ☆").params["id"]
    b = L.create("RX3 B").params["id"]
    L.add_tracks(a, tracks[:5])
    L.move_tracks(a, b, tracks[:min(2, len(tracks))])
    L.rename(a, "RX3 A renamed — ünïcødé")
    if len(L.playlist_track_ids(a)) >= 3:
        L.move_track_position(a, 1, 3)
    existing = [n.id for n in L.walk() if not n.is_folder and n.id not in (a, b)]
    if existing and L.playlist_track_ids(existing[0]):
        L.remove_tracks(existing[0], L.playlist_track_ids(existing[0])[:1])
    return L.ed.finalize()


def compare_with_pypdb(pypdb, data: bytes):
    theirs = pypdb.Database(data)
    ours = PdbReader(data)
    assert sorted((n.id, n.parent_id, n.name, n.is_folder) for n in theirs.playlist_tree) == \
        sorted((n.id, n.parent_id, n.name, n.is_folder) for n in ours.playlist_tree())
    assert sorted((e.playlist_id, e.entry_index, e.track_id) for e in theirs.playlist_entries) == \
        sorted((e.playlist_id, e.entry_index, e.track_id) for e in ours.playlist_entries())
    assert sorted(t.id for t in theirs.tracks) == sorted(t.id for t in ours.tracks())


@pytest.mark.oracle
def test_pypdb_reads_our_files(pypdb, library_bytes):
    compare_with_pypdb(pypdb, library_bytes)
    compare_with_pypdb(pypdb, edited(library_bytes))


@pytest.mark.oracle
def test_rekordcrate_lists_our_tree(rekordcrate, library_bytes, tmp_path):
    data = edited(library_bytes)
    f = tmp_path / "export.pdb"
    f.write_bytes(data)
    out = subprocess.run([rekordcrate, "list-playlists", str(f)], capture_output=True,
                         text=True, check=True).stdout
    L = Library(PdbEditor(data))
    for n in L.walk():
        assert n.name in out
    assert out.count("♫") == len(PdbReader(data).playlist_entries())


@pytest.mark.oracle
@pytest.mark.parametrize("path", real_exports() or [None])
def test_edit_real_rekordbox_exports(path, pypdb, rekordcrate, tmp_path):
    if path is None:
        pytest.skip("no real exports configured (RX3LM_REAL_EXPORTS)")
    original = path.read_bytes()
    assert validate(original).ok, f"{path}: {validate(original)}"
    data = edited(original)
    rep = validate(data)
    assert rep.ok, rep
    compare_with_pypdb(pypdb, data)
    f = tmp_path / "export.pdb"
    f.write_bytes(data)
    subprocess.run([rekordcrate, "list-playlists", str(f)], capture_output=True, check=True)
    subprocess.run([rekordcrate, "dump-pdb", str(f)], capture_output=True, check=True)
    # Only playlist pages, header and newly allocated pages may differ.
    r0, r1 = PdbReader(original), PdbReader(data)
    allowed = {0} | {p.index for t in (7, 8) for p in r1.table_pages(t)}
    for i in range(len(original) // r0.page_size):
        if i not in allowed:
            assert original[i * 4096:(i + 1) * 4096] == data[i * 4096:(i + 1) * 4096], i

import pytest

from rx3lm.library import Library, LibraryError
from rx3lm.pdb import PdbEditor, PdbReader, Table, validate


def lib_for(data) -> Library:
    return Library(PdbEditor(data))


def ids(lib):
    return {n.name: n.id for n in lib.walk()}


def assert_valid(lib):
    rep = validate(lib.ed.finalize())
    assert rep.ok, rep


def non_playlist_pages_unchanged(before: bytes, after: bytes):
    """Every page outside tables 7/8 and the header page must be byte-identical:
    tracks, cues/beatgrid references, artwork, history, colours stay untouched."""
    r = PdbReader(before)
    allowed = {0}
    for t in (Table.PLAYLIST_TREE, Table.PLAYLIST_ENTRIES):
        allowed |= {p.index for p in PdbReader(after).table_pages(t)}
    ps = r.page_size
    for i in range(len(before) // ps):
        if i in allowed:
            continue
        assert before[i * ps:(i + 1) * ps] == after[i * ps:(i + 1) * ps], f"page {i} changed"


def test_add_no_duplicates(library_bytes):
    L = lib_for(library_bytes)
    p = ids(L)
    op = L.add_tracks(p["WARM UP"], [1, 2, 101])
    assert op.params["skipped_duplicates"] == [101]
    assert L.playlist_track_ids(p["WARM UP"])[-2:] == [1, 2]
    assert 1 in L.playlist_track_ids(p["INBOX"])  # copy, not move
    assert_valid(L)


def test_add_refuses_folder_and_unknown(library_bytes):
    L = lib_for(library_bytes)
    p = ids(L)
    with pytest.raises(LibraryError):
        L.add_tracks(p["SETS"], [1])
    with pytest.raises(LibraryError):
        L.add_tracks(p["INBOX"], [99999])
    assert not L.ed.modified


def test_move_preserves_other_memberships(library_bytes):
    L = lib_for(library_bytes)
    p = ids(L)
    L.add_tracks(p["MAYBE"], [5])
    L.move_tracks(p["INBOX"], p["WARM UP"], [5, 6])
    assert 5 not in L.playlist_track_ids(p["INBOX"])
    assert 5 in L.playlist_track_ids(p["WARM UP"])
    assert 5 in L.playlist_track_ids(p["MAYBE"])
    assert L.containing_playlists(5) == [p["WARM UP"], p["MAYBE"]]
    assert_valid(L)
    non_playlist_pages_unchanged(library_bytes, L.ed.finalize())


def test_move_requires_membership_in_source(library_bytes):
    L = lib_for(library_bytes)
    p = ids(L)
    with pytest.raises(LibraryError):
        L.move_tracks(p["INBOX"], p["WARM UP"], [150])
    with pytest.raises(LibraryError):
        L.move_tracks(p["INBOX"], p["INBOX"], [1])
    assert not L.ed.modified


def test_remove_only_from_selected_playlist(library_bytes):
    L = lib_for(library_bytes)
    p = ids(L)
    L.add_tracks(p["PEAK TIME"], [161])
    L.remove_tracks(p["MAYBE"], [161, 162])
    assert 161 in L.playlist_track_ids(p["PEAK TIME"])
    assert len(L.playlist_track_ids(p["MAYBE"])) == 8
    assert 161 in L.tracks()
    assert_valid(L)


def test_create_rename_delete(library_bytes):
    L = lib_for(library_bytes)
    p = ids(L)
    op = L.create("Après-minuit ✦", p["SETS"])
    new = op.params["id"]
    assert L.path(new) == ["SETS", "Après-minuit ✦"]
    with pytest.raises(LibraryError):
        L.create("Après-minuit ✦", p["SETS"])
    L.rename(new, "LATE")
    assert L.nodes()[new].name == "LATE" and L.nodes()[new].id == new
    L.add_tracks(new, [1, 2])
    L.delete(new)
    assert new not in L.nodes()
    assert 1 in L.tracks()
    assert_valid(L)


def test_rename_keeps_id_and_content(library_bytes):
    L = lib_for(library_bytes)
    p = ids(L)
    before = L.playlist_track_ids(p["INBOX"])
    L.rename(p["INBOX"], "INBOX 2026")
    assert L.playlist_track_ids(p["INBOX"]) == before
    assert L.nodes()[p["INBOX"]].sort_order == 0


def test_delete_folder_needs_recursive(library_bytes):
    L = lib_for(library_bytes)
    p = ids(L)
    with pytest.raises(LibraryError):
        L.delete(p["ARCHIVE"])
    L.delete(p["ARCHIVE"], recursive=True)
    assert "Closing ☾" not in ids(L)
    assert_valid(L)


def test_reorder_and_position(library_bytes):
    L = lib_for(library_bytes)
    p = ids(L)
    L.move_track_position(p["MAYBE"], 1, 10)
    assert L.playlist_track_ids(p["MAYBE"]) == list(range(162, 171)) + [161]
    assert [e.entry_index for e in L.entries(p["MAYBE"])] == list(range(1, 11))
    assert_valid(L)


def test_move_node_between_folders(library_bytes):
    L = lib_for(library_bytes)
    p = ids(L)
    L.move_node(p["MAYBE"], p["ARCHIVE"], 0)
    assert L.path(p["MAYBE"]) == ["ARCHIVE", "MAYBE"]
    assert [n.name for n in L.children(p["ARCHIVE"])][0] == "MAYBE"
    with pytest.raises(LibraryError):
        L.move_node(p["ARCHIVE"], p["2025 · Ålesund"])
    assert_valid(L)


@pytest.mark.parametrize("action", ["add", "remove", "move", "create", "rename",
                                    "delete", "reorder", "move_node"])
def test_every_inverse_restores_state(library_bytes, action):
    L = lib_for(library_bytes)
    p = ids(L)

    def state():
        return [(n.id, n.parent_id, n.sort_order, n.name, L.playlist_track_ids(n.id))
                for n in sorted(L.nodes().values(), key=lambda n: n.id)]

    s0 = state()
    op = {
        "add": lambda: L.add_tracks(p["MAYBE"], [1, 2, 3]),
        "remove": lambda: L.remove_tracks(p["INBOX"], [10, 50]),
        "move": lambda: L.move_tracks(p["INBOX"], p["PEAK TIME"], [3, 4]),
        "create": lambda: L.create("TMP"),
        "rename": lambda: L.rename(p["MAYBE"], "PERHAPS"),
        "delete": lambda: L.delete(p["ARCHIVE"], recursive=True),
        "reorder": lambda: L.move_track_position(p["WARM UP"], 3, 1),
        "move_node": lambda: L.move_node(p["MAYBE"], p["ARCHIVE"]),
    }[action]()
    assert state() != s0
    L.apply_inverse(op.inverse)
    assert state() == s0
    assert_valid(L)


def test_find_and_containing(library_bytes):
    L = lib_for(library_bytes)
    assert [n.name for n in L.find("peak")] == ["PEAK TIME"]
    assert [n.name for n in L.find("☾")] == ["Closing ☾"]


@pytest.mark.parametrize("bad", ["", "   ", "a\x01b", "x" * 300])
def test_invalid_names(library_bytes, bad):
    with pytest.raises(LibraryError):
        lib_for(library_bytes).create(bad)

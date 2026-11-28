import struct

import pytest

from rx3lm.pdb import PdbEditor, PdbReader, Table, build_empty_pdb, validate
from rx3lm.pdb import strings
from rx3lm.pdb.reader import FLAG_HAS_DELETIONS


@pytest.mark.parametrize("text", ["", "INBOX", "x" * 126, "x" * 127, "y" * 3000,
                                  "PEAK TIME ☾", "東京 Deep", "Ålesund · ñ", "\U0001F3B5 emoji"])
def test_string_roundtrip(text):
    enc = strings.encode(text)
    assert strings.decode(enc, 0) == text
    assert strings.encoded_length(enc, 0) == len(enc)


def test_string_kinds_match_rekordbox_rules():
    assert strings.encode("abc")[0] == 2 * 4 + 1
    assert strings.encode("a" * 126)[0] & 1
    assert strings.encode("a" * 127)[0] == 0x40
    assert strings.encode("é")[0] == 0x90


def test_blank_database_is_valid():
    data = build_empty_pdb()
    rep = validate(data)
    assert rep.ok, rep
    r = PdbReader(data)
    assert len(r.tables) == 20
    assert [c.name for c in r.colors()] == ["Pink", "Red", "Orange", "Yellow",
                                           "Green", "Aqua", "Blue", "Purple"]
    assert r.playlist_tree() == []


def test_library_fixture_valid(library_bytes):
    rep = validate(library_bytes)
    assert rep.ok, rep
    r = PdbReader(library_bytes)
    assert len(r.tracks()) == 200
    names = {n.name for n in r.playlist_tree()}
    assert {"INBOX", "WARM UP", "PEAK TIME", "MAYBE", "Closing ☾"} <= names


def test_append_and_delete_bookkeeping(library_bytes):
    ed = PdbEditor(library_bytes)
    r = PdbReader(library_bytes)
    target = r.playlist_entries()[0]
    ed.delete_row(target.ref)
    off = target.ref.page * ed.page_size
    assert ed.buf[off + 0x1B] & FLAG_HAS_DELETIONS
    # delete-only save sentinel
    assert struct.unpack_from("<HH", ed.buf, off + 0x20) == (0x1FFF, 0x1FFF)
    img = ed.finalize()
    assert validate(img).ok
    r2 = PdbReader(img)
    assert len(r2.playlist_entries()) == len(r.playlist_entries()) - 1
    assert r2.sequence == r.sequence + 1
    # the deleted row is still physically there, just not present
    assert sum(1 for _ in r2.row_refs(Table.PLAYLIST_ENTRIES, include_deleted=True)) == \
        len(r.playlist_entries())


def test_more_than_255_slots_in_one_page():
    ed = PdbEditor(build_empty_pdb())
    from rx3lm.pdb.tracks import append_track
    append_track(ed, track_id=1, title="t", file_path="/Contents/t.mp3")
    ed.append_playlist_node(1, 0, 0, False, "BIG")
    for i in range(1, 600):
        ed.append_playlist_entry(i, 1, 1)
    img = ed.finalize()
    assert validate(img).ok
    r = PdbReader(img)
    pages = [p for p in r.table_pages(Table.PLAYLIST_ENTRIES) if not p.is_index]
    assert len(pages) >= 2
    assert max(p.slot_count for p in pages) > 255
    assert len(r.playlist_entries()) == 599


def test_finalize_is_idempotent(library_bytes):
    ed = PdbEditor(library_bytes)
    ed.append_playlist_node(999, 0, 99, False, "X")
    a = ed.finalize()
    b = ed.finalize()
    assert a == b
    assert PdbReader(a).sequence == PdbReader(library_bytes).sequence + 1


def test_untouched_session_changes_nothing(library_bytes):
    ed = PdbEditor(library_bytes)
    assert ed.finalize() == library_bytes
    assert ed.changed_pages() == []


def test_validator_catches_corruption(library_bytes):
    bad = bytearray(library_bytes)
    page = PdbReader(library_bytes).tables[Table.PLAYLIST_ENTRIES].last_page
    struct.pack_into("<H", bad, page * 4096 + 0x1E, 4)  # used_size lies
    assert not validate(bytes(bad)).ok
    assert not validate(b"\x01" * 4096).ok
    assert not validate(library_bytes[:5000]).ok

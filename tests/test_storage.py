import hashlib

import pytest

from rx3lm import storage
from rx3lm.library import LibraryError
from rx3lm.pdb import PdbReader, validate
from rx3lm.storage import ReadOnlyError, Stick, StorageError, undo_last


class PowerLoss(BaseException):
    """Simulated power cut / stick yanked: nothing after it runs."""


def sha(b):
    return hashlib.sha256(b).hexdigest()


def pid(stick_obj, name):
    lib = stick_obj.session().lib
    return {n.name: n.id for n in lib.walk()}[name]


def do_move(st):
    s = st.session()
    s.run("move_tracks", pid(st, "INBOX"), pid(st, "WARM UP"), list(range(1, 11)))
    s.run("create", "NEW")
    return s


def test_commit_roundtrip_and_journal(stick):
    st = Stick(stick)
    before = st.read()
    ids = do_move(st).commit()
    assert len(ids) == 2
    st2 = Stick(stick)
    assert validate(st2.read()).ok
    ops = st2.journal.ops()
    assert [o["status"] for o in ops] == ["committed", "committed"]
    assert {"op_id", "device_id", "session_id", "ts", "type", "db_seq_before",
            "db_seq_after", "sha_before", "sha_after"} <= set(ops[0])
    assert not st2.wal.exists()
    assert (stick / "RX3LM" / "baseline").exists()
    assert st2.baseline_path().read_bytes() == before


def test_dry_run_writes_nothing(stick):
    st = Stick(stick)
    before = st.read()
    s = do_move(st)
    s.commit(dry_run=True)
    assert st.read() == before
    assert st.journal.ops() == []


@pytest.mark.parametrize("pages_written", [0, 1, 2])
def test_power_loss_during_page_writes_rolls_forward(stick, monkeypatch, pages_written):
    st = Stick(stick)
    s = do_move(st)
    expected = s.editor.finalize()
    real = Stick._apply_pages

    def partial(self, pages, final_len, *, use_post):
        if use_post:
            real(self, pages[:pages_written], final_len, use_post=True)
            raise PowerLoss()
        return real(self, pages, final_len, use_post=use_post)

    monkeypatch.setattr(Stick, "_apply_pages", partial)
    with pytest.raises(PowerLoss):
        s.commit()
    monkeypatch.setattr(Stick, "_apply_pages", real)
    st2 = Stick(stick)
    assert st2.recovered.startswith(("committed", "aborted"))
    data = st2.read()
    assert validate(data).ok
    if pages_written == 0:
        # untouched file: WAL says before-state, op aborted
        assert st2.recovered.startswith("aborted")
    else:
        assert data == expected
    assert not st2.wal.exists()


def test_torn_wal_means_untouched(stick, monkeypatch):
    st = Stick(stick)
    before = st.read()
    s = do_move(st)
    real_write = storage._write_durable

    def torn(path, data):
        if path.name == "pending.wal":
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data[: len(data) // 2])
            raise PowerLoss()
        return real_write(path, data)

    monkeypatch.setattr(storage, "_write_durable", torn)
    with pytest.raises(PowerLoss):
        s.commit()
    monkeypatch.setattr(storage, "_write_durable", real_write)
    st2 = Stick(stick)
    assert st2.recovered.startswith("aborted")
    assert st2.read() == before
    assert all(o["status"] == "aborted" for o in st2.journal.ops())


def test_power_loss_after_write_before_journal(stick, monkeypatch):
    st = Stick(stick)
    s = do_move(st)
    expected = s.editor.finalize()
    real = Stick._finish_wal

    def die(self, meta, status, note):
        raise PowerLoss()

    monkeypatch.setattr(Stick, "_finish_wal", die)
    with pytest.raises(PowerLoss):
        s.commit()
    monkeypatch.setattr(Stick, "_finish_wal", real)
    st2 = Stick(stick)
    assert st2.recovered.startswith("committed")
    assert st2.read() == expected
    assert all(o["status"] == "committed" for o in st2.journal.ops())


def test_garbage_in_file_falls_back_to_rollback(stick, monkeypatch):
    """Pages scribbled with junk mid-write: redo from WAL still restores."""
    st = Stick(stick)
    s = do_move(st)
    expected = s.editor.finalize()
    real = Stick._apply_pages

    def scribble(self, pages, final_len, *, use_post):
        with open(self.pdb, "r+b") as fh:
            fh.seek(pages[-1][0] * 4096)
            fh.write(b"\xAA" * 4096)
        raise PowerLoss()

    monkeypatch.setattr(Stick, "_apply_pages", scribble)
    with pytest.raises(PowerLoss):
        s.commit()
    monkeypatch.setattr(Stick, "_apply_pages", real)
    st2 = Stick(stick)
    assert st2.read() == expected


def test_concurrent_modification_refused(stick):
    st = Stick(stick)
    s1 = st.session()
    s1.run("create", "A")
    s2 = st.session()
    s2.run("create", "B")
    s1.commit()
    with pytest.raises(StorageError):
        s2.commit()


def test_lock_held_by_live_process(stick):
    import json
    import os
    import socket
    st = Stick(stick)
    (stick / "RX3LM" / "lock").write_text(json.dumps(
        {"pid": os.getppid(), "host": socket.gethostname()}))
    s = st.session()
    s.run("create", "A")
    with pytest.raises(StorageError, match="locked"):
        s.commit()


def test_stale_lock_is_broken(stick):
    import json
    import socket
    st = Stick(stick)
    (stick / "RX3LM" / "lock").write_text(json.dumps(
        {"pid": 2 ** 22 - 3, "host": socket.gethostname()}))
    s = st.session()
    s.run("create", "A")
    assert s.commit()


def test_corrupt_database_is_read_only(stick):
    pdb = stick / "PIONEER" / "rekordbox" / "export.pdb"
    data = bytearray(pdb.read_bytes())
    from rx3lm.pdb import Table
    page = PdbReader(bytes(data)).tables[Table.PLAYLIST_ENTRIES].last_page
    data[page * 4096 + 0x1E] ^= 0x04  # break a page's size arithmetic
    pdb.write_bytes(bytes(data))
    st = Stick(stick)
    assert st.readonly_reason
    s = st.session()
    with pytest.raises(LibraryError):
        s.run("create", "")  # validation happens first anyway
    s.run("create", "X")
    with pytest.raises(ReadOnlyError):
        s.commit()


def test_invalid_post_image_never_written(stick, monkeypatch):
    st = Stick(stick)
    before = st.read()
    s = st.session()
    s.run("create", "X")
    monkeypatch.setattr(storage, "validate",
                        lambda data: type("R", (), {"ok": False, "__str__": lambda self: "boom"})())
    with pytest.raises(StorageError, match="validation"):
        s.commit()
    assert st.read() == before


def test_undo_chain(stick):
    st = Stick(stick)
    original = st.read()
    do_move(st).commit()
    undo_last(Stick(stick))   # undoes "create"
    undo_last(Stick(stick))   # undoes "move"
    st3 = Stick(stick)
    lib = st3.session().lib
    orig_lib = __import__("rx3lm.library", fromlist=["Library"]).Library(
        __import__("rx3lm.pdb", fromlist=["PdbEditor"]).PdbEditor(original))
    for n in orig_lib.walk():
        assert lib.playlist_track_ids(n.id) == orig_lib.playlist_track_ids(n.id)
    assert [n.name for n in lib.walk()] == [n.name for n in orig_lib.walk()]
    with pytest.raises(LibraryError):
        undo_last(st3)


def test_backups_rotate(stick):
    st = Stick(stick)
    for i in range(8):
        s = Stick(stick).session()
        s.run("create", f"P{i}")
        s.commit()
    assert len(list((stick / "RX3LM" / "backups").glob("*.pdb"))) == storage.KEEP_BACKUPS


def test_reexport_starts_new_baseline_and_archives(stick):
    st = Stick(stick)
    do_move(st).commit()
    # simulate rekordbox re-exporting a different library onto the stick
    from rx3lm.fixtures import build_library
    fresh = build_library(220, seed=99)
    (stick / "PIONEER" / "rekordbox" / "export.pdb").write_bytes(fresh)
    st2 = Stick(stick)
    s = st2.session()
    s.run("create", "after re-export")
    s.commit()
    assert st2.baseline_path().read_bytes() == fresh
    ops = st2.journal.ops()
    assert all(o.get("archived") for o in ops[:2])
    assert not ops[-1].get("archived")

"""Section 18 acceptance scenario, executed against the laboratory stack.

What this proves: the database, journal, recovery and sync logic satisfy the
acceptance criteria on synthetic data. What it does NOT prove: anything about
the XDJ-RX3 hardware, real rekordbox, audio continuity or browser refresh.
Those rows of TEST_PLAN.md remain open until Phase 2/6.
"""

from rx3lm.fixtures import desktop_from_stick, export_from_desktop
from rx3lm.pdb import PdbReader, Table, validate
from rx3lm.storage import Stick, undo_last
from rx3lm.sync import bridge
from rx3lm.sync.desktop import Action


def names(st):
    lib = st.session().lib
    return {n.name: n.id for n in lib.walk()}


def track_pages(data: bytes) -> bytes:
    r = PdbReader(data)
    out = b""
    for t in (Table.TRACKS, Table.ARTISTS, Table.ARTWORK, Table.HISTORY_ENTRIES, Table.KEYS):
        for p in r.table_pages(t):
            out += data[p.index * 4096:(p.index + 1) * 4096]
    return out


def test_section_18_acceptance(stick):
    st = Stick(stick)
    original = st.read()
    desk = desktop_from_stick(original)
    p = names(st)
    lib = st.session().lib
    assert [len(lib.playlist_track_ids(p[n])) for n in ("INBOX", "WARM UP", "PEAK TIME", "MAYBE")] \
        == [100, 30, 30, 10]

    # Meanwhile, on the computer, the DJ adds one track to WARM UP.
    warm_d = next(n for n in desk.nodes().values() if n.name == "WARM UP")
    desk.apply([Action("set_tracks", warm_d.id, tracks=warm_d.tracks + ["c1365"])])  # track 195

    # Console session(s): every op is its own commit, as Quick Classify would do.
    def op(method, *args, **kw):
        s = Stick(stick).session()
        r = s.run(method, *args, **kw)
        s.commit()
        return r

    for t in range(1, 11):
        op("move_tracks", p["INBOX"], p["WARM UP"], [t])
    for t in range(11, 16):
        op("move_tracks", p["INBOX"], p["PEAK TIME"], [t])
    for t in (171, 172, 173):
        op("add_tracks", p["WARM UP"], [t])
        op("add_tracks", p["PEAK TIME"], [t])
    op("remove_tracks", p["MAYBE"], [161, 162])
    new_id = op("create", "AFTER HOURS", p["SETS"]).params["id"]
    op("add_tracks", new_id, [180, 181])
    op("rename", p["MAYBE"], "MAYBE LATER")
    op("add_tracks", new_id, [182])
    undo_last(Stick(stick))                               # undo: 182 not added

    # Power cycle / eject + reinsert == reopen from disk.
    st = Stick(stick)
    assert st.recovered is None
    after_console = st.read()
    assert validate(after_console).ok
    assert track_pages(after_console) == track_pages(original)   # cues/grids untouched
    lib = st.session().lib
    assert len(lib.playlist_track_ids(p["INBOX"])) == 85
    assert len(lib.playlist_track_ids(p["WARM UP"])) == 43
    assert len(lib.playlist_track_ids(p["PEAK TIME"])) == 38
    assert len(lib.playlist_track_ids(p["MAYBE"])) == 8
    assert lib.playlist_track_ids(new_id) == [180, 181]
    assert len(lib.tracks()) == 200

    # Sync to the Collection.
    plan = bridge.prepare(st, desk)
    assert plan.clean, plan.summary()
    assert not plan.unmatched_tracks
    collection_size = len(desk.tracks())
    bridge.apply(st, desk, plan)
    assert len(desk.tracks()) == collection_size                  # no duplicates
    nodes = {n.name: n for n in desk.nodes().values()}
    assert "MAYBE" not in nodes and len(nodes["MAYBE LATER"].tracks) == 8
    assert len(nodes["INBOX"].tracks) == 85
    assert "c1365" in nodes["WARM UP"].tracks                    # desktop edit kept
    assert len(nodes["WARM UP"].tracks) == 44
    assert nodes["AFTER HOURS"].tracks == ["c1260", "c1267"]
    assert len(set(nodes["WARM UP"].tracks)) == len(nodes["WARM UP"].tracks)

    # Fresh export from the desktop onto the stick: console edits survive.
    reexported = export_from_desktop(desk, original)
    (stick / "PIONEER" / "rekordbox" / "export.pdb").write_bytes(reexported)
    st = Stick(stick)
    lib = st.session().lib
    by_name = {n.name: n.id for n in lib.walk()}
    assert len(lib.playlist_track_ids(by_name["INBOX"])) == 85
    assert len(lib.playlist_track_ids(by_name["WARM UP"])) == 44
    assert lib.playlist_track_ids(by_name["AFTER HOURS"]) == [180, 181]
    assert "MAYBE LATER" in by_name
    # and a second sync is a no-op
    assert bridge.prepare(st, desk).actions == []

    # Rollback to the pre-session original remains possible from the stick.
    backups = sorted((stick / "RX3LM" / "backups").glob("*.pdb"))
    assert backups
    hist = list((stick / "RX3LM" / "sync" / "history").glob("*.pdb"))
    assert any(h.read_bytes() == original for h in hist)


def test_thousands_of_tracks_and_deep_nesting(tmp_path):
    from rx3lm.fixtures import build_library, write_stick
    big = {f"CRATE {i:02d}": list(range(1 + i * 150, 1 + (i + 1) * 150)) for i in range(20)}
    root = write_stick(tmp_path / "big", build_library(3000, big))
    st = Stick(root)
    s = st.session()
    L = s.lib
    folder = 0
    for depth in range(6):
        folder = s.run("create", f"LEVEL {depth}", folder, folder=True).params["id"]
    leaf = s.run("create", "DEEP", folder).params["id"]
    crates = [n.id for n in L.walk() if n.name.startswith("CRATE")]
    s.run("move_tracks", crates[0], leaf, list(range(1, 151)))
    s.commit()
    st2 = Stick(root)
    L2 = st2.session().lib
    assert len(L2.path(leaf)) == 7 and len(L2.playlist_track_ids(leaf)) == 150
    assert validate(st2.read()).ok

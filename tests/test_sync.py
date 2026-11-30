import pytest

from rx3lm.fixtures import desktop_from_stick
from rx3lm.storage import Stick
from rx3lm.sync import bridge
from rx3lm.sync.desktop import DesktopTrack, match_tracks
from rx3lm.sync.merge import merge_tracks
from rx3lm.sync.snapshot import snapshot


# -- merge ------------------------------------------------------------------------

def test_merge_compatible_edits_both_kept():
    m = merge_tracks(list("abcd"), list("abcdx"), list("abcdy"))
    assert m.clean and m.tracks == list("abcdyx")


def test_merge_removes_from_either_side():
    m = merge_tracks(list("abcd"), list("acd"), list("abc"))
    assert m.tracks == list("ac")


def test_merge_one_side_reorder_wins():
    m = merge_tracks(list("abcd"), list("dcba"), list("abcde"))
    assert m.clean and m.tracks == list("dcbae")


def test_merge_both_reorder_conflict():
    m = merge_tracks(list("abcd"), list("dcba"), list("badc"))
    assert not m.clean
    assert merge_tracks(list("abcd"), list("dcba"), list("badc"),
                        order_preference="ours").tracks == list("dcba")


def test_merge_idempotent():
    m1 = merge_tracks(list("abc"), list("abx"), list("abc"))
    m2 = merge_tracks(list("abx"), list("abx"), m1.tracks)
    assert m2.tracks == m1.tracks


# -- matching ---------------------------------------------------------------------

def test_match_by_name_size_then_meta_and_ambiguity(library_bytes):
    snap = snapshot(library_bytes)
    t1, t2, t3 = (snap.tracks[i] for i in (1, 2, 3))
    desk = {
        "a": DesktopTrack("a", "/m/" + t1.filename, "x", "y", t1.file_size, 1),
        "b": DesktopTrack("b", "/m/renamed.mp3", t2.title, t2.artist, 1, t2.duration),
        "c1": DesktopTrack("c1", "/m/" + t3.filename, "", "", t3.file_size, 0),
        "c2": DesktopTrack("c2", "/n/" + t3.filename, "", "", t3.file_size, 0),
    }
    m, unmatched, amb = match_tracks({1: t1, 2: t2, 3: t3, 4: snap.tracks[4]}, desk)
    assert m[t1.file_path] == "a" and m[t2.file_path] == "b"
    assert amb == [t3.file_path] and unmatched == [snap.tracks[4].file_path]


# -- planner via the bridge ---------------------------------------------------------

def setup(stick):
    st = Stick(stick)
    desk = desktop_from_stick(st.read())
    lib = st.session().lib
    p = {n.name: n.id for n in lib.walk()}
    return st, desk, p


def dpl(desk, name):
    return next(n for n in desk.nodes().values() if n.name == name)


def test_nothing_to_sync_on_fresh_stick(stick):
    st, desk, _ = setup(stick)
    plan = bridge.prepare(st, desk)
    assert plan.clean and plan.actions == []


def test_console_move_reaches_collection(stick):
    st, desk, p = setup(stick)
    s = st.session()
    s.run("move_tracks", p["INBOX"], p["WARM UP"], [1, 2, 3])
    s.commit()
    plan = bridge.prepare(Stick(stick), desk)
    assert plan.clean, plan.summary()
    bridge.apply(Stick(stick), desk, plan)
    inbox, warm = dpl(desk, "INBOX"), dpl(desk, "WARM UP")
    assert len(inbox.tracks) == 97 and len(warm.tracks) == 33
    assert warm.tracks[-3:] == ["c7", "c14", "c21"]
    # idempotent: second run has nothing to do
    assert bridge.prepare(Stick(stick), desk).actions == []
    assert Stick(stick).journal.unsynced_ops() == []


def test_concurrent_desktop_edit_preserved(stick):
    st, desk, p = setup(stick)
    s = st.session()
    s.run("move_tracks", p["INBOX"], p["WARM UP"], [1])
    s.commit()
    warm = dpl(desk, "WARM UP")
    from rx3lm.sync.desktop import Action
    desk.apply([Action("set_tracks", warm.id, tracks=warm.tracks + ["c1400"])])
    plan = bridge.prepare(Stick(stick), desk)
    assert plan.clean
    bridge.apply(Stick(stick), desk, plan)
    tracks = dpl(desk, "WARM UP").tracks
    assert "c1400" in tracks and "c7" in tracks


def test_delete_vs_desktop_edit_is_conflict(stick):
    st, desk, p = setup(stick)
    s = st.session()
    s.run("delete", p["MAYBE"])
    s.commit()
    from rx3lm.sync.desktop import Action
    maybe = dpl(desk, "MAYBE")
    desk.apply([Action("set_tracks", maybe.id, tracks=maybe.tracks[:-1])])
    plan = bridge.prepare(Stick(stick), desk)
    assert not plan.clean
    with pytest.raises(RuntimeError):
        bridge.apply(Stick(stick), desk, plan)
    plan2 = bridge.prepare(Stick(stick), desk, resolutions={p["MAYBE"]: "console"})
    assert plan2.clean
    bridge.apply(Stick(stick), desk, plan2)
    assert all(n.name != "MAYBE" for n in desk.nodes().values())


def test_rename_and_create_with_folder(stick):
    st, desk, p = setup(stick)
    s = st.session()
    s.run("rename", p["PEAK TIME"], "PEAK ⚡")
    f = s.run("create", "CLUB X", 0, folder=True).params["id"]
    n = s.run("create", "OPENERS", f).params["id"]
    s.run("add_tracks", n, [5, 6, 7])
    s.commit()
    plan = bridge.prepare(Stick(stick), desk)
    assert plan.clean, plan.summary()
    bridge.apply(Stick(stick), desk, plan)
    nodes = desk.nodes()
    folder = next(x for x in nodes.values() if x.name == "CLUB X")
    openers = next(x for x in nodes.values() if x.name == "OPENERS")
    assert openers.parent_id == folder.id and openers.tracks == ["c35", "c42", "c49"]
    assert any(x.name == "PEAK ⚡" for x in nodes.values())
    # further console edit after sync goes through the saved mapping
    s = Stick(stick).session()
    s.run("add_tracks", n, [8])
    s.commit()
    plan = bridge.prepare(Stick(stick), desk)
    assert plan.clean and len(plan.actions) == 1
    bridge.apply(Stick(stick), desk, plan)
    assert next(x for x in desk.nodes().values() if x.name == "OPENERS").tracks[-1] == "c56"


def test_name_collision_on_new_playlist_needs_choice(stick):
    st, desk, p = setup(stick)
    from rx3lm.sync.desktop import ROOT, Action
    desk.apply([Action("create", "new:x", name="LATE", parent=ROOT, tracks=["c7"])])
    s = st.session()
    nid = s.run("create", "LATE").params["id"]
    s.run("add_tracks", nid, [2])
    s.commit()
    plan = bridge.prepare(Stick(stick), desk)
    assert not plan.clean
    plan = bridge.prepare(Stick(stick), desk, resolutions={nid: "console"})
    bridge.apply(Stick(stick), desk, plan)
    late = [x for x in desk.nodes().values() if x.name == "LATE"]
    assert len(late) == 1 and late[0].tracks == ["c7", "c14"]


def test_native_tag_list_playlist_is_detected(stick):
    """A playlist created by the console's own Tag List (not via our journal)
    is still found by the state diff and synced."""
    from rx3lm.pdb import PdbEditor
    pdb = stick / "PIONEER" / "rekordbox" / "export.pdb"
    st = Stick(stick)
    desk = desktop_from_stick(st.read())
    st.ensure_baseline(st.read())
    ed = PdbEditor(pdb.read_bytes())
    ed.append_playlist_node(500, 0, 9, False, "TAG LIST 001")
    for i, t in enumerate([11, 12], start=1):
        ed.append_playlist_entry(i, t, 500)
    pdb.write_bytes(ed.finalize())
    plan = bridge.prepare(Stick(stick), desk)
    assert plan.clean
    assert [a.kind for a in plan.actions] == ["create"]
    assert plan.actions[0].name == "TAG LIST 001"


def test_route_d_tag_list_poured_into_existing_playlist(stick):
    from rx3lm.pdb import PdbEditor
    pdb = stick / "PIONEER" / "rekordbox" / "export.pdb"
    st = Stick(stick)
    desk = desktop_from_stick(st.read())
    st.ensure_baseline(st.read())
    ed = PdbEditor(pdb.read_bytes())
    ed.append_playlist_node(500, 0, 9, False, "TAG LIST 001")
    for i, t in enumerate([11, 12, 101], start=1):
        ed.append_playlist_entry(i, t, 500)
    pdb.write_bytes(ed.finalize())
    warm = dpl(desk, "WARM UP")
    plan = bridge.prepare(Stick(stick), desk, resolutions={500: f"into:{warm.id}"})
    assert plan.clean and [a.kind for a in plan.actions] == ["set_tracks"]
    bridge.apply(Stick(stick), desk, plan)
    tracks = dpl(desk, "WARM UP").tracks
    assert tracks[-2:] == ["c77", "c84"] and tracks.count("c707") == 1
    assert all(n.name != "TAG LIST 001" for n in desk.nodes().values())


def test_route_b_official_xml_roundtrip(stick, tmp_path):
    from rx3lm.sync.rbxml import build_xml
    from rx3lm.sync.xmldesktop import XmlDesktop
    st = Stick(stick)
    mem = desktop_from_stick(st.read())
    # Write a "rekordbox collection export" equivalent of the desktop.
    nodes = mem.nodes()
    tracks = mem.tracks()
    xml = build_xml([((n.name,), n.tracks) for n in nodes.values() if not n.is_folder],
                    tracks, folder="SETS", include_all_tracks=True)
    coll = tmp_path / "collection.xml"
    coll.write_bytes(xml)
    desk = XmlDesktop(coll)
    assert len(desk.tracks()) == 200
    p = {n.name: n.id for n in st.session().lib.walk()}
    s = st.session()
    s.run("move_tracks", p["INBOX"], p["WARM UP"], [1, 2])
    s.run("delete", p["MAYBE"])
    s.commit()
    plan = bridge.prepare(Stick(stick), desk)
    assert plan.clean, plan.summary()
    bridge.apply(Stick(stick), desk, plan)
    assert desk.pending_xml and b"WARM UP" in desk.pending_xml
    assert any("delete playlist" in m for m in desk.manual_steps)
    # the generated XML is itself readable as a collection
    out = tmp_path / "import.xml"
    out.write_bytes(desk.pending_xml)
    again = XmlDesktop(out)
    warm = next(n for n in again.nodes().values() if n.name.endswith("WARM UP"))
    assert len(warm.tracks) == 32


def test_route_d_into_by_playlist_name(stick):
    from rx3lm.pdb import PdbEditor
    pdb = stick / "PIONEER" / "rekordbox" / "export.pdb"
    st = Stick(stick)
    desk = desktop_from_stick(st.read())
    st.ensure_baseline(st.read())
    ed = PdbEditor(pdb.read_bytes())
    ed.append_playlist_node(500, 0, 9, False, "TAG LIST 002")
    ed.append_playlist_entry(1, 12, 500)
    pdb.write_bytes(ed.finalize())
    for target in ("PEAK TIME", "SETS/PEAK TIME"):
        plan = bridge.prepare(Stick(stick), desk, resolutions={500: f"into:{target}"})
        assert plan.clean and [a.kind for a in plan.actions] == ["set_tracks"], target
    plan = bridge.prepare(Stick(stick), desk, resolutions={500: "into:NOPE"})
    assert not plan.clean

from rx3lm.fixtures import build_library, desktop_from_stick, export_from_desktop
from rx3lm.library import Library
from rx3lm.pdb import PdbEditor
from rx3lm.pdb.lineage import descends_from


def test_surgical_edits_keep_lineage(library_bytes):
    L = Library(PdbEditor(library_bytes))
    p = {n.name: n.id for n in L.walk()}
    L.rename(p["INBOX"], "IN")
    L.move_tracks(p["WARM UP"], p["MAYBE"], [101])
    L.move_node(p["MAYBE"], p["ARCHIVE"])
    L.delete(p["PEAK TIME"])
    assert descends_from(library_bytes, L.ed.finalize())


def test_reexport_breaks_lineage(library_bytes):
    desk = desktop_from_stick(library_bytes)
    from rx3lm.sync.desktop import ROOT, Action
    desk.apply([Action("create", "new:1", name="AAA FIRST", parent=ROOT, tracks=[])])
    again = export_from_desktop(desk, library_bytes)
    assert not descends_from(library_bytes, again)
    assert not descends_from(library_bytes, build_library(200, seed=3))
    assert not descends_from(library_bytes, b"garbage" * 1000)

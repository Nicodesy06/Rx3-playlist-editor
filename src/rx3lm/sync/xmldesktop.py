"""Route B desktop adapter: official rekordbox XML in, rekordbox XML out.

Input:  the Collection exported by rekordbox ("File > Export Collection in
        xml format") — a documented, official feature.
Output: an XML holding the final state of every playlist the plan touches,
        to be imported with rekordbox's own "Import Playlist" from the
        rekordbox xml tree.

Limits (by construction of the official route): rekordbox import creates
playlists; deletions, renames and moves are listed for the user to do by hand.
"""

from __future__ import annotations

import urllib.parse
from pathlib import Path
from xml.etree import ElementTree as ET

from .desktop import ROOT, Action, DesktopNode, DesktopTrack
from .rbxml import build_xml


def _path_from_location(loc: str) -> str:
    p = urllib.parse.urlparse(loc)
    path = urllib.parse.unquote(p.path)
    if len(path) > 2 and path[0] == "/" and path[2] == ":":  # /C:/...
        path = path[1:]
    return path


class XmlDesktop:
    def __init__(self, xml_path: str | Path):
        tree = ET.parse(xml_path)
        root = tree.getroot()
        self._tracks: dict[str, DesktopTrack] = {}
        for t in root.iter("TRACK"):
            if t.get("Location") is None:
                continue
            tid = t.get("TrackID")
            self._tracks[tid] = DesktopTrack(
                tid, _path_from_location(t.get("Location")), t.get("Name", ""),
                t.get("Artist", ""), int(t.get("Size", "0") or 0),
                int(t.get("TotalTime", "0") or 0))
        self._nodes: dict[str, DesktopNode] = {}
        pls = root.find("PLAYLISTS")
        counter = [0]

        def walk(el, parent):
            for node in el.findall("NODE"):
                counter[0] += 1
                nid = f"x{counter[0]}"
                folder = node.get("Type") == "0"
                keys = [k.get("Key") for k in node.findall("TRACK")]
                self._nodes[nid] = DesktopNode(nid, parent, node.get("Name", ""), folder,
                                               [k for k in keys if k in self._tracks])
                if folder:
                    walk(node, nid)

        if pls is not None:
            top = pls.find("NODE")  # ROOT
            if top is not None:
                walk(top, ROOT)
        self.pending_xml: bytes | None = None
        self.manual_steps: list[str] = []
        self.manual_items: list[dict] = []   # same steps, structured (for translated UIs)

    def tracks(self) -> dict[str, DesktopTrack]:
        return dict(self._tracks)

    def nodes(self) -> dict[str, DesktopNode]:
        return {k: DesktopNode(v.id, v.parent_id, v.name, v.is_folder, list(v.tracks))
                for k, v in self._nodes.items()}

    def _label(self, nid: str) -> str:
        out, cur = [], self._nodes.get(nid)
        while cur is not None:
            out.append(cur.name)
            cur = self._nodes.get(cur.parent_id)
        return "/".join(reversed(out))

    def _step(self, kind: str, label: str, text: str, name: str | None = None) -> None:
        self.manual_steps.append(text)
        self.manual_items.append({"kind": kind, "label": label, "name": name})

    def apply(self, actions: list[Action]) -> dict[str, str]:
        """Does not modify rekordbox: renders the import XML + manual steps."""
        playlists, created = [], {}
        for a in actions:
            if a.kind == "create" and not a.is_folder:
                playlists.append(([a.name], list(a.tracks or [])))
                created[a.target] = f"xml:{a.name}"
            elif a.kind == "set_tracks":
                playlists.append(([self._label(a.target) or (a.name or a.target)], list(a.tracks)))
                self._step("replace", self._label(a.target),
                           f"replace the content of '{self._label(a.target)}' with the imported copy")
            elif a.kind == "delete":
                self._step("delete", self._label(a.target), f"delete playlist '{self._label(a.target)}'")
            elif a.kind == "rename":
                self._step("rename", self._label(a.target), f"rename '{self._label(a.target)}' to '{a.name}'",
                           name=a.name)
            elif a.kind == "move":
                self._step("move", self._label(a.target), f"move '{self._label(a.target)}' to another folder")
            elif a.kind == "create" and a.is_folder:
                self._step("folder", a.name, f"create folder '{a.name}'")
        self.pending_xml = build_xml(playlists, self._tracks)
        return created

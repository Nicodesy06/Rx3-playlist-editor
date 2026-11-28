"""Official-route fallback: write a rekordbox XML (DJ_PLAYLISTS) file.

rekordbox can display an "Imported Library" from an XML file (Preferences >
Advanced > rekordbox xml) and import playlists from it into the Collection.
This route only uses documented, official rekordbox features, but it can only
ADD playlists: it cannot delete or rename existing ones, so the resulting
synchronisation is partial (see SYNC_PROTOCOL.md, "Route B").

Track ``Location`` values are the DESKTOP file paths, so rekordbox recognises
tracks already in the Collection instead of importing duplicates (expected
behaviour per rekordbox XML documentation; to be confirmed in Phase 2).
"""

from __future__ import annotations

import datetime
import urllib.parse
from xml.etree import ElementTree as ET

from .desktop import DesktopTrack


def _location(path: str) -> str:
    p = path.replace("\\", "/")
    if not p.startswith("/"):
        p = "/" + p  # Windows drive letter paths: file://localhost/C:/...
    return "file://localhost" + urllib.parse.quote(p, safe="/:")


def build_xml(playlists: list[tuple[list[str], list[str]]],
              tracks: dict[str, DesktopTrack], *, folder: str | None = None,
              include_all_tracks: bool = False) -> bytes:
    """``playlists`` = [(path names, desktop track ids)]. All are placed under
    one folder (default "RX3 SYNC <date>") to never collide with existing ones."""
    folder = folder or f"RX3 SYNC {datetime.date.today().isoformat()}"
    root = ET.Element("DJ_PLAYLISTS", Version="1.0.0")
    ET.SubElement(root, "PRODUCT", Name="rx3lm", Version="0.1", Company="")
    used = list(tracks) if include_all_tracks else []
    seen = set(used)
    for _, ids in playlists:
        for i in ids:
            if i not in seen:
                seen.add(i)
                used.append(i)
    coll = ET.SubElement(root, "COLLECTION", Entries=str(len(used)))
    key = {}
    for n, tid in enumerate(used, start=1):
        t = tracks[tid]
        key[tid] = str(n)
        ET.SubElement(coll, "TRACK", TrackID=str(n), Name=t.title, Artist=t.artist,
                      TotalTime=str(t.duration), Size=str(t.file_size),
                      Location=_location(t.path))
    pls = ET.SubElement(root, "PLAYLISTS")
    top = ET.SubElement(pls, "NODE", Type="0", Name="ROOT", Count="1")
    holder = ET.SubElement(top, "NODE", Type="0", Name=folder, Count=str(len(playlists)))
    for path, ids in playlists:
        node = ET.SubElement(holder, "NODE", Name=" / ".join(path), Type="1",
                             KeyType="0", Entries=str(len(ids)))
        for tid in ids:
            ET.SubElement(node, "TRACK", Key=key[tid])
    ET.indent(root)
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="utf-8")

"""Does one export.pdb descend from another by surgical edits only?

Surgical editors (this tool, and — SOURCE-SUPPORTED/INFERRED — the RX3's own
DeviceSQL writer for Tag List playlists and history) never move existing rows:
deletion clears a presence bit, renames append, numeric fields are patched in
place. A rekordbox *re-export* instead rebuilds the file and reassigns
playlist ids, which silently invalidates any id-based diff.

So: every track row and every playlist-tree row of the baseline must still be
found at the same (page, slot) in the candidate, carrying the same id and the
same string bytes. If yes, ids in both files mean the same things.
"""

from __future__ import annotations

import struct

from .reader import PdbReader, Table


def descends_from(baseline: bytes, candidate: bytes) -> bool:
    try:
        b, c = PdbReader(baseline), PdbReader(candidate)
    except ValueError:
        return False
    if b.page_size != c.page_size or len(candidate) < len(baseline) // 2:
        return False
    for table, id_off, str_check in ((Table.TRACKS, 0x48, "track"),
                                     (Table.PLAYLIST_TREE, 12, "tree")):
        try:
            cand = {(r.page, r.slot): r.offset
                    for r in c.row_refs(table, include_deleted=True)}
            refs = list(b.row_refs(table, include_deleted=True))
        except ValueError:
            return False
        for ref in refs:
            off = cand.get((ref.page, ref.slot))
            if off is None or off != ref.offset:
                return False
            if baseline[ref.offset + id_off: ref.offset + id_off + 4] != \
                    candidate[off + id_off: off + id_off + 4]:
                return False
            if str_check == "tree":
                if baseline[ref.offset + 20: ref.offset + 24] != candidate[off + 20: off + 24]:
                    return False
            else:
                rel = struct.unpack_from("<H", baseline, ref.offset + 0x5E + 2 * 20)[0]
                if baseline[ref.offset + rel: ref.offset + rel + 8] != \
                        candidate[off + rel: off + rel + 8]:
                    return False
    return True

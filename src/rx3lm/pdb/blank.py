"""Build a structurally valid, empty Device Library ``export.pdb`` from scratch.

Used to generate non-proprietary test fixtures. The layout reproduces the
empty rekordbox export shipped with rekordcrate (``data/complete_export/empty``):
20 tables, each starting with an index page followed by its empty candidate,
default colour rows, browser column names and the two browse-menu tables.

What is deliberately NOT reproduced: table 19 ("history sync", one row of
unknown meaning) stays empty. Fixtures built here are for the laboratory;
hardware tests must use a real rekordbox export (see TEST_PLAN.md).
"""

from __future__ import annotations

import struct

from . import strings
from .editor import PdbEditor, align4
from .reader import FLAG_INDEX, PAGE_HEADER, Table

PAGE_SIZE = 4096
NUM_TABLES = 20

COLORS = ["Pink", "Red", "Orange", "Yellow", "Green", "Aqua", "Blue", "Purple"]

# (id, unknown u16, name) as observed in a real empty export.
COLUMNS = [
    (1, 0x80, "GENRE"), (2, 0x81, "ARTIST"), (3, 0x82, "ALBUM"),
    (4, 0x83, "TRACK"), (5, 0x85, "BPM"), (6, 0x86, "RATING"),
    (7, 0x87, "YEAR"), (8, 0x88, "REMIXER"), (9, 0x89, "LABEL"),
    (10, 0x8A, "ORIGINAL ARTIST"), (11, 0x8B, "KEY"), (12, 0x8D, "CUE"),
    (13, 0x8E, "COLOR"), (14, 0x92, "TIME"), (15, 0x93, "BITRATE"),
    (16, 0x94, "FILE NAME"), (17, 0x84, "PLAYLIST"), (18, 0x98, "HOT CUE BANK"),
    (19, 0x95, "HISTORY"), (20, 0x91, "SEARCH"), (21, 0x96, "COMMENTS"),
    (22, 0x8C, "DATE ADDED"), (23, 0x97, "DJ PLAY COUNT"), (24, 0x90, "FOLDER"),
    (25, 0xA1, "DEFAULT"), (26, 0xA2, "ALPHABET"), (27, 0xAA, "MATCHING"),
]

# Browse-menu configuration rows (8 bytes each, semantics partly unknown),
# copied as observed: tables 17 and 18 of a real empty export.
MENU17 = [
    (0x01, 0x01, 0x0163), (0x05, 0x06, 0x0105), (0x06, 0x07, 0x0163),
    (0x07, 0x08, 0x0163), (0x08, 0x09, 0x0163), (0x09, 0x0A, 0x0163),
    (0x0A, 0x0B, 0x0163), (0x0D, 0x0F, 0x0163), (0x0E, 0x13, 0x0104),
    (0x0F, 0x14, 0x0106), (0x10, 0x15, 0x0163), (0x12, 0x17, 0x0163),
    (0x02, 0x02, 0x10002), (0x03, 0x03, 0x20003), (0x04, 0x04, 0x30001),
    (0x0B, 0x0C, 0x40063), (0x11, 0x05, 0x50063), (0x13, 0x16, 0x60063),
    (0x14, 0x12, 0x70063), (0x1B, 0x1A, 0x80263), (0x18, 0x11, 0x90063),
    (0x16, 0x1B, 0xA0063),
]
MENU18 = [
    (0x01, 0x06, 0x01), (0x15, 0x07, 0x01), (0x0E, 0x08, 0x01),
    (0x08, 0x09, 0x01), (0x09, 0x0A, 0x01), (0x0A, 0x0B, 0x01),
    (0x0F, 0x0D, 0x01), (0x0D, 0x0F, 0x01), (0x17, 0x10, 0x01),
    (0x16, 0x11, 0x01), (0x19, 0x00, 0x100), (0x1A, 0x01, 0x200),
    (0x02, 0x02, 0x300), (0x03, 0x03, 0x400), (0x05, 0x04, 0x500),
    (0x06, 0x05, 0x600), (0x0B, 0x0C, 0x700),
]


def _index_page(index: int, table: int, next_page: int) -> bytes:
    page = bytearray(PAGE_SIZE)
    struct.pack_into("<IIIII", page, 0, 0, index, table, next_page, 1)
    page[0x1B] = FLAG_INDEX | 0x24
    struct.pack_into("<HHHHHH", page, 0x1C, 0, 0, 0x1FFF, 0x1FFF, 1004, 0)
    struct.pack_into("<IIII", page, PAGE_HEADER, index, 0x03FFFFFF, 0x03FFFFFF, 0)
    heap = PAGE_HEADER + 16
    page[heap : heap + 4] = b"\x00\x00\xff\x1f"
    page[heap + 4 : heap + 4 + 4016] = b"\xf8\xff\xff\x1f" * 1004
    return bytes(page)


def build_empty_pdb() -> bytes:
    """Return the bytes of an empty export.pdb with default lookup rows."""
    pages = NUM_TABLES * 2 + 1
    buf = bytearray(PAGE_SIZE * pages)
    struct.pack_into("<IIIIIII", buf, 0, 0, PAGE_SIZE, NUM_TABLES, pages, 1, 1, 0)
    for t in range(NUM_TABLES):
        idx, cand = 2 * t + 1, 2 * t + 2
        struct.pack_into("<IIII", buf, 0x1C + 16 * t, t, cand, idx, idx)
        buf[idx * PAGE_SIZE : (idx + 1) * PAGE_SIZE] = _index_page(idx, t, cand)

    ed = PdbEditor(buf)
    for i, name in enumerate(COLORS, start=1):
        s = strings.encode(name)
        row = struct.pack("<IBHB", 0, 0, i, 0) + s
        ed.append_row(Table.COLORS, row, align4(8 + len(s)))
    for cid, unk, name in COLUMNS:
        s = strings.encode("￺" + name + "￻")
        row = struct.pack("<HH", cid, unk) + s
        ed.append_row(Table.COLUMNS, row, align4(4 + len(s)))
    for a, b, c in MENU17:
        ed.append_row(Table.MENU17, struct.pack("<HHI", a, b, c), 8)
    for a, b, c in MENU18:
        ed.append_row(Table.MENU18, struct.pack("<HHI", a, b, c), 8)
    return ed.finalize()

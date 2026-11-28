"""Read-side model of a rekordbox ``export.pdb`` (Device Library).

Only the tables needed for playlist management are decoded into objects
(tracks, artists, playlist tree, playlist entries, colors, columns); every
other table is walked structurally so validation can still see it.

Layout facts are SOURCE-SUPPORTED by fragmede/rekordbox-pdb FORMAT.md and the
crate-digger Kaitai spec, and cross-checked by this project's tests against
two independent parsers (rekordbox-pdb, rekordcrate).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Iterator

from . import strings

PAGE_HEADER = 0x28
FLAG_DATA = 0x24
FLAG_HAS_DELETIONS = 0x10
FLAG_INDEX = 0x40


class Table(IntEnum):
    TRACKS = 0
    GENRES = 1
    ARTISTS = 2
    ALBUMS = 3
    LABELS = 4
    KEYS = 5
    COLORS = 6
    PLAYLIST_TREE = 7
    PLAYLIST_ENTRIES = 8
    UNKNOWN9 = 9
    UNKNOWN10 = 10
    HISTORY_PLAYLISTS = 11
    HISTORY_ENTRIES = 12
    ARTWORK = 13
    UNKNOWN14 = 14
    UNKNOWN15 = 15
    COLUMNS = 16
    MENU17 = 17
    MENU18 = 18
    HISTORY = 19


@dataclass(frozen=True)
class RowRef:
    """Physical location of one row: page index, slot, absolute byte offset."""

    table: int
    page: int
    slot: int
    offset: int


@dataclass(frozen=True)
class TableInfo:
    type: int
    empty_candidate: int
    first_page: int
    last_page: int
    entry_offset: int  # where this entry lives in the file header


@dataclass(frozen=True)
class PageInfo:
    index: int
    table: int
    next_page: int
    generation: int
    slot_count: int
    present_count: int
    flags: int
    free_size: int
    used_size: int
    written: int
    prev_slots: int

    @property
    def is_index(self) -> bool:
        return bool(self.flags & FLAG_INDEX)


@dataclass(frozen=True)
class Track:
    id: int
    title: str
    artist_id: int
    file_path: str
    filename: str
    file_size: int
    duration: int
    tempo: int
    key_id: int
    analyze_path: str
    ref: RowRef = field(compare=False, repr=False)


@dataclass(frozen=True)
class Artist:
    id: int
    name: str
    ref: RowRef = field(compare=False, repr=False)


@dataclass(frozen=True)
class NamedRow:
    id: int
    name: str
    ref: RowRef = field(compare=False, repr=False)


@dataclass(frozen=True)
class PlaylistNode:
    id: int
    parent_id: int
    sort_order: int
    is_folder: bool
    name: str
    raw_folder_flag: int
    ref: RowRef = field(compare=False, repr=False)


@dataclass(frozen=True)
class PlaylistEntry:
    entry_index: int
    track_id: int
    playlist_id: int
    ref: RowRef = field(compare=False, repr=False)


def dir_bytes(n: int) -> int:
    """Bytes used by a row directory holding ``n`` slots."""
    return 2 * n + 4 * ((n + 15) // 16) if n else 0


class PdbReader:
    """Parses an in-memory export.pdb. Cheap to rebuild after each edit."""

    def __init__(self, data: bytes | bytearray):
        self.buf = data
        if len(data) < 0x1C:
            raise ValueError("file too small to be an export.pdb")
        (zero, self.page_size, self.num_tables, self.next_unused_page,
         self.unknown_10, self.sequence) = struct.unpack_from("<IIIIII", data, 0)
        if zero != 0 or self.page_size not in (512, 1024, 2048, 4096, 8192, 16384):
            raise ValueError("not an export.pdb (bad header)")
        if not 1 <= self.num_tables <= 64:
            raise ValueError("implausible table count")
        self.tables: dict[int, TableInfo] = {}
        for i in range(self.num_tables):
            off = 0x1C + 16 * i
            t, ec, fp, lp = struct.unpack_from("<IIII", data, off)
            self.tables[t] = TableInfo(t, ec, fp, lp, off)

    # -- pages -----------------------------------------------------------------

    def page(self, index: int) -> PageInfo:
        off = index * self.page_size
        if off + PAGE_HEADER > len(self.buf):
            raise ValueError(f"page {index} beyond end of file")
        b = self.buf
        idx, ttype, nxt, gen = struct.unpack_from("<IIII", b, off + 4)
        n = b[off + 0x18] + 0x100 * (b[off + 0x19] & 1)
        present = struct.unpack_from("<H", b, off + 0x19)[0] >> 5
        flags = b[off + 0x1B]
        free, used, written, prev = struct.unpack_from("<HHHH", b, off + 0x1C)
        return PageInfo(idx, ttype, nxt, gen, n, present, flags, free, used,
                        written, prev)

    def table_pages(self, table: int) -> Iterator[PageInfo]:
        """Walk a table's page chain from first_page to last_page inclusive."""
        info = self.tables[table]
        index, seen = info.first_page, set()
        while True:
            if index in seen:
                raise ValueError(f"page cycle in table {table} at page {index}")
            seen.add(index)
            page = self.page(index)
            yield page
            if index == info.last_page:
                return
            index = page.next_page

    def slots(self, page: PageInfo) -> Iterator[tuple[int, int, bool]]:
        """Yield (slot, heap_offset, present) for every directory slot."""
        if page.is_index:
            return
        base_page = page.index * self.page_size
        for slot in range(page.slot_count):
            group, bit = divmod(slot, 16)
            base = base_page + self.page_size - group * 0x24
            presence = struct.unpack_from("<H", self.buf, base - 4)[0]
            heap_off = struct.unpack_from("<H", self.buf, base - 6 - 2 * bit)[0]
            yield slot, heap_off, bool(presence >> bit & 1)

    def row_refs(self, table: int, include_deleted: bool = False) -> Iterator[RowRef]:
        for page in self.table_pages(table):
            if page.is_index:
                continue
            base = page.index * self.page_size + PAGE_HEADER
            for slot, heap_off, present in self.slots(page):
                if present or include_deleted:
                    yield RowRef(table, page.index, slot, base + heap_off)

    # -- typed rows ------------------------------------------------------------

    def _u32(self, off: int) -> int:
        return struct.unpack_from("<I", self.buf, off)[0]

    def _u16(self, off: int) -> int:
        return struct.unpack_from("<H", self.buf, off)[0]

    def _track_string(self, row: int, slot: int) -> str:
        rel = self._u16(row + 0x5E + 2 * slot)
        return strings.decode(self.buf, row + rel)

    def tracks(self) -> list[Track]:
        out = []
        for ref in self.row_refs(Table.TRACKS):
            r = ref.offset
            out.append(Track(
                id=self._u32(r + 0x48),
                title=self._track_string(r, 17),
                artist_id=self._u32(r + 0x44),
                file_path=self._track_string(r, 20),
                filename=self._track_string(r, 19),
                file_size=self._u32(r + 0x10),
                duration=self._u16(r + 0x54),
                tempo=self._u32(r + 0x38),
                key_id=self._u32(r + 0x20),
                analyze_path=self._track_string(r, 14),
                ref=ref,
            ))
        return out

    def artists(self) -> list[Artist]:
        out = []
        for ref in self.row_refs(Table.ARTISTS):
            r = ref.offset
            subtype = self._u16(r)
            rid = self._u32(r + 4)
            name_off = self._u16(r + 0x0A) if subtype & 0x04 else self.buf[r + 9]
            out.append(Artist(rid, strings.decode(self.buf, r + name_off), ref))
        return out

    def named_rows(self, table: int) -> list[NamedRow]:
        """Genres, labels, artwork, history playlists: u32 id + string."""
        out = []
        for ref in self.row_refs(table):
            out.append(NamedRow(self._u32(ref.offset),
                                strings.decode(self.buf, ref.offset + 4), ref))
        return out

    def colors(self) -> list[NamedRow]:
        out = []
        for ref in self.row_refs(Table.COLORS):
            r = ref.offset
            out.append(NamedRow(self._u16(r + 5), strings.decode(self.buf, r + 8), ref))
        return out

    def keys(self) -> list[NamedRow]:
        out = []
        for ref in self.row_refs(Table.KEYS):
            r = ref.offset
            out.append(NamedRow(self._u32(r), strings.decode(self.buf, r + 8), ref))
        return out

    def playlist_tree(self) -> list[PlaylistNode]:
        out = []
        for ref in self.row_refs(Table.PLAYLIST_TREE):
            r = ref.offset
            parent, _unk, sort_order, nid, folder = struct.unpack_from("<IIIII", self.buf, r)
            out.append(PlaylistNode(nid, parent, sort_order, folder != 0,
                                    strings.decode(self.buf, r + 20), folder, ref))
        return out

    def playlist_entries(self) -> list[PlaylistEntry]:
        out = []
        for ref in self.row_refs(Table.PLAYLIST_ENTRIES):
            idx, tid, pid = struct.unpack_from("<III", self.buf, ref.offset)
            out.append(PlaylistEntry(idx, tid, pid, ref))
        return out

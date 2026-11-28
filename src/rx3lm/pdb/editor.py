"""Surgical editor for rekordbox ``export.pdb`` files.

Mirrors how rekordbox itself saves (SOURCE-SUPPORTED, fragmede/rekordbox-pdb
FORMAT.md "Writing"):

* the file is never rewritten; touched pages are patched;
* rows are appended into page heaps (directory grows down from page end);
* a row is deleted by clearing its presence bit (slot, offset and heap bytes
  stay forever) and the page gets the has-deletions flag (0x34);
* a variable-size update (e.g. renaming a playlist) is delete + append;
* fixed-width fields are patched in place.

Points that are INFERRED rather than observed are marked ``# INFERRED``.

The editor only works in memory. Persisting to the USB stick goes through
``rx3lm.storage`` which journals touched pages so a crash or a yanked stick
can always be rolled forward or back.
"""

from __future__ import annotations

import struct

from . import strings
from .reader import (FLAG_DATA, FLAG_HAS_DELETIONS, FLAG_INDEX, PAGE_HEADER,
                     PdbReader, RowRef, Table, dir_bytes)

MAX_SLOTS_PER_PAGE = 511  # slot-count encoding is 9 bits


def align4(n: int) -> int:
    return (n + 3) & ~3


class PdbEditor:
    """In-memory edit session over one export.pdb image."""

    def __init__(self, data: bytes | bytearray):
        self.original = bytes(data)
        self.buf = bytearray(data)
        self._reader: PdbReader | None = None
        hdr = self.reader
        self.page_size = hdr.page_size
        self._orig_slots: dict[int, int] = {}
        self._appends: dict[int, int] = {}
        self._deletes: dict[int, int] = {}
        self._gen_stamp: dict[int, int] = {}
        self._touched: dict[int, set[int]] = {}
        self._finalized_sequence: int | None = None

    # -- state -----------------------------------------------------------------

    @property
    def reader(self) -> PdbReader:
        if self._reader is None:
            self._reader = PdbReader(self.buf)
        return self._reader

    def _dirty(self) -> None:
        self._reader = None

    @property
    def modified(self) -> bool:
        return bool(self._touched)

    def _u16(self, off: int) -> int:
        return struct.unpack_from("<H", self.buf, off)[0]

    def _u32(self, off: int) -> int:
        return struct.unpack_from("<I", self.buf, off)[0]

    def _put(self, off: int, fmt: str, *values: int) -> None:
        struct.pack_into(fmt, self.buf, off, *values)

    def _slot_count(self, page_off: int) -> int:
        return self.buf[page_off + 0x18] + 0x100 * (self.buf[page_off + 0x19] & 1)

    def _present_count(self, page_off: int, n: int) -> int:
        count = 0
        for group in range((n + 15) // 16):
            base = page_off + self.page_size - group * 0x24
            in_group = min(16, n - group * 16)
            count += bin(self._u16(base - 4) & ((1 << in_group) - 1)).count("1")
        return count

    def _write_slot_header(self, page_off: int, n: int) -> None:
        present = self._present_count(page_off, n)
        self.buf[page_off + 0x18] = n & 0xFF
        self._put(page_off + 0x19, "<H", (present << 5) | (1 if n > 255 else 0))

    # -- save-transaction bookkeeping -------------------------------------------

    def _begin_page(self, table: int, page_index: int) -> None:
        """First structural touch of a page in this session."""
        if page_index in self._orig_slots:
            return
        page_off = page_index * self.page_size
        n = self._slot_count(page_off)
        self._orig_slots[page_index] = n
        self._appends[page_index] = 0
        self._deletes[page_index] = 0
        # A new save clears the written-this-save masks.
        for group in range((n + 15) // 16):
            self._put(page_off + self.page_size - group * 0x24 - 2, "<H", 0)
        if table not in self._gen_stamp:
            gen = max(p.generation for p in self.reader.table_pages(table))
            self._gen_stamp[table] = gen + 1
        self._touched.setdefault(table, set()).add(page_index)

    def _refresh_save_fields(self, page_index: int) -> None:
        page_off = page_index * self.page_size
        if self._appends[page_index]:
            self._put(page_off + 0x20, "<H", self._appends[page_index])
            self._put(page_off + 0x22, "<H", self._orig_slots[page_index])
        else:
            # Delete-only save: both fields carry the 0x1fff sentinel.
            self._put(page_off + 0x20, "<HH", 0x1FFF, 0x1FFF)

    # -- page allocation ------------------------------------------------------------

    def _allocate_page(self, table: int) -> int:
        info = self.reader.tables[table]
        new_page = info.empty_candidate
        next_unused = self._u32(0x0C)
        needed = (new_page + 1) * self.page_size
        if len(self.buf) < needed:
            self.buf.extend(bytes(needed - len(self.buf)))
        page_off = new_page * self.page_size
        self.buf[page_off : page_off + self.page_size] = bytes(self.page_size)
        self._put(page_off + 0x04, "<III", new_page, table, next_unused)
        self.buf[page_off + 0x1B] = FLAG_DATA
        self._put(page_off + 0x1C, "<H", self.page_size - PAGE_HEADER)
        old_last = info.last_page
        self._put(info.entry_offset + 4, "<I", next_unused)   # empty_candidate
        self._put(info.entry_offset + 12, "<I", new_page)     # last_page
        self._put(0x0C, "<I", next_unused + 1)
        if self.buf[old_last * self.page_size + 0x1B] & FLAG_INDEX:
            heap = old_last * self.page_size + PAGE_HEADER
            if self._u32(heap + 4) == 0x03FFFFFF:
                self._put(heap + 4, "<I", new_page)
                self._touched.setdefault(table, set()).add(old_last)
        self._dirty()
        self._begin_page(table, new_page)
        return new_page

    # -- primitive operations ----------------------------------------------------------

    def append_row(self, table: int, row: bytes, alloc: int,
                   index_shift_at: int | None = None) -> RowRef:
        """Append one row at the end of ``table``; returns where it landed."""
        if alloc < len(row):
            raise ValueError("allocation smaller than row")
        if alloc > self.page_size - PAGE_HEADER - dir_bytes(1):
            raise ValueError("row does not fit in a page")
        info = self.reader.tables[table]
        page_index = info.last_page
        page_off = page_index * self.page_size
        if self.buf[page_off + 0x1B] & FLAG_INDEX:
            page_index = self._allocate_page(table)
            page_off = page_index * self.page_size
        n = self._slot_count(page_off)
        used = self._u16(page_off + 0x1E)
        if (n + 1 > MAX_SLOTS_PER_PAGE or
                PAGE_HEADER + used + alloc + dir_bytes(n + 1) > self.page_size):
            page_index = self._allocate_page(table)
            page_off = page_index * self.page_size
            n, used = 0, 0
        self._begin_page(table, page_index)

        group, bit = divmod(n, 16)
        base = page_off + self.page_size - group * 0x24
        if bit == 0:
            self._put(base - 4, "<HH", 0, 0)
        start = page_off + PAGE_HEADER + used
        self.buf[start : start + alloc] = row + bytes(alloc - len(row))
        if index_shift_at is not None:
            self._put(start + index_shift_at, "<H", 0x20 * n)
        self._put(base - 6 - 2 * bit, "<H", used)
        self._put(base - 4, "<H", self._u16(base - 4) | (1 << bit))
        self._put(base - 2, "<H", self._u16(base - 2) | (1 << bit))

        new_n = n + 1
        used += alloc
        self._write_slot_header(page_off, new_n)
        self._put(page_off + 0x1C, "<HH",
                  self.page_size - PAGE_HEADER - used - dir_bytes(new_n), used)
        self._appends[page_index] += 1
        self._refresh_save_fields(page_index)
        self._dirty()
        return RowRef(table, page_index, n, start)

    def delete_row(self, ref: RowRef) -> None:
        """Delete a row by clearing its presence bit (rekordbox semantics)."""
        page_off = ref.page * self.page_size
        n = self._slot_count(page_off)
        if not 0 <= ref.slot < n:
            raise ValueError("slot out of range")
        group, bit = divmod(ref.slot, 16)
        base = page_off + self.page_size - group * 0x24
        presence = self._u16(base - 4)
        if not presence >> bit & 1:
            raise ValueError("row already deleted")
        self._begin_page(ref.table, ref.page)
        self._put(base - 4, "<H", presence & ~(1 << bit))
        # INFERRED: a row deleted in the same save that wrote it also loses
        # its written bit (it is no longer a live row of this save).
        written = self._u16(base - 2)
        if written >> bit & 1:
            self._put(base - 2, "<H", written & ~(1 << bit))
            self._appends[ref.page] = max(0, self._appends[ref.page] - 1)
        self._write_slot_header(page_off, n)
        self.buf[page_off + 0x1B] |= FLAG_HAS_DELETIONS
        self._deletes[ref.page] += 1
        self._refresh_save_fields(ref.page)
        self._dirty()

    def patch_u32(self, ref: RowRef, field_offset: int, value: int) -> None:
        """Patch a fixed-width u32 field of a live row in place."""
        if not 0 <= value <= 0xFFFFFFFF:
            raise ValueError("u32 out of range")
        self._begin_page(ref.table, ref.page)
        self._put(ref.offset + field_offset, "<I", value)
        self._dirty()

    # -- typed row builders --------------------------------------------------------------

    @staticmethod
    def playlist_node_row(node_id: int, parent_id: int, sort_order: int,
                          is_folder: bool, name: str) -> tuple[bytes, int]:
        s = strings.encode(name)
        row = struct.pack("<IIIII", parent_id, 0, sort_order, node_id,
                          1 if is_folder else 0) + s
        return row, align4(20 + len(s))

    def append_playlist_node(self, node_id: int, parent_id: int, sort_order: int,
                             is_folder: bool, name: str) -> RowRef:
        row, alloc = self.playlist_node_row(node_id, parent_id, sort_order,
                                            is_folder, name)
        return self.append_row(Table.PLAYLIST_TREE, row, alloc)

    def append_playlist_entry(self, entry_index: int, track_id: int,
                              playlist_id: int) -> RowRef:
        row = struct.pack("<III", entry_index, track_id, playlist_id)
        return self.append_row(Table.PLAYLIST_ENTRIES, row, 12)

    # -- finishing ------------------------------------------------------------------------

    def finalize(self) -> bytes:
        """Stamp generations and bump the save sequence; return the image."""
        if self._touched:
            for table, pages in self._touched.items():
                for page in pages:
                    off = page * self.page_size
                    if not self.buf[off + 0x1B] & FLAG_INDEX:
                        self._put(off + 0x10, "<I", self._gen_stamp[table])
            if self._finalized_sequence is None:
                self._finalized_sequence = self._u32(0x14) + 1
            self._put(0x14, "<I", self._finalized_sequence)
            self._dirty()
        return bytes(self.buf)

    def changed_pages(self) -> list[int]:
        """Page indices whose bytes differ from the session's starting image."""
        ps = self.page_size
        image = self.finalize()
        total = max(len(image), len(self.original)) // ps
        out = []
        for i in range(total):
            a = self.original[i * ps : (i + 1) * ps]
            b = image[i * ps : (i + 1) * ps]
            if a != b:
                out.append(i)
        return out

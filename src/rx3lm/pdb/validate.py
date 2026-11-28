"""Structural and referential validation of an export.pdb image.

Every invariant checked here was observed on real rekordbox exports
(fragmede/rekordbox-pdb FORMAT.md: 202/202 data pages across four exports).
A write is only committed to the stick if the post-image passes
``validate()`` with no errors.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .reader import PAGE_HEADER, PdbReader, Table, dir_bytes


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def __str__(self) -> str:
        lines = [f"ERROR: {e}" for e in self.errors]
        lines += [f"warning: {w}" for w in self.warnings]
        return "\n".join(lines) or "OK"


def validate(data: bytes | bytearray, *, referential: bool = True) -> Report:
    rep = Report()
    try:
        r = PdbReader(data)
    except ValueError as exc:
        rep.errors.append(str(exc))
        return rep
    ps = r.page_size
    max_page_in_file = len(data) // ps
    if len(data) % ps:
        rep.errors.append("file length is not a multiple of the page size")

    owner: dict[int, int] = {}
    for t, info in r.tables.items():
        for p in (info.first_page, info.last_page, info.empty_candidate):
            if p >= r.next_unused_page:
                rep.errors.append(f"table {t}: page {p} >= next_unused_page")
        try:
            pages = list(r.table_pages(t))
        except ValueError as exc:
            rep.errors.append(f"table {t}: {exc}")
            continue
        if pages and pages[-1].next_page != info.empty_candidate:
            rep.errors.append(f"table {t}: last page next != empty candidate")
        for pg in pages:
            if pg.index in owner:
                rep.errors.append(f"page {pg.index} shared by tables {owner[pg.index]} and {t}")
            owner[pg.index] = t
            if pg.table != t:
                rep.errors.append(f"page {pg.index}: table type {pg.table}, expected {t}")
            if pg.is_index:
                continue
            n, used, free = pg.slot_count, pg.used_size, pg.free_size
            if used % 4:
                rep.errors.append(f"page {pg.index}: used_size not 4-aligned")
            if 2 * n + 4 * ((n + 15) // 16) != ps - PAGE_HEADER - used - free:
                rep.errors.append(f"page {pg.index}: size arithmetic broken "
                                  f"(n={n} used={used} free={free})")
            if PAGE_HEADER + used + dir_bytes(n) > ps:
                rep.errors.append(f"page {pg.index}: heap overlaps directory")
            present, last_off = 0, -1
            for slot, off, live in r.slots(pg):
                present += live
                if off % 4:
                    rep.errors.append(f"page {pg.index} slot {slot}: offset not aligned")
                if off >= used and n:
                    rep.errors.append(f"page {pg.index} slot {slot}: offset beyond heap")
                if off <= last_off:
                    rep.errors.append(f"page {pg.index} slot {slot}: offsets not ascending")
                last_off = off
            if present != pg.present_count:
                rep.errors.append(f"page {pg.index}: present count {pg.present_count} "
                                  f"!= presence bits {present}")
            if pg.slot_count and present < pg.slot_count and not pg.flags & 0x10:
                rep.warnings.append(f"page {pg.index}: deleted slots without 0x10 flag")
        if info.last_page >= max_page_in_file:
            rep.errors.append(f"table {t}: last page beyond end of file")

    if not rep.ok or not referential:
        return rep

    try:
        tracks = {t.id for t in r.tracks()}
        tree = r.playlist_tree()
        entries = r.playlist_entries()
    except (ValueError, IndexError, UnicodeDecodeError) as exc:
        rep.errors.append(f"row decoding failed: {exc}")
        return rep
    nodes: dict[int, object] = {}
    for n in tree:
        if n.id in nodes:
            rep.errors.append(f"duplicate live playlist-tree id {n.id}")
        nodes[n.id] = n
    for n in tree:
        if n.parent_id and (n.parent_id not in nodes or not nodes[n.parent_id].is_folder):
            rep.errors.append(f"playlist {n.id} '{n.name}': parent {n.parent_id} missing or not a folder")
    # Cycle check
    for n in tree:
        seen, cur = set(), n
        while cur.parent_id and cur.parent_id in nodes:
            if cur.id in seen:
                rep.errors.append(f"playlist tree cycle at {n.id}")
                break
            seen.add(cur.id)
            cur = nodes[cur.parent_id]
    sibling_orders: dict[tuple[int, int], int] = {}
    for n in tree:
        key = (n.parent_id, n.sort_order)
        if key in sibling_orders:
            rep.warnings.append(f"playlists {sibling_orders[key]} and {n.id} share sort_order")
        sibling_orders[key] = n.id
    seen_idx: set[tuple[int, int]] = set()
    for e in entries:
        if e.track_id not in tracks:
            rep.errors.append(f"entry {e.entry_index} of playlist {e.playlist_id}: unknown track {e.track_id}")
        node = nodes.get(e.playlist_id)
        if node is None:
            rep.errors.append(f"entry references missing playlist {e.playlist_id}")
        elif node.is_folder:
            rep.errors.append(f"entry references folder {e.playlist_id}")
        if (e.playlist_id, e.entry_index) in seen_idx:
            rep.errors.append(f"duplicate entry_index {e.entry_index} in playlist {e.playlist_id}")
        seen_idx.add((e.playlist_id, e.entry_index))
    return rep

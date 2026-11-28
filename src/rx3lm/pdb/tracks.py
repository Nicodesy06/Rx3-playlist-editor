"""Track / artist row construction — used ONLY to build test fixtures.

RX3 Library Manager never creates, alters or deletes track rows on a real
stick: playlist management only touches the playlist tree (table 7) and
playlist entries (table 8). Row layouts follow fragmede/rekordbox-pdb
(``edit.py``, MIT) and FORMAT.md.
"""

from __future__ import annotations

import struct

from . import strings
from .editor import PdbEditor, align4
from .reader import Table

FILE_TYPE_CODES = {".mp3": 0x01, ".m4a": 0x04, ".wav": 0x0B, ".aiff": 0x0C,
                   ".aif": 0x0C, ".flac": 0x05}


def append_artist(ed: PdbEditor, artist_id: int, name: str) -> None:
    s = strings.encode(name)
    row = struct.pack("<HHIBB", 0x60, 0, artist_id, 0x03, 0x0A) + s
    ed.append_row(Table.ARTISTS, row, align4(10 + align4(len(s))) + 4,
                  index_shift_at=2)


def append_track(ed: PdbEditor, *, track_id: int, title: str, file_path: str,
                 artist_id: int = 0, tempo: int = 12000, duration: int = 300,
                 file_size: int = 0, key_id: int = 0, unique: int | None = None,
                 analyze_path: str = "", date_added: str = "2026-01-01") -> None:
    filename = file_path.rsplit("/", 1)[-1]
    texts = [
        "", "", "2", "2", "",
        "", "ON", "ON", "", "",
        date_added, "", "", "",
        analyze_path, date_added,
        "", title, "", filename, file_path,
    ]
    encoded = [strings.encode(t) for t in texts]
    alloc = 0x88 + sum(align4(len(e)) for e in encoded) + 4
    ext = "." + file_path.rsplit(".", 1)[-1].lower() if "." in file_path else ""
    fixed = struct.pack(
        "<HHIIIIIHH12IHHHHHHBBHH",
        0x0024, 0, 0x000C0700, 44100, 0, file_size,
        unique if unique is not None else 0x00100000 + track_id,
        0xAE49, 0x03DD,
        0, key_id, 0, 0, 0,
        320, 0, tempo, 0, 0, artist_id, track_id,
        0, 0, 0, 16, duration,
        0x0029, 0, 0, FILE_TYPE_CODES.get(ext, 0x01), 0x0003,
    )
    offsets, blob, pos = [], bytearray(), 0x88
    for enc in encoded:
        if enc[0] & 1 == 0 and pos % 4:
            pad = 4 - pos % 4
            blob.extend(bytes(pad))
            pos += pad
        offsets.append(pos)
        blob.extend(enc)
        pos += len(enc)
    row = fixed + struct.pack("<21H", *offsets) + bytes(blob)
    ed.append_row(Table.TRACKS, row, max(alloc, len(row)), index_shift_at=2)

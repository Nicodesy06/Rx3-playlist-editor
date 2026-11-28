"""DeviceSQL string codec (rekordbox export.pdb).

Encoding rules (SOURCE-SUPPORTED: fragmede/rekordbox-pdb FORMAT.md, crate-digger
rekordbox_pdb.ksy):

* first byte odd   -> short ASCII, length (b >> 1) - 1, text at +1
* first byte 0x40  -> long ASCII,  u16 total length at +1, text at +4
* first byte 0x90  -> long UTF-16LE, same framing as 0x40

rekordbox picks: pure ASCII <= 126 chars -> short; longer ASCII -> 0x40;
any non-ASCII character -> 0x90.
"""

from __future__ import annotations

import struct

MAX_SHORT_ASCII = 126
MAX_LONG_BYTES = 0xFFFF - 4


def encode(text: str) -> bytes:
    """Encode ``text`` exactly the way rekordbox does."""
    try:
        raw = text.encode("ascii")
    except UnicodeEncodeError:
        payload = text.encode("utf-16-le")
        if len(payload) > MAX_LONG_BYTES:
            raise ValueError("string too long for DeviceSQL encoding") from None
        return struct.pack("<BHB", 0x90, len(payload) + 4, 0) + payload
    if len(raw) <= MAX_SHORT_ASCII:
        return bytes([(len(raw) + 1) * 2 + 1]) + raw
    if len(raw) > MAX_LONG_BYTES:
        raise ValueError("string too long for DeviceSQL encoding")
    return struct.pack("<BHB", 0x40, len(raw) + 4, 0) + raw


def decode(buf: bytes | bytearray | memoryview, off: int) -> str:
    """Decode the DeviceSQL string starting at ``off``."""
    kind = buf[off]
    if kind & 1:
        length = (kind >> 1) - 1
        return bytes(buf[off + 1 : off + 1 + length]).decode("ascii", "replace")
    if kind in (0x40, 0x90):
        total = struct.unpack_from("<H", buf, off + 1)[0]
        payload = bytes(buf[off + 4 : off + total])
        if kind == 0x40:
            return payload.decode("ascii", "replace")
        # ISRC oddity: kind 0x90 whose payload is 0x03 + ASCII + 0x00.
        if payload[:1] == b"\x03":
            return payload[1:].rstrip(b"\x00").decode("ascii", "replace")
        return payload.decode("utf-16-le", "replace")
    raise ValueError(f"unknown DeviceSQL string kind 0x{kind:02x} at {off:#x}")


def encoded_length(buf: bytes | bytearray, off: int) -> int:
    kind = buf[off]
    if kind & 1:
        return kind >> 1
    return struct.unpack_from("<H", buf, off + 1)[0]

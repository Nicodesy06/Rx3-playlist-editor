"""Regression for the first released app: 'No module named inflate64'.

Pioneer's GPL source archives are Deflate64-compressed zips. The toolkit's
key reader needs the inflate64 package; this builds a synthetic Deflate64 zip
(random bytes, not the real package) and reads it through the toolkit's own
code. The packaged app's --self-test imports the same libraries."""
import os
import struct
import sys
import zlib
from pathlib import Path

import pytest

TOOLKIT = Path(__file__).resolve().parents[1] / "build" / "toolkit"


def test_toolkit_reads_deflate64_member(tmp_path):
    if not (TOOLKIT / "app/firmware/key_source.py").exists():
        pytest.skip("run tools/build_toolkit.sh first")
    inflate64 = pytest.importorskip("inflate64")
    sys.path.insert(0, str(TOOLKIT))
    from app.firmware import key_source as ks
    payload = os.urandom(200_000) + b"RX3LM" * 20000
    d = inflate64.Deflater()
    comp = d.deflate(payload) + d.flush()
    name = b"pioneerdj_xdj_rx3.tar.bz2.00"
    crc = zlib.crc32(payload)
    local = struct.pack("<IHHHHHIIIHH", 0x04034B50, 20, 0, 9, 0, 0, crc, len(comp), len(payload), len(name), 0) + name
    central = struct.pack("<IHHHHHHIIIHHHHHII", 0x02014B50, 20, 20, 0, 9, 0, 0, crc, len(comp),
                          len(payload), len(name), 0, 0, 0, 0, 0, 0) + name
    end = struct.pack("<IHHHHIIH", 0x06054B50, 0, 0, 1, 1, len(central), len(local) + len(comp), 0)
    f = tmp_path / "part.zip"
    f.write_bytes(local + comp + central + end)
    part = ks.Part(url="", name=f.name, size=f.stat().st_size, sha256="", member=name.decode())
    assert b"".join(ks._inflated(f, part)) == payload


def test_app_requirements_cover_lazy_imports():
    req = (Path(__file__).resolve().parents[1] / "packaging/requirements-app.txt").read_text()
    for module in ("inflate64", "certifi", "pycdlib", "cryptography"):
        assert module in req

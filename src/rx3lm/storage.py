"""Crash-safe persistence of playlist edits on a FAT32/exFAT USB stick.

FAT gives no atomic rename and no ordering guarantees, so the stick is never
trusted to "do the right thing" mid-write. Instead (see SAFETY_AND_RECOVERY.md):

1.  the edited image is validated in memory; an invalid image is never written;
2.  a pristine *baseline* copy of export.pdb is kept from the first edit after
    every fresh rekordbox export (this is also the "original" state for the
    three-way sync with the desktop);
3.  a write-ahead log (WAL) holding pre- and post-images of every touched page,
    plus SHA-256 of the whole file before/after, is written and fsynced BEFORE
    export.pdb is modified;
4.  only the touched pages are overwritten in place (no FAT chain changes
    unless the file grows), then fsync, then a read-back hash check;
5.  the WAL is deleted only once the journal says "committed".

On every open, a leftover WAL is resolved: complete WAL + post-hash present ->
committed; pre-hash present -> aborted; anything else -> roll forward from the
WAL, or back, or finally restore the baseline and go read-only.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import struct
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from .journal import Journal
from .library import Library, LibraryError, Op
from .pdb.editor import PdbEditor
from .pdb.lineage import descends_from
from .pdb.validate import validate

WAL_MAGIC = b"RX3WAL01"
STATE_DIR = "RX3LM"
PDB_REL = Path("PIONEER") / "rekordbox" / "export.pdb"
KEEP_BACKUPS = 5


class StorageError(Exception):
    pass


class ReadOnlyError(StorageError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _fsync_dir(path: Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _write_durable(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    _fsync_dir(path.parent)


# -- WAL encoding -------------------------------------------------------------

def encode_wal(meta: dict, pages: list[tuple[int, bytes | None, bytes | None]]) -> bytes:
    """meta JSON + for each page (index, pre-image or None, post-image or None)."""
    body = bytearray()
    mj = json.dumps(meta, sort_keys=True).encode()
    body += struct.pack("<I", len(mj)) + mj + struct.pack("<I", len(pages))
    for index, pre, post in pages:
        flags = (1 if pre is not None else 0) | (2 if post is not None else 0)
        body += struct.pack("<IB", index, flags)
        body += pre or b""
        body += post or b""
    digest = hashlib.sha256(body).digest()
    return WAL_MAGIC + struct.pack("<I", len(body)) + bytes(body) + digest


def decode_wal(blob: bytes, page_size: int):
    if len(blob) < 12 or blob[:8] != WAL_MAGIC:
        raise StorageError("WAL header missing or torn")
    (length,) = struct.unpack_from("<I", blob, 8)
    body = blob[12 : 12 + length]
    digest = blob[12 + length : 12 + length + 32]
    if len(body) != length or hashlib.sha256(body).digest() != digest:
        raise StorageError("WAL torn or corrupt")
    (mlen,) = struct.unpack_from("<I", body, 0)
    meta = json.loads(body[4 : 4 + mlen])
    pos = 4 + mlen
    (count,) = struct.unpack_from("<I", body, pos)
    pos += 4
    pages = []
    for _ in range(count):
        index, flags = struct.unpack_from("<IB", body, pos)
        pos += 5
        pre = post = None
        if flags & 1:
            pre = body[pos : pos + page_size]
            pos += page_size
        if flags & 2:
            post = body[pos : pos + page_size]
            pos += page_size
        pages.append((index, pre, post))
    return meta, pages


# -- the stick ----------------------------------------------------------------

@dataclass
class OpenResult:
    recovered: str | None
    readonly_reason: str | None


class Stick:
    """One mounted USB stick holding a Device Library export."""

    def __init__(self, root: str | Path, *, device_id: str | None = None):
        self.root = Path(root)
        self.pdb = self.root / PDB_REL
        if not self.pdb.is_file():
            raise StorageError(f"no Device Library at {self.pdb}")
        self.state = self.root / STATE_DIR
        self.wal = self.state / "wal" / "pending.wal"
        self.journal = Journal(self.state / "journal.jsonl")
        self.device_id = device_id or self._stick_id()
        self.readonly_reason: str | None = None
        self.recovered = self.recover()
        self._check_compat()

    def _stick_id(self) -> str:
        self.state.mkdir(exist_ok=True)
        f = self.state / "stick.json"
        if f.exists():
            return json.loads(f.read_text())["stick_id"]
        sid = str(uuid.uuid4())
        _write_durable(f, json.dumps({"stick_id": sid, "created": time.time()}).encode())
        return sid

    def read(self) -> bytes:
        return self.pdb.read_bytes()

    def _check_compat(self) -> None:
        rep = validate(self.read())
        if not rep.ok:
            self.readonly_reason = "export.pdb failed validation: " + "; ".join(rep.errors[:3])

    # -- lock -------------------------------------------------------------------

    def _lock(self) -> Path:
        lock = self.state / "lock"
        self.state.mkdir(exist_ok=True)
        info = json.dumps({"pid": os.getpid(), "host": socket.gethostname(), "t": time.time()})
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                held = json.loads(lock.read_text())
            except (OSError, ValueError):
                held = {}
            alive = False
            if held.get("host") == socket.gethostname():
                try:
                    os.kill(int(held.get("pid", -1)), 0)
                    alive = True
                except (OSError, ValueError):
                    alive = False
            if alive:
                raise StorageError(f"stick is locked by pid {held.get('pid')}")
            lock.unlink(missing_ok=True)  # stale lock from a dead process
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, info.encode())
        os.fsync(fd)
        os.close(fd)
        return lock

    # -- baseline and backups --------------------------------------------------------

    def baseline_path(self) -> Path | None:
        meta = self.state / "baseline" / "baseline.json"
        if not meta.exists():
            return None
        return self.state / "baseline" / json.loads(meta.read_text())["file"]

    def baseline_meta(self) -> dict | None:
        meta = self.state / "baseline" / "baseline.json"
        return json.loads(meta.read_text()) if meta.exists() else None

    def baseline_is_stale(self, current: bytes) -> bool:
        """True when ``current`` does not descend surgically from the baseline
        (typically: rekordbox re-exported the stick)."""
        base = self.baseline_path()
        if base is None or not base.exists():
            return True
        return not descends_from(base.read_bytes(), current)

    def ensure_baseline(self, current: bytes) -> bool:
        """Keep the pristine export from the first edit after an export.

        A new baseline is taken when there is none, or when export.pdb no longer
        descends from it (rekordbox re-exported). Returns True if one was taken.
        Edits made natively by the console (Tag List playlists, history) keep
        the lineage and therefore keep the baseline.
        """
        if not self.baseline_is_stale(current):
            return False
        if self.baseline_meta() is not None and self.journal.unsynced_ops():
            # Re-export happened with console edits not yet synced: keep them
            # in the journal (archived) and the old baseline in history.
            self.journal.archive(reason="re-export detected with unsynced console edits")
        old = self.baseline_path()
        if old is not None and old.exists():
            hist = self.state / "sync" / "history"
            hist.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(old, hist / old.name)
        cur_sha = sha256(current)
        bdir = self.state / "baseline"
        bdir.mkdir(parents=True, exist_ok=True)
        name = f"export.{cur_sha[:16]}.pdb"
        _write_durable(bdir / name, current)
        _write_durable(bdir / "baseline.json", json.dumps(
            {"file": name, "sha256": cur_sha, "taken": time.time()}).encode())
        if old is not None and old.exists() and old.name != name:
            old.unlink()
        return True

    def _backup(self, current: bytes) -> None:
        bdir = self.state / "backups"
        bdir.mkdir(parents=True, exist_ok=True)
        seq = struct.unpack_from("<I", current, 0x14)[0]
        _write_durable(bdir / f"export.seq{seq:08d}.pdb", current)
        olds = sorted(bdir.glob("export.seq*.pdb"))
        for old in olds[:-KEEP_BACKUPS]:
            old.unlink(missing_ok=True)

    # -- recovery ------------------------------------------------------------------

    def recover(self) -> str | None:
        outcome = self._recover_wal()
        self._reconcile_prepared()
        return outcome

    def _reconcile_prepared(self) -> None:
        """Ops left "prepared" with no WAL (e.g. torn WAL): decide by hash."""
        dangling = [o for o in self.journal.ops() if o.get("status") == "prepared"]
        if not dangling or self.wal.exists():
            return
        cur = sha256(self.read())
        for op in dangling:
            status = "committed" if cur == op.get("sha_after") else "aborted"
            self.journal.set_status(op["op_id"], status, note="reconciled after interruption")

    def _recover_wal(self) -> str | None:
        if not self.wal.exists():
            return None
        current = self.read()
        page_size = struct.unpack_from("<I", current, 4)[0]
        try:
            meta, pages = decode_wal(self.wal.read_bytes(), page_size)
        except StorageError:
            # A torn WAL means export.pdb was never touched (WAL is fsynced
            # before the first page write).
            self._finish_wal(None, "aborted", "torn WAL discarded")
            return "aborted: WAL was incomplete, database untouched"
        cur = sha256(current)
        if cur == meta["sha_after"]:
            self._finish_wal(meta, "committed", "found applied after interruption")
            return "committed: interrupted after write, confirmed"
        if cur == meta["sha_before"]:
            self._finish_wal(meta, "aborted", "found unapplied after interruption")
            return "aborted: interrupted before write, database unchanged"
        # Partially written: roll forward from the WAL.
        self._apply_pages(pages, meta["new_len"], use_post=True)
        if sha256(self.read()) == meta["sha_after"]:
            self._finish_wal(meta, "committed", "rolled forward")
            return "committed: partial write rolled forward"
        self._apply_pages(pages, meta["orig_len"], use_post=False)
        if sha256(self.read()) == meta["sha_before"]:
            self._finish_wal(meta, "aborted", "rolled back")
            return "aborted: partial write rolled back"
        base = self.baseline_path()
        if base and base.exists():
            shutil.copyfile(base, self.pdb)
        self._finish_wal(meta, "failed", "restored baseline")
        self.readonly_reason = "recovery restored the baseline; inspect before editing"
        return "failed: baseline restored, stick is read-only"

    def _apply_pages(self, pages, final_len: int, *, use_post: bool) -> None:
        with open(self.pdb, "r+b") as fh:
            for index, pre, post in pages:
                img = post if use_post else pre
                if img is None:
                    continue
                fh.seek(index * len(img))
                fh.write(img)
            fh.truncate(final_len)
            fh.flush()
            os.fsync(fh.fileno())

    def _finish_wal(self, meta: dict | None, status: str, note: str) -> None:
        if meta:
            for op_id in meta.get("op_ids", []):
                self.journal.set_status(op_id, status, note=note)
        self.wal.unlink(missing_ok=True)
        _fsync_dir(self.wal.parent)

    # -- sessions ----------------------------------------------------------------

    def session(self, session_id: str | None = None) -> "Session":
        if self.readonly_reason:
            return Session(self, session_id, readonly=True)
        return Session(self, session_id)


class Session:
    """One edit transaction: library ops on an in-memory copy, then commit."""

    def __init__(self, stick: Stick, session_id: str | None = None, *, readonly: bool = False):
        self.stick = stick
        self.session_id = session_id or str(uuid.uuid4())
        self.readonly = readonly
        self.before = stick.read()
        self.editor = PdbEditor(self.before)
        self.lib = Library(self.editor)
        self.ops: list[Op] = []

    def run(self, method: str, *args, **kwargs) -> Op:
        op = getattr(self.lib, method)(*args, **kwargs)
        self.ops.append(op)
        return op

    def plan(self) -> dict:
        after = self.editor.finalize()
        return {"ops": [o.to_dict() for o in self.ops],
                "changed_pages": self.editor.changed_pages(),
                "sha_before": sha256(self.before), "sha_after": sha256(after),
                "validation": str(validate(after))}

    def commit(self, *, dry_run: bool = False, undo_of: str | None = None) -> list[str]:
        if not self.ops:
            return []
        if self.readonly:
            raise ReadOnlyError(self.stick.readonly_reason or "read-only session")
        after = self.editor.finalize()
        rep = validate(after)
        if not rep.ok:
            raise StorageError("edited image failed validation, nothing written:\n" + str(rep))
        if dry_run:
            return []
        st = self.stick
        ps = self.editor.page_size
        changed = self.editor.changed_pages()
        pages = []
        for i in changed:
            pre = self.before[i * ps : (i + 1) * ps] if (i + 1) * ps <= len(self.before) else None
            post = after[i * ps : (i + 1) * ps] if (i + 1) * ps <= len(after) else None
            pages.append((i, pre, post))
        lock = st._lock()
        try:
            if st.read() != self.before:
                raise StorageError("export.pdb changed on disk since this session started")
            need = len(self.before) * 2 + len(changed) * ps * 2 + (1 << 20)
            if shutil.disk_usage(st.root).free < need:
                raise StorageError("not enough free space on the stick for a safe write")
            st.ensure_baseline(self.before)
            st._backup(self.before)
            seq_before = struct.unpack_from("<I", self.before, 0x14)[0]
            seq_after = struct.unpack_from("<I", after, 0x14)[0]
            op_ids = []
            for op in self.ops:
                op_id = str(uuid.uuid4())
                op_ids.append(op_id)
                st.journal.append({
                    "op_id": op_id, "device_id": st.device_id, "session_id": self.session_id,
                    "ts": time.time(), "type": op.type, "params": op.params,
                    "inverse": op.inverse, "undo_of": undo_of,
                    "db_seq_before": seq_before, "db_seq_after": seq_after,
                    "sha_before": sha256(self.before), "sha_after": sha256(after),
                    "status": "prepared"})
            meta = {"op_ids": op_ids, "sha_before": sha256(self.before),
                    "sha_after": sha256(after), "orig_len": len(self.before),
                    "new_len": len(after), "page_size": ps}
            st.wal.parent.mkdir(parents=True, exist_ok=True)
            _write_durable(st.wal, encode_wal(meta, pages))
            st._apply_pages(pages, len(after), use_post=True)
            if sha256(st.read()) != meta["sha_after"]:
                st._apply_pages(pages, len(self.before), use_post=False)
                st._finish_wal(meta, "aborted", "read-back mismatch, rolled back")
                raise StorageError("read-back verification failed; rolled back")
            st._finish_wal(meta, "committed", "")
            return op_ids
        finally:
            lock.unlink(missing_ok=True)


def undo_last(stick: Stick) -> list[str]:
    """Undo the most recent committed, not-yet-undone operation."""
    target = stick.journal.last_undoable()
    if target is None:
        raise LibraryError("nothing to undo")
    s = stick.session()
    s.ops.append(s.lib.apply_inverse(target["inverse"]))
    s.ops[-1].type = "undo"
    s.ops[-1].params = {"undo_of": target["op_id"], "original_type": target["type"]}
    return s.commit(undo_of=target["op_id"])

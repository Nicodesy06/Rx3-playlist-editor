"""Append-only JSON-lines change journal stored on the stick (RX3LM/journal.jsonl).

Records are of two shapes:

* an operation record (has "type"), written with status "prepared";
* a status record {"op_id", "status", "note", "ts"} appended later.

Folding the file yields the current status of every operation. Writes are
appended and fsynced; a torn last line (power loss) is ignored on read, which
is safe because the WAL protocol in ``storage`` never relies on a status line
that was not durably written before acting.

Idempotency: every operation has a UUID ``op_id``; the desktop bridge records
which op_ids it has applied and never applies one twice.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path


class Journal:
    def __init__(self, path: Path):
        self.path = Path(path)

    def _append_line(self, record: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n"
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())

    def append(self, record: dict) -> None:
        self._append_line(record)

    def set_status(self, op_id: str, status: str, note: str = "") -> None:
        self._append_line({"op_id": op_id, "status": status, "note": note, "ts": time.time()})

    def raw(self) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        with open(self.path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue  # torn trailing line
        return out

    def ops(self) -> list[dict]:
        """Operation records in order, each with its folded latest status."""
        ops: dict[str, dict] = {}
        order: list[str] = []
        for rec in self.raw():
            if "type" in rec:
                if rec["op_id"] not in ops:
                    order.append(rec["op_id"])
                ops[rec["op_id"]] = dict(rec)
            elif rec.get("op_id") in ops:
                ops[rec["op_id"]]["status"] = rec["status"]
                if rec.get("note"):
                    ops[rec["op_id"]]["note"] = rec["note"]
                if rec.get("synced"):
                    ops[rec["op_id"]]["synced"] = True
            elif rec.get("archive"):
                for op_id in order:
                    ops[op_id]["archived"] = True
        return [ops[i] for i in order]

    def committed(self) -> list[dict]:
        return [o for o in self.ops() if o.get("status") == "committed"]

    def last_committed_sha(self) -> str | None:
        done = self.committed()
        return done[-1]["sha_after"] if done else None

    def unsynced_ops(self) -> list[dict]:
        return [o for o in self.committed()
                if not o.get("archived") and not o.get("synced")]

    def last_undoable(self) -> dict | None:
        committed = self.committed()
        undone = {o["undo_of"] for o in committed if o.get("undo_of")}
        for op in reversed(committed):
            if op["type"] == "undo" or op.get("archived"):
                continue
            if op["op_id"] in undone:
                continue
            return op
        return None

    def archive(self, reason: str) -> None:
        """Mark all current ops as belonging to a superseded export."""
        self._append_line({"archive": True, "reason": reason, "ts": time.time()})

    def mark_synced(self, op_ids: list[str], target: str) -> None:
        for op_id in op_ids:
            self._append_line({"op_id": op_id, "status": "committed",
                               "note": f"synced to {target}", "ts": time.time(),
                               "synced": True})

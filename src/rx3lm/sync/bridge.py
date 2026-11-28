"""Desktop Sync Bridge orchestration: stick -> desktop Collection.

    plan = prepare(stick, desktop)      # read-only, safe to run any time
    result = apply(stick, desktop, plan) # only if plan.clean (or resolved)

After a successful apply the stick's baseline is *rebased* to the synced state,
so the next sync only carries newer console edits, and the journal entries are
marked synced (idempotency: a re-run finds nothing to do).
"""

from __future__ import annotations

import json
import shutil
import time

from ..storage import Stick, _write_durable, sha256
from .desktop import DesktopLibrary, SyncPlan, plan_sync
from .snapshot import snapshot


def _mapping_file(stick: Stick):
    return stick.state / "sync" / "mapping.json"


def load_mapping(stick: Stick) -> dict[int, str]:
    f = _mapping_file(stick)
    if not f.exists():
        return {}
    data = json.loads(f.read_text())
    if data.get("baseline_sha") != (stick.baseline_meta() or {}).get("sha256"):
        return {}
    return {int(k): v for k, v in data["mapping"].items()}


def prepare(stick: Stick, desktop: DesktopLibrary,
            resolutions: dict[int, str] | None = None) -> SyncPlan:
    current = stick.read()
    # A fresh export (or first contact) becomes the baseline: nothing on the
    # stick is then newer than the Collection it came from.
    stick.ensure_baseline(current)
    base_path = stick.baseline_path()
    base = base_path.read_bytes() if base_path and base_path.exists() else current
    return plan_sync(snapshot(base), snapshot(current), desktop,
                     saved_mapping=load_mapping(stick), resolutions=resolutions)


def apply(stick: Stick, desktop: DesktopLibrary, plan: SyncPlan) -> dict:
    if not plan.clean:
        raise RuntimeError("plan has unresolved conflicts")
    current = stick.read()
    created = desktop.apply(plan.actions) if plan.actions else {}
    mapping = dict(plan.mapping)
    for key, did in created.items():
        mapping[int(key.split(":", 1)[1])] = did
    # Rebase: the synced state becomes the new baseline.
    bdir = stick.state / "baseline"
    bdir.mkdir(parents=True, exist_ok=True)
    sha = sha256(current)
    name = f"export.{sha[:16]}.pdb"
    old = stick.baseline_path()
    _write_durable(bdir / name, current)
    _write_durable(bdir / "baseline.json", json.dumps(
        {"file": name, "sha256": sha, "taken": time.time(), "rebased_by_sync": True}).encode())
    if old and old.exists() and old.name != name:
        hist = stick.state / "sync" / "history"
        hist.mkdir(parents=True, exist_ok=True)
        shutil.move(str(old), hist / old.name)
    _write_durable(_mapping_file(stick), json.dumps(
        {"baseline_sha": sha, "mapping": {str(k): v for k, v in mapping.items()}}).encode())
    ops = [o["op_id"] for o in stick.journal.unsynced_ops()]
    stick.journal.mark_synced(ops, "desktop")
    return {"actions": len(plan.actions), "ops_marked_synced": len(ops), "created": created}

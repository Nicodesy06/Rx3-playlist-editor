"""rx3lm command line — laboratory front-end over the library engine.

Every mutating command accepts --dry-run (validate + show touched pages, write
nothing). Run against a COPY of a real stick until Phase 2 is signed off.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .library import LibraryError
from .pdb.validate import validate
from .storage import Stick, StorageError, undo_last


def _resolve(lib, ref: str) -> int:
    if ref.isdigit():
        return int(ref)
    path = [p for p in ref.split("/") if p]
    matches = [n.id for n in lib.walk() if lib.path(n.id) == path]
    if not matches:
        matches = [n.id for n in lib.walk() if n.name == ref]
    if len(matches) != 1:
        raise LibraryError(f"playlist '{ref}' not found or ambiguous ({len(matches)} matches)")
    return matches[0]


def _tracks(s: str) -> list[int]:
    out = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return out


def cmd_tree(st: Stick, a) -> None:
    lib = st.session().lib
    for n in lib.walk():
        depth = len(lib.path(n.id)) - 1
        kind = "[F]" if n.is_folder else f"({len(lib.entries(n.id))})"
        print(f"{'  ' * depth}{n.name}  {kind}  #{n.id}")


def cmd_show(st: Stick, a) -> None:
    lib = st.session().lib
    pid = _resolve(lib, a.playlist)
    tracks = lib.tracks()
    for pos, e in enumerate(lib.entries(pid), start=1):
        t = tracks[e.track_id]
        print(f"{pos:4d}. [{t.id}] {t.title}  — {t.file_path}")


def cmd_contains(st: Stick, a) -> None:
    lib = st.session().lib
    for pid in lib.containing_playlists(a.track):
        print("/".join(lib.path(pid)))


def cmd_console(st: Stick, a) -> int:
    from .console import apply_console, pending_groups
    groups = pending_groups(st)
    for gid, ops in groups:
        for r in ops:
            print(f"{gid}  {r['type']:6s} {r.get('track_path')}  ->  {r.get('playlist_path')}")
    if not groups:
        print("no pending console edits")
        return 0
    if a.apply or a.dry_run:
        rep = apply_console(st, dry_run=a.dry_run)
        print(f"{'would apply' if a.dry_run else 'applied'} {rep.operations} operation(s) "
              f"from {len(rep.applied_groups)} console action(s)")
        for msg in rep.skipped:
            print(f"  skipped: {msg}")
    return 0


def cmd_sync(st: Stick, a) -> int:
    from .sync import bridge
    resolutions = {}
    for item in a.resolve:
        k, v = item.split("=", 1)
        resolutions[int(k)] = v
    if a.collection_xml:
        from .sync.xmldesktop import XmlDesktop
        desk = XmlDesktop(a.collection_xml)
    else:
        from .sync.masterdb import MasterDbDesktop
        desk = MasterDbDesktop(a.masterdb or None)
    from .console import apply_console
    if a.apply:
        rep = apply_console(st)
        if rep.applied_groups:
            print(f"applied {rep.operations} console edit(s) to the stick first")
    archived = [o for o in st.journal.ops() if o.get("archived") and not o.get("synced")]
    plan = bridge.prepare(st, desk, resolutions)
    if archived:
        print(f"WARNING: {len(archived)} console edit(s) were overwritten by a re-export "
              f"before being synced; see 'rx3lm log'.")
    print(plan.summary())
    if not a.apply:
        return 0 if plan.clean else 3
    if not plan.clean:
        print("refusing to apply: resolve conflicts with --resolve", file=sys.stderr)
        return 3
    if a.masterdb is not None:
        print(f"master.db backed up to {desk.backup(a.backup_dir)}")
    result = bridge.apply(st, desk, plan)
    if a.collection_xml:
        out = Path(a.out or "rx3lm-import.xml")
        out.write_bytes(desk.pending_xml)
        print(f"wrote {out}: import it in rekordbox (rekordbox xml tree > Import Playlist)")
        for m in desk.manual_steps:
            print(f"  manual step: {m}")
    print(json.dumps(result, ensure_ascii=False))
    return 0


def _mutate(st: Stick, a, fn) -> None:
    s = st.session()
    fn(s)
    if a.dry_run:
        print(json.dumps(s.plan(), indent=2, ensure_ascii=False))
        return
    ids = s.commit()
    print(f"committed {len(ids)} operation(s)")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rx3lm", description=__doc__)
    p.add_argument("stick", help="root of the USB stick (folder that contains PIONEER/)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tree")
    sub.add_parser("validate")
    sub.add_parser("log")
    sub.add_parser("undo")
    sp = sub.add_parser("show"); sp.add_argument("playlist")
    sp = sub.add_parser("contains"); sp.add_argument("track", type=int)
    for name in ("add", "remove"):
        sp = sub.add_parser(name); sp.add_argument("playlist"); sp.add_argument("tracks")
        sp.add_argument("--dry-run", action="store_true")
    sp = sub.add_parser("move"); sp.add_argument("src"); sp.add_argument("dst"); sp.add_argument("tracks")
    sp.add_argument("--dry-run", action="store_true")
    sp = sub.add_parser("create"); sp.add_argument("name"); sp.add_argument("--parent", default="0")
    sp.add_argument("--folder", action="store_true"); sp.add_argument("--dry-run", action="store_true")
    sp = sub.add_parser("rename"); sp.add_argument("playlist"); sp.add_argument("name")
    sp.add_argument("--dry-run", action="store_true")
    sp = sub.add_parser("delete"); sp.add_argument("playlist"); sp.add_argument("--recursive", action="store_true")
    sp.add_argument("--yes", action="store_true", help="confirm deletion"); sp.add_argument("--dry-run", action="store_true")
    sp = sub.add_parser("reorder"); sp.add_argument("playlist"); sp.add_argument("from_pos", type=int)
    sp.add_argument("to_pos", type=int); sp.add_argument("--dry-run", action="store_true")
    sp = sub.add_parser("console", help="show / apply the edits made on the RX3")
    sp.add_argument("--apply", action="store_true"); sp.add_argument("--dry-run", action="store_true")
    sp = sub.add_parser("quick", help="show or set the LIBRARY tab destinations (max 6)")
    sp.add_argument("playlists", nargs="*")
    sp = sub.add_parser("sync", help="plan (and optionally apply) stick -> rekordbox Collection")
    src = sp.add_mutually_exclusive_group(required=True)
    src.add_argument("--collection-xml", help="rekordbox 'Export Collection in xml format' file (Route B)")
    src.add_argument("--masterdb", nargs="?", const="", help="rekordbox master.db (Route A, EXPERIMENTAL)")
    sp.add_argument("--out", help="Route B: where to write the XML to import into rekordbox")
    sp.add_argument("--resolve", action="append", default=[],
                    help="USB_ID=console|desktop|skip|into:<rekordbox playlist name or path>  (repeatable)")
    sp.add_argument("--apply", action="store_true", help="apply the plan (default: show only)")
    sp.add_argument("--backup-dir", default=".", help="Route A: where to back up master.db")
    a = p.parse_args(argv)

    try:
        st = Stick(a.stick)
        if st.recovered:
            print(f"recovery: {st.recovered}", file=sys.stderr)
        if st.readonly_reason:
            print(f"READ-ONLY: {st.readonly_reason}", file=sys.stderr)
        if a.cmd == "tree":
            cmd_tree(st, a)
        elif a.cmd == "show":
            cmd_show(st, a)
        elif a.cmd == "contains":
            cmd_contains(st, a)
        elif a.cmd == "validate":
            rep = validate(st.read())
            print(rep)
            return 0 if rep.ok else 1
        elif a.cmd == "log":
            for o in st.journal.ops():
                print(f"{o['op_id'][:8]} {o['status']:10s} {o['type']:9s} {json.dumps(o['params'], ensure_ascii=False)}")
        elif a.cmd == "sync":
            return cmd_sync(st, a)
        elif a.cmd == "console":
            return cmd_console(st, a)
        elif a.cmd == "quick":
            from .console import read_quick, write_quick
            for path in (write_quick(st, a.playlists) if a.playlists else read_quick(st)):
                print(path)
        elif a.cmd == "undo":
            print(f"undone via {undo_last(st)}")
        else:
            def fn(s):
                L = s.lib
                if a.cmd == "add":
                    s.run("add_tracks", _resolve(L, a.playlist), _tracks(a.tracks))
                elif a.cmd == "remove":
                    s.run("remove_tracks", _resolve(L, a.playlist), _tracks(a.tracks))
                elif a.cmd == "move":
                    s.run("move_tracks", _resolve(L, a.src), _resolve(L, a.dst), _tracks(a.tracks))
                elif a.cmd == "create":
                    parent = 0 if a.parent == "0" else _resolve(L, a.parent)
                    s.run("create", a.name, parent, folder=a.folder)
                elif a.cmd == "rename":
                    s.run("rename", _resolve(L, a.playlist), a.name)
                elif a.cmd == "delete":
                    if not (a.yes or a.dry_run):
                        raise LibraryError("deleting needs --yes (tracks and files are never deleted)")
                    s.run("delete", _resolve(L, a.playlist), recursive=a.recursive)
                elif a.cmd == "reorder":
                    s.run("move_track_position", _resolve(L, a.playlist), a.from_pos, a.to_pos)
            _mutate(st, a, fn)
    except (LibraryError, StorageError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Collection-level adapter for the rekordbox 6/7 desktop database (master.db).

STATUS: EXPERIMENTAL, NOT TESTED AGAINST A REAL master.db IN THIS REPOSITORY.

Uses pyrekordbox (MIT) which opens the SQLCipher master.db and provides
playlist editing helpers. Safety rules enforced here:

* refuses to run while rekordbox is running (pyrekordbox also refuses commit);
* copies master.db (+ -wal/-shm if present) to a timestamped backup first;
* applies only the planned minimal actions, then commits once;
* never creates, edits or deletes DjmdContent (tracks).

Install with:  pip install pyrekordbox  (and its SQLCipher dependency).
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from .desktop import ROOT, Action, DesktopNode, DesktopTrack


class MasterDbDesktop:
    def __init__(self, db_path: str | Path | None = None):
        try:
            from pyrekordbox import MasterDatabase  # type: ignore
            from pyrekordbox.utils import get_rekordbox_pid  # type: ignore
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise RuntimeError("pyrekordbox is required for the master.db adapter") from exc
        if get_rekordbox_pid():
            raise RuntimeError("close rekordbox before synchronising")
        self._db = MasterDatabase(path=db_path) if db_path else MasterDatabase()
        self.db_path = Path(getattr(self._db, "db_directory", "") or "")

    def backup(self, dest_dir: str | Path) -> Path:
        dest = Path(dest_dir) / time.strftime("master-%Y%m%d-%H%M%S")
        dest.mkdir(parents=True, exist_ok=False)
        for name in ("master.db", "master.db-wal", "master.db-shm", "masterPlaylists6.xml"):
            src = self.db_path / name
            if src.exists():
                shutil.copy2(src, dest / name)
        return dest

    def tracks(self) -> dict[str, DesktopTrack]:
        out = {}
        for c in self._db.get_content():
            artist = c.Artist.Name if getattr(c, "Artist", None) else ""
            out[str(c.ID)] = DesktopTrack(str(c.ID), c.FolderPath or "", c.Title or "",
                                          artist or "", int(c.FileSize or 0), int(c.Length or 0))
        return out

    def nodes(self) -> dict[str, DesktopNode]:
        out = {}
        for p in self._db.get_playlist():
            if p.is_smart_playlist:
                continue
            parent = str(p.ParentID) if p.ParentID and str(p.ParentID) != "root" else ROOT
            songs = sorted(self._db.get_playlist_songs(PlaylistID=p.ID), key=lambda s: s.TrackNo)
            out[str(p.ID)] = DesktopNode(str(p.ID), parent, p.Name, p.is_folder,
                                         [str(s.ContentID) for s in songs])
        return out

    def apply(self, actions: list[Action]) -> dict[str, str]:
        created: dict[str, str] = {}
        db = self._db
        for a in actions:
            target = created.get(a.target, a.target)
            parent = created.get(a.parent, a.parent) if a.parent else None
            parent = None if parent == ROOT else parent
            if a.kind == "create":
                node = (db.create_playlist_folder(a.name, parent=parent) if a.is_folder
                        else db.create_playlist(a.name, parent=parent))
                created[a.target] = str(node.ID)
                for cid in a.tracks or []:
                    db.add_to_playlist(node, cid)
            elif a.kind == "delete":
                db.delete_playlist(target)
            elif a.kind == "rename":
                db.rename_playlist(target, a.name)
            elif a.kind == "move":
                db.move_playlist(target, parent=parent)
            elif a.kind == "set_tracks":
                songs = sorted(db.get_playlist_songs(PlaylistID=target), key=lambda s: s.TrackNo)
                current = [str(s.ContentID) for s in songs]
                if current == list(a.tracks):
                    continue
                for s in songs:
                    db.remove_from_playlist(target, s, commit=False)
                for cid in a.tracks:
                    db.add_to_playlist(target, cid)
            else:
                raise ValueError(a.kind)
        db.commit()
        return created

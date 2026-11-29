<!-- SPDX-License-Identifier: MPL-2.0 -->
# 📚 Library Manager

A **LIBRARY** tab on each deck, in the place of STEMS, that sorts the track you are playing into your rekordbox playlists while you mix.

```text
 KEY | LIBRARY
 [ INBOX ]  [ WARM UP ]  [ PEAK TIME ]  [ UNDO ]
```

| You do | What happens |
| --- | --- |
| Tap a playlist | The deck's track is added to it. The button lights up. |
| Tap a lit playlist | The track is taken out of that playlist. |
| **LIBRARY TAP = MOVE** (Utility) | Adding also takes the track out of the other playlists on the tab. Put INBOX on the tab and a tap on WARM UP moves the track out of INBOX. |
| Tap UNDO | The last tap is reverted. |

A lit button always tells the truth for the loaded track: you can see at a glance where a track already is.

## Choosing the playlists

On the computer, once per drive:

```sh
rx3lm /Volumes/USB quick "INBOX" "WARM UP" "PEAK TIME"
```

Without this, the tab shows the first playlists of your library. **LIBRARY BUTTONS** in Utility picks 2 to 5 (3 by default). Short names read best: the pads hold about 9 letters with 3 playlists, 7 with 4, 6 with 5.

## Where the edits go

The tab never writes your rekordbox database on the player. Each tap is appended to `RX3LM/console.jsonl` on the drive and the tab shows the result immediately. At home:

```sh
rx3lm /Volumes/USB sync --collection-xml collection.xml --apply   # or --masterdb
```

applies them to the drive's library and to your rekordbox Collection. The player's own browser shows the new playlist contents after that.

## Good to know

- **Stems and Library Manager share the right-hand tab**: pick one of the two.
- Only tracks from the drive that carries the mod can be sorted; anything else shows "LOAD A TRACK FROM THIS USB".
- Eject the drive from the player before pulling it: a tap writes a few hundred bytes to it.
- Power off, pull the drive, power on: the player is stock again.

---

# For whoever builds this

| File | Role |
| --- | --- |
| `rx3_library_manager_module.c` | glue: row, jobs on the loader worker, notices, settings |
| `libmgr/lm.c`, `lm.h` | engine, shared with the host tests of RX3 Library Manager |
| `module.sh` | links the drive to `/tmp/rx3-libmgr`, exports options, stages tab art in slots 11–15 |
| core patch | five tab images `0x160b`–`0x160f` and their selection in `performance_tab_image()` |

Threads: `fire()` and `track_did_load()` only copy and queue; every file access runs on the loader worker; the renderer reads atomics. libc imports: `open read lseek close write fsync mem*` (fsync is new to the allowlist; glibc 2.13 exports it).

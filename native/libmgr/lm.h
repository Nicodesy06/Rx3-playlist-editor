/* SPDX-License-Identifier: MPL-2.0
 *
 * libmgr — the console-side engine of RX3 Library Manager.
 *
 * Freestanding C for the XDJ-RX3 performance core (ARMv7, -nostdlib): no
 * allocation, no stdio, no printf. It only calls open/read/lseek/close/write/
 * fsync and mem* / strlen, which the host process (rbp, glibc 2.13) exports.
 *
 * What it does, deliberately and only:
 *   - reads PIONEER/rekordbox/export.pdb READ-ONLY (tracks, playlist tree,
 *     the entries of the quick-destination playlists);
 *   - identifies a deck's loaded track by its file path;
 *   - keeps a virtual membership state (export + console edits);
 *   - appends console edits as JSON lines to RX3LM/console.jsonl.
 *
 * It never writes export.pdb. The desktop tool (rx3lm) applies console.jsonl
 * to export.pdb with its journaled, crash-safe writer. Same formats as the
 * Python reference implementation (src/rx3lm), checked by tests/test_native.py.
 */
#ifndef RX3_LIBMGR_H
#define RX3_LIBMGR_H

#include "lm_platform.h"

#define LM_MAX_PAGE        16384u
#define LM_TRACK_SLOTS     65536u     /* open-addressing table, power of two */
#define LM_MAX_TRACKS      32768u
#define LM_MAX_TRACK_ID    131072u    /* bitsets cover ids below this */
#define LM_MAX_NODES       4096u
#define LM_NAME_UNITS      40u
#define LM_MAX_QUICK       6u
#define LM_CAPTION         24u        /* ASCII caption incl. terminator */
#define LM_PATH_MAX        1024u
#define LM_UNDO_DEPTH      32u
#define LM_GROUP_OPS       (LM_MAX_QUICK + 1u)

enum lm_status { LM_OK = 0, LM_ERR_OPEN, LM_ERR_FORMAT, LM_ERR_LIMIT, LM_ERR_IO };

struct lm_track_slot { uint64_t hash; uint32_t id; uint32_t path_offset; };

struct lm_node {
    uint32_t id, parent, sort, folder;
    uint16_t name[LM_NAME_UNITS];
    uint16_t name_len;
};

struct lm_quick {
    int node;                                  /* index into nodes, -1 none */
    char caption[LM_CAPTION];                  /* atlas-safe ASCII */
    uint32_t members[LM_MAX_TRACK_ID / 32u];   /* bitset of track ids */
};

struct lm_op { uint8_t add; uint8_t quick; uint32_t track; };

struct lm_group {
    char id[40];
    uint8_t count;
    struct lm_op ops[LM_GROUP_OPS];
};

struct lm_lib {
    uint32_t page_size, sequence, file_size;
    uint32_t track_count, node_count, quick_count;
    struct lm_track_slot tracks[LM_TRACK_SLOTS];
    struct lm_node nodes[LM_MAX_NODES];
    struct lm_quick quick[LM_MAX_QUICK];
    struct lm_group undo[LM_UNDO_DEPTH];
    uint32_t undo_top, undo_count, op_counter;
    char root[512];                            /* stick root, no trailing / */
};

/* Load export.pdb under `root`, resolving quick destinations from
   RX3LM/quick.txt (one playlist path per line, "FOLDER/PLAYLIST") or, when
   absent, the first playlists in tree order. */
int lm_load(struct lm_lib *lib, const char *root, unsigned int quick_wanted);

/* Cheap change check: header sequence number and file size. */
int lm_changed(const struct lm_lib *lib);

/* Track id for a loaded file path (any absolute path ending with the export's
   file path, e.g. "/mnt/usb1/Contents/A/B.mp3"), or 0. */
uint32_t lm_track_for_path(const struct lm_lib *lib, const char *path);

int lm_in_quick(const struct lm_lib *lib, unsigned int quick, uint32_t track);
unsigned int lm_quick_mask(const struct lm_lib *lib, uint32_t track);

/* Tap on a destination. Lit (track already there): remove it. Unlit: add it,
   and in move mode remove it from every other quick destination. The change
   is applied to the virtual state, journaled, and becomes undoable. Returns
   the number of primitive operations (0: nothing to do), <0 on error. */
int lm_tap(struct lm_lib *lib, uint32_t track, unsigned int quick, int move_mode,
           uint64_t now_us);

/* Undo the most recent tap group. Returns 1 if something was undone. */
int lm_undo(struct lm_lib *lib, uint64_t now_us);

/* Exposed for tests. */
uint64_t lm_hash(const char *bytes, size_t length);
size_t lm_caption_from_name(const uint16_t *name, size_t length, char *out, size_t cap);

#endif

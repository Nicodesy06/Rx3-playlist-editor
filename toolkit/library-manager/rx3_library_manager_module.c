/* SPDX-License-Identifier: MPL-2.0
 *
 * Library Manager: a LIBRARY tab on each deck of the XDJ-RX3.
 *
 *   [ INBOX ] [ WARM UP ] [ PEAK TIME ] [ UNDO ]
 *
 * Each destination button is lit when the deck's loaded track is in that
 * playlist. Tap an unlit button: the track is added. Tap a lit button: it is
 * removed. With LIBRARY TAP = MOVE (a live Utility option) adding also takes
 * the track out of the other quick playlists. UNDO reverts the last tap.
 * 2-5 destinations (LIBRARY BUTTONS); captions are shortened to what the
 * native pad width holds.
 *
 * Threads, following the core's rules:
 *   input thread   fire()            -> queues a job, flips MOVE, returns
 *   render thread  caption/is_on     -> reads published words only
 *   load thread    track_did_load()  -> copies the path, queues a job
 *   watcher        tick() / 50 ms    -> queues load / change-check jobs
 *   loader worker  jobs              -> the only owner of `lib` and the files
 *
 * The engine (libmgr) reads export.pdb read-only and appends to
 * RX3LM/console.jsonl. It never writes export.pdb: the computer applies the
 * edits with `rx3lm console --apply` / `rx3lm sync`.
 */
#include "../core/api/rx3_module_api.h"
#define LM_FREESTANDING 1
#include "libmgr/lm.c"

#define LIBMGR_ROOT  "/tmp/rx3-libmgr"
#define PANEL_ID     2u            /* the STEMS position; manifest conflicts with stems */
#define TAB_IMAGE    0x160bu       /* TAB_IMAGE_LIBRARY (core patch): artwork slot 11 */
#define JOB_SLOTS    16u

static const struct rx3_services *framework;
static struct lm_lib lib;                         /* loader worker only */

/* Published state (atomics). */
static unsigned int ready;                        /* 1 once lib is loaded */
static unsigned int load_error;
static unsigned int generation;
static unsigned int quick_count;
static uint16_t captions[LM_MAX_QUICK][LM_CAPTION];  /* written only while ready == 0 */
static unsigned int deck_track[2];
static unsigned int deck_mask[2];
static unsigned int move_mode;
static unsigned int load_pending, check_pending, ticks;

/* Paths handed over by the load thread. */
static char deck_path[2][LM_PATH_MAX];
static unsigned int deck_path_seq[2];

static const uint16_t L_LOADING[] = {'L','O','A','D','I','N','G',0};
static const uint16_t L_NOLIB[]   = {'N','O',' ','L','I','B','R','A','R','Y',0};
static const uint16_t L_UNDO[]    = {'U','N','D','O',0};
static const uint16_t L_EMPTY[]   = {0};

static void read_mode(void);
static void bump(void) { __atomic_add_fetch(&generation, 1u, __ATOMIC_SEQ_CST); }

static uint64_t now_us(void)
{
    struct { long s, us; } tv;
    if (gettimeofday((void *)&tv, 0)) return 0;
    return (uint64_t)(unsigned long)tv.s * 1000000u + (uint64_t)(unsigned long)tv.us;
}

static void notice(unsigned int deck, unsigned int id, const char *prefix, const char *name)
{
    if (!framework->notices || deck > 1u) return;
    static uint16_t text[2][RX3_NOTICE_TEXT_UNITS];
    unsigned int n = 0;
    for (const char *p = prefix; *p && n + 1 < RX3_NOTICE_TEXT_UNITS; p++) text[deck][n++] = (uint16_t)*p;
    for (const char *p = name; p && *p && n + 1 < RX3_NOTICE_TEXT_UNITS; p++) text[deck][n++] = (uint16_t)*p;
    text[deck][n] = 0;
    struct rx3_notice note = { &lib, id, deck, 1u, 2500u, text[deck] };
    (void)framework->notices->post(&note);
}

/* Characters the native pad width holds for typical capitals, measured with
   the core's atlas and row geometry (tools/preview_library.py): 3 controls
   -> 12, 4 -> 9, 5 -> 7, 6 -> 6. Row = destinations + UNDO. */
static unsigned int caption_room(unsigned int destinations)
{
    static const unsigned char room[] = {11, 11, 11, 9, 7, 6, 5};
    return room[destinations < sizeof room ? destinations : sizeof room - 1u];
}

/* "LATE WARM UP" -> "LATEWARMUP" if that fits, else plain truncation. */
static void shorten(const char *in, unsigned int room, uint16_t *out)
{
    unsigned int n = 0, len = 0, letters = 0;
    while (in[len]) { if (in[len] != ' ') letters++; len++; }
    int squeeze = len > room && letters <= room;
    for (unsigned int i = 0; in[i] && n < room && n + 1 < LM_CAPTION; i++) {
        if (squeeze && in[i] == ' ') continue;
        out[n++] = (uint16_t)in[i];
    }
    while (n && out[n - 1] == ' ') n--;
    out[n] = 0;
}

static void publish_masks(void)
{
    for (unsigned int d = 0; d < 2u; d++) {
        unsigned int t = __atomic_load_n(&deck_track[d], __ATOMIC_SEQ_CST);
        __atomic_store_n(&deck_mask[d], t ? lm_quick_mask(&lib, t) : 0u, __ATOMIC_SEQ_CST);
    }
    bump();
}

/* -- jobs (loader worker) ----------------------------------------------------- */

enum { JOB_LOAD, JOB_CHECK, JOB_TRACK, JOB_TAP, JOB_UNDO };
struct job { unsigned int used, kind, deck, widget; };
static struct job jobs[JOB_SLOTS];

static void resolve_decks(void)
{
    for (unsigned int d = 0; d < 2u; d++) {
        char path[LM_PATH_MAX];
        unsigned int seq;
        do {   /* seqlock-style copy against a concurrent load-thread write */
            seq = __atomic_load_n(&deck_path_seq[d], __ATOMIC_SEQ_CST);
            memcpy(path, deck_path[d], sizeof path);
        } while (seq & 1u || seq != __atomic_load_n(&deck_path_seq[d], __ATOMIC_SEQ_CST));
        path[sizeof path - 1] = 0;
        __atomic_store_n(&deck_track[d], lm_track_for_path(&lib, path), __ATOMIC_SEQ_CST);
    }
}

static void do_load(void)
{
    __atomic_store_n(&ready, 0u, __ATOMIC_SEQ_CST);
    const char *buttons = getenv("RX3_LIBRARY_MANAGER_QUICK");
    unsigned int wanted = buttons && buttons[0] >= '2' && buttons[0] <= '5' ? (unsigned)(buttons[0] - '0') : 3u;
    int rc = lm_load(&lib, LIBMGR_ROOT, wanted);
    __atomic_store_n(&load_error, (unsigned)rc, __ATOMIC_SEQ_CST);
    if (rc != LM_OK) { framework->log_number("library-manager: load failed, code ", (unsigned long)rc); bump(); return; }
    for (unsigned int q = 0; q < lib.quick_count; q++)
        shorten(lib.quick[q].caption, caption_room(lib.quick_count), captions[q]);
    __atomic_store_n(&quick_count, lib.quick_count, __ATOMIC_SEQ_CST);
    resolve_decks();
    publish_masks();
    __atomic_store_n(&ready, 1u, __ATOMIC_SEQ_CST);
    framework->log_number("library-manager: tracks ", lib.track_count);
    bump();
}

static void run_job(void *context)
{
    struct job *j = (struct job *)context;
    switch (j->kind) {
    case JOB_LOAD:
        do_load();
        __atomic_store_n(&load_pending, 0u, __ATOMIC_SEQ_CST);
        break;
    case JOB_CHECK:
        if (__atomic_load_n(&ready, __ATOMIC_SEQ_CST) && lm_changed(&lib)) do_load();
        __atomic_store_n(&check_pending, 0u, __ATOMIC_SEQ_CST);
        break;
    case JOB_TRACK:
        if (__atomic_load_n(&ready, __ATOMIC_SEQ_CST)) { resolve_decks(); publish_masks(); }
        break;
    case JOB_TAP: {
        unsigned int t = __atomic_load_n(&deck_track[j->deck], __ATOMIC_SEQ_CST);
        if (!__atomic_load_n(&ready, __ATOMIC_SEQ_CST)) break;
        if (!t) { notice(j->deck, 1u, "LOAD A TRACK FROM THIS USB", ""); break; }
        int was_in = lm_in_quick(&lib, j->widget, t);
        int rc = lm_tap(&lib, t, j->widget, (int)__atomic_load_n(&move_mode, __ATOMIC_SEQ_CST), now_us());
        if (rc > 0) notice(j->deck, 1u, was_in ? "REMOVED FROM " : "ADDED TO ", lib.quick[j->widget].caption);
        else notice(j->deck, 1u, "NOT SAVED: USB NOT WRITABLE", "");
        publish_masks();
        break;
    }
    case JOB_UNDO:
        if (!__atomic_load_n(&ready, __ATOMIC_SEQ_CST)) break;
        notice(j->deck, 1u, lm_undo(&lib, now_us()) > 0 ? "UNDONE" : "NOTHING TO UNDO", "");
        publish_masks();
        break;
    }
    __atomic_store_n(&j->used, 0u, __ATOMIC_SEQ_CST);
}

static void discard_job(void *context) { __atomic_store_n(&((struct job *)context)->used, 0u, __ATOMIC_SEQ_CST); }

static int submit(unsigned int kind, unsigned int deck, unsigned int widget)
{
    for (unsigned int i = 0; i < JOB_SLOTS; i++) {
        unsigned int expected = 0;
        if (!__atomic_compare_exchange_n(&jobs[i].used, &expected, 1u, 0, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST))
            continue;
        jobs[i].kind = kind; jobs[i].deck = deck; jobs[i].widget = widget;
        struct rx3_load_job job = { run_job, discard_job, &jobs[i] };
        if (framework->loader->submit(&lib, &job)) return 1;
        __atomic_store_n(&jobs[i].used, 0u, __ATOMIC_SEQ_CST);
        return 0;
    }
    return 0;
}

/* -- the row (render and input threads) ----------------------------------------- */

static unsigned int row_count(unsigned int deck)
{
    (void)deck;
    if (!__atomic_load_n(&ready, __ATOMIC_SEQ_CST)) return 1u;
    return __atomic_load_n(&quick_count, __ATOMIC_SEQ_CST) + 1u;
}

static const uint16_t *row_caption(unsigned int deck, unsigned int widget, unsigned int part)
{
    (void)deck; (void)part;
    if (!__atomic_load_n(&ready, __ATOMIC_SEQ_CST))
        return __atomic_load_n(&load_error, __ATOMIC_SEQ_CST) ? L_NOLIB : L_LOADING;
    unsigned int q = __atomic_load_n(&quick_count, __ATOMIC_SEQ_CST);
    if (widget < q) return captions[widget];
    if (widget == q) return L_UNDO;
    return L_EMPTY;
}

static int row_is_on(unsigned int deck, unsigned int widget, unsigned int part)
{
    (void)part;
    if (!__atomic_load_n(&ready, __ATOMIC_SEQ_CST) || deck > 1u) return 0;
    unsigned int q = __atomic_load_n(&quick_count, __ATOMIC_SEQ_CST);
    if (widget < q) return (int)((__atomic_load_n(&deck_mask[deck], __ATOMIC_SEQ_CST) >> widget) & 1u);
    return 0;
}

static unsigned int row_kind(unsigned int deck, unsigned int widget)
{
    (void)deck;
    if (!__atomic_load_n(&ready, __ATOMIC_SEQ_CST)) return RX3_PAD_STATUS;
    unsigned int q = __atomic_load_n(&quick_count, __ATOMIC_SEQ_CST);
    return widget == q ? RX3_PAD_BUTTON : RX3_PAD_TOGGLE;
}

static void row_fire(unsigned int deck, unsigned int widget, unsigned int part)
{
    (void)part;
    if (deck > 1u || !__atomic_load_n(&ready, __ATOMIC_SEQ_CST)) return;
    unsigned int q = __atomic_load_n(&quick_count, __ATOMIC_SEQ_CST);
    if (widget < q) { (void)submit(JOB_TAP, deck, widget); return; }
    if (widget == q) (void)submit(JOB_UNDO, deck, 0u);
}

static int row_needs_refresh(void)
{
    static unsigned int seen;
    unsigned int g = __atomic_load_n(&generation, __ATOMIC_SEQ_CST);
    int changed = g != seen;
    seen = g;
    return changed;
}

static const struct rx3_pad_widget widgets[6] = {
    {RX3_PAD_TOGGLE, 1}, {RX3_PAD_TOGGLE, 1}, {RX3_PAD_TOGGLE, 1},
    {RX3_PAD_TOGGLE, 1}, {RX3_PAD_TOGGLE, 1}, {RX3_PAD_BUTTON, 1},
};

static const struct rx3_pad_row library_row = {
    .panel_id = PANEL_ID, .tab_image = TAB_IMAGE, .scope = RX3_PAD_SCOPE_DECK,
    .count = 6u, .widgets = widgets, .live_count = row_count,
    .caption = row_caption, .is_on = row_is_on, .fire = row_fire,
    .needs_refresh = row_needs_refresh, .kind = row_kind,
};

/* -- lifecycle ---------------------------------------------------------------------- */

static int configured(void)
{
    const char *value = getenv("RX3_LIBRARY_MANAGER");
    return value && value[0] == '1';
}

static int start(const struct rx3_services *services)
{
    framework = services;
    if (!services->loader || !services->panels) return 0;
    if (!services->loader->claim(&lib)) return 0;
    if (!services->panels->register_row(&library_row)) {
        services->loader->release(&lib);
        return 0;
    }
    read_mode();
    __atomic_store_n(&load_pending, 1u, __ATOMIC_SEQ_CST);
    if (!submit(JOB_LOAD, 0u, 0u)) __atomic_store_n(&load_pending, 0u, __ATOMIC_SEQ_CST);
    services->log_line("library-manager: LIBRARY tab registered");
    return 1;
}

static void stop(void)
{
    if (!framework) return;
    if (framework->panels) framework->panels->unregister_row(&library_row);
    if (framework->loader) framework->loader->release(&lib);
}

static void track_did_load(unsigned int deck, void *reader, const void *track_info)
{
    (void)reader;
    if (deck > 1u) return;
    const char *path = (const char *)track_info;   /* StTrackInfo starts with the path */
    __atomic_add_fetch(&deck_path_seq[deck], 1u, __ATOMIC_SEQ_CST);
    unsigned int i = 0;
    for (; path && path[i] && i + 1 < LM_PATH_MAX; i++) deck_path[deck][i] = path[i];
    deck_path[deck][i] = 0;
    __atomic_add_fetch(&deck_path_seq[deck], 1u, __ATOMIC_SEQ_CST);
    __atomic_store_n(&deck_track[deck], 0u, __ATOMIC_SEQ_CST);
    __atomic_store_n(&deck_mask[deck], 0u, __ATOMIC_SEQ_CST);
    bump();
    (void)submit(JOB_TRACK, deck, 0u);
}

static void read_mode(void)
{
    const char *value = framework->settings ? framework->settings->value("library-manager.mode") : 0;
    if (!value) value = getenv("RX3_LIBRARY_MANAGER_MODE");
    __atomic_store_n(&move_mode, value && value[0] == 'm' ? 1u : 0u, __ATOMIC_SEQ_CST);
}

static void tick(void)
{
    unsigned int t = ++ticks;
    if (t % 20u == 0u) read_mode();      /* a Utility change applies within 1 s */
    if (!__atomic_load_n(&ready, __ATOMIC_SEQ_CST)) {
        /* The drive may be announced after rbp starts: retry every 2 s. */
        unsigned int expected = 0;
        if (t % 40u == 0u &&
            __atomic_compare_exchange_n(&load_pending, &expected, 1u, 0, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST) &&
            !submit(JOB_LOAD, 0u, 0u))
            __atomic_store_n(&load_pending, 0u, __ATOMIC_SEQ_CST);
        return;
    }
    /* export.pdb changed (e.g. a native TAG LIST playlist): reload every 5 s check. */
    unsigned int expected = 0;
    if (t % 100u == 0u &&
        __atomic_compare_exchange_n(&check_pending, &expected, 1u, 0, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST) &&
        !submit(JOB_CHECK, 0u, 0u))
        __atomic_store_n(&check_pending, 0u, __ATOMIC_SEQ_CST);
}

const struct rx3_module rx3_library_manager_module = {
    .version = RX3_MODULE_API_VERSION, .size = sizeof(struct rx3_module),
    .name = "library-manager", .configured = configured, .start = start, .stop = stop,
    .track_did_load = track_did_load, .tick = tick,
};

/* SPDX-License-Identifier: MPL-2.0
 * libmgr engine. See lm.h for the contract. Layout facts: DATABASE_FORMATS.md. */
#include "lm.h"

#define PAGE_HEADER 0x28u
#define TABLE_TRACKS 0u
#define TABLE_TREE 7u
#define TABLE_ENTRIES 8u

static uint8_t page_buf[LM_MAX_PAGE];

/* -- small freestanding helpers ------------------------------------------- */

static size_t lm_strlen(const char *s) { size_t n = 0; while (s[n]) n++; return n; }

static uint16_t rd16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static uint32_t rd32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static int read_at(int fd, uint32_t offset, void *dst, uint32_t length)
{
    if (lseek(fd, (off_t)offset, SEEK_SET) != (off_t)offset) return -1;
    uint8_t *out = (uint8_t *)dst;
    while (length) {
        ssize_t got = read(fd, out, length);
        if (got <= 0) return -1;
        out += got;
        length -= (uint32_t)got;
    }
    return 0;
}

static int write_all(int fd, const char *data, size_t length)
{
    while (length) {
        ssize_t put = write(fd, data, length);
        if (put <= 0) return -1;
        data += put;
        length -= (size_t)put;
    }
    return 0;
}

/* Append-only text builder over a caller buffer; overflow is sticky. */
struct sbuf { char *p; size_t len, cap; int overflow; };

static void sb_put(struct sbuf *b, const char *s, size_t n)
{
    if (b->overflow || b->len + n >= b->cap) { b->overflow = 1; return; }
    memcpy(b->p + b->len, s, n);
    b->len += n;
    b->p[b->len] = 0;
}
static void sb_str(struct sbuf *b, const char *s) { sb_put(b, s, lm_strlen(s)); }
static void sb_uint(struct sbuf *b, uint64_t v)
{
    char d[24]; int n = 0;
    do { d[n++] = (char)('0' + (v % 10u)); v /= 10u; } while (v && n < 24);
    while (n) { char c = d[--n]; sb_put(b, &c, 1); }
}
static void sb_hex(struct sbuf *b, uint64_t v)
{
    static const char hex[] = "0123456789abcdef";
    char d[17]; int n = 0;
    do { d[n++] = hex[v & 15u]; v >>= 4; } while (v && n < 16);
    while (n) { char c = d[--n]; sb_put(b, &c, 1); }
}
/* JSON string body: UTF-8 passes through, quotes/backslash/control escaped. */
static void sb_json(struct sbuf *b, const char *s, size_t n)
{
    static const char hex[] = "0123456789abcdef";
    for (size_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)s[i];
        if (c == '"' || c == '\\') { char e[2] = {'\\', (char)c}; sb_put(b, e, 2); }
        else if (c < 0x20) { char e[6] = {'\\','u','0','0', hex[c >> 4], hex[c & 15]}; sb_put(b, e, 6); }
        else sb_put(b, (const char *)&c, 1);
    }
}

/* -- text ------------------------------------------------------------------- */

uint64_t lm_hash(const char *bytes, size_t length)
{
    uint64_t h = 1469598103934665603ull;
    for (size_t i = 0; i < length; i++) { h ^= (unsigned char)bytes[i]; h *= 1099511628211ull; }
    return h ? h : 1u;
}

static size_t utf16_to_utf8(const uint16_t *in, size_t units, char *out, size_t cap)
{
    size_t n = 0;
    for (size_t i = 0; i < units; i++) {
        uint32_t c = in[i];
        if (c >= 0xD800u && c < 0xDC00u && i + 1 < units && in[i + 1] >= 0xDC00u && in[i + 1] < 0xE000u) {
            c = 0x10000u + ((c - 0xD800u) << 10) + (in[i + 1] - 0xDC00u);
            i++;
        }
        uint8_t e[4]; size_t k;
        if (c < 0x80u) { e[0] = (uint8_t)c; k = 1; }
        else if (c < 0x800u) { e[0] = (uint8_t)(0xC0 | (c >> 6)); e[1] = (uint8_t)(0x80 | (c & 63)); k = 2; }
        else if (c < 0x10000u) { e[0] = (uint8_t)(0xE0 | (c >> 12)); e[1] = (uint8_t)(0x80 | ((c >> 6) & 63)); e[2] = (uint8_t)(0x80 | (c & 63)); k = 3; }
        else { e[0] = (uint8_t)(0xF0 | (c >> 18)); e[1] = (uint8_t)(0x80 | ((c >> 12) & 63)); e[2] = (uint8_t)(0x80 | ((c >> 6) & 63)); e[3] = (uint8_t)(0x80 | (c & 63)); k = 4; }
        if (n + k >= cap) break;
        memcpy(out + n, e, k);
        n += k;
    }
    out[n] = 0;
    return n;
}

/* Decode a DeviceSQL string at p (bounded by end) into UTF-16 units. */
static size_t dsql_utf16(const uint8_t *p, const uint8_t *end, uint16_t *out, size_t cap)
{
    if (p >= end) return 0;
    uint8_t kind = p[0];
    size_t n = 0;
    if (kind & 1u) {
        size_t len = (size_t)(kind >> 1) - 1u;
        if (p + 1 + len > end) return 0;
        for (size_t i = 0; i < len && n < cap; i++) out[n++] = p[1 + i];
        return n;
    }
    if ((kind == 0x40u || kind == 0x90u) && p + 4 <= end) {
        size_t total = rd16(p + 1);
        if (total < 4u || p + total > end) return 0;
        if (kind == 0x40u) {
            for (size_t i = 4; i < total && n < cap; i++) out[n++] = p[i];
        } else {
            for (size_t i = 4; i + 1 < total && n < cap; i += 2) out[n++] = rd16(p + i);
        }
    }
    return n;
}

static size_t dsql_utf8(const uint8_t *p, const uint8_t *end, char *out, size_t cap)
{
    uint16_t units[LM_PATH_MAX];
    size_t n = dsql_utf16(p, end, units, LM_PATH_MAX);
    return utf16_to_utf8(units, n, out, cap);
}

/* Glyphs present in the core's pad atlas: A-Z 0-9 space # % ( ) * + - . / : < > */
size_t lm_caption_from_name(const uint16_t *name, size_t length, char *out, size_t cap)
{
    /* Latin-1 Supplement 0xC0..0xFF folded to ASCII letters ('_' = drop). */
    static const char latin1[] =
        "AAAAAAACEEEEIIII" "DNOOOOO_OUUUUY_S" "AAAAAAACEEEEIIII" "DNOOOOO_OUUUUY_Y";
    static const char punct[] = " #%()*+-./:<>";
    size_t n = 0;
    for (size_t i = 0; i < length && n + 1 < cap; i++) {
        uint32_t c = name[i];
        char a = 0;
        if (c >= 'a' && c <= 'z') a = (char)(c - 32u);
        else if ((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9')) a = (char)c;
        else if (c >= 0xC0u && c <= 0xFFu) a = latin1[c - 0xC0u] == '_' ? 0 : latin1[c - 0xC0u];
        else if (c == 0x152u || c == 0x153u) a = 'O';
        else if (c == '_' || c == '&' || c == ',' || c == '\'') a = c == '&' ? '+' : ' ';
        else for (const char *q = punct; *q; q++) if ((uint32_t)*q == c) a = *q;
        if (!a) continue;
        if (a == ' ' && (n == 0 || out[n - 1] == ' ')) continue;
        out[n++] = a;
    }
    while (n && out[n - 1] == ' ') n--;
    if (!n) { const char *d = "PLAYLIST"; while (*d && n + 1 < cap) out[n++] = *d++; }
    out[n] = 0;
    return n;
}

/* -- page walking ------------------------------------------------------------- */

struct table_dir { uint32_t first, last; };

static int table_lookup(const uint8_t *header, uint32_t count, uint32_t type, struct table_dir *out)
{
    for (uint32_t i = 0; i < count; i++) {
        const uint8_t *e = header + 0x1Cu + 16u * i;
        if (rd32(e) == type) { out->first = rd32(e + 8); out->last = rd32(e + 12); return 0; }
    }
    return -1;
}

typedef void (*row_fn)(struct lm_lib *, uint32_t page, const uint8_t *row, const uint8_t *page_end);

static int walk_table(struct lm_lib *lib, int fd, const struct table_dir *t, row_fn fn)
{
    uint32_t page = t->first, guard = 0, ps = lib->page_size;
    uint32_t max_pages = lib->file_size / ps;
    for (;;) {
        if (page >= max_pages || ++guard > max_pages) return LM_ERR_FORMAT;
        if (read_at(fd, page * ps, page_buf, ps)) return LM_ERR_IO;
        if (rd32(page_buf + 4) != page) return LM_ERR_FORMAT;
        if (!(page_buf[0x1B] & 0x40u)) {
            uint32_t n = page_buf[0x18] + 256u * (page_buf[0x19] & 1u);
            for (uint32_t slot = 0; slot < n; slot++) {
                uint32_t base = ps - (slot / 16u) * 0x24u, bit = slot % 16u;
                if (base < 6u + 2u * bit) return LM_ERR_FORMAT;
                if (!((rd16(page_buf + base - 4) >> bit) & 1u)) continue;
                uint32_t row = PAGE_HEADER + rd16(page_buf + base - 6 - 2 * bit);
                if (row + 24u > ps) return LM_ERR_FORMAT;
                fn(lib, page, page_buf + row, page_buf + ps);
            }
        }
        if (page == t->last) return LM_OK;
        page = rd32(page_buf + 0x0C);
    }
}

static int load_failed;

static void on_track(struct lm_lib *lib, uint32_t page, const uint8_t *row, const uint8_t *end)
{
    if (row + 0x88 > end) { load_failed = LM_ERR_FORMAT; return; }
    uint32_t id = rd32(row + 0x48);
    const uint8_t *s = row + rd16(row + 0x5E + 2 * 20);
    char path[LM_PATH_MAX];
    size_t n = dsql_utf8(s, end, path, sizeof path);
    if (!n || !id) return;
    if (lib->track_count >= LM_MAX_TRACKS) { load_failed = LM_ERR_LIMIT; return; }
    uint64_t h = lm_hash(path, n);
    uint32_t i = (uint32_t)h & (LM_TRACK_SLOTS - 1u);
    while (lib->tracks[i].hash) i = (i + 1u) & (LM_TRACK_SLOTS - 1u);
    lib->tracks[i].hash = h;
    lib->tracks[i].id = id;
    lib->tracks[i].path_offset = page * lib->page_size + (uint32_t)(s - page_buf);
    lib->track_count++;
}

static void on_node(struct lm_lib *lib, uint32_t page, const uint8_t *row, const uint8_t *end)
{
    (void)page;
    if (lib->node_count >= LM_MAX_NODES) { load_failed = LM_ERR_LIMIT; return; }
    struct lm_node *n = &lib->nodes[lib->node_count++];
    n->parent = rd32(row);
    n->sort = rd32(row + 8);
    n->id = rd32(row + 12);
    n->folder = rd32(row + 16) != 0;
    n->name_len = (uint16_t)dsql_utf16(row + 20, end, n->name, LM_NAME_UNITS);
}

static void on_entry(struct lm_lib *lib, uint32_t page, const uint8_t *row, const uint8_t *end)
{
    (void)page; (void)end;
    uint32_t track = rd32(row + 4), playlist = rd32(row + 8);
    if (track >= LM_MAX_TRACK_ID) return;
    for (uint32_t q = 0; q < lib->quick_count; q++)
        if (lib->quick[q].node >= 0 && lib->nodes[lib->quick[q].node].id == playlist)
            lib->quick[q].members[track / 32u] |= 1u << (track % 32u);
}

/* -- playlist tree helpers ------------------------------------------------------ */

static int node_index(const struct lm_lib *lib, uint32_t id)
{
    for (uint32_t i = 0; i < lib->node_count; i++) if (lib->nodes[i].id == id) return (int)i;
    return -1;
}

/* "FOLDER/SUB/PLAYLIST" in UTF-8. */
static size_t node_path(const struct lm_lib *lib, int index, char *out, size_t cap)
{
    int chain[32], depth = 0;
    while (index >= 0 && depth < 32) {
        chain[depth++] = index;
        index = lib->nodes[index].parent ? node_index(lib, lib->nodes[index].parent) : -1;
    }
    size_t n = 0;
    out[0] = 0;
    while (depth--) {
        const struct lm_node *node = &lib->nodes[chain[depth]];
        if (n && n + 1 < cap) out[n++] = '/';
        n += utf16_to_utf8(node->name, node->name_len, out + n, cap - n);
    }
    return n;
}

static void add_quick(struct lm_lib *lib, int index)
{
    for (uint32_t q = 0; q < lib->quick_count; q++) if (lib->quick[q].node == index) return;
    if (lib->quick_count >= LM_MAX_QUICK) return;
    struct lm_quick *q = &lib->quick[lib->quick_count++];
    q->node = index;
    lm_caption_from_name(lib->nodes[index].name, lib->nodes[index].name_len, q->caption, LM_CAPTION);
}

static void default_quick(struct lm_lib *lib, uint32_t parent, unsigned int wanted, int depth)
{
    if (depth > 16) return;
    uint32_t last = 0; int first = 1;
    for (;;) {   /* children of `parent` in sort order, without sorting storage */
        int best = -1;
        for (uint32_t i = 0; i < lib->node_count; i++) {
            const struct lm_node *n = &lib->nodes[i];
            if (n->parent != parent || (!first && n->sort <= last)) continue;
            if (best < 0 || n->sort < lib->nodes[best].sort) best = (int)i;
        }
        if (best < 0 || lib->quick_count >= wanted) return;
        first = 0;
        last = lib->nodes[best].sort;
        if (lib->nodes[best].folder) default_quick(lib, lib->nodes[best].id, wanted, depth + 1);
        else add_quick(lib, best);
    }
}

static void resolve_quick(struct lm_lib *lib, unsigned int wanted)
{
    char file[600], text[4096], path[LM_PATH_MAX];
    struct sbuf b = {file, 0, sizeof file, 0};
    sb_str(&b, lib->root);
    sb_str(&b, "/RX3LM/quick.txt");
    int fd = b.overflow ? -1 : open(file, O_RDONLY);
    if (fd >= 0) {
        ssize_t got = read(fd, text, sizeof text - 1);
        close(fd);
        if (got > 0) {
            text[got] = 0;
            char *line = text;
            while (*line && lib->quick_count < wanted) {
                char *end = line;
                while (*end && *end != '\n') end++;
                char *stop = end;
                while (stop > line && (stop[-1] == '\r' || stop[-1] == ' ')) stop--;
                size_t len = (size_t)(stop - line);
                if (len && line[0] != '#') {
                    for (uint32_t i = 0; i < lib->node_count; i++) {
                        if (lib->nodes[i].folder) continue;
                        size_t pn = node_path(lib, (int)i, path, sizeof path);
                        if (pn == len && !memcmp(path, line, len)) { add_quick(lib, (int)i); break; }
                    }
                }
                line = *end ? end + 1 : end;
            }
        }
    }
    if (!lib->quick_count) default_quick(lib, 0, wanted, 0);
}

/* -- public API -------------------------------------------------------------------- */

static int pdb_path(const struct lm_lib *lib, char *out, size_t cap)
{
    struct sbuf b = {out, 0, cap, 0};
    sb_str(&b, lib->root);
    sb_str(&b, "/PIONEER/rekordbox/export.pdb");
    return b.overflow ? -1 : 0;
}

int lm_load(struct lm_lib *lib, const char *root, unsigned int quick_wanted)
{
    memset(lib, 0, sizeof *lib);
    size_t rl = lm_strlen(root);
    while (rl > 1 && root[rl - 1] == '/') rl--;
    if (rl >= sizeof lib->root) return LM_ERR_LIMIT;
    memcpy(lib->root, root, rl);
    lib->root[rl] = 0;
    if (quick_wanted > LM_MAX_QUICK) quick_wanted = LM_MAX_QUICK;
    for (uint32_t q = 0; q < LM_MAX_QUICK; q++) lib->quick[q].node = -1;

    char file[600];
    if (pdb_path(lib, file, sizeof file)) return LM_ERR_LIMIT;
    int fd = open(file, O_RDONLY);
    if (fd < 0) return LM_ERR_OPEN;
    uint8_t header[0x1C + 16 * 64];
    int rc = LM_ERR_FORMAT;
    off_t size = lseek(fd, 0, SEEK_END);
    if (size > 0 && read_at(fd, 0, header, 0x1C) == 0) {
        uint32_t ps = rd32(header + 4), tables = rd32(header + 8);
        lib->page_size = ps;
        lib->sequence = rd32(header + 0x14);
        lib->file_size = (uint32_t)size;
        struct table_dir tt, tn, te;
        if (rd32(header) == 0 && ps >= 512u && ps <= LM_MAX_PAGE && tables && tables <= 64u &&
            read_at(fd, 0, header, 0x1Cu + 16u * tables) == 0 &&
            !table_lookup(header, tables, TABLE_TRACKS, &tt) &&
            !table_lookup(header, tables, TABLE_TREE, &tn) &&
            !table_lookup(header, tables, TABLE_ENTRIES, &te)) {
            load_failed = 0;
            rc = walk_table(lib, fd, &tt, on_track);
            if (rc == LM_OK) rc = walk_table(lib, fd, &tn, on_node);
            if (rc == LM_OK && !load_failed) {
                resolve_quick(lib, quick_wanted);
                rc = walk_table(lib, fd, &te, on_entry);
            }
            if (rc == LM_OK && load_failed) rc = load_failed;
        }
    }
    close(fd);
    return rc;
}

int lm_changed(const struct lm_lib *lib)
{
    char file[600];
    uint8_t header[0x18];
    if (pdb_path(lib, file, sizeof file)) return 1;
    int fd = open(file, O_RDONLY);
    if (fd < 0) return 1;
    off_t size = lseek(fd, 0, SEEK_END);
    int changed = size != (off_t)lib->file_size || read_at(fd, 0, header, sizeof header) ||
                  rd32(header + 0x14) != lib->sequence;
    close(fd);
    return changed;
}

static const struct lm_track_slot *find_hash(const struct lm_lib *lib, uint64_t h)
{
    uint32_t i = (uint32_t)h & (LM_TRACK_SLOTS - 1u);
    while (lib->tracks[i].hash) {
        if (lib->tracks[i].hash == h) return &lib->tracks[i];
        i = (i + 1u) & (LM_TRACK_SLOTS - 1u);
    }
    return 0;
}

uint32_t lm_track_for_path(const struct lm_lib *lib, const char *path)
{
    if (!path) return 0;
    size_t n = lm_strlen(path);
    /* Longest suffix first: "/mnt/usb1/Contents/a.mp3", "/usb1/Contents/a.mp3", ... */
    for (size_t i = 0; i < n; i++) {
        if (path[i] != '/') continue;
        const struct lm_track_slot *t = find_hash(lib, lm_hash(path + i, n - i));
        if (t) return t->id;
    }
    return 0;
}

static const struct lm_track_slot *find_id(const struct lm_lib *lib, uint32_t id)
{
    for (uint32_t i = 0; i < LM_TRACK_SLOTS; i++)
        if (lib->tracks[i].hash && lib->tracks[i].id == id) return &lib->tracks[i];
    return 0;
}

int lm_in_quick(const struct lm_lib *lib, unsigned int quick, uint32_t track)
{
    if (quick >= lib->quick_count || !track || track >= LM_MAX_TRACK_ID) return 0;
    return (lib->quick[quick].members[track / 32u] >> (track % 32u)) & 1u;
}

unsigned int lm_quick_mask(const struct lm_lib *lib, uint32_t track)
{
    unsigned int mask = 0;
    for (unsigned int q = 0; q < lib->quick_count; q++) mask |= (unsigned)lm_in_quick(lib, q, track) << q;
    return mask;
}

static void set_member(struct lm_lib *lib, unsigned int q, uint32_t track, int on)
{
    uint32_t *w = &lib->quick[q].members[track / 32u];
    if (on) *w |= 1u << (track % 32u); else *w &= ~(1u << (track % 32u));
}

static void make_group_id(struct lm_lib *lib, uint64_t now_us, char *out, size_t cap)
{
    struct sbuf b = {out, 0, cap, 0};
    sb_str(&b, "c");
    sb_hex(&b, now_us);
    sb_str(&b, "-");
    sb_uint(&b, ++lib->op_counter);
}

static int journal_append(const struct lm_lib *lib, const char *text, size_t length)
{
    char file[600];
    struct sbuf b = {file, 0, sizeof file, 0};
    sb_str(&b, lib->root);
    sb_str(&b, "/RX3LM/console.jsonl");
    if (b.overflow) return -1;
    int fd = open(file, O_WRONLY | O_APPEND | O_CREAT, 0644);
    if (fd < 0) return -1;
    int rc = write_all(fd, text, length);
    if (fsync(fd)) rc = -1;
    close(fd);
    return rc;
}

static int track_path(const struct lm_lib *lib, uint32_t track, char *out, size_t cap)
{
    const struct lm_track_slot *t = find_id(lib, track);
    char file[600];
    uint8_t raw[LM_PATH_MAX * 2 + 4];
    out[0] = 0;
    if (!t || pdb_path(lib, file, sizeof file)) return -1;
    int fd = open(file, O_RDONLY);
    if (fd < 0) return -1;
    uint32_t want = sizeof raw;
    if (t->path_offset + want > lib->file_size) want = lib->file_size - t->path_offset;
    int rc = read_at(fd, t->path_offset, raw, want);
    close(fd);
    if (rc) return -1;
    dsql_utf8(raw, raw + want, out, cap);
    return 0;
}

static char line_buf[LM_GROUP_OPS * (2 * LM_PATH_MAX + 256)];

static int journal_group(struct lm_lib *lib, const struct lm_group *g, uint64_t now_us)
{
    struct sbuf b = {line_buf, 0, sizeof line_buf, 0};
    char tpath[LM_PATH_MAX], ppath[LM_PATH_MAX];
    for (unsigned int i = 0; i < g->count; i++) {
        const struct lm_op *op = &g->ops[i];
        const struct lm_node *node = &lib->nodes[lib->quick[op->quick].node];
        size_t pn = node_path(lib, lib->quick[op->quick].node, ppath, sizeof ppath);
        track_path(lib, op->track, tpath, sizeof tpath);
        sb_str(&b, "{\"v\":1,\"source\":\"console\",\"op_id\":\"");
        sb_str(&b, g->id); sb_str(&b, "."); sb_uint(&b, i);
        sb_str(&b, "\",\"group\":\""); sb_str(&b, g->id);
        sb_str(&b, "\",\"ts_us\":"); sb_uint(&b, now_us);
        sb_str(&b, op->add ? ",\"type\":\"add\"" : ",\"type\":\"remove\"");
        sb_str(&b, ",\"track_id\":"); sb_uint(&b, op->track);
        sb_str(&b, ",\"track_path\":\""); sb_json(&b, tpath, lm_strlen(tpath));
        sb_str(&b, "\",\"playlist_id\":"); sb_uint(&b, node->id);
        sb_str(&b, ",\"playlist_path\":\""); sb_json(&b, ppath, pn);
        sb_str(&b, "\"}\n");
    }
    if (b.overflow) return -1;
    return journal_append(lib, line_buf, b.len);
}

int lm_tap(struct lm_lib *lib, uint32_t track, unsigned int quick, int move_mode, uint64_t now_us)
{
    if (!track || track >= LM_MAX_TRACK_ID || quick >= lib->quick_count || !find_id(lib, track))
        return -1;
    struct lm_group g;
    memset(&g, 0, sizeof g);
    if (lm_in_quick(lib, quick, track)) {
        g.ops[g.count++] = (struct lm_op){0, (uint8_t)quick, track};
    } else {
        g.ops[g.count++] = (struct lm_op){1, (uint8_t)quick, track};
        if (move_mode)
            for (unsigned int q = 0; q < lib->quick_count; q++)
                if (q != quick && lm_in_quick(lib, q, track))
                    g.ops[g.count++] = (struct lm_op){0, (uint8_t)q, track};
    }
    make_group_id(lib, now_us, g.id, sizeof g.id);
    for (unsigned int i = 0; i < g.count; i++) set_member(lib, g.ops[i].quick, track, g.ops[i].add);
    if (journal_group(lib, &g, now_us)) {
        for (unsigned int i = 0; i < g.count; i++) set_member(lib, g.ops[i].quick, track, !g.ops[i].add);
        return -2;
    }
    lib->undo[lib->undo_top] = g;
    lib->undo_top = (lib->undo_top + 1u) % LM_UNDO_DEPTH;
    if (lib->undo_count < LM_UNDO_DEPTH) lib->undo_count++;
    return g.count;
}

int lm_undo(struct lm_lib *lib, uint64_t now_us)
{
    if (!lib->undo_count) return 0;
    uint32_t top = (lib->undo_top + LM_UNDO_DEPTH - 1u) % LM_UNDO_DEPTH;
    const struct lm_group *g = &lib->undo[top];
    char id[40], text[160];
    make_group_id(lib, now_us, id, sizeof id);
    struct sbuf b = {text, 0, sizeof text, 0};
    sb_str(&b, "{\"v\":1,\"source\":\"console\",\"op_id\":\""); sb_str(&b, id);
    sb_str(&b, ".0\",\"group\":\""); sb_str(&b, id);
    sb_str(&b, "\",\"ts_us\":"); sb_uint(&b, now_us);
    sb_str(&b, ",\"type\":\"undo\",\"undo_of\":\""); sb_str(&b, g->id); sb_str(&b, "\"}\n");
    if (b.overflow || journal_append(lib, text, b.len)) return -2;
    for (unsigned int i = g->count; i--;) set_member(lib, g->ops[i].quick, g->ops[i].track, !g->ops[i].add);
    lib->undo_top = top;
    lib->undo_count--;
    return 1;
}

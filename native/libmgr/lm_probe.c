/* SPDX-License-Identifier: MPL-2.0
 * Host test driver: lm_probe ROOT QUICK [tap:<loaded path>:<quick>:<move> | undo | lookup:<path>]...
 * Prints one JSON object describing the engine state after the commands. */
#include <stdio.h>
#include <stdlib.h>
#include "lm.h"

static struct lm_lib lib;

static void json_caption(const char *s) { printf("\"%s\"", s); }

int main(int argc, char **argv)
{
    if (argc < 3) { fprintf(stderr, "usage: lm_probe ROOT QUICK [cmd...]\n"); return 2; }
    int rc = lm_load(&lib, argv[1], (unsigned)atoi(argv[2]));
    if (rc) { printf("{\"error\":%d}\n", rc); return 1; }
    unsigned long long clock = 1700000000000000ull;
    printf("{\"tracks\":%u,\"nodes\":%u,\"results\":[", lib.track_count, lib.node_count);
    for (int i = 3; i < argc; i++) {
        char *a = argv[i];
        if (i > 3) printf(",");
        if (!strncmp(a, "tap:", 4)) {
            char *path = a + 4, *q = strrchr(path, ':'); *q = 0;
            char *m = strrchr(path, ':'); *m = 0;
            uint32_t t = lm_track_for_path(&lib, path);
            printf("%d", lm_tap(&lib, t, (unsigned)atoi(m + 1), atoi(q + 1), clock += 1000));
        } else if (!strcmp(a, "undo")) {
            printf("%d", lm_undo(&lib, clock += 1000));
        } else if (!strncmp(a, "lookup:", 7)) {
            printf("%u", lm_track_for_path(&lib, a + 7));
        }
    }
    printf("],\"quick\":[");
    for (unsigned q = 0; q < lib.quick_count; q++) {
        if (q) printf(",");
        printf("{\"caption\":"); json_caption(lib.quick[q].caption);
        printf(",\"playlist_id\":%u,\"members\":[", lib.nodes[lib.quick[q].node].id);
        int first = 1;
        for (uint32_t t = 1; t < LM_MAX_TRACK_ID; t++)
            if (lm_in_quick(&lib, q, t)) { printf(first ? "%u" : ",%u", t); first = 0; }
        printf("]}");
    }
    printf("]}\n");
    return 0;
}

/* backtracking.c - seat a group together.
 *
 * Try one bay, then two neighbouring bays, ... up to the whole coach. Inside a
 * window passengers are placed one at a time, hardest first; a branch is pruned
 * when the berth is taken or a passenger who needs a lower berth is offered
 * another type, and the search backs up to try the next berth. */
#include <string.h>
#include "rf.h"

/* THE IDEA
 *   place(passenger k):
 *       for each free berth in the window:
 *           choose it                      <- make a choice
 *           if place(passenger k + 1)      <- recurse
 *               return success
 *           un-choose it                   <- backtrack, try the next one
 *       return failure
 * Search holds everything the recursion shares, so place() needs only one argument. */
typedef struct {
    long n;                 /* passengers */
    int *need_lower;        /* per passenger */
    Item *pref;             /* preferred berth type or NULL */
    long *order;            /* passengers, hardest first */
    long nc;                /* candidate berths in this window */
    long *cand;             /* index into berths / types */
    char *used;             /* per candidate */
    long *chosen;           /* candidate given to each passenger */
    Item berths, types;     /* lists: every berth of the coach, bay by bay */
    long calls, max_calls;
    Tracer t;
} Search;

static int is_lower(Search *s, long berth) { return strcmp(item_cstr(list_at(s->types, berth)), "LB") == 0; }

/* need a lower berth: 0, have a preference: 1, anything goes: 2
 * Hardest first: if a senior cannot be seated we find out early and waste less work. */
static int rank(Search *s, long p) { return s->need_lower[p] ? 0 : s->pref[p] ? 1 : 2; }

/* insertion sort by rank (stable)
 * Fine here although it is O(n^2): a group has at most 6 people. */
static void sort_by_difficulty(Search *s)
{
    for (long i = 0; i < s->n; i++) {
        long j = i - 1;
        while (j >= 0 && rank(s, s->order[j]) > rank(s, i)) {
            s->order[j + 1] = s->order[j];
            j--;
        }
        s->order[j + 1] = i;
    }
}

/* seat passenger order[k] and everyone after; 1 = done, 0 = dead end */
static int place(Search *s, long k)
{
    s->calls++;
    COUNT(s->t, "calls");
    /* Base case: everyone has a berth. */
    if (k == s->n) return 1;
    /* Safety limit, so a hopeless case cannot run for ever. */
    if (s->calls >= s->max_calls) return 0;
    long p = s->order[k];
    /* two passes: preferred berth type first, then the rest */
    for (int want_pref = s->pref[p] ? 1 : 0; want_pref >= 0; want_pref--) {
        for (long c = 0; c < s->nc; c++) {
            Item berth = list_at(s->berths, s->cand[c]), type = list_at(s->types, s->cand[c]);
            int is_pref = s->pref[p] && item_equal(type, s->pref[p]) == 1;
            if (is_pref != want_pref) continue;
            /* Prune 1: someone in the group already has this berth. */
            if (s->used[c]) {
                COUNT(s->t, "clashes");
                continue;
            }
            /* Prune 2: this passenger must get a lower berth and this is not one. */
            if (s->need_lower[p] && !is_lower(s, s->cand[c])) {
                STEP(s->t, "prune", "{s:l,s:l,s:O,s:s}", "depth", k, "passenger", p, "berth", berth,
                     "reason", "needs lower berth");
                COUNT(s->t, "pruned");
                continue;
            }
            /* Make the choice, then seat the next passenger. */
            s->used[c] = 1;
            s->chosen[p] = c;
            STEP(s->t, "choose", "{s:l,s:l,s:O,s:O}", "depth", k, "passenger", p, "berth", berth, "type", type);
            if (place(s, k + 1)) return 1;
            s->used[c] = 0;                       /* undo and try the next berth */
            STEP(s->t, "backtrack", "{s:l,s:l,s:O}", "depth", k, "passenger", p, "berth", berth);
            COUNT(s->t, "backtracks");
        }
    }
    return 0;
}

/* bays[b] .. bays[b + 1] - 1 are bay b's positions in berths / types.
 * need / prefs: one entry per passenger (prefs may hold None).
 * On success placement gets (berth, type) per passenger.
 * info = {span, first bay, calls}. Returns 1 seated, 0 impossible, 2 gave up, -1 error.
 * The outer loop: grow the window of bays from 1 upwards, so the first success is the tightest seating. */
int seat_search(Item is_free, Item berths, Item types, const long *bays, long nb, const long *need,
                Item prefs, long n, long max_calls, Item placement, long *info, Tracer t)
{
    long total = bays[nb], needed = 0;
    int result = 0;
    Search s = {.n = n, .berths = berths, .types = types, .max_calls = max_calls, .t = t};
    s.need_lower = rf_alloc(n * sizeof(int));
    s.pref = rf_alloc(n * sizeof(Item));
    s.order = rf_alloc(n * sizeof(long));
    s.chosen = rf_alloc(n * sizeof(long));
    s.cand = rf_alloc(total * sizeof(long));
    s.used = rf_alloc(total);
    char *known = rf_alloc(total);                /* 0 = not asked yet, 1 = taken, 2 = free */
    for (long p = 0; p < n; p++) {
        Item pref = list_at(prefs, p);
        s.need_lower[p] = need[p] != 0;
        needed += s.need_lower[p];
        s.pref[p] = item_test(NULL, pref) == 1 ? pref : NULL;
    }
    sort_by_difficulty(&s);

    for (long span = 1; span <= nb && !result; span++) {
        for (long start = 0; start + span <= nb && !result; start++) {
            long lowers = 0, end = start + span - 1;
            s.nc = 0;
            for (long b = bays[start]; b < bays[start + span]; b++) {
                if (!known[b]) {
                    int yes = item_test(is_free, list_at(berths, b));
                    if (yes < 0) { result = -1; break; }
                    known[b] = yes ? 2 : 1;
                }
                if (known[b] == 1) continue;
                s.cand[s.nc++] = b;
                lowers += is_lower(&s, b);
            }
            /* Not enough free berths in this window: no need to search it. */
            if (result || s.nc < n) continue;
            /* Not enough lower berths for those who need one: skip the window too. */
            if (needed > lowers) {
                STEP(t, "prune_window", "{s:[ll],s:s}", "bays", start, end, "reason", "not enough lower berths");
                continue;
            }
            STEP(t, "try_window", "{s:[ll],s:l}", "bays", start, end, "free", s.nc);
            memset(s.used, 0, total);
            if (place(&s, 0)) {
                result = 1;
                info[0] = span;
                info[1] = start;
                for (long p = 0; p < n; p++) {
                    long b = s.cand[s.chosen[p]];
                    list_emit(placement, "(OO)", list_at(berths, b), list_at(types, b));
                }
            } else if (s.calls >= max_calls) {
                result = 2;
            }
        }
    }
    info[2] = s.calls;
    free(s.need_lower);
    free(s.pref);
    free(s.order);
    free(s.chosen);
    free(s.cand);
    free(s.used);
    free(known);
    return failed() ? -1 : result;
}

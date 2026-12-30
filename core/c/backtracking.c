/* backtracking.c - seat a group together.
 *
 *   place(passenger k):
 *       for each free berth in the window:
 *           choose it
 *           if place(passenger k + 1) works: return success
 *           un-choose it                        <- backtrack, try the next berth
 *       return failure
 *
 * The window starts as one bay, then two neighbouring bays, ... up to the whole coach,
 * so the first success is also the closest seating. */
#include <string.h>
#include "rf.h"

/* Everything the search needs, so that place() does not take ten arguments. */
typedef struct {
    long n;                 /* number of passengers */
    int *need_lower;        /* per passenger: must have a lower berth? */
    Item *pref;             /* per passenger: preferred berth type, or NULL */
    long *order;            /* passengers, hardest to seat first */
    Item berths;            /* list: every berth number of the coach, bay by bay */
    Item types;             /* list: the type of each berth */
    long *cand;             /* free berths in the window (positions in the lists) */
    long ncand;
    int *used;              /* per candidate: already given to someone? */
    long *chosen;           /* per passenger: which candidate they got */
    long calls;
    long max_calls;
    Tracer t;
} Search;

static int is_lower(Search *s, long b)
{
    return strcmp(item_cstr(list_at(s->types, b)), "LB") == 0;
}

/* 0 = needs a lower berth, 1 = has a preference, 2 = anything goes */
static int rank(Search *s, long p)
{
    if (s->need_lower[p]) return 0;
    if (s->pref[p] != NULL) return 1;
    return 2;
}

/* Insertion sort by rank. Hardest first, so dead ends are found early. */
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

static int place(Search *s, long k);

/* Try to give candidate c to passenger p (the k-th to be seated), then seat the rest. */
static int try_berth(Search *s, long k, long p, long c)
{
    Item berth = list_at(s->berths, s->cand[c]);
    Item type = list_at(s->types, s->cand[c]);
    if (s->used[c]) {                                       /* someone in the group has it */
        COUNT(s->t, "clashes");
        return 0;
    }
    if (s->need_lower[p] && !is_lower(s, s->cand[c])) {     /* must be a lower berth */
        STEP(s->t, "prune", "{s:l,s:l,s:O,s:s}", "depth", k, "passenger", p, "berth", berth,
             "reason", "needs lower berth");
        COUNT(s->t, "pruned");
        return 0;
    }
    s->used[c] = 1;                                         /* choose */
    s->chosen[p] = c;
    STEP(s->t, "choose", "{s:l,s:l,s:O,s:O}", "depth", k, "passenger", p, "berth", berth, "type", type);
    if (place(s, k + 1)) return 1;
    s->used[c] = 0;                                         /* un-choose: backtrack */
    STEP(s->t, "backtrack", "{s:l,s:l,s:O}", "depth", k, "passenger", p, "berth", berth);
    COUNT(s->t, "backtracks");
    return 0;
}

/* Is candidate c of the type passenger p prefers? */
static int is_preferred(Search *s, long p, long c)
{
    if (s->pref[p] == NULL) return 0;
    return item_equal(list_at(s->types, s->cand[c]), s->pref[p]) == 1;
}

/* Seat the k-th passenger and everyone after. 1 = done, 0 = dead end. */
static int place(Search *s, long k)
{
    s->calls++;
    COUNT(s->t, "calls");
    if (k == s->n) return 1;                                /* everyone has a berth */
    if (s->calls >= s->max_calls) return 0;                 /* give up, do not run for ever */
    long p = s->order[k];
    for (long c = 0; c < s->ncand; c++) {                   /* first the preferred type */
        if (is_preferred(s, p, c) && try_berth(s, k, p, c)) return 1;
    }
    for (long c = 0; c < s->ncand; c++) {                   /* then all the others */
        if (!is_preferred(s, p, c) && try_berth(s, k, p, c)) return 1;
    }
    return 0;
}

/* Search one window: bays start .. end. */
static int search_window(Search *s, const int *is_free, const long *bays, long start, long end)
{
    long lowers = 0, needed = 0;
    s->ncand = 0;
    for (long b = bays[start]; b < bays[end + 1]; b++) {
        if (!is_free[b]) continue;
        s->cand[s->ncand] = b;
        s->used[s->ncand] = 0;
        s->ncand++;
        if (is_lower(s, b)) lowers++;
    }
    for (long p = 0; p < s->n; p++) {
        if (s->need_lower[p]) needed++;
    }
    if (s->ncand < s->n) return 0;                          /* too few free berths */
    if (needed > lowers) {                                  /* too few lower berths */
        STEP(s->t, "prune_window", "{s:[ll],s:s}", "bays", start, end, "reason", "not enough lower berths");
        return 0;
    }
    STEP(s->t, "try_window", "{s:[ll],s:l}", "bays", start, end, "free", s->ncand);
    return place(s, 0);
}

/* is_free: list of True / False per berth.
 * bays[b] .. bays[b + 1] - 1 are the positions of bay b. need, prefs: one per passenger.
 * placement gets (berth, type) per passenger. info = {bays used, first bay, calls}.
 * Returns 1 = seated, 0 = impossible, 2 = gave up, -1 = error. */
int seat_search(Item is_free, Item berths, Item types, const long *bays, long nb, const long *need,
                Item prefs, long n, long max_calls, Item placement, long *info, Tracer t)
{
    long total = bays[nb];
    int result = 0;
    int *free_berth = rf_alloc(total * sizeof(int));
    Search s;
    s.n = n;
    s.need_lower = rf_alloc(n * sizeof(int));
    s.pref = rf_alloc(n * sizeof(Item));
    s.order = rf_alloc(n * sizeof(long));
    s.chosen = rf_alloc(n * sizeof(long));
    s.cand = rf_alloc(total * sizeof(long));
    s.used = rf_alloc(total * sizeof(int));
    s.ncand = 0;
    s.berths = berths;
    s.types = types;
    s.calls = 0;
    s.max_calls = max_calls;
    s.t = t;
    for (long b = 0; b < total; b++) free_berth[b] = item_test(NULL, list_at(is_free, b));
    for (long p = 0; p < n; p++) {
        s.need_lower[p] = need[p] != 0;
        if (item_test(NULL, list_at(prefs, p)) == 1) s.pref[p] = list_at(prefs, p);
    }
    sort_by_difficulty(&s);

    for (long span = 1; span <= nb && result == 0; span++) {
        for (long start = 0; start + span <= nb && result == 0; start++) {
            if (search_window(&s, free_berth, bays, start, start + span - 1)) {
                result = 1;
                info[0] = span;
                info[1] = start;
            } else if (s.calls >= max_calls) {
                result = 2;
            }
        }
    }
    if (result == 1) {
        for (long p = 0; p < n; p++) {
            long b = s.cand[s.chosen[p]];
            list_emit(placement, "(OO)", list_at(berths, b), list_at(types, b));
        }
    }
    info[2] = s.calls;
    free(free_berth);
    free(s.need_lower);
    free(s.pref);
    free(s.order);
    free(s.chosen);
    free(s.cand);
    free(s.used);
    if (failed()) return -1;
    return result;
}

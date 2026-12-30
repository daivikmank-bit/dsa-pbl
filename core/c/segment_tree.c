/* segment_tree.c - range add, range max / min with lazy tags. O(log n) each.
 *
 * Node 1 is the root; children of k are 2k and 2k + 1. mx / mn include the
 * node's own pending add, so mx[k] == max(mx[2k], mx[2k+1]) + lazy[k]. */
#include <limits.h>
#include "rf.h"

/* HOW IT WORKS (4 segments, leaves = berths sold on each one)
 *                1 [0..3]
 *           2 [0..1]    3 [2..3]
 *          4 [0] 5 [1] 6 [2] 7 [3]
 * Each node stores the max of its range. A booking adds 1 to a range; a train is
 * sold out for a trip when the max over the trip's segments reaches the capacity.
 *
 * Lazy idea: when a whole node is inside the range, add to that node only and note
 * it in lazy[] instead of visiting everything below it. */
typedef struct { long n; long *mx, *mn, *lazy; } Seg;

static long max2(long a, long b) { return a > b ? a : b; }
static long min2(long a, long b) { return a < b ? a : b; }

/* Recompute a parent from its two children, plus its own pending add. */
static void pull(Seg *s, long k)
{
    s->mx[k] = max2(s->mx[2 * k], s->mx[2 * k + 1]) + s->lazy[k];
    s->mn[k] = min2(s->mn[2 * k], s->mn[2 * k + 1]) + s->lazy[k];
}

/* Fill the leaves, then work out each parent on the way back up: O(n). */
static void build(Seg *s, long k, long lo, long hi, Item values)
{
    if (lo == hi) {
        s->mx[k] = s->mn[k] = (long)item_as_int(list_at(values, lo));
        return;
    }
    long mid = (lo + hi) / 2;
    build(s, 2 * k, lo, mid, values);
    build(s, 2 * k + 1, mid + 1, hi, values);
    pull(s, k);
}

void seg_free(Seg *s)
{
    if (!s) return;
    free(s->mx);
    free(s->mn);
    free(s->lazy);
    free(s);
}

/* values: a list of n whole numbers, or NULL for all zeros */
Seg *seg_new(long n, Item values)
{
    if (n <= 0) { fail(FAIL_VALUE, "n must be positive"); return NULL; }
    if (values && list_len(values) != n) { fail(FAIL_VALUE, "values must have length n"); return NULL; }
    Seg *s = rf_alloc(sizeof *s);
    s->n = n;
    /* 4n slots are always enough, even when n is not a power of two. */
    s->mx = rf_alloc(4 * n * sizeof(long));
    s->mn = rf_alloc(4 * n * sizeof(long));
    s->lazy = rf_alloc(4 * n * sizeof(long));
    if (values) build(s, 1, 0, n - 1, values);
    if (failed()) { seg_free(s); return NULL; }
    return s;
}

static int check_range(Seg *s, long l, long r)
{
    if (0 <= l && l <= r && r < s->n) return 0;
    return fail(FAIL_INDEX, "range %ld..%ld outside 0..%ld", l, r, s->n - 1);
}

/* Recursive add of v to positions l..r. Node k covers lo..hi. */
static void add(Seg *s, long k, long lo, long hi, long l, long r, long v, Tracer t)
{
    COUNT(t, "nodes_visited");
    /* Case 1: the node lies fully inside l..r. Tag it and stop: this keeps it O(log n). */
    if (l <= lo && hi <= r) {
        s->mx[k] += v;
        s->mn[k] += v;
        s->lazy[k] += v;
        STEP(t, "tag", "{s:l,s:l,s:l,s:l}", "node", k, "lo", lo, "hi", hi, "lazy", s->lazy[k]);
        return;
    }
    long mid = (lo + hi) / 2;
    /* Case 2: partly inside. Go into whichever halves overlap l..r, then fix this node. */
    if (l <= mid) add(s, 2 * k, lo, mid, l, r, v, t);
    if (r > mid) add(s, 2 * k + 1, mid + 1, hi, l, r, v, t);
    pull(s, k);
    STEP(t, "pull", "{s:l,s:l,s:l,s:l}", "node", k, "lo", lo, "hi", hi, "max", s->mx[k]);
}

int seg_range_add(Seg *s, long l, long r, long v, Tracer t)
{
    if (check_range(s, l, r) < 0) return -1;
    STEP(t, "range_add", "{s:l,s:l,s:l}", "lo", l, "hi", r, "value", v);
    add(s, 1, 0, s->n - 1, l, r, v, t);
    return 0;
}

/* lazy tags on the path are added on the way back up (no push-down)
 *
 * Same walk as add(). The children do not know about this node's pending add, so
 * lazy[k] is added to the answer before returning it. */
static long query(Seg *s, long k, long lo, long hi, long l, long r, int want_max, Tracer t)
{
    COUNT(t, "nodes_visited");
    if (l <= lo && hi <= r) {
        STEP(t, "cover", "{s:l,s:l,s:l}", "node", k, "lo", lo, "hi", hi);
        return want_max ? s->mx[k] : s->mn[k];
    }
    /* Start from the worst possible value, so any real value replaces it. */
    long mid = (lo + hi) / 2, best = want_max ? LONG_MIN : LONG_MAX;
    if (l <= mid) best = query(s, 2 * k, lo, mid, l, r, want_max, t);
    if (r > mid) {
        long b = query(s, 2 * k + 1, mid + 1, hi, l, r, want_max, t);
        best = want_max ? max2(best, b) : min2(best, b);
    }
    return best + s->lazy[k];
}

long seg_query_max(Seg *s, long l, long r, Tracer t)
{
    if (check_range(s, l, r) < 0) return -1;
    long res = query(s, 1, 0, s->n - 1, l, r, 1, t);
    STEP(t, "query_max", "{s:l,s:l,s:l}", "lo", l, "hi", r, "result", res);
    return res;
}

long seg_query_min(Seg *s, long l, long r, Tracer t)
{
    if (check_range(s, l, r) < 0) return -1;
    return query(s, 1, 0, s->n - 1, l, r, 0, t);
}

/* For the tests: check that every parent agrees with its children. */
static int verify(Seg *s, long k, long lo, long hi)
{
    if (lo == hi) return s->mx[k] == s->mn[k] ? 0 : fail(FAIL_ASSERT, "leaf %ld: max != min", k);
    long mid = (lo + hi) / 2, l = 2 * k, r = 2 * k + 1;
    if (verify(s, l, lo, mid) < 0 || verify(s, r, mid + 1, hi) < 0) return -1;
    if (s->mx[k] != max2(s->mx[l], s->mx[r]) + s->lazy[k])
        return fail(FAIL_ASSERT, "node %ld [%ld,%ld] max is stale", k, lo, hi);
    if (s->mn[k] != min2(s->mn[l], s->mn[r]) + s->lazy[k])
        return fail(FAIL_ASSERT, "node %ld [%ld,%ld] min is stale", k, lo, hi);
    return 0;
}

int seg_check(Seg *s) { return verify(s, 1, 0, s->n - 1); }
long seg_node_max(Seg *s, long k) { return s->mx[k]; }
long seg_node_lazy(Seg *s, long k) { return s->lazy[k]; }

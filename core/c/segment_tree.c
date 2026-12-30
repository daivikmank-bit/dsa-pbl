/* segment_tree.c - add to a range, max / min of a range, each O(log n).
 *
 * 4 segments (leaves = berths sold on each one):
 *                1 [0..3]
 *           2 [0..1]    3 [2..3]
 *          4 [0] 5 [1] 6 [2] 7 [3]
 * The tree is kept in arrays: the children of node k are 2k and 2k + 1. Each node stores
 * the max and min of its range. A trip is sold out when its max reaches the capacity.
 *
 * Lazy idea: when a whole node is inside the range, add to that node only and note the
 * amount in lazy[], instead of going down to every leaf. */
#include <limits.h>
#include "rf.h"

typedef struct {
    long n;                 /* number of leaves */
    long *mx;               /* max of each node's range */
    long *mn;               /* min of each node's range */
    long *lazy;             /* amount the children do not know about yet */
} Seg;

static long bigger(long a, long b)
{
    if (a > b) return a;
    return b;
}

static long smaller(long a, long b)
{
    if (a < b) return a;
    return b;
}

/* Work out a node again from its two children, plus its own lazy amount. */
static void update_node(Seg *s, long k)
{
    s->mx[k] = bigger(s->mx[2 * k], s->mx[2 * k + 1]) + s->lazy[k];
    s->mn[k] = smaller(s->mn[2 * k], s->mn[2 * k + 1]) + s->lazy[k];
}

/* Fill the leaves, then every parent on the way back up. O(n). */
static void build(Seg *s, long k, long lo, long hi, Item values)
{
    if (lo == hi) {
        s->mx[k] = (long)item_as_int(list_at(values, lo));
        s->mn[k] = s->mx[k];
        return;
    }
    long mid = (lo + hi) / 2;
    build(s, 2 * k, lo, mid, values);
    build(s, 2 * k + 1, mid + 1, hi, values);
    update_node(s, k);
}

void seg_free(Seg *s)
{
    if (s == NULL) return;
    free(s->mx);
    free(s->mn);
    free(s->lazy);
    free(s);
}

/* values: a list of n whole numbers, or NULL for all zeros */
Seg *seg_new(long n, Item values)
{
    if (n <= 0) {
        fail(FAIL_VALUE, "n must be positive");
        return NULL;
    }
    if (values != NULL && list_len(values) != n) {
        fail(FAIL_VALUE, "values must have length n");
        return NULL;
    }
    Seg *s = rf_alloc(sizeof(Seg));
    s->n = n;
    s->mx = rf_alloc(4 * n * sizeof(long));      /* 4n places are always enough */
    s->mn = rf_alloc(4 * n * sizeof(long));
    s->lazy = rf_alloc(4 * n * sizeof(long));
    if (values != NULL) build(s, 1, 0, n - 1, values);
    if (failed()) {
        seg_free(s);
        return NULL;
    }
    return s;
}

static int check_range(Seg *s, long l, long r)
{
    if (l < 0 || l > r || r >= s->n)
        return fail(FAIL_INDEX, "range %ld..%ld outside 0..%ld", l, r, s->n - 1);
    return 0;
}

/* Add v to positions l..r. Node k covers lo..hi. */
static void add(Seg *s, long k, long lo, long hi, long l, long r, long v, Tracer t)
{
    COUNT(t, "nodes_visited");
    if (l <= lo && hi <= r) {               /* node fully inside: note it and stop */
        s->mx[k] += v;
        s->mn[k] += v;
        s->lazy[k] += v;
        STEP(t, "tag", "{s:l,s:l,s:l,s:l}", "node", k, "lo", lo, "hi", hi, "lazy", s->lazy[k]);
        return;
    }
    long mid = (lo + hi) / 2;               /* partly inside: go into the halves that overlap */
    if (l <= mid) add(s, 2 * k, lo, mid, l, r, v, t);
    if (r > mid) add(s, 2 * k + 1, mid + 1, hi, l, r, v, t);
    update_node(s, k);
    STEP(t, "pull", "{s:l,s:l,s:l,s:l}", "node", k, "lo", lo, "hi", hi, "max", s->mx[k]);
}

int seg_range_add(Seg *s, long l, long r, long v, Tracer t)
{
    if (check_range(s, l, r) < 0) return -1;
    STEP(t, "range_add", "{s:l,s:l,s:l}", "lo", l, "hi", r, "value", v);
    add(s, 1, 0, s->n - 1, l, r, v, t);
    return 0;
}

/* Max of l..r. The children do not know this node's lazy amount, so add it at the end. */
static long query_max(Seg *s, long k, long lo, long hi, long l, long r, Tracer t)
{
    COUNT(t, "nodes_visited");
    if (l <= lo && hi <= r) {
        STEP(t, "cover", "{s:l,s:l,s:l}", "node", k, "lo", lo, "hi", hi);
        return s->mx[k];
    }
    long mid = (lo + hi) / 2;
    long best = LONG_MIN;                   /* smaller than any real value */
    if (l <= mid) best = query_max(s, 2 * k, lo, mid, l, r, t);
    if (r > mid) best = bigger(best, query_max(s, 2 * k + 1, mid + 1, hi, l, r, t));
    return best + s->lazy[k];
}

/* The same for the min. */
static long query_min(Seg *s, long k, long lo, long hi, long l, long r, Tracer t)
{
    COUNT(t, "nodes_visited");
    if (l <= lo && hi <= r) {
        STEP(t, "cover", "{s:l,s:l,s:l}", "node", k, "lo", lo, "hi", hi);
        return s->mn[k];
    }
    long mid = (lo + hi) / 2;
    long best = LONG_MAX;
    if (l <= mid) best = query_min(s, 2 * k, lo, mid, l, r, t);
    if (r > mid) best = smaller(best, query_min(s, 2 * k + 1, mid + 1, hi, l, r, t));
    return best + s->lazy[k];
}

long seg_query_max(Seg *s, long l, long r, Tracer t)
{
    if (check_range(s, l, r) < 0) return -1;
    long result = query_max(s, 1, 0, s->n - 1, l, r, t);
    STEP(t, "query_max", "{s:l,s:l,s:l}", "lo", l, "hi", r, "result", result);
    return result;
}

long seg_query_min(Seg *s, long l, long r, Tracer t)
{
    if (check_range(s, l, r) < 0) return -1;
    return query_min(s, 1, 0, s->n - 1, l, r, t);
}

/* For the tests: does every parent agree with its children? */
static int verify(Seg *s, long k, long lo, long hi)
{
    if (lo == hi) {
        if (s->mx[k] != s->mn[k]) return fail(FAIL_ASSERT, "leaf %ld: max != min", k);
        return 0;
    }
    long mid = (lo + hi) / 2;
    if (verify(s, 2 * k, lo, mid) < 0) return -1;
    if (verify(s, 2 * k + 1, mid + 1, hi) < 0) return -1;
    if (s->mx[k] != bigger(s->mx[2 * k], s->mx[2 * k + 1]) + s->lazy[k])
        return fail(FAIL_ASSERT, "node %ld [%ld,%ld] max is stale", k, lo, hi);
    if (s->mn[k] != smaller(s->mn[2 * k], s->mn[2 * k + 1]) + s->lazy[k])
        return fail(FAIL_ASSERT, "node %ld [%ld,%ld] min is stale", k, lo, hi);
    return 0;
}

int seg_check(Seg *s) { return verify(s, 1, 0, s->n - 1); }
long seg_node_max(Seg *s, long k) { return s->mx[k]; }
long seg_node_lazy(Seg *s, long k) { return s->lazy[k]; }

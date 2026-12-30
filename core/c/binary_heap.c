/* binary_heap.c - priority queue in an array, and heap sort (Lab 7).
 *
 * parent(i) = (i - 1) / 2, children 2i + 1 and 2i + 2.
 * push / pop O(log n), heapify O(n) bottom-up, heap sort O(n log n). */
#include "rf.h"

/* HOW IT WORKS (min-heap)
 *          1                array:  [1 | 3 | 2 | 7 | 5]
 *        3   2              index:   0   1   2   3   4
 *       7 5
 * The tree has no gaps, so it needs no pointers: children and parent are found by
 * arithmetic. Rule: a parent is never worse than its children, so the best item is
 * always at a[0]. The rest is NOT fully sorted. */
typedef struct {
    Item *a;                /* the heap itself */
    long n;                 /* items in it */
    long cap;               /* room in the array */
    int is_max;             /* 1 = max-heap, 0 = min-heap */
    Item key;               /* function that gives an item's priority */
} Heap;

Heap *heap_new(int is_max, Item key)
{
    Heap *h = rf_alloc(sizeof *h);
    h->cap = 8;
    h->a = rf_alloc(h->cap * sizeof(Item));
    h->is_max = is_max;
    h->key = key;              /* borrowed */
    return h;
}

static void clear(Heap *h)
{
    for (long i = 0; i < h->n; i++) item_drop(h->a[i]);
    h->n = 0;
}

void heap_free(Heap *h)
{
    if (!h) return;
    clear(h);
    free(h->a);
    free(h);
}

/* 1 if x belongs strictly nearer the top than y, -1 on error
 * The only place that knows min from max: a max-heap just compares the other way round. */
static int before(Heap *h, Item x, Item y)
{
    Item kx = item_apply(h->key, x);
    if (kx == NULL) return -1;
    Item ky = item_apply(h->key, y);
    if (ky == NULL) {
        item_drop(kx);
        return -1;
    }
    int result;
    if (h->is_max) result = item_less(ky, kx);
    else result = item_less(kx, ky);
    item_drop(kx);
    item_drop(ky);
    return result;
}

static int higher(Heap *h, long i, long j, Tracer t)
{
    COUNT(t, "comparisons");
    return before(h, h->a[i], h->a[j]);
}

static void swap(Heap *h, long i, long j, Tracer t)
{
    Item x = h->a[i];
    h->a[i] = h->a[j];
    h->a[j] = x;
    COUNT(t, "swaps");
    STEP(t, "swap", "{s:l,s:l}", "i", i, "j", j);
}

/* both return where the item ended up, or -1 on error
 *
 * A new item starts at the bottom. While it is better than its parent, swap them.
 * The tree's height is log n, so at most log n swaps. */
static long sift_up(Heap *h, long i, Tracer t)
{
    while (i > 0) {
        long p = (i - 1) / 2;
        int up = higher(h, i, p, t);
        if (up < 0) return -1;
        if (!up) break;
        swap(h, i, p, t);
        i = p;
    }
    return i;
}

/* The item at i may be too weak for its place. Swap it with its better child until
 * both children are worse. Again at most log n swaps. */
static long sift_down(Heap *h, long i, Tracer t)
{
    while (1) {
        long best = i;
        /* best = the strongest of the node and its (up to two) children. */
        for (long c = 2 * i + 1; c <= 2 * i + 2 && c < h->n; c++) {
            int up = higher(h, c, best, t);
            if (up < 0) return -1;
            if (up) best = c;
        }
        if (best == i) return i;
        swap(h, i, best, t);
        i = best;
    }
}

/* Make room for cap items (copy to a bigger array). */
static void reserve(Heap *h, long cap)
{
    if (cap <= h->cap) return;
    Item *bigger = rf_alloc(cap * sizeof(Item));
    for (long k = 0; k < h->n; k++) bigger[k] = h->a[k];
    free(h->a);
    h->a = bigger;
    h->cap = cap;
}

static Item shown(Item label, Item x)
{
    Item named = item_apply(label, x);
    Item printable = item_plain_deep(named);
    item_drop(named);
    return printable;
}

/* Put the item in the first free place at the bottom, then let it rise. O(log n). */
long heap_push(Heap *h, Item x, Item label, Tracer t)
{
    if (h->n == h->cap) reserve(h, h->cap * 2);
    h->a[h->n] = item_keep(x);
    h->n++;
    STEP(t, "push", "{s:l,s:N}", "index", h->n - 1, "value", shown(label, x));
    return sift_up(h, h->n - 1, t);
}

/* Take the root; the last item fills the hole (keeps the tree gap-free), then sinks. O(log n). */
Item heap_pop(Heap *h, Item label, Tracer t)
{
    if (h->n == 0) {
        fail(FAIL_HEAP_EMPTY, "pop from empty heap");
        return NULL;
    }
    Item top = h->a[0];
    h->n--;
    h->a[0] = h->a[h->n];                 /* last item to the top, then sink it */
    STEP(t, "pop", "{s:N}", "value", shown(label, top));
    if (h->n > 0 && sift_down(h, 0, t) < 0) {
        item_drop(top);
        return NULL;
    }
    return top;
}

Item heap_peek(Heap *h)
{
    if (h->n == 0) {
        fail(FAIL_HEAP_EMPTY, "peek at empty heap");
        return NULL;
    }
    return item_keep(h->a[0]);
}

/* push then pop in one sift */
Item heap_pushpop(Heap *h, Item x, Tracer t)
{
    int first = 0;                        /* does the top come before x? */
    if (h->n > 0) first = before(h, h->a[0], x);
    if (first < 0) return NULL;
    if (!first) return item_keep(x);
    Item top = h->a[0];
    h->a[0] = item_keep(x);
    if (sift_down(h, 0, t) < 0) {
        item_drop(top);
        return NULL;
    }
    return top;
}

/* replace item i with one at least as near the top
 * The item became more urgent, so it can only move up. */
long heap_decrease_key(Heap *h, long i, Item x, Item label, Tracer t)
{
    if (i < 0 || i >= h->n) return fail(FAIL_INDEX, "%ld", i);
    int worse = before(h, h->a[i], x);
    if (worse < 0) return -1;
    if (worse) return fail(FAIL_VALUE, "new key would move the item away from the top");
    Item old = h->a[i];
    h->a[i] = item_keep(x);
    item_drop(old);
    STEP(t, "decrease_key", "{s:l,s:N}", "index", i, "value", shown(label, x));
    return sift_up(h, i, t);
}

/* The last item fills the hole. It may be better or worse than its new surroundings: try both ways. */
Item heap_remove_at(Heap *h, long i, Item label, Tracer t)
{
    if (i < 0 || i >= h->n) {
        fail(FAIL_INDEX, "%ld", i);
        return NULL;
    }
    Item x = h->a[i];
    h->n--;
    if (i != h->n) {
        h->a[i] = h->a[h->n];
        long j = sift_up(h, i, t);
        if (j == i) j = sift_down(h, i, t);
        if (j < 0) {
            item_drop(x);
            return NULL;
        }
    }
    STEP(t, "remove_at", "{s:l,s:N}", "index", i, "value", shown(label, x));
    return x;
}

long heap_index_where(Heap *h, Item pred)
{
    for (long k = 0; k < h->n; k++) {
        int hit = item_test(pred, h->a[k]);
        if (hit < 0) return -1;
        if (hit) return k;
    }
    return -1;
}

/* replace the contents and build bottom-up (Floyd): O(n)
 *
 * Why O(n) and not O(n log n)? Half the nodes are leaves and do nothing, a quarter
 * sink at most 1 level, an eighth at most 2... the total adds up to less than 2n. */
int heap_heapify(Heap *h, Item items, Tracer t)
{
    long n = list_len(items);
    clear(h);
    reserve(h, n);
    for (long k = 0; k < n; k++) h->a[k] = item_keep(list_at(items, k));
    h->n = n;
    /* n / 2 - 1 is the last node that has a child; leaves are already fine. */
    for (long i = n / 2 - 1; i >= 0; i--)
        if (sift_down(h, i, t) < 0) return -1;
    STEP(t, "heapify", "{s:l}", "size", n);
    return 0;
}

long heap_len(Heap *h) { return h->n; }

void heap_items(Heap *h, Item out)
{
    for (long k = 0; k < h->n; k++) list_add(out, h->a[k]);
}

int heap_check(Heap *h)
{
    for (long i = 1; i < h->n; i++) {
        int bad = before(h, h->a[i], h->a[(i - 1) / 2]);
        if (bad < 0) return -1;
        if (bad) return fail(FAIL_ASSERT, "heap property broken at %ld (parent %ld)", i, (i - 1) / 2);
    }
    return 0;
}

/* ---- heap sort ---------------------------------------------------------------
 * Stable: every entry remembers its input position, which breaks ties. */
typedef struct {
    Item key;               /* what we sort by */
    Item item;
    long pos;               /* place in the input */
} Entry;

/* Different keys: compare them. Equal keys: the one that came first in the input wins. */
static int entry_before(Entry *x, Entry *y, int reverse, Tracer t)
{
    COUNT(t, "comparisons");
    int eq = item_equal(x->key, y->key);
    if (eq < 0) return -1;
    if (eq) return x->pos < y->pos;
    if (reverse) return item_less(y->key, x->key);
    return item_less(x->key, y->key);
}

/* The same sift down as above, on entries. */
static int entry_sift_down(Entry *a, long n, long i, int reverse, Tracer t)
{
    while (1) {
        long best = i;
        for (long c = 2 * i + 1; c <= 2 * i + 2 && c < n; c++) {
            int up = entry_before(&a[c], &a[best], reverse, t);
            if (up < 0) return -1;
            if (up) best = c;
        }
        if (best == i) return 0;
        Entry x = a[i];
        a[i] = a[best];
        a[best] = x;
        COUNT(t, "swaps");
        STEP(t, "swap", "{s:l,s:l}", "i", i, "j", best);
        i = best;
    }
}

/* Step 1: build a heap, O(n). Step 2: pop the best item n times, O(log n) each. Total O(n log n). */
int heap_sort(Item items, Item key, int reverse, Item out, Tracer t)
{
    long n = list_len(items);
    long size = n;
    int ok = 1;
    Entry *a = rf_alloc(n * sizeof(Entry));
    for (long i = 0; i < n && ok; i++) {
        a[i].item = item_keep(list_at(items, i));
        a[i].key = item_apply(key, a[i].item);
        a[i].pos = i;
        ok = a[i].key != NULL;
    }
    for (long i = n / 2 - 1; i >= 0 && ok; i--) ok = entry_sift_down(a, n, i, reverse, t) == 0;
    if (ok) STEP(t, "heapify", "{s:l}", "size", n);
    while (size > 0 && ok) {
        Entry top = a[0];
        /* Take the top, move the last entry up, and shrink the heap by one. */
        size--;
        a[0] = a[size];
        a[size] = top;                    /* parked behind the heap, freed below */
        STEP(t, "pop", "{s:[NlN]}", "value", item_plain_deep(top.key), top.pos, item_plain_deep(top.item));
        ok = entry_sift_down(a, size, 0, reverse, t) == 0;
        list_add(out, top.item);
    }
    for (long i = 0; i < n; i++) {
        item_drop(a[i].key);
        item_drop(a[i].item);
    }
    free(a);
    if (!ok) return -1;
    return 0;
}

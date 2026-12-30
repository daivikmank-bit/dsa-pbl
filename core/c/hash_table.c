/* hash_table.c - open addressing with double hashing or linear probing (Lab 6).
 *
 *     linear:  slot_k = (h1 + k) mod m
 *     double:  slot_k = (h1 + k * h2) mod m,   h2 forced odd
 *
 * m is a power of two, so an odd step reaches every slot. Deleting leaves a
 * tombstone so later keys on the same probe sequence are still found. The table
 * doubles when (keys + tombstones) / m passes 0.6. */
#include "rf.h"

/* HOW IT WORKS
 *   key "PNR123" --hash--> 64-bit number --mod m--> slot
 * If that slot is taken by another key (a collision), try the next slot of the
 * key's probe sequence until the key or an EMPTY slot is found.
 *
 * States of a slot. DELETED (a tombstone) is needed because EMPTY means "stop
 * searching": emptying a slot in the middle would hide keys stored after it. */
enum { EMPTY, USED, DELETED };

/* 64-bit FNV-1a, for strings
 * Each character is mixed in with XOR, then a multiply by a large prime spreads it over all bits. */
uint64_t fnv1a(const char *s, long n)
{
    uint64_t h = 0xCBF29CE484222325ULL;
    for (long i = 0; i < n; i++) {
        h ^= (unsigned char)s[i];
        h *= 0x100000001B3ULL;
    }
    return h;
}

/* SplitMix64 finaliser: spreads the bits of an integer */
uint64_t mix64(uint64_t x)
{
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ULL;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBULL;
    return x ^ (x >> 31);
}

uint64_t hash_key(Item key)
{
    uint64_t h = 0;
    item_hash(key, &h);
    return h;
}

/* Turn a hash into a slot number 0 .. m - 1. */
static long first_slot(uint64_t h, long m) { return h % m; }

/* Linear probing: always step 1, so keys pile up in clusters.
 * Double hashing: the step comes from a second hash, so two keys that collide at the
 * same slot usually go different ways. | 1 makes it odd: it then visits every slot. */
static long step_size(Hash *t, uint64_t h)
{
    if (t->linear) return 1;
    uint64_t second = mix64(h ^ 0x9E3779B97F4A7C15ULL) | 1;
    return second % t->cap;
}

Hash *hash_new(long capacity, int linear)
{
    Hash *h = rf_alloc(sizeof *h);
    h->cap = 8;
    /* Round the capacity up to a power of two. */
    while (h->cap < capacity) h->cap *= 2;
    h->linear = linear;
    h->slots = rf_alloc(h->cap * sizeof(Slot));
    return h;
}

void hash_free(Hash *h)
{
    if (!h) return;
    for (long i = 0; i < h->cap; i++) {
        item_drop(h->slots[i].key);
        item_drop(h->slots[i].value);
    }
    free(h->slots);
    free(h);
}

/* What a search found. */
typedef struct {
    long at;                /* slot of the key, or -1 */
    long free;              /* first slot where it could go, or -1 */
    long probes;            /* slots looked at */
} Found;

static Item shown_key(Slot *s)
{
    if (s->state == DELETED) return item_str("<deleted>");
    return item_text(s->key);
}

/* Follow the key's probe sequence. Returns -1 if comparing keys failed.
 *
 * The heart of the table: put, get and delete all start here.
 *   EMPTY slot    -> the key is not in the table, stop
 *   DELETED slot  -> remember the first one (put can reuse it), keep going
 *   USED slot     -> compare; if it is another key, keep going */
static int locate(Hash *h, Item key, uint64_t hash, Found *f, Tracer t)
{
    long i = first_slot(hash, h->cap);
    long step = step_size(h, hash);
    f->at = -1;
    f->free = -1;
    f->probes = 0;
    for (long k = 0; k < h->cap; k++) {
        Slot *s = &h->slots[i];
        f->probes++;
        COUNT(t, "probes");
        STEP(t, "probe", "{s:l,s:N,s:N}", "slot", i, "key", item_text(key), "found", shown_key(s));
        if (s->state == EMPTY) {
            if (f->free < 0) f->free = i;
            return 0;
        }
        if (s->state == DELETED) {
            if (f->free < 0) f->free = i;
        } else if (s->hash == hash) {
            /* Stored hashes are compared first: cheap, and nearly always enough to rule a key out. */
            int eq = item_equal(s->key, key);
            if (eq < 0) return -1;
            if (eq) {
                f->at = i;
                return 0;
            }
        }
        i = (i + step) % h->cap;            /* next slot, wrapping round at the end */
    }
    return 0;
}

/* Every key's slot depends on m, so all keys are placed again in the bigger table.
 * Tombstones are left behind. O(n), but rare because the size doubles each time. */
static void resize(Hash *h, long new_cap, Tracer t)
{
    Slot *old = h->slots;
    long old_cap = h->cap;
    h->slots = rf_alloc(new_cap * sizeof(Slot));
    h->cap = new_cap;
    h->tombstones = 0;
    for (long k = 0; k < old_cap; k++) {
        if (old[k].state != USED) continue;
        long i = first_slot(old[k].hash, new_cap);
        long step = step_size(h, old[k].hash);
        while (h->slots[i].state != EMPTY) i = (i + step) % new_cap;
        h->slots[i] = old[k];
    }
    free(old);
    h->resizes++;
    STEP(t, "resize", "{s:l}", "capacity", new_cap);
}

static void trace_hash(Hash *h, Item key, uint64_t hash, Tracer t)
{
    const char *probing = "double";
    if (h->linear) probing = "linear";
    STEP(t, "hash", "{s:N,s:l,s:s}", "key", item_text(key), "slot", first_slot(hash, h->cap),
         "probing", probing);
}

/* Insert or overwrite. Average O(1). */
int hash_put(Hash *h, Item key, Item value, Tracer t)
{
    uint64_t hash;
    Found f;
    if (item_hash(key, &hash) < 0) return -1;     /* reject bad keys before touching the table */
    trace_hash(h, key, hash, t);
    if (locate(h, key, hash, &f, t) < 0) return -1;
    /* The key is already there: only swap the value. */
    if (f.at >= 0) {
        Item old = h->slots[f.at].value;
        h->slots[f.at].value = item_keep(value);
        STEP(t, "update", "{s:l,s:l}", "slot", f.at, "probes", f.probes);
        item_drop(old);
        return 0;
    }
    Slot *s = &h->slots[f.free];
    /* Reusing a tombstone's slot. */
    if (s->state == DELETED) h->tombstones--;
    s->key = item_keep(key);
    s->value = item_keep(value);
    s->hash = hash;
    s->state = USED;
    h->size++;
    STEP(t, "insert", "{s:l,s:l}", "slot", f.free, "probes", f.probes);
    /* Load factor check. Tombstones count too: they lengthen searches just like keys. */
    if ((double)(h->size + h->tombstones) / h->cap > 0.6) resize(h, h->cap * 2, t);
    return 0;
}

/* Slot of the key, -1 if it is missing, -2 on error. */
static long find(Hash *h, Item key, Tracer t)
{
    uint64_t hash;
    Found f;
    if (item_hash(key, &hash) < 0) return -2;
    trace_hash(h, key, hash, t);
    if (locate(h, key, hash, &f, t) < 0) return -2;
    return f.at;
}

Item hash_get(Hash *h, Item key, Item fallback, Tracer t)
{
    long i = find(h, key, t);
    if (i == -2) return NULL;
    if (i < 0) return item_keep(fallback);
    return item_keep(h->slots[i].value);
}

int hash_contains(Hash *h, Item key, Tracer t)
{
    long i = find(h, key, t);
    if (i == -2) return -1;
    return i >= 0;
}

/* Remove key and hand back its value. Missing: the fallback, or KeyError if that is NULL. */
Item hash_delete(Hash *h, Item key, Item fallback, Tracer t)
{
    uint64_t hash;
    Found f;
    if (item_hash(key, &hash) < 0) return NULL;
    if (locate(h, key, hash, &f, NULL) < 0) return NULL;
    if (f.at < 0) {
        if (!fallback) fail_key(key);
        return item_keep(fallback);
    }
    Slot *s = &h->slots[f.at];
    Item value = s->value;
    Item old_key = s->key;
    s->key = NULL;
    s->value = NULL;
    /* Leave a tombstone, not EMPTY. */
    s->state = DELETED;
    h->size--;
    h->tombstones++;
    STEP(t, "delete", "{s:N,s:l}", "key", item_text(key), "slot", f.at);
    item_drop(old_key);
    return value;
}

/* what: 0 = (key, value) pairs, 1 = keys, 2 = values; in slot order */
void hash_items(Hash *h, int what, Item out)
{
    for (long i = 0; i < h->cap; i++) {
        Slot *s = &h->slots[i];
        if (s->state != USED) continue;
        if (what == 0) list_emit(out, "(OO)", s->key, s->value);
        else if (what == 1) list_add(out, s->key);
        else list_add(out, s->value);
    }
}

/* number of slots a lookup of key visits; they are appended to out unless it is NULL
 * For the UI: the same walk as locate(), writing down each slot. */
static long probe_path(Hash *h, Item key, uint64_t hash, Item out)
{
    long i = first_slot(hash, h->cap);
    long step = step_size(h, hash);
    for (long k = 0; k < h->cap; k++) {
        Slot *s = &h->slots[i];
        if (out) list_emit(out, "l", i);
        if (s->state == EMPTY) return k + 1;
        if (s->state == USED && s->hash == hash && item_equal(s->key, key)) return k + 1;
        i = (i + step) % h->cap;
    }
    return h->cap;
}

long hash_probe_path(Hash *h, Item key, Item out)
{
    uint64_t hash;
    if (item_hash(key, &hash) < 0) return -1;
    return probe_path(h, key, hash, out);
}

/* slot of the k-th probe for key, whatever is stored there */
long hash_probe_slot(Hash *h, Item key, long k)
{
    uint64_t hash;
    if (item_hash(key, &hash) < 0) return -1;
    return (first_slot(hash, h->cap) + k * step_size(h, hash)) % h->cap;
}

/* Quality check: how far the unluckiest key is from its first slot. */
long hash_longest_probe(Hash *h)
{
    long best = 0;
    for (long i = 0; i < h->cap; i++) {
        if (h->slots[i].state != USED) continue;
        long n = probe_path(h, h->slots[i].key, h->slots[i].hash, NULL);
        if (n > best) best = n;
    }
    return best;
}

/* one slot for the picture: {"index", "key", "state"} */
Item hash_describe_slot(Hash *h, long i)
{
    Slot *s = &h->slots[i];
    const char *state = "empty";
    if (s->state == USED) state = "used";
    if (s->state == DELETED) state = "deleted";
    return item_build("{s:l,s:N,s:s}", "index", i, "key", shown_key(s), "state", state);
}

long hash_len(Hash *h) { return h->size; }
long hash_capacity(Hash *h) { return h->cap; }
long hash_tombstones(Hash *h) { return h->tombstones; }
long hash_resizes(Hash *h) { return h->resizes; }

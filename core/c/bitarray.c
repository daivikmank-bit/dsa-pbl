/* bitarray.c - an array of bits, 64 of them packed into each word.
 *
 * One bit per route segment: 1 = berth sold on that segment, 0 = free.
 * Bit i is in word i / 64, at position i % 64.
 * One bit is O(1); a range of k bits is O(k). */
#include "rf.h"

typedef struct {
    uint64_t *words;
    long size;              /* number of bits */
    long nwords;
} Bits;

Bits *bits_new(long size)
{
    if (size < 0) {
        fail(FAIL_VALUE, "size must be >= 0");
        return NULL;
    }
    Bits *b = rf_alloc(sizeof(Bits));
    b->size = size;
    b->nwords = size / 64 + 1;
    b->words = rf_alloc(b->nwords * sizeof(uint64_t));      /* all bits start as 0 */
    return b;
}

void bits_free(Bits *b)
{
    if (b == NULL) return;
    free(b->words);
    free(b);
}

/* 1ULL << p is a number with only bit p set. */
static void set_bit(Bits *b, long i) { b->words[i / 64] |= 1ULL << (i % 64); }
static void clear_bit(Bits *b, long i) { b->words[i / 64] &= ~(1ULL << (i % 64)); }
static int get_bit(Bits *b, long i) { return (b->words[i / 64] >> (i % 64)) & 1; }

/* C does not check array bounds, so we do. */
static int check(Bits *b, long i)
{
    if (i < 0 || i >= b->size) return fail(FAIL_INDEX, "bit %ld outside 0..%ld", i, b->size - 1);
    return 0;
}

static int check_range(Bits *b, long i, long j)
{
    if (i > j) return fail(FAIL_VALUE, "empty range %ld..%ld", i, j);
    if (check(b, i) < 0) return -1;
    return check(b, j);
}

int bits_get(Bits *b, long i)
{
    if (check(b, i) < 0) return -1;
    return get_bit(b, i);
}

/* Sell segments i..j. */
int bits_set_range(Bits *b, long i, long j, Tracer t)
{
    if (check_range(b, i, j) < 0) return -1;
    for (long k = i; k <= j; k++) set_bit(b, k);
    STEP(t, "set_range", "{s:l,s:l}", "lo", i, "hi", j);
    return 0;
}

/* Free segments i..j again. */
int bits_clear_range(Bits *b, long i, long j, Tracer t)
{
    if (check_range(b, i, j) < 0) return -1;
    for (long k = i; k <= j; k++) clear_bit(b, k);
    STEP(t, "clear_range", "{s:l,s:l}", "lo", i, "hi", j);
    return 0;
}

/* Is any segment in i..j already sold? */
int bits_any_in(Bits *b, long i, long j, Tracer t)
{
    if (check_range(b, i, j) < 0) return -1;
    int hit = 0;
    for (long k = i; k <= j; k++) {
        if (get_bit(b, k)) {
            hit = 1;
            break;
        }
    }
    STEP(t, "any_in", "{s:l,s:l,s:N}", "lo", i, "hi", j, "result", item_bool(hit));
    return hit;
}

/* Are all segments in i..j sold? */
int bits_all_in(Bits *b, long i, long j)
{
    if (check_range(b, i, j) < 0) return -1;
    for (long k = i; k <= j; k++) {
        if (!get_bit(b, k)) return 0;
    }
    return 1;
}

long bits_count(Bits *b)
{
    long total = 0;
    for (long k = 0; k < b->size; k++) total += get_bit(b, k);
    return total;
}

/* Length of the free stretch around i..j. The berth with the SMALLEST gap is chosen
 * (best fit), which keeps long free stretches for long journeys. */
long bits_free_gap(Bits *b, long i, long j)
{
    while (i > 0 && !get_bit(b, i - 1)) i--;
    while (j < b->size - 1 && !get_bit(b, j + 1)) j++;
    return j - i + 1;
}

Bits *bits_copy(Bits *b)
{
    Bits *c = bits_new(b->size);
    for (long k = 0; k < b->nwords; k++) c->words[k] = b->words[k];
    return c;
}

/* "0001110" */
Item bits_string(Bits *b)
{
    char *s = rf_alloc(b->size + 1);        /* + 1 for the '\0' at the end */
    for (long i = 0; i < b->size; i++) s[i] = '0' + get_bit(b, i);
    Item out = item_str(s);
    free(s);
    return out;
}

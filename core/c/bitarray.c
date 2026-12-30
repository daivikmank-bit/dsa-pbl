/* bitarray.c - fixed-size array of bits packed into 64-bit words.
 * get O(1); range operations O(n / 64): one mask per word touched. */
#include "rf.h"

/* HOW IT WORKS
 * One bit per route segment: 1 = berth sold on that segment, 0 = free.
 *   bit i lives in word i / 64, at position i % 64
 * A 64-bit word holds 64 segments, so one AND checks up to 64 of them at once. */
typedef struct { uint64_t *words; long size, nwords; } Bits;

Bits *bits_new(long size)
{
    if (size < 0) { fail(FAIL_VALUE, "size must be >= 0"); return NULL; }
    Bits *b = rf_alloc(sizeof *b);
    b->size = size;
    /* Round up: 65 bits need 2 words. */
    b->nwords = (size + 63) / 64;
    if (!b->nwords) b->nwords = 1;
    b->words = rf_alloc(b->nwords * sizeof *b->words);
    return b;
}

void bits_free(Bits *b)
{
    if (!b) return;
    free(b->words);
    free(b);
}

/* C does not check array bounds for us, so do it here. */
static int check(Bits *b, long i)
{
    if (i < 0 || i >= b->size) return fail(FAIL_INDEX, "bit %ld outside 0..%ld", i, b->size - 1);
    return 0;
}

static int check_range(Bits *b, long i, long j)
{
    if (i > j) return fail(FAIL_VALUE, "empty range %ld..%ld", i, j);
    return check(b, i) < 0 || check(b, j) < 0 ? -1 : 0;
}

/* the bits of word w that belong to i..j
 *
 * Example with i = 2, j = 4:  ...00011100
 *   ~0ULL >> (63 - (hi - lo))  gives hi - lo + 1 ones on the right:  ...00000111
 *   << lo                      moves them into place:                ...00011100
 * The first and last word are partly covered; words in between get all 64 ones. */
static uint64_t mask_of(long w, long i, long j)
{
    long lo = w == i / 64 ? i % 64 : 0;
    long hi = w == j / 64 ? j % 64 : 63;
    return (~0ULL >> (63 - (hi - lo))) << lo;
}

/* Shift the wanted bit to the right end, then keep only that bit. */
static int bit(Bits *b, long i) { return (b->words[i / 64] >> (i % 64)) & 1; }
int bits_get(Bits *b, long i) { return check(b, i) < 0 ? -1 : bit(b, i); }

/* Sell segments i..j: OR turns the masked bits on and leaves the others alone. */
int bits_set_range(Bits *b, long i, long j, Tracer t)
{
    if (check_range(b, i, j) < 0) return -1;
    for (long w = i / 64; w <= j / 64; w++) b->words[w] |= mask_of(w, i, j);
    STEP(t, "set_range", "{s:l,s:l}", "lo", i, "hi", j);
    return 0;
}

/* Free segments i..j: AND with the inverted mask turns only those bits off. */
int bits_clear_range(Bits *b, long i, long j, Tracer t)
{
    if (check_range(b, i, j) < 0) return -1;
    for (long w = i / 64; w <= j / 64; w++) b->words[w] &= ~mask_of(w, i, j);
    STEP(t, "clear_range", "{s:l,s:l}", "lo", i, "hi", j);
    return 0;
}

/* Is any segment of i..j already sold? If yes, the berth cannot be sold for this trip. */
int bits_any_in(Bits *b, long i, long j, Tracer t)
{
    if (check_range(b, i, j) < 0) return -1;
    int hit = 0;
    for (long w = i / 64; w <= j / 64 && !hit; w++) hit = (b->words[w] & mask_of(w, i, j)) != 0;
    STEP(t, "any_in", "{s:l,s:l,s:N}", "lo", i, "hi", j, "result", item_bool(hit));
    return hit;
}

/* All bits set means word AND mask gives back the whole mask. */
int bits_all_in(Bits *b, long i, long j)
{
    if (check_range(b, i, j) < 0) return -1;
    for (long w = i / 64; w <= j / 64; w++) {
        uint64_t m = mask_of(w, i, j);
        if ((b->words[w] & m) != m) return 0;
    }
    return 1;
}

long bits_count(Bits *b)
{
    long total = 0;
    for (long k = 0; k < b->nwords; k++)
        /* w & (w - 1) removes the lowest 1, so the loop runs once per set bit, not 64 times. */
        for (uint64_t w = b->words[k]; w; w &= w - 1) total++;   /* Kernighan: clear lowest set bit */
    return total;
}

/* length of the run of clear bits around i..j
 *
 * Best fit: the berth with the SMALLEST free gap around the trip is chosen, so long
 * free stretches stay available for long journeys. */
long bits_free_gap(Bits *b, long i, long j)
{
    long lo = i, hi = j;
    while (lo - 1 >= 0 && !bit(b, lo - 1)) lo--;
    while (hi + 1 < b->size && !bit(b, hi + 1)) hi++;
    return hi - lo + 1;
}

Bits *bits_copy(Bits *b)
{
    Bits *c = bits_new(b->size);
    for (long k = 0; k < b->nwords; k++) c->words[k] = b->words[k];
    return c;
}

Item bits_string(Bits *b)
{
    char *s = rf_alloc(b->size + 1);
    for (long i = 0; i < b->size; i++) s[i] = bit(b, i) ? '1' : '0';
    Item out = item_str(s);
    free(s);
    return out;
}

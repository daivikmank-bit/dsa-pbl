/* array2d.c - 2-D array (coaches x berths) in one flat row-major block.
 * index = coach * berths + berth, so get / set are O(1). */
#include "rf.h"

/* HOW IT WORKS (3 coaches x 4 berths, row-major)
 *   coach 0: cells[0..3]   coach 1: cells[4..7]   coach 2: cells[8..11]
 *   (coach 1, berth 2) -> 1 * 4 + 2 = cells[6]
 * One block of memory, so finding a cell is one multiplication and one addition. */
typedef struct {
    Item *cells;
    long coaches;
    long berths;
} Matrix;

Matrix *matrix_new(long coaches, long berths, Item fill)
{
    if (coaches <= 0 || berths <= 0) {
        fail(FAIL_VALUE, "dimensions must be positive");
        return NULL;
    }
    Matrix *m = rf_alloc(sizeof *m);
    m->coaches = coaches;
    m->berths = berths;
    m->cells = rf_alloc(coaches * berths * sizeof(Item));
    /* Every cell starts with the same value, and each cell holds it separately. */
    for (long i = 0; i < coaches * berths; i++) m->cells[i] = item_keep(fill);
    return m;
}

void matrix_free(Matrix *m)
{
    if (!m) return;
    for (long i = 0; i < m->coaches * m->berths; i++) item_drop(m->cells[i]);
    free(m->cells);
    free(m);
}

/* The row-major formula, after checking that the coach and berth exist. */
static long index_of(Matrix *m, long coach, long berth)
{
    if (coach < 0 || coach >= m->coaches || berth < 0 || berth >= m->berths)
        return fail(FAIL_INDEX, "(%ld, %ld) outside %ldx%ld", coach, berth, m->coaches, m->berths);
    return coach * m->berths + berth;
}

/* Keep the new value BEFORE dropping the old one: they may be the same object. */
static void put(Matrix *m, long i, Item value)
{
    Item old = m->cells[i];
    m->cells[i] = item_keep(value);
    item_drop(old);
}

/* O(1): no searching, only the index formula. */
Item matrix_get(Matrix *m, long coach, long berth, Tracer t)
{
    long i = index_of(m, coach, berth);
    if (i < 0) return NULL;
    STEP(t, "get", "{s:l,s:l,s:l}", "coach", coach, "berth", berth, "index", i);
    return item_keep(m->cells[i]);
}

int matrix_set(Matrix *m, long coach, long berth, Item value, Tracer t)
{
    long i = index_of(m, coach, berth);
    if (i < 0) return -1;
    STEP(t, "set", "{s:l,s:l,s:l}", "coach", coach, "berth", berth, "index", i);
    put(m, i, value);
    return 0;
}

/* A coach's berths sit next to each other, so a row is one straight run of cells. */
int matrix_row(Matrix *m, long coach, Item out, Tracer t)
{
    long start = index_of(m, coach, 0);
    if (start < 0) return -1;
    STEP(t, "row", "{s:l,s:l,s:l}", "coach", coach, "start", start, "end", start + m->berths - 1);
    for (long b = 0; b < m->berths; b++) list_add(out, m->cells[start + b]);
    return 0;
}

void matrix_fill(Matrix *m, Item value)
{
    for (long i = 0; i < m->coaches * m->berths; i++) put(m, i, value);
}

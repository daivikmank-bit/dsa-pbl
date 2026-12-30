/* array2d.c - 2-D array (coaches x berths) in one flat row-major block.
 * index = coach * berths + berth, so get / set are O(1). */
#include "rf.h"

typedef struct { Item *cells; long coaches, berths; } Matrix;

Matrix *matrix_new(long coaches, long berths, Item fill)
{
    if (coaches <= 0 || berths <= 0) { fail(FAIL_VALUE, "dimensions must be positive"); return NULL; }
    Matrix *m = rf_alloc(sizeof *m);
    m->coaches = coaches;
    m->berths = berths;
    m->cells = rf_alloc(coaches * berths * sizeof(Item));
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

static long index_of(Matrix *m, long coach, long berth)
{
    if (coach < 0 || coach >= m->coaches || berth < 0 || berth >= m->berths)
        return fail(FAIL_INDEX, "(%ld, %ld) outside %ldx%ld", coach, berth, m->coaches, m->berths);
    return coach * m->berths + berth;
}

static void put(Matrix *m, long i, Item value)
{
    Item old = m->cells[i];
    m->cells[i] = item_keep(value);
    item_drop(old);
}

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

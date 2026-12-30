/* stack.c - array-backed LIFO with doubling growth.
 * push O(1) amortised, pop / peek O(1). */
#include "rf.h"

Stack *stack_new(long capacity)
{
    Stack *s = rf_alloc(sizeof *s);
    s->cap = capacity > 1 ? capacity : 1;
    s->data = rf_alloc(s->cap * sizeof(void *));
    return s;
}

static void grow(Stack *s)
{
    void **bigger = rf_alloc(2 * s->cap * sizeof(void *));
    for (long i = 0; i < s->top; i++) bigger[i] = s->data[i];
    free(s->data);
    s->data = bigger;
    s->cap *= 2;
}

void stack_put(Stack *s, void *x)
{
    if (s->top == s->cap) grow(s);
    s->data[s->top++] = x;
}

void *stack_take(Stack *s) { return s->top ? s->data[--s->top] : NULL; }

void stack_free_raw(Stack *s)
{
    if (!s) return;
    free(s->data);
    free(s);
}

/* the Stack class: holds Items and reports its steps ------------------------------ */
static Item shown(Item label, Item x)
{
    Item l = item_apply(label, x), p = item_plain(l);
    item_drop(l);
    return p;
}

void stack_push(Stack *s, Item x, Item label, Tracer t)
{
    if (s->top == s->cap) {
        grow(s);
        STEP(t, "grow", "{s:l}", "capacity", s->cap);
    }
    s->data[s->top++] = item_keep(x);
    STEP(t, "push", "{s:l,s:N}", "index", s->top - 1, "value", shown(label, x));
}

Item stack_pop(Stack *s, Item label, Tracer t)
{
    if (!s->top) { fail(FAIL_STACK_EMPTY, "pop from empty stack"); return NULL; }
    Item x = stack_take(s);
    STEP(t, "pop", "{s:l,s:N}", "index", s->top, "value", shown(label, x));
    return x;
}

Item stack_peek(Stack *s)
{
    if (!s->top) { fail(FAIL_STACK_EMPTY, "peek at empty stack"); return NULL; }
    return item_keep(s->data[s->top - 1]);
}

void stack_clear(Stack *s) { while (s->top) item_drop(stack_take(s)); }
long stack_len(Stack *s) { return s->top; }
long stack_capacity(Stack *s) { return s->cap; }
void stack_items(Stack *s, Item out) { for (long i = 0; i < s->top; i++) list_add(out, s->data[i]); }

void stack_free(Stack *s)
{
    if (!s) return;
    stack_clear(s);
    stack_free_raw(s);
}

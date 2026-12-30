/* stack.c - array-backed LIFO with doubling growth.
 * push O(1) amortised, pop / peek O(1). */
#include "rf.h"

/* HOW IT WORKS
 *   data -> [ a | b | c |   |   ]     top = 3 (number of items), cap = 5 (room)
 *                         ^ the next push goes here
 * top is both the count and the index of the next free slot. */
Stack *stack_new(long capacity)
{
    Stack *s = rf_alloc(sizeof *s);
    s->cap = capacity;
    if (s->cap < 1) s->cap = 1;
    s->data = rf_alloc(s->cap * sizeof(void *));
    return s;
}

/* Array is full: make one twice as big and copy everything over.
 * Doubling makes a copy rare: n pushes copy fewer than 2n items in total, so one
 * push is O(1) on average ("amortised"), even though a single grow is O(n). */
static void grow(Stack *s)
{
    void **bigger = rf_alloc(2 * s->cap * sizeof(void *));
    for (long i = 0; i < s->top; i++) bigger[i] = s->data[i];
    /* The old array is no longer needed; without this line it would leak. */
    free(s->data);
    s->data = bigger;
    s->cap *= 2;
}

/* Plain push and pop. Other structures use these for their own work, e.g. tree
 * traversals keep nodes here. They store the pointer only: no tracing. */
void stack_put(Stack *s, void *x)
{
    if (s->top == s->cap) grow(s);
    s->data[s->top] = x;
    s->top++;
}

void *stack_take(Stack *s)
{
    if (s->top == 0) return NULL;
    s->top--;
    return s->data[s->top];
}

void stack_free_raw(Stack *s)
{
    if (!s) return;
    free(s->data);
    free(s);
}

/* the Stack class: holds Items and reports its steps ------------------------------ */
/* The value as the UI should show it: apply the label function, then make it printable. */
static Item shown(Item label, Item x)
{
    Item named = item_apply(label, x);
    Item printable = item_plain(named);
    item_drop(named);
    return printable;
}

/* Lab push: item_keep() tells Python "I am holding this object, do not delete it". */
void stack_push(Stack *s, Item x, Item label, Tracer t)
{
    if (s->top == s->cap) {
        grow(s);
        STEP(t, "grow", "{s:l}", "capacity", s->cap);
    }
    s->data[s->top] = item_keep(x);
    s->top++;
    STEP(t, "push", "{s:l,s:N}", "index", s->top - 1, "value", shown(label, x));
}

/* Lab pop: underflow check first, then take the top item. There is no item_drop():
 * our hold on the object is handed to the caller together with the object. */
Item stack_pop(Stack *s, Item label, Tracer t)
{
    if (s->top == 0) {
        fail(FAIL_STACK_EMPTY, "pop from empty stack");
        return NULL;
    }
    Item x = stack_take(s);
    STEP(t, "pop", "{s:l,s:N}", "index", s->top, "value", shown(label, x));
    return x;
}

/* Look at the top without removing it. Both the stack and the caller now hold it, so keep once more. */
Item stack_peek(Stack *s)
{
    if (s->top == 0) {
        fail(FAIL_STACK_EMPTY, "peek at empty stack");
        return NULL;
    }
    return item_keep(s->data[s->top - 1]);
}

void stack_clear(Stack *s)
{
    while (s->top > 0) item_drop(stack_take(s));
}

long stack_len(Stack *s) { return s->top; }
long stack_capacity(Stack *s) { return s->cap; }

/* bottom to top */
void stack_items(Stack *s, Item out)
{
    for (long i = 0; i < s->top; i++) list_add(out, s->data[i]);
}

/* Called when the Python Stack object is deleted: release the items, then the memory. */
void stack_free(Stack *s)
{
    if (!s) return;
    stack_clear(s);
    stack_free_raw(s);
}

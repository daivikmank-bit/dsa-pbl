/* queue.c - queue using a circular linked list (Lab 5).
 *
 * Only the tail is stored: tail->next is the head.
 *     enqueue: link the new node after the tail, then move the tail to it
 *     dequeue: unlink tail->next
 * Both O(1); searching or removing in the middle is O(n). */
#include "rf.h"

Queue *queue_new(long capacity, Item key)
{
    Queue *q = rf_alloc(sizeof *q);
    q->capacity = capacity;
    q->key = key;              /* borrowed: the wrapper keeps it alive */
    return q;
}

void queue_link(Queue *q, void *x)
{
    QNode *n = rf_alloc(sizeof *n);
    n->value = x;
    if (!q->tail) {
        n->next = n;                      /* one node: points at itself */
    } else {
        n->next = q->tail->next;          /* new node -> head */
        q->tail->next = n;                /* old tail -> new node */
    }
    q->tail = n;
    q->size++;
}

/* unlink cur, the node after prev */
static void *unlink_after(Queue *q, QNode *prev, QNode *cur)
{
    void *x = cur->value;
    if (cur == prev) {
        q->tail = NULL;                   /* it was the only node */
    } else {
        prev->next = cur->next;
        if (cur == q->tail) q->tail = prev;
    }
    q->size--;
    free(cur);
    return x;
}

void *queue_unlink(Queue *q) { return q->tail ? unlink_after(q, q->tail, q->tail->next) : NULL; }

void queue_free_raw(Queue *q)
{
    if (!q) return;
    while (q->tail) queue_unlink(q);
    free(q);
}

void queue_free(Queue *q)
{
    if (!q) return;
    while (q->tail) item_drop(queue_unlink(q));
    free(q);
}

int queue_is_full(Queue *q) { return q->capacity && q->size >= q->capacity; }
long queue_len(Queue *q) { return q->size; }

long queue_enqueue(Queue *q, Item x, Tracer t)
{
    if (queue_is_full(q)) {
        STEP(t, "reject_full", "{s:N}", "value", item_label(q->key, x));
        return fail(FAIL_QUEUE_FULL, "queue is full");
    }
    queue_link(q, item_keep(x));
    STEP(t, "enqueue", "{s:N,s:l}", "value", item_label(q->key, x), "position", q->size - 1);
    return q->size - 1;
}

int queue_try_enqueue(Queue *q, Item x, Tracer t)
{
    if (queue_is_full(q)) {
        STEP(t, "reject_full", "{s:N}", "value", item_label(q->key, x));
        return 0;
    }
    queue_enqueue(q, x, t);
    return 1;
}

Item queue_dequeue(Queue *q, Tracer t)
{
    if (!q->tail) { fail(FAIL_QUEUE_EMPTY, "dequeue from empty queue"); return NULL; }
    Item x = queue_unlink(q);
    STEP(t, "dequeue", "{s:N}", "value", item_label(q->key, x));
    return x;
}

Item queue_peek(Queue *q, int back)
{
    if (!q->tail) { fail(FAIL_QUEUE_EMPTY, "peek at empty queue"); return NULL; }
    return item_keep(back ? q->tail->value : q->tail->next->value);
}

/* does key(x) equal wanted? */
static int key_is(Item key, Item x, Item wanted)
{
    Item k = item_apply(key, x);
    if (!k) return -1;
    int eq = item_equal(k, wanted);
    item_drop(k);
    return eq;
}

/* Remove the first match: key(value) == wanted, or pred(value) when pred is given. */
Item queue_remove(Queue *q, Item wanted, Item pred, Tracer t)
{
    QNode *prev = q->tail, *cur = prev ? prev->next : NULL;
    for (long i = 0, n = q->size; i < n; i++) {
        COUNT(t, "visits");
        int hit = pred ? item_test(pred, cur->value) : key_is(q->key, cur->value, wanted);
        if (hit < 0) return NULL;
        if (hit) {
            Item x = unlink_after(q, prev, cur);
            STEP(t, "remove", "{s:N}", "value", item_label(q->key, x));
            return x;
        }
        prev = cur;
        cur = cur->next;
    }
    return item_text(NULL);               /* None */
}

long queue_position(Queue *q, Item wanted)
{
    QNode *cur = q->tail ? q->tail->next : NULL;
    for (long i = 0; i < q->size; i++, cur = cur->next) {
        int hit = key_is(q->key, cur->value, wanted);
        if (hit < 0) return -1;
        if (hit) return i;
    }
    return -1;
}

void queue_front(Queue *q, long k, Item out)
{
    QNode *cur = q->tail ? q->tail->next : NULL;
    for (long i = 0; i < q->size && i < k; i++, cur = cur->next) list_add(out, cur->value);
}

/* node access, for looking at the links */
QNode *queue_tail(Queue *q) { return q->tail; }
QNode *qnode_next(QNode *n) { return n->next; }
Item qnode_value(QNode *n) { return item_keep(n->value); }

/* Sliding window rate limiter: times up to `cutoff` leave at the head, t joins at the
 * tail. Each time enters and leaves once, so O(1) amortised. */
int limiter_allow(Queue *q, Item cutoff, Item now, Tracer t)
{
    while (q->tail) {
        int later = item_less(cutoff, q->tail->next->value);
        if (later < 0) return -1;
        if (later) break;
        item_drop(queue_dequeue(q, t));
    }
    return queue_try_enqueue(q, now, t);
}

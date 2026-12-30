/* queue.c - queue using a circular linked list (Lab 5).
 *
 * Only the tail is stored: tail->next is the head.
 *     enqueue: link the new node after the tail, then move the tail to it
 *     dequeue: unlink tail->next
 * Both O(1); searching or removing in the middle is O(n). */
#include "rf.h"

/* HOW IT WORKS
 *      tail --------------------+
 *                               v
 *      [a] -> [b] -> [c] -> [d]        head = tail->next = a
 *       ^-------------------+
 * Why keep only the tail? From the tail we reach the head in one step, so both
 * ends are O(1) with a single pointer. With only a head, enqueue would be O(n). */
Queue *queue_new(long capacity, Item key)
{
    Queue *q = rf_alloc(sizeof *q);
    q->capacity = capacity;
    q->key = key;              /* borrowed: the wrapper keeps it alive */
    return q;
}

/* Enqueue at the back. Order matters: point the new node at the head BEFORE changing tail->next. */
void queue_link(Queue *q, void *x)
{
    QNode *n = rf_alloc(sizeof *n);
    n->value = x;
    if (q->tail == NULL) {
        n->next = n;                      /* one node: points at itself */
    } else {
        n->next = q->tail->next;          /* new node -> head */
        q->tail->next = n;                /* old tail -> new node */
    }
    q->tail = n;
    q->size++;
}

/* unlink cur, the node after prev
 *
 * Shared by dequeue and remove. A singly linked node cannot see the one before it,
 * so the caller passes prev as well. Three cases:
 *   1. only node      -> the queue becomes empty (tail = NULL)
 *   2. cur is tail    -> bypass it and move tail back to prev
 *   3. anywhere else  -> just bypass it */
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

/* Dequeue = remove the node after the tail, which is the head. */
void *queue_unlink(Queue *q)
{
    if (q->tail == NULL) return NULL;
    return unlink_after(q, q->tail, q->tail->next);
}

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

int queue_is_full(Queue *q)
{
    if (q->capacity == 0) return 0;         /* no limit */
    return q->size >= q->capacity;
}

long queue_len(Queue *q) { return q->size; }

/* Lab enqueue: overflow check, link the node, return the 0-based place in line. */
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

/* Same, but returns 0 when full instead of an error (used by the rate limiter). */
int queue_try_enqueue(Queue *q, Item x, Tracer t)
{
    if (queue_is_full(q)) {
        STEP(t, "reject_full", "{s:N}", "value", item_label(q->key, x));
        return 0;
    }
    queue_enqueue(q, x, t);
    return 1;
}

/* Lab dequeue: underflow check, then unlink the head. First in, first out. */
Item queue_dequeue(Queue *q, Tracer t)
{
    if (q->tail == NULL) {
        fail(FAIL_QUEUE_EMPTY, "dequeue from empty queue");
        return NULL;
    }
    Item x = queue_unlink(q);
    STEP(t, "dequeue", "{s:N}", "value", item_label(q->key, x));
    return x;
}

Item queue_peek(Queue *q, int back)
{
    if (q->tail == NULL) {
        fail(FAIL_QUEUE_EMPTY, "peek at empty queue");
        return NULL;
    }
    if (back) return item_keep(q->tail->value);
    return item_keep(q->tail->next->value);         /* the head */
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
    /* Start at the head with prev = tail, so removing the head needs no special case. */
    if (q->tail == NULL) return item_text(NULL);     /* None */
    QNode *prev = q->tail;
    QNode *cur = q->tail->next;
    long n = q->size;
    for (long i = 0; i < n; i++) {
        COUNT(t, "visits");
        int hit;
        if (pred != NULL) hit = item_test(pred, cur->value);
        else hit = key_is(q->key, cur->value, wanted);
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

/* "What is my waitlist number?" Walk from the head and count. O(n). */
long queue_position(Queue *q, Item wanted)
{
    if (q->tail == NULL) return -1;
    QNode *cur = q->tail->next;
    for (long i = 0; i < q->size; i++) {
        int hit = key_is(q->key, cur->value, wanted);
        if (hit < 0) return -1;
        if (hit) return i;
        cur = cur->next;
    }
    return -1;
}

void queue_front(Queue *q, long k, Item out)
{
    if (q->tail == NULL) return;
    QNode *cur = q->tail->next;
    /* Count nodes instead of testing for NULL: a circular list has no NULL at its end. */
    for (long i = 0; i < q->size && i < k; i++) {
        list_add(out, cur->value);
        cur = cur->next;
    }
}

/* node access, for looking at the links */
QNode *queue_tail(Queue *q) { return q->tail; }
QNode *qnode_next(QNode *n) { return n->next; }
Item qnode_value(QNode *n) { return item_keep(n->value); }

/* Sliding window rate limiter: times up to `cutoff` leave at the head, t joins at the
 * tail. Each time enters and leaves once, so O(1) amortised.
 *
 * Example: limit 3 per 1000 ms, queue holds [100, 400, 900], new request at 1200.
 * cutoff = 1200 - 1000 = 200, so 100 leaves, 1200 joins: allowed. If three recent
 * times were still inside the window the queue would be full: rejected. */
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

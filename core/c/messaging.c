/* messaging.c - passenger messaging system (Lab 3).
 *
 *   send() -> outbox queue -> deliver() -> the recipient's own inbox queue
 *
 * inbox[] is an array of queues. A hash table maps a PNR to its place in that array.
 * A full inbox drops its oldest message. send O(1), deliver O(1) per message. */
#include "rf.h"

typedef struct {
    Queue *outbox;
    Queue **inbox;          /* one queue per recipient */
    long count, cap;        /* inboxes in use, room in the array */
    Hash *index;            /* PNR -> position in inbox[] */
    long limit;             /* most messages one inbox keeps */
    Item label;             /* names a message for the picture */
} Post;

Post *post_new(long inbox_limit, Item label)
{
    Post *p = rf_alloc(sizeof(Post));
    p->outbox = queue_new(0, label);
    p->cap = 8;
    p->inbox = rf_alloc(p->cap * sizeof(Queue *));
    p->index = hash_new(8, 0);
    p->limit = inbox_limit;
    p->label = label;
    return p;
}

void post_free(Post *p)
{
    if (p == NULL) return;
    for (long i = 0; i < p->count; i++) queue_free(p->inbox[i]);
    free(p->inbox);
    hash_free(p->index);
    queue_free(p->outbox);
    free(p);
}

/* A recipient's inbox, or NULL if they never got a message. */
Queue *post_inbox(Post *p, Item to)
{
    Item none = item_int(-1);
    Item found = hash_get(p->index, to, none, NULL);
    item_drop(none);
    if (found == NULL) return NULL;
    long i = (long)item_as_int(found);
    item_drop(found);
    if (i < 0) return NULL;
    return p->inbox[i];
}

/* First message for this recipient: make an inbox. */
static Queue *open_inbox(Post *p, Item to)
{
    if (p->count == p->cap) {               /* array full: double it */
        Queue **bigger = rf_alloc(2 * p->cap * sizeof(Queue *));
        for (long i = 0; i < p->count; i++) bigger[i] = p->inbox[i];
        free(p->inbox);
        p->inbox = bigger;
        p->cap *= 2;
    }
    Queue *box = queue_new(p->limit, p->label);
    p->inbox[p->count] = box;
    Item position = item_int(p->count);
    hash_put(p->index, to, position, NULL);
    item_drop(position);
    p->count++;
    return box;
}

/* Only queues the message; deliver() moves it on. */
void post_send(Post *p, Item msg) { queue_enqueue(p->outbox, msg, NULL); }

/* Move every waiting message to its recipient's inbox, oldest first. */
int post_deliver(Post *p, Item delivered, Tracer t)
{
    while (p->outbox->size > 0) {
        Item msg = queue_dequeue(p->outbox, NULL);
        Item to = item_field(msg, "to");
        if (to == NULL) {
            item_drop(msg);
            return -1;
        }
        Queue *box = post_inbox(p, to);
        if (box == NULL) box = open_inbox(p, to);
        if (queue_is_full(box)) {           /* make room: the oldest is at the head */
            Item old = queue_dequeue(box, NULL);
            STEP(t, "drop_oldest", "{s:N,s:O}", "id", item_field(old, "id"), "to", to);
            item_drop(old);
        }
        queue_enqueue(box, msg, NULL);
        STEP(t, "deliver", "{s:N,s:O}", "id", item_field(msg, "id"), "to", to);
        list_add(delivered, msg);
        item_drop(to);
        item_drop(msg);
    }
    return 0;
}

Queue *post_outbox(Post *p) { return p->outbox; }
long post_recipients(Post *p) { return p->count; }

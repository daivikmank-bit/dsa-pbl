/* messaging.c - passenger messaging system (Lab 3).
 *
 * outbox:  a queue of messages waiting to go out, in send order
 * inboxes: hash table recipient -> bounded queue; when it is full the oldest
 *          message is dequeued to make room
 * send O(1); deliver O(1) average per message. */
#include "rf.h"

/* HOW IT WORKS
 *   send() -> outbox queue -> deliver() -> hash table[PNR] -> that PNR's inbox queue
 * It is built from two other lab structures: queue.c and hash_table.c. */
typedef struct { Queue *outbox; Hash *inboxes; long limit; Item label; } Post;

Post *post_new(long inbox_limit, Item label)
{
    Post *p = rf_alloc(sizeof *p);
    p->limit = inbox_limit;
    p->label = label;                  /* borrowed */
    p->outbox = queue_new(0, label);
    p->inboxes = hash_new(8, 0);
    return p;
}

/* the table stores each inbox's address as a whole number
 * Turn the stored number back into a pointer. */
static Queue *as_queue(Item address) { return (Queue *)(intptr_t)item_as_int(address); }

void post_free(Post *p)
{
    if (!p) return;
    for (long i = 0; i < p->inboxes->cap; i++)
        if (p->inboxes->slots[i].value) queue_free(as_queue(p->inboxes->slots[i].value));
    hash_free(p->inboxes);
    queue_free(p->outbox);
    free(p);
}

/* a recipient's inbox, or NULL */
Queue *post_inbox(Post *p, Item to)
{
    Item none = item_int(0), address = hash_get(p->inboxes, to, none, NULL);
    Queue *box = address ? as_queue(address) : NULL;
    item_drop(address);
    item_drop(none);
    return box;
}

/* First message for this PNR: create its inbox and remember it in the table. */
static Queue *open_inbox(Post *p, Item to)
{
    Queue *box = queue_new(p->limit, p->label);
    Item address = item_int((intptr_t)box);
    int bad = hash_put(p->inboxes, to, address, NULL);
    item_drop(address);
    if (bad) { queue_free(box); return NULL; }
    return box;
}

/* Only queues the message; nothing reaches an inbox until deliver(). */
void post_send(Post *p, Item msg) { queue_enqueue(p->outbox, msg, NULL); }

/* move every waiting message to its recipient's inbox, oldest first */
int post_deliver(Post *p, Item delivered, Tracer t)
{
    while (p->outbox->size) {
        Item msg = queue_dequeue(p->outbox, NULL), to = item_field(msg, "to");
        Queue *box = to ? post_inbox(p, to) : NULL;
        if (to && !box && !failed()) box = open_inbox(p, to);
        if (!box) { item_drop(to); item_drop(msg); return -1; }
        if (queue_is_full(box)) {
            /* Inbox full: the oldest message is at the head, so one dequeue makes room. */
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
long post_recipients(Post *p) { return p->inboxes->size; }

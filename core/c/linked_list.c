/* linked_list.c - doubly linked list of a train's stops.
 * append / insert_after / remove O(1); find / index_of / slice O(n).
 *
 * Callers may still hold a node they removed, so removed nodes are parked on a
 * second chain and freed together with the list. */
#include "rf.h"

/* HOW IT WORKS
 *   head                       tail
 *   [NDLS] <-> [BPL] <-> [PUNE] <-> [SBC]
 * Every node knows both neighbours, so a node can be removed or inserted after in
 * O(1) once we have it. linked = 1 while the node is in the list. */
typedef struct RNode {
    Item value;
    long id;
    int linked;
    struct RNode *prev;
    struct RNode *next;
} RNode;

typedef struct {
    RNode *head;
    RNode *tail;
    RNode *removed;
    long size;
    long next_id;
    Item key;               /* function that gives a stop's station code */
} RouteList;

RouteList *route_new(Item key)
{
    RouteList *r = rf_alloc(sizeof *r);
    r->key = key;              /* borrowed */
    return r;
}

static void free_chain(RNode *n)
{
    while (n) {
        RNode *next = n->next;
        item_drop(n->value);
        free(n);
        n = next;
    }
}

void route_free(RouteList *r)
{
    if (!r) return;
    free_chain(r->head);
    free_chain(r->removed);
    free(r);
}

/* A node that is not joined to its neighbours yet. */
static RNode *new_node(RouteList *r, Item value)
{
    RNode *n = rf_alloc(sizeof *n);
    n->value = item_keep(value);
    n->id = r->next_id++;
    n->linked = 1;
    r->size++;
    return n;
}

/* Add at the end. The tail pointer makes this O(1): no walk from the head. */
RNode *route_append(RouteList *r, Item value, Tracer t)
{
    RNode *n = new_node(r, value);
    n->prev = r->tail;
    /* If the list was empty (no tail), the new node is also the head. */
    if (r->tail) r->tail->next = n;
    else r->head = n;
    r->tail = n;
    STEP(t, "append", "{s:l,s:N}", "node", n->id, "value", item_label(r->key, value));
    return n;
}

/* Before:  node <-> after          After:  node <-> n <-> after
 * Four links change: two inside n, then one in each neighbour. */
RNode *route_insert_after(RouteList *r, RNode *node, Item value, Tracer t)
{
    if (node == NULL || !node->linked) {
        fail(FAIL_VALUE, "node is not in the list");
        return NULL;
    }
    if (node == r->tail) return route_append(r, value, t);
    RNode *n = new_node(r, value);
    n->prev = node;
    n->next = node->next;
    node->next->prev = n;
    node->next = n;
    STEP(t, "insert_after", "{s:l,s:l,s:N}", "after", node->id, "node", n->id,
         "value", item_label(r->key, value));
    return n;
}

/* Make the two neighbours point past n. If a neighbour is missing, n was the head
 * or the tail, so that pointer moves instead. */
Item route_remove(RouteList *r, RNode *n, Tracer t)
{
    if (n == NULL || !n->linked) {
        fail(FAIL_VALUE, "node is not in the list");
        return NULL;
    }
    if (n->prev) n->prev->next = n->next;
    else r->head = n->next;
    if (n->next) n->next->prev = n->prev;
    else r->tail = n->prev;
    /* Park it on the removed chain (see the top of the file): freed later, not now. */
    n->linked = 0;
    n->prev = NULL;
    n->next = r->removed;
    r->removed = n;
    r->size--;
    STEP(t, "remove", "{s:l}", "node", n->id);
    return item_keep(n->value);
}

/* Does this stop have the wanted station code? */
static int key_is(RouteList *r, RNode *n, Item wanted)
{
    Item k = item_apply(r->key, n->value);
    if (!k) return -1;
    int eq = item_equal(k, wanted);
    item_drop(k);
    return eq;
}

/* Linear search from the head: O(n). */
RNode *route_find(RouteList *r, Item wanted, Tracer t)
{
    long visits = 0;
    for (RNode *cur = r->head; cur; cur = cur->next) {
        visits++;
        COUNT(t, "visits");
        int hit = key_is(r, cur, wanted);
        if (hit < 0) return NULL;
        if (hit) {
            STEP(t, "find", "{s:l,s:N,s:l}", "node", cur->id, "found", item_bool(1), "visits", visits);
            return cur;
        }
    }
    STEP(t, "find", "{s:N,s:l}", "found", item_bool(0), "visits", visits);
    return NULL;
}

long route_index_of(RouteList *r, Item wanted)
{
    long i = 0;
    for (RNode *cur = r->head; cur != NULL; cur = cur->next) {
        int hit = key_is(r, cur, wanted);
        if (hit < 0) return -1;
        if (hit) return i;
        i++;
    }
    return -1;
}

/* values from from_key to to_key, inclusive; 0 if either is missing or the order is wrong
 * Find the first station, then collect stops until the second. Reaching the end means wrong direction. */
int route_slice(RouteList *r, Item from_key, Item to_key, Item out, Tracer t)
{
    RNode *start = route_find(r, from_key, t);
    for (RNode *cur = start; cur; cur = cur->next) {
        list_add(out, cur->value);
        int hit = key_is(r, cur, to_key);
        if (hit < 0) return -1;
        if (hit) {
            STEP(t, "slice", "{s:l,s:l,s:l}", "start", start->id, "end", cur->id, "length", list_len(out));
            return 1;
        }
    }
    return 0;
}

/* The prev pointers let us walk either way. */
void route_values(RouteList *r, int backwards, Item out)
{
    if (backwards) {
        for (RNode *cur = r->tail; cur != NULL; cur = cur->prev) list_add(out, cur->value);
    } else {
        for (RNode *cur = r->head; cur != NULL; cur = cur->next) list_add(out, cur->value);
    }
}

void route_labels(RouteList *r, Item out)
{
    for (RNode *cur = r->head; cur; cur = cur->next)
        list_emit(out, "{s:l,s:N}", "id", cur->id, "label", item_label(r->key, cur->value));
}

long route_len(RouteList *r) { return r->size; }
RNode *route_head(RouteList *r) { return r->head; }
RNode *route_tail(RouteList *r) { return r->tail; }
RNode *rnode_next(RNode *n)
{
    if (!n->linked) return NULL;            /* a removed node has no neighbours */
    return n->next;
}
RNode *rnode_prev(RNode *n) { return n->prev; }
long rnode_id(RNode *n) { return n->id; }
Item rnode_value(RNode *n) { return item_keep(n->value); }

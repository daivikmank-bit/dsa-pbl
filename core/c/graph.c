/* graph.c - adjacency lists, BFS and DFS (the station network).
 *
 * Vertices are numbered 0..V-1; a hash table maps station code -> number. Each
 * vertex keeps a linked list of outgoing edges. BFS and DFS are O(V + E). */
#include "rf.h"

typedef struct GEdge { long src, to; Item info; struct GEdge *next; } GEdge;
typedef struct { Item *keys, *data; GEdge **heads; long n, cap; Hash *index; } Graph;

Graph *graph_new(void)
{
    Graph *g = rf_alloc(sizeof *g);
    g->cap = 8;
    g->keys = rf_alloc(g->cap * sizeof(Item));
    g->data = rf_alloc(g->cap * sizeof(Item));
    g->heads = rf_alloc(g->cap * sizeof(GEdge *));
    g->index = hash_new(8, 0);
    return g;
}

void graph_free(Graph *g)
{
    if (!g) return;
    for (long v = 0; v < g->n; v++) {
        item_drop(g->keys[v]);
        item_drop(g->data[v]);
        while (g->heads[v]) {
            GEdge *e = g->heads[v];
            g->heads[v] = e->next;
            item_drop(e->info);
            free(e);
        }
    }
    hash_free(g->index);
    free(g->keys);
    free(g->data);
    free(g->heads);
    free(g);
}

static void *bigger(void *old, long n, long cap)
{
    void **a = old, **b = rf_alloc(cap * sizeof(void *));
    for (long i = 0; i < n; i++) b[i] = a[i];
    free(old);
    return b;
}

/* vertex number of key, -1 if it has none, -2 on error */
long graph_find(Graph *g, Item key)
{
    Item missing = item_int(-1), v = hash_get(g->index, key, missing, NULL);
    long out = v ? (long)item_as_int(v) : -2;
    item_drop(v);
    item_drop(missing);
    return out;
}

long graph_add_vertex(Graph *g, Item key, Item data)
{
    long v = graph_find(g, key);
    if (v != -1) return v;
    if (g->n == g->cap) {
        g->cap *= 2;
        g->keys = bigger(g->keys, g->n, g->cap);
        g->data = bigger(g->data, g->n, g->cap);
        g->heads = bigger(g->heads, g->n, g->cap);
    }
    v = g->n++;
    g->keys[v] = item_keep(key);
    g->data[v] = item_keep(data);
    Item number = item_int(v);
    hash_put(g->index, key, number, NULL);
    item_drop(number);
    return v;
}

/* one direction a -> b; info is the edge record handed back to callers */
void graph_link(Graph *g, long a, long b, Item info)
{
    GEdge *e = rf_alloc(sizeof *e);
    e->src = a;
    e->to = b;
    e->info = item_keep(info);
    e->next = g->heads[a];
    g->heads[a] = e;
}

static int check(Graph *g, long v)
{
    return v >= 0 && v < g->n ? 0 : fail(FAIL_INDEX, "vertex %ld outside 0..%ld", v, g->n - 1);
}

int graph_neighbours(Graph *g, long v, Item out)
{
    if (check(g, v) < 0) return -1;
    for (GEdge *e = g->heads[v]; e; e = e->next) list_add(out, e->info);
    return 0;
}

int graph_has_edge(Graph *g, long a, long b)
{
    for (GEdge *e = g->heads[a]; e; e = e->next)
        if (e->to == b) return 1;
    return 0;
}

/* every edge once: undirected edges are reported from the lower vertex */
void graph_edges(Graph *g, int directed, Item out)
{
    for (long v = 0; v < g->n; v++)
        for (GEdge *e = g->heads[v]; e; e = e->next)
            if (directed || e->src < e->to) list_add(out, e->info);
}

long graph_len(Graph *g) { return g->n; }
Item graph_key(Graph *g, long v) { return check(g, v) < 0 ? NULL : item_keep(g->keys[v]); }
Item graph_data(Graph *g, long v) { return check(g, v) < 0 ? NULL : item_keep(g->data[v]); }
void graph_keys(Graph *g, Item out) { for (long v = 0; v < g->n; v++) list_add(out, g->keys[v]); }

/* ---- BFS and DFS --------------------------------------------------------------- */

/* blocked: table whose keys are (from, to) pairs, or NULL */
static int is_blocked(Graph *g, GEdge *e, Hash *blocked)
{
    if (!blocked) return 0;
    Item pair = item_build("(OO)", g->keys[e->src], g->keys[e->to]);
    int hit = hash_contains(blocked, pair, NULL);
    item_drop(pair);
    return hit;
}

/* Fewest edges from src to dst. Fills path (keys) and edges (records); returns the
 * number of edges, or -1 if dst cannot be reached. */
long graph_bfs(Graph *g, long src, long dst, Hash *blocked, Item path, Item edges, Tracer t)
{
    long hops = -1;
    char *seen = rf_alloc(g->n);
    long *depth = rf_alloc(g->n * sizeof(long));
    GEdge **prev = rf_alloc(g->n * sizeof(GEdge *));     /* edge that discovered each vertex */
    Queue *q = queue_new(0, NULL);
    Item v = item_int(src);
    queue_enqueue(q, v, t);
    item_drop(v);
    seen[src] = 1;
    while (q->size) {
        v = queue_dequeue(q, t);
        long u = (long)item_as_int(v);
        item_drop(v);
        STEP(t, "visit", "{s:O,s:l}", "node", g->keys[u], "depth", depth[u]);
        if (u == dst) {
            hops = depth[u];
            /* walk back along prev, then read the edges off a stack in travel order */
            Stack *back = stack_new(hops + 1);
            for (long w = dst; w != src; w = prev[w]->src) stack_put(back, prev[w]);
            list_add(path, g->keys[src]);
            while (back->top) {
                GEdge *e = stack_take(back);
                list_add(edges, e->info);
                list_add(path, g->keys[e->to]);
            }
            stack_free_raw(back);
            STEP(t, "path", "{s:O}", "nodes", path);
            break;
        }
        for (GEdge *e = g->heads[u]; e; e = e->next) {
            if (seen[e->to] || is_blocked(g, e, blocked)) continue;
            seen[e->to] = 1;
            depth[e->to] = depth[u] + 1;
            prev[e->to] = e;
            v = item_int(e->to);
            queue_enqueue(q, v, t);
            item_drop(v);
            STEP(t, "discover", "{s:O,s:O}", "node", g->keys[e->to], "via", g->keys[u]);
        }
    }
    queue_free(q);
    free(seen);
    free(depth);
    free(prev);
    return hops;
}

static void visit(Graph *g, long u, long c, long depth, long *comp, Hash *blocked, Tracer t)
{
    comp[u] = c;
    STEP(t, "enter", "{s:O,s:l,s:l}", "node", g->keys[u], "component", c, "depth", depth);
    for (GEdge *e = g->heads[u]; e; e = e->next)
        if (comp[e->to] == -1 && !is_blocked(g, e, blocked)) visit(g, e->to, c, depth + 1, comp, blocked, t);
    STEP(t, "leave", "{s:O,s:l}", "node", g->keys[u], "depth", depth);
}

/* recursive DFS; writes each vertex's component number to out, returns how many there are */
long graph_components(Graph *g, Hash *blocked, Item out, Tracer t)
{
    long count = 0, *comp = rf_alloc(g->n * sizeof(long));
    for (long v = 0; v < g->n; v++) comp[v] = -1;
    for (long v = 0; v < g->n; v++)
        if (comp[v] == -1) visit(g, v, count++, 0, comp, blocked, t);
    for (long v = 0; v < g->n; v++) list_emit(out, "l", comp[v]);
    free(comp);
    return count;
}

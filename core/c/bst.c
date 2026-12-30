/* bst.c - binary search tree (Lab 10): the ordered index behind RailFix.
 * insert / search / delete / floor / ceiling O(h); range O(h + k). */
#include "rf.h"

typedef struct { BinNode *root; long size; } Bst;

Bst *bst_new(void) { return rf_alloc(sizeof(Bst)); }

static void free_node(BinNode *n, Item unused)
{
    (void)unused;
    item_drop(n->key);
    item_drop(n->value);
    free(n);
}

void bst_free(Bst *t)
{
    if (!t) return;
    bin_postorder(t->root, free_node, NULL);      /* children before their parent */
    free(t);
}

static BinNode *new_node(Item key, Item value)
{
    BinNode *n = rf_alloc(sizeof *n);
    n->key = item_keep(key);
    n->value = item_keep(value);
    return n;
}

#define VISIT(t, n) do { COUNT(t, "comparisons"); \
                         STEP(t, "visit", "{s:N}", "key", item_plain((n)->key)); } while (0)

int bst_insert(Bst *t, Item key, Item value, Tracer tr)
{
    BinNode **link = &t->root;                    /* the pointer the new node will hang from */
    long depth = 0;
    while (*link) {
        BinNode *cur = *link;
        VISIT(tr, cur);
        int eq = item_equal(key, cur->key);
        if (eq < 0) return -1;
        if (eq) {                                 /* overwrite */
            Item old = cur->value;
            cur->value = item_keep(value);
            item_drop(old);
            return 0;
        }
        int less = item_less(key, cur->key);
        if (less < 0) return -1;
        link = less ? &cur->left : &cur->right;
        depth++;
    }
    *link = new_node(key, value);
    t->size++;
    STEP(tr, "insert", "{s:N,s:l}", "key", item_plain(key), "depth", depth);
    return 0;
}

/* 1 = found (*out set), 0 = missing, -1 = error */
static int find(Bst *t, Item key, BinNode **out, Tracer tr)
{
    BinNode *cur = t->root;
    while (cur) {
        VISIT(tr, cur);
        int eq = item_equal(key, cur->key);
        if (eq < 0) return -1;
        if (eq) { *out = cur; return 1; }
        int less = item_less(key, cur->key);
        if (less < 0) return -1;
        cur = less ? cur->left : cur->right;
    }
    return 0;
}

Item bst_search(Bst *t, Item key, Item fallback, Tracer tr)
{
    BinNode *n = NULL;
    int hit = find(t, key, &n, tr);
    return hit < 0 ? NULL : item_keep(hit ? n->value : fallback);
}

int bst_contains(Bst *t, Item key, Tracer tr)
{
    BinNode *n;
    return find(t, key, &n, tr);
}

Item bst_delete(Bst *t, Item key, Tracer tr)
{
    BinNode **link = &t->root;
    while (*link) {
        int eq = item_equal((*link)->key, key);
        if (eq < 0) return NULL;
        if (eq) break;
        COUNT(tr, "comparisons");
        int less = item_less(key, (*link)->key);
        if (less < 0) return NULL;
        link = less ? &(*link)->left : &(*link)->right;
    }
    BinNode *n = *link;
    if (!n) { fail_key(key); return NULL; }
    Item value = n->value, old_key = n->key;
    if (n->left && n->right) {
        /* two children: move the in-order successor here, then unlink its node */
        link = &n->right;
        while ((*link)->left) link = &(*link)->left;
        BinNode *s = *link;
        n->key = s->key;
        n->value = s->value;
        n = s;
    }
    *link = n->left ? n->left : n->right;
    free(n);
    t->size--;
    STEP(tr, "delete", "{s:N}", "key", item_plain(key));
    item_drop(old_key);
    return value;
}

/* pairs with lo <= key <= hi, in order; subtrees outside are skipped */
int bst_range(Bst *t, Item lo, Item hi, Item out, Tracer tr)
{
    Stack *st = stack_new(32);
    BinNode *cur = t->root;
    int ok = 0;
    while (cur || st->top) {
        while (cur) {
            COUNT(tr, "comparisons");
            int below = item_less(cur->key, lo);
            if (below < 0) { ok = -1; goto done; }
            if (below) {                          /* everything on the left is smaller still */
                cur = cur->right;
            } else {
                stack_put(st, cur);
                cur = cur->left;
            }
        }
        if (!st->top) break;
        cur = stack_take(st);
        int above = item_less(hi, cur->key);
        if (above < 0) ok = -1;
        if (above) break;
        STEP(tr, "visit", "{s:N}", "key", item_plain(cur->key));
        list_emit(out, "(OO)", cur->key, cur->value);
        cur = cur->right;
    }
done:
    stack_free_raw(st);
    return ok;
}

static Item pair(BinNode *n) { return n ? item_build("(OO)", n->key, n->value) : item_text(NULL); }

Item bst_edge(Bst *t, int want_max)
{
    BinNode *cur = t->root;
    if (!cur) { fail(FAIL_KEY, want_max ? "max of empty BST" : "min of empty BST"); return NULL; }
    while (want_max ? cur->right : cur->left) cur = want_max ? cur->right : cur->left;
    return pair(cur);
}

/* floor: largest key <= key. ceiling (up = 1): smallest key >= key. None if there is none. */
Item bst_nearest(Bst *t, Item key, int up, Tracer tr)
{
    BinNode *cur = t->root, *best = NULL;
    while (cur) {
        VISIT(tr, cur);
        int eq = item_equal(cur->key, key);
        if (eq < 0) return NULL;
        if (eq) return pair(cur);
        int less = item_less(cur->key, key);
        if (less < 0) return NULL;
        if (less != up) best = cur;               /* on the wanted side: remember, look closer */
        cur = less ? cur->right : cur->left;
    }
    return pair(best);
}

/* Insert sorted keys middle first, then the middle of each half, level by level.
 * Gives height floor(log2 n) instead of a linked list. */
int bst_build_balanced(Bst *t, Item keys, Item values, Tracer tr)
{
    typedef struct { long lo, hi; } Span;
    Queue *q = queue_new(0, NULL);
    long n = list_len(keys);
    int ok = 0;
    if (n) {
        Span *all = rf_alloc(sizeof *all);
        all->hi = n - 1;
        queue_link(q, all);
    }
    while (q->size) {
        Span *s = queue_unlink(q);
        long mid = (s->lo + s->hi) / 2;
        if (ok == 0) ok = bst_insert(t, list_at(keys, mid), list_at(values, mid), tr);
        Span half[2] = {{s->lo, mid - 1}, {mid + 1, s->hi}};
        for (int k = 0; k < 2 && ok == 0; k++) {
            if (half[k].lo > half[k].hi) continue;
            Span *h = rf_alloc(sizeof *h);
            *h = half[k];
            queue_link(q, h);
        }
        free(s);
    }
    queue_free_raw(q);
    return ok;
}

static void emit_pair(BinNode *n, Item out) { list_emit(out, "(OO)", n->key, n->value); }

/* order: 0 = inorder, 1 = preorder, 2 = postorder, 3 = levelorder */
void bst_walk(Bst *t, int order, Item out)
{
    void (*walk[])(BinNode *, Visit, Item) = {bin_inorder, bin_preorder, bin_postorder, bin_levelorder};
    walk[order](t->root, emit_pair, out);
}

BinNode *bst_root(Bst *t) { return t->root; }
long bst_len(Bst *t) { return t->size; }

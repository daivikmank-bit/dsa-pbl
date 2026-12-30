/* bst.c - binary search tree (Lab 10): the ordered index behind RailFix.
 *
 *            50            left subtree  < node
 *         30    70         right subtree > node
 *       20  40    80
 *
 * Each comparison skips one whole side, so a search costs O(h), h = height:
 * about log n for a bushy tree, but n if the keys were inserted in sorted order. */
#include "rf.h"

typedef struct {
    BinNode *root;
    long size;
} Bst;

Bst *bst_new(void)
{
    return rf_alloc(sizeof(Bst));
}

void bst_free(Bst *t)
{
    if (t == NULL) return;
    bin_free(t->root);
    free(t);
}

/* Compare two keys like strcmp: -1 if a < b, 0 if equal, 1 if a > b.
 * ERROR if they cannot be compared (say, a number with a string). */
#define ERROR -2
static int compare(Item a, Item b)
{
    int equal = item_equal(a, b);
    if (equal < 0) return ERROR;
    if (equal) return 0;
    int less = item_less(a, b);
    if (less < 0) return ERROR;
    if (less) return -1;
    return 1;
}

static void trace_visit(BinNode *n, Tracer tr)
{
    COUNT(tr, "comparisons");
    STEP(tr, "visit", "{s:N}", "key", item_plain(n->key));
}

/* Walk down to the free place where the key belongs, remembering the parent. */
int bst_insert(Bst *t, Item key, Item value, Tracer tr)
{
    BinNode *parent = NULL;
    BinNode *cur = t->root;
    long depth = 0;
    int c = 0;
    while (cur != NULL) {
        trace_visit(cur, tr);
        c = compare(key, cur->key);
        if (c == ERROR) return -1;
        if (c == 0) {                       /* key already there: replace its value */
            Item old = cur->value;
            cur->value = item_keep(value);
            item_drop(old);
            return 0;
        }
        parent = cur;
        if (c < 0) cur = cur->left;
        else cur = cur->right;
        depth++;
    }
    BinNode *n = bin_new_node(NULL, key, value);
    if (parent == NULL) t->root = n;        /* the tree was empty */
    else if (c < 0) parent->left = n;
    else parent->right = n;
    t->size++;
    STEP(tr, "insert", "{s:N,s:l}", "key", item_plain(key), "depth", depth);
    return 0;
}

/* The node with this key, or NULL if it is missing. */
static BinNode *find(Bst *t, Item key, Tracer tr)
{
    BinNode *cur = t->root;
    while (cur != NULL) {
        trace_visit(cur, tr);
        int c = compare(key, cur->key);
        if (c == ERROR) return NULL;
        if (c == 0) return cur;
        if (c < 0) cur = cur->left;
        else cur = cur->right;
    }
    return NULL;
}

Item bst_search(Bst *t, Item key, Item fallback, Tracer tr)
{
    BinNode *n = find(t, key, tr);
    if (failed()) return NULL;
    if (n == NULL) return item_keep(fallback);
    return item_keep(n->value);
}

int bst_contains(Bst *t, Item key, Tracer tr)
{
    return find(t, key, tr) != NULL;
}

/* Delete has three cases:
 *   1. leaf:         the parent's pointer becomes NULL
 *   2. one child:    the parent's pointer goes to that child
 *   3. two children: copy the in-order successor (smallest key on the right side) into
 *                    this node, then delete the successor, which is case 1 or 2 */
Item bst_delete(Bst *t, Item key, Tracer tr)
{
    BinNode *parent = NULL;
    BinNode *cur = t->root;
    while (cur != NULL) {
        int c = compare(key, cur->key);
        if (c == ERROR) return NULL;
        if (c == 0) break;
        COUNT(tr, "comparisons");
        parent = cur;
        if (c < 0) cur = cur->left;
        else cur = cur->right;
    }
    if (cur == NULL) {
        fail_key(key);
        return NULL;
    }
    Item value = cur->value;                /* given back to the caller */
    Item old_key = cur->key;

    if (cur->left != NULL && cur->right != NULL) {          /* case 3 */
        BinNode *s = cur->right;            /* one step right, then left as far as possible */
        parent = cur;
        while (s->left != NULL) {
            parent = s;
            s = s->left;
        }
        cur->key = s->key;
        cur->value = s->value;
        cur = s;                            /* now remove the successor's node */
    }

    BinNode *child = cur->left;             /* cases 1 and 2: the only child, or NULL */
    if (child == NULL) child = cur->right;
    if (parent == NULL) t->root = child;
    else if (parent->left == cur) parent->left = child;
    else parent->right = child;
    free(cur);
    t->size--;

    STEP(tr, "delete", "{s:N}", "key", item_plain(key));
    item_drop(old_key);
    return value;
}

/* All pairs with lo <= key <= hi, in sorted order. An inorder walk that skips the left
 * side when it is too small and the right side when it is too big.
 * Returns 0 when a key above hi was reached (stop), 1 to go on, -1 on error. */
static int range(BinNode *n, Item lo, Item hi, Item out, Tracer tr)
{
    if (n == NULL) return 1;
    COUNT(tr, "comparisons");
    int too_small = item_less(n->key, lo);
    if (too_small < 0) return -1;
    if (too_small) return range(n->right, lo, hi, out, tr);

    int go_on = range(n->left, lo, hi, out, tr);
    if (go_on != 1) return go_on;
    int too_big = item_less(hi, n->key);
    if (too_big < 0) return -1;
    if (too_big) return 0;
    STEP(tr, "visit", "{s:N}", "key", item_plain(n->key));
    list_emit(out, "(OO)", n->key, n->value);
    return range(n->right, lo, hi, out, tr);
}

int bst_range(Bst *t, Item lo, Item hi, Item out, Tracer tr)
{
    if (range(t->root, lo, hi, out, tr) < 0) return -1;
    return 0;
}

/* (key, value) of a node, or None */
static Item pair(BinNode *n)
{
    if (n == NULL) return item_text(NULL);
    return item_build("(OO)", n->key, n->value);
}

/* Smallest key: keep going left. Largest key: keep going right. */
Item bst_edge(Bst *t, int want_max)
{
    BinNode *cur = t->root;
    if (cur == NULL) {
        if (want_max) fail(FAIL_KEY, "max of empty BST");
        else fail(FAIL_KEY, "min of empty BST");
        return NULL;
    }
    if (want_max) {
        while (cur->right != NULL) cur = cur->right;
    } else {
        while (cur->left != NULL) cur = cur->left;
    }
    return pair(cur);
}

/* up = 0, floor:   largest key <= key
 * up = 1, ceiling: smallest key >= key (first departure after 10:00) */
Item bst_nearest(Bst *t, Item key, int up, Tracer tr)
{
    BinNode *cur = t->root;
    BinNode *best = NULL;
    while (cur != NULL) {
        trace_visit(cur, tr);
        int c = compare(cur->key, key);
        if (c == ERROR) return NULL;
        if (c == 0) return pair(cur);
        if (c < 0) {                        /* this key is smaller: a floor candidate */
            if (!up) best = cur;
            cur = cur->right;
        } else {                            /* this key is bigger: a ceiling candidate */
            if (up) best = cur;
            cur = cur->left;
        }
    }
    return pair(best);
}

/* Insert sorted keys middle first, then do the same with each half.
 * 1..7 goes in as 4 2 1 3 6 5 7: height 2 instead of 6. */
static int build(Bst *t, Item keys, Item values, long lo, long hi, Tracer tr)
{
    if (lo > hi) return 0;
    long mid = (lo + hi) / 2;
    if (bst_insert(t, list_at(keys, mid), list_at(values, mid), tr) < 0) return -1;
    if (build(t, keys, values, lo, mid - 1, tr) < 0) return -1;
    return build(t, keys, values, mid + 1, hi, tr);
}

int bst_build_balanced(Bst *t, Item keys, Item values, Tracer tr)
{
    return build(t, keys, values, 0, list_len(keys) - 1, tr);
}

void bst_walk(Bst *t, int order, Item out) { bin_walk(t->root, order, out); }
BinNode *bst_root(Bst *t) { return t->root; }
long bst_len(Bst *t) { return t->size; }

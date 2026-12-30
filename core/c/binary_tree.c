/* binary_tree.c - zone -> division -> station hierarchy as a binary tree (Lab 9).
 *
 *   Railway view              Stored as
 *       IR                    IR
 *      /  \                   | left = first child
 *    CR    WR                 CR --right = next sibling--> WR
 *   /  \                      | left
 * Pune Mumbai                 Pune --right--> Mumbai
 *
 * A zone can have any number of divisions, yet each node needs only two pointers.
 * To visit all children of n: start at n->left, then keep following ->right. */
#include "rf.h"

typedef struct {
    BinNode *root;
    BinNode *removed;       /* removed nodes: Python may still hold them, so free them last */
    long size;
} Tree;

Tree *tree_new(Item root_id, Item root_label, Item no_data)
{
    Tree *t = rf_alloc(sizeof(Tree));
    t->root = bin_new_node(root_id, root_label, no_data);
    t->size = 1;
    return t;
}

void tree_free(Tree *t)
{
    if (t == NULL) return;
    bin_free(t->root);
    while (t->removed != NULL) {
        BinNode *next = t->removed->next_removed;
        bin_free(t->removed);
        t->removed = next;
    }
    free(t);
}

/* Preorder search: this node, then its children (left), then its siblings (right). */
static BinNode *find(BinNode *n, Item id, Tracer tr)
{
    if (n == NULL) return NULL;
    COUNT(tr, "visits");
    int equal = item_equal(n->id, id);
    if (equal < 0) return NULL;
    if (equal) return n;
    BinNode *hit = find(n->left, id, tr);
    if (hit != NULL || failed()) return hit;
    return find(n->right, id, tr);
}

BinNode *tree_find(Tree *t, Item id, Tracer tr) { return find(t->root, id, tr); }

/* Add a child after the parent's last child. */
BinNode *tree_add_child(Tree *t, BinNode *parent, Item id, Item label, Item data, Tracer tr)
{
    BinNode *n = bin_new_node(id, label, data);
    n->parent = parent;
    if (parent->left == NULL) {
        parent->left = n;                   /* first child */
    } else {
        BinNode *last = parent->left;
        while (last->right != NULL) last = last->right;
        last->right = n;                    /* next sibling of the last child */
    }
    t->size++;
    STEP(tr, "add_child", "{s:N,s:N}", "parent", item_text(parent->id), "node", item_text(id));
    return n;
}

/* The node itself plus everything below it. */
long tree_count(BinNode *n)
{
    long total = 1;
    for (BinNode *c = n->left; c != NULL; c = c->right) total += tree_count(c);
    return total;
}

/* Take a node and everything below it out of the tree. */
void tree_detach(Tree *t, BinNode *n)
{
    BinNode *parent = n->parent;
    if (parent->left == n) {
        parent->left = n->right;            /* it was the first child */
    } else {
        BinNode *before = parent->left;     /* find the sibling just before n */
        while (before->right != n) before = before->right;
        before->right = n->right;
    }
    n->right = NULL;
    n->parent = NULL;
    t->size -= tree_count(n);
    n->next_removed = t->removed;
    t->removed = n;
}

/* (depth, node) for a node and everything below it. The node goes to Python as an address. */
void tree_preorder(BinNode *n, long depth, Item out)
{
    list_emit(out, "(lL)", depth, (long long)(intptr_t)n);
    for (BinNode *c = n->left; c != NULL; c = c->right) tree_preorder(c, depth + 1, out);
}

/* The same, level by level. At the start of each round the queue holds exactly one level. */
void tree_levelorder(Tree *t, Item out)
{
    Queue *q = queue_new(0, NULL);
    long depth = 0;
    queue_link(q, t->root);
    while (q->size > 0) {
        long width = q->size;
        for (long i = 0; i < width; i++) {
            BinNode *n = queue_unlink(q);
            list_emit(out, "(lL)", depth, (long long)(intptr_t)n);
            for (BinNode *c = n->left; c != NULL; c = c->right) queue_link(q, c);
        }
        depth++;
    }
    queue_free_raw(q);
}

void tree_walk(Tree *t, int order, Item out) { bin_walk(t->root, order, out); }

/* reading a node from Python */
BinNode *tree_root(Tree *t) { return t->root; }
long tree_len(Tree *t) { return t->size; }
BinNode *tnode_parent(BinNode *n) { return n->parent; }
BinNode *tnode_left(BinNode *n) { return n->left; }
BinNode *tnode_right(BinNode *n) { return n->right; }
Item tnode_id(BinNode *n) { return item_keep(n->id); }
Item tnode_label(BinNode *n) { return item_keep(n->key); }
Item tnode_data(BinNode *n) { return item_keep(n->value); }

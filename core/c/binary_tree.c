/* binary_tree.c - zone -> division -> station hierarchy as a binary tree (Lab 9).
 *
 * Left-child / right-sibling rule: `left` is a node's first child, `right` its
 * next sibling, so two pointers are enough however many children a node has. */
#include "rf.h"

/* HOW IT WORKS
 *   Railway view              Stored as
 *       IR                    IR
 *      /  \                   | left = first child
 *    CR    WR                 CR --right = next sibling--> WR
 *   /  \                      | left
 * Pune Mumbai                 Pune --right--> Mumbai
 * A zone can have any number of divisions, yet each node still has two pointers.
 *
 * BinNode is the FIRST member, so a TreeNode* can be used as a BinNode* and the shared
 * traversals in binary_node.c work on this tree too. */
typedef struct TreeNode {
    BinNode b;                         /* key = label, value = data; must stay first */
    Item id;
    struct TreeNode *parent;
    struct TreeNode *next_removed;
} TreeNode;
typedef struct { TreeNode *root, *removed; long size; } Tree;

#define FIRST_CHILD(n)  ((TreeNode *)(n)->b.left)
#define NEXT_SIBLING(n) ((TreeNode *)(n)->b.right)

/* A node that is not attached to a parent yet. */
static TreeNode *new_node(Item id, Item label, Item data)
{
    TreeNode *n = rf_alloc(sizeof *n);
    n->id = item_keep(id);
    n->b.key = item_keep(label);
    n->b.value = item_keep(data);
    return n;
}

Tree *tree_new(Item root_id, Item root_label, Item no_data)
{
    Tree *t = rf_alloc(sizeof *t);
    t->root = new_node(root_id, root_label, no_data);
    t->size = 1;
    return t;
}

static void free_node(BinNode *n, Item unused)
{
    (void)unused;
    item_drop(((TreeNode *)n)->id);
    item_drop(n->key);
    item_drop(n->value);
    free(n);
}

void tree_free(Tree *t)
{
    if (!t) return;
    bin_postorder(&t->root->b, free_node, NULL);
    while (t->removed) {
        TreeNode *next = t->removed->next_removed;
        bin_postorder(&t->removed->b, free_node, NULL);
        t->removed = next;
    }
    free(t);
}

/* pre-order search, children left to right */
TreeNode *tree_find(Tree *t, Item id, Tracer tr)
{
    TreeNode *hit = NULL;
    Stack *st = stack_new(32), *kids = stack_new(32);
    stack_put(st, t->root);
    while (st->top) {
        TreeNode *n = stack_take(st);
        COUNT(tr, "visits");
        int eq = item_equal(n->id, id);
        if (eq) { hit = eq > 0 ? n : NULL; break; }
        /* This loop is how to visit all children: go to the first child, then follow the siblings. */
        for (TreeNode *c = FIRST_CHILD(n); c; c = NEXT_SIBLING(c)) stack_put(kids, c);
        while (kids->top) stack_put(st, stack_take(kids));   /* reversed: first child on top */
    }
    stack_free_raw(st);
    stack_free_raw(kids);
    return hit;
}

/* Attach at the end of the parent's children, so they keep the order they were added in. */
TreeNode *tree_add_child(Tree *t, TreeNode *parent, Item id, Item label, Item data, Tracer tr)
{
    TreeNode *n = new_node(id, label, data);
    n->parent = parent;
    BinNode **link = &parent->b.left;
    while (*link) link = &(*link)->right;         /* end of the sibling chain */
    *link = &n->b;
    t->size++;
    STEP(tr, "add_child", "{s:N,s:N}", "parent", item_text(parent->id), "node", item_text(id));
    return n;
}

/* Recursion: the node itself plus the counts of all its children's subtrees. */
long tree_count(TreeNode *n)
{
    long total = 1;
    for (TreeNode *c = FIRST_CHILD(n); c; c = NEXT_SIBLING(c)) total += tree_count(c);
    return total;
}

/* Detach a node with its subtree. It stays readable until the tree is freed. */
void tree_detach(Tree *t, TreeNode *n)
{
    BinNode **link = &n->parent->b.left;
    while (*link != &n->b) link = &(*link)->right;
    /* The next sibling takes n's place in the chain. */
    *link = n->b.right;
    n->b.right = NULL;
    n->parent = NULL;
    t->size -= tree_count(n);
    n->next_removed = t->removed;
    t->removed = n;
}

/* (depth, node address) rows, recursive pre-order over the hierarchy */
void tree_preorder(TreeNode *n, long depth, Item out)
{
    list_emit(out, "(lL)", depth, (long long)(intptr_t)n);
    for (TreeNode *c = FIRST_CHILD(n); c; c = NEXT_SIBLING(c)) tree_preorder(c, depth + 1, out);
}

/* the same rows breadth first; the queue holds one level at a time */
void tree_levelorder(Tree *t, Item out)
{
    Queue *q = queue_new(0, NULL);
    queue_link(q, t->root);
    for (long depth = 0; q->size; depth++) {
        for (long width = q->size; width; width--) {
            TreeNode *n = queue_unlink(q);
            list_emit(out, "(lL)", depth, (long long)(intptr_t)n);
            for (TreeNode *c = FIRST_CHILD(n); c; c = NEXT_SIBLING(c)) queue_link(q, c);
        }
    }
    queue_free_raw(q);
}

static void emit_id(BinNode *n, Item out) { list_add(out, ((TreeNode *)n)->id); }

/* binary order: 0 = inorder, 1 = preorder, 2 = postorder, 3 = levelorder */
void tree_walk(Tree *t, int order, Item out)
{
    void (*walk[])(BinNode *, Visit, Item) = {bin_inorder, bin_preorder, bin_postorder, bin_levelorder};
    walk[order](&t->root->b, emit_id, out);
}

TreeNode *tree_root(Tree *t) { return t->root; }
long tree_len(Tree *t) { return t->size; }
TreeNode *tnode_parent(TreeNode *n) { return n->parent; }
TreeNode *tnode_left(TreeNode *n) { return FIRST_CHILD(n); }
TreeNode *tnode_right(TreeNode *n) { return NEXT_SIBLING(n); }
Item tnode_id(TreeNode *n) { return item_keep(n->id); }
Item tnode_label(TreeNode *n) { return item_keep(n->b.key); }
Item tnode_data(TreeNode *n) { return item_keep(n->b.value); }

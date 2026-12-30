/* binary_node.c - binary tree traversals (Lab 9), shared by the BST and the zone tree.
 * All iterative with the lab stack / queue, so a skewed tree cannot overflow the
 * call stack. Each visits every node once: O(n). */
#include "rf.h"

/* node, left, right
 *
 * Example tree used below:      50
 *                             30    70
 *                           20  40
 * `visit` is a function pointer: what to do with each node (save the key, free it...).
 *
 * Preorder: 50 30 20 40 70. The right child is pushed first so the left comes out first. */
void bin_preorder(BinNode *root, Visit visit, Item out)
{
    Stack *st = stack_new(32);
    if (root) stack_put(st, root);
    while (st->top) {
        BinNode *n = stack_take(st);
        visit(n, out);
        if (n->right) stack_put(st, n->right);
        if (n->left) stack_put(st, n->left);
    }
    stack_free_raw(st);
}

/* left, node, right
 *
 * Inorder: 20 30 40 50 70, which is sorted order for a BST. Go left as far as possible
 * while stacking the nodes passed, visit the last one, then do the same on its right. */
void bin_inorder(BinNode *root, Visit visit, Item out)
{
    Stack *st = stack_new(32);
    BinNode *cur = root;
    while (cur || st->top) {
        for (; cur; cur = cur->left) stack_put(st, cur);
        cur = stack_take(st);
        visit(cur, out);
        cur = cur->right;
    }
    stack_free_raw(st);
}

/* left, right, node: a node-right-left walk, reversed by a second stack
 *
 * Postorder: 20 40 30 70 50. Children come before their parent, so this is the safe
 * order for freeing a tree: a node is freed only after everything below it. */
void bin_postorder(BinNode *root, Visit visit, Item out)
{
    Stack *st = stack_new(32), *rev = stack_new(32);
    if (root) stack_put(st, root);
    while (st->top) {
        BinNode *n = stack_take(st);
        stack_put(rev, n);
        if (n->left) stack_put(st, n->left);
        if (n->right) stack_put(st, n->right);
    }
    while (rev->top) visit(stack_take(rev), out);
    stack_free_raw(st);
    stack_free_raw(rev);
}

/* breadth first, with the circular linked queue
 * Level order: 50 30 70 20 40. A queue gives the oldest node first, so a level finishes before the next. */
void bin_levelorder(BinNode *root, Visit visit, Item out)
{
    Queue *q = queue_new(0, NULL);
    if (root) queue_link(q, root);
    while (q->size) {
        BinNode *n = queue_unlink(q);
        visit(n, out);
        if (n->left) queue_link(q, n->left);
        if (n->right) queue_link(q, n->right);
    }
    queue_free_raw(q);
}

/* edges on the longest root-to-leaf path; -1 for an empty tree. Level by level. */
long bin_height(BinNode *root)
{
    long height = -1;
    Queue *q = queue_new(0, NULL);
    if (root) queue_link(q, root);
    while (q->size) {
        height++;
        /* The queue now holds exactly one level. Remove it all; its children form the next level. */
        for (long width = q->size; width; width--) {
            BinNode *n = queue_unlink(q);
            if (n->left) queue_link(q, n->left);
            if (n->right) queue_link(q, n->right);
        }
    }
    queue_free_raw(q);
    return height;
}

/* A leaf has no children at all. Any traversal order works for counting. */
long bin_count_leaves(BinNode *root)
{
    long total = 0;
    Stack *st = stack_new(32);
    if (root) stack_put(st, root);
    while (st->top) {
        BinNode *n = stack_take(st);
        if (!n->left && !n->right) total++;
        if (n->left) stack_put(st, n->left);
        if (n->right) stack_put(st, n->right);
    }
    stack_free_raw(st);
    return total;
}

/* At most max_nodes rows (id, label, parent id, side) for the picture; side 0 = left.
 * Ids are 1, 2, ... in the order the rows are written. */
void bin_rows(BinNode *root, long max_nodes, Item out)
{
    if (!root) return;
    Stack *nodes = stack_new(32), *ids = stack_new(32);
    long count = 1;
    list_emit(out, "(lNll)", 1L, item_plain(root->key), 0L, 0L);
    stack_put(nodes, root);
    stack_put(ids, (void *)(intptr_t)1);
    while (nodes->top) {
        BinNode *n = stack_take(nodes);
        long id = (long)(intptr_t)stack_take(ids);
        BinNode *child[2] = {n->left, n->right};
        for (long side = 0; side < 2; side++) {
            if (!child[side] || count >= max_nodes) continue;
            count++;
            list_emit(out, "(lNll)", count, item_plain(child[side]->key), id, side);
            stack_put(nodes, child[side]);
            stack_put(ids, (void *)(intptr_t)count);
        }
    }
    stack_free_raw(nodes);
    stack_free_raw(ids);
}

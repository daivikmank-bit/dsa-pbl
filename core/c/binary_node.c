/* binary_node.c - binary tree operations (Lab 9), used by the BST and the zone tree.
 * Every function visits each node once, so all are O(n).
 *
 * Example tree used below:      50
 *                             30    70
 *                           20  40
 */
#include "rf.h"

BinNode *bin_new_node(Item id, Item key, Item value)
{
    BinNode *n = rf_alloc(sizeof(BinNode));      /* left, right and parent start as NULL */
    n->id = item_keep(id);
    n->key = item_keep(key);
    n->value = item_keep(value);
    return n;
}

/* Free the children first, then the node itself (postorder). */
void bin_free(BinNode *n)
{
    if (n == NULL) return;
    bin_free(n->left);
    bin_free(n->right);
    item_drop(n->id);
    item_drop(n->key);
    item_drop(n->value);
    free(n);
}

/* Write one node to the output: its id in the zone tree, (key, value) in the BST. */
static void output(BinNode *n, Item out)
{
    if (n->id != NULL) list_add(out, n->id);
    else list_emit(out, "(OO)", n->key, n->value);
}

/* node, left, right: 50 30 20 40 70 */
void bin_preorder(BinNode *n, Item out)
{
    if (n == NULL) return;
    output(n, out);
    bin_preorder(n->left, out);
    bin_preorder(n->right, out);
}

/* left, node, right: 20 30 40 50 70 (sorted order in a BST) */
void bin_inorder(BinNode *n, Item out)
{
    if (n == NULL) return;
    bin_inorder(n->left, out);
    output(n, out);
    bin_inorder(n->right, out);
}

/* left, right, node: 20 40 30 70 50 */
void bin_postorder(BinNode *n, Item out)
{
    if (n == NULL) return;
    bin_postorder(n->left, out);
    bin_postorder(n->right, out);
    output(n, out);
}

/* level by level: 50 30 70 20 40. The queue gives back the oldest node first. */
void bin_levelorder(BinNode *root, Item out)
{
    Queue *q = queue_new(0, NULL);
    if (root != NULL) queue_link(q, root);
    while (q->size > 0) {
        BinNode *n = queue_unlink(q);
        output(n, out);
        if (n->left != NULL) queue_link(q, n->left);
        if (n->right != NULL) queue_link(q, n->right);
    }
    queue_free_raw(q);
}

/* order: 0 = inorder, 1 = preorder, 2 = postorder, 3 = level order */
void bin_walk(BinNode *root, int order, Item out)
{
    if (order == 0) bin_inorder(root, out);
    else if (order == 1) bin_preorder(root, out);
    else if (order == 2) bin_postorder(root, out);
    else bin_levelorder(root, out);
}

/* Height in edges: 1 + the taller side. An empty tree is -1, so a single node is 0. */
long bin_height(BinNode *n)
{
    if (n == NULL) return -1;
    long left = bin_height(n->left);
    long right = bin_height(n->right);
    if (left > right) return left + 1;
    return right + 1;
}

/* A leaf has no children. */
long bin_count_leaves(BinNode *n)
{
    if (n == NULL) return 0;
    if (n->left == NULL && n->right == NULL) return 1;
    return bin_count_leaves(n->left) + bin_count_leaves(n->right);
}

/* For the picture on the website: rows of (number, label, parent's number, side),
 * at most max_nodes of them. side 0 = left child, 1 = right child. */
void bin_rows(BinNode *root, long max_nodes, Item out)
{
    if (root == NULL) return;
    Stack *st = stack_new(32);
    long count = 1;
    root->number = 1;
    list_emit(out, "(lNll)", root->number, item_plain(root->key), 0L, 0L);
    stack_put(st, root);
    while (st->top > 0) {
        BinNode *n = stack_take(st);
        if (n->left != NULL && count < max_nodes) {
            count++;
            n->left->number = count;
            list_emit(out, "(lNll)", count, item_plain(n->left->key), n->number, 0L);
            stack_put(st, n->left);
        }
        if (n->right != NULL && count < max_nodes) {
            count++;
            n->right->number = count;
            list_emit(out, "(lNll)", count, item_plain(n->right->key), n->number, 1L);
            stack_put(st, n->right);
        }
    }
    stack_free_raw(st);
}

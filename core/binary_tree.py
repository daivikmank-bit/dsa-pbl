"""BinaryTree: the zone -> division -> station hierarchy, stored as a binary tree.
C code: core/c/binary_tree.c, traversals in core/c/binary_node.c

Any tree becomes a binary tree with the left-child / right-sibling rule:
``left`` points at a node's first child, ``right`` at its next sibling. So every
node has exactly two pointers however many children it has, and the binary-tree
operations below (traversals, height, leaf count) work on it directly.
The tree helpers (add_child, path_to, subtree_count) read it back as the
railway hierarchy: a node's children are its left child and that child's right chain.

| Method                       | Time |
| ---------------------------- | ---- |
| add_child(parent_id, id, ..) | O(n) find + O(c) append (c = children) |
| find(id)                     | O(n) |
| preorder / levelorder        | O(n) |
| subtree_count(id)            | O(size of subtree) |
| path_to(id)                  | O(n) |
| binary pre/in/post/level-order | O(n) |
| binary_height / count_leaves | O(n) |
Space: O(n).
"""

from core._lib import fill, lib, on
from core.bst import binary_snapshot
from core.tracer import tracer_or_null


class TreeNode:
    """Handle on one C node; it keeps its tree alive."""

    __slots__ = ("_c", "_tree")

    def __init__(self, c, tree):
        self._c = c
        self._tree = tree

    id = property(lambda self: lib.tnode_id(self._c))
    label = property(lambda self: lib.tnode_label(self._c))
    data = property(lambda self: lib.tnode_data(self._c))
    left = property(lambda self: self._tree._node(lib.tnode_left(self._c)))      # first child
    right = property(lambda self: self._tree._node(lib.tnode_right(self._c)))    # next sibling
    parent = property(lambda self: self._tree._node(lib.tnode_parent(self._c)))

    def children(self):
        c = self.left
        while c is not None:
            yield c
            c = c.right

    def __eq__(self, other):
        return isinstance(other, TreeNode) and self._c == other._c

    def __hash__(self):
        return hash(self._c)


class BinaryTree:
    _c = None

    def __init__(self, root_id="IR", root_label="Indian Railways", tracer=None):
        self._c = lib.tree_new(root_id, root_label, None)
        self.tracer = tracer_or_null(tracer)

    def __del__(self, _free=lib.tree_free):
        _free(self._c)

    def _node(self, c):
        return None if c is None else TreeNode(c, self)

    @property
    def root(self):
        return self._node(lib.tree_root(self._c))

    def find(self, node_id):
        """Iterative pre-order search. O(n)."""
        return self._node(lib.tree_find(self._c, node_id, on(self.tracer)))

    def _need(self, node_id):
        n = self.find(node_id)
        if n is None:
            raise KeyError(node_id)
        return n

    def add_child(self, parent_id, node_id, label=None, data=None):
        parent = parent_id if isinstance(parent_id, TreeNode) else self._need(parent_id)
        if parent._tree is not self:
            raise ValueError("parent belongs to another tree")
        return self._node(lib.tree_add_child(self._c, parent._c, node_id,
                                             label if label is not None else str(node_id), data,
                                             on(self.tracer)))

    def remove(self, node_id):
        """Detach a node and its subtree. O(n)."""
        n = self._need(node_id)
        if n == self.root:
            raise KeyError(node_id)
        lib.tree_detach(self._c, n._c)
        return n

    def preorder(self, start=None):
        """Recursive pre-order: list of (depth, node)."""
        rows = fill(lib.tree_preorder, (start or self.root)._c, 0)
        return [(d, TreeNode(c, self)) for d, c in rows]

    def levelorder(self):
        return [(d, TreeNode(c, self)) for d, c in fill(lib.tree_levelorder, self._c)]

    def subtree_count(self, node_id):
        return lib.tree_count(self._need(node_id)._c)

    def leaves_under(self, node_id):
        n = self._need(node_id)
        return [x for _, x in self.preorder(n) if x.left is None and x != n]

    def path_to(self, node_id):
        n = self.find(node_id)
        if n is None:
            return None
        path = []
        while n is not None:
            path.append(n.id)
            n = n.parent
        path.reverse()
        return path

    def __len__(self):
        return lib.tree_len(self._c)

    def snapshot(self, start=None, max_depth=3):
        def build(n, depth):
            d = {"id": str(n.id), "label": n.label, "count": lib.tree_count(n._c), "children": []}
            if depth < max_depth:
                d["children"] = [build(c, depth + 1) for c in n.children()]
            return d

        s = self.find(start) if start is not None else self.root
        return {"type": "tree", "kind": "nary", "root": build(s, 0)}

    # binary-tree operations (on the left / right pointers) -----------------------------
    def binary_preorder(self):
        """Node, left, right. O(n)."""
        return fill(lib.tree_walk, self._c, 1)

    def binary_inorder(self):
        """Left, node, right. O(n)."""
        return fill(lib.tree_walk, self._c, 0)

    def binary_postorder(self):
        """Left, right, node. O(n)."""
        return fill(lib.tree_walk, self._c, 2)

    def binary_levelorder(self):
        """Breadth first over left / right pointers, with the lab queue. O(n)."""
        return fill(lib.tree_walk, self._c, 3)

    def binary_height(self):
        """Edges on the longest root-to-leaf path of the binary form. O(n)."""
        return lib.bin_height(lib.tree_root(self._c))

    def count_leaves(self):
        """Binary leaves (no left, no right). O(n)."""
        return lib.bin_count_leaves(lib.tree_root(self._c))

    def binary_snapshot(self, max_nodes=120):
        """The tree as the binary tree it is stored as: children [left = first child, right = next sibling]."""
        return {"type": "tree", "kind": "binary", "size": len(self), "height": self.binary_height(),
                "root": binary_snapshot(lib.tree_root(self._c), max_nodes)}

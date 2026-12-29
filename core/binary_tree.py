"""BinaryTree: the zone -> division -> station hierarchy, stored as a binary tree.

Any tree becomes a binary tree with the left-child / right-sibling rule:
``left`` points at a node's first child, ``right`` at its next sibling. So every
node has exactly two pointers however many children it has, and the binary-tree
operations below (traversals, height, leaf count, mirror) work on it directly.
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

from core.bst import binary_snapshot
from core.circular_queue import CircularLinkedQueue
from core.stack import Stack
from core.tracer import tracer_or_null


class TreeNode:
    __slots__ = ("id", "label", "data", "left", "right", "parent")

    def __init__(self, node_id, label, data=None):
        self.id = node_id
        self.label = label
        self.data = data
        self.left = None      # first child
        self.right = None     # next sibling
        self.parent = None

    @property
    def key(self):            # binary_snapshot labels nodes by .key
        return self.label

    def children(self):
        c = self.left
        while c is not None:
            yield c
            c = c.right


class BinaryTree:
    def __init__(self, root_id="IR", root_label="Indian Railways", tracer=None):
        self.root = TreeNode(root_id, root_label)
        self._size = 1
        self.tracer = tracer_or_null(tracer)

    def find(self, node_id):
        """Iterative pre-order search. O(n)."""
        st = Stack()
        st.push(self.root)
        while not st.is_empty():
            n = st.pop()
            self.tracer.count("visits")
            if n.id == node_id:
                return n
            # push siblings chain reversed so children pop left to right
            kids = Stack()
            for c in n.children():
                kids.push(c)
            while not kids.is_empty():
                st.push(kids.pop())
        return None

    def add_child(self, parent_id, node_id, label=None, data=None):
        parent = parent_id if isinstance(parent_id, TreeNode) else self.find(parent_id)
        if parent is None:
            raise KeyError(parent_id)
        node = TreeNode(node_id, label if label is not None else str(node_id), data)
        node.parent = parent
        if parent.left is None:
            parent.left = node
        else:
            c = parent.left
            while c.right is not None:
                c = c.right
            c.right = node
        self._size += 1
        self.tracer.step("add_child", parent=str(parent.id), node=str(node_id))
        return node

    def remove(self, node_id):
        """Detach a node and its subtree. O(n)."""
        n = self.find(node_id)
        if n is None or n is self.root:
            raise KeyError(node_id)
        p = n.parent
        if p.left is n:
            p.left = n.right
        else:
            c = p.left
            while c.right is not n:
                c = c.right
            c.right = n.right
        self._size -= self._count(n)
        n.parent = n.right = None
        return n

    def preorder(self, start=None):
        """Recursive pre-order: list of (depth, node)."""
        out = []
        self._pre(start or self.root, 0, out)
        return out

    def _pre(self, n, depth, out):
        out.append((depth, n))
        for c in n.children():
            self._pre(c, depth + 1, out)

    def levelorder(self):
        out, q = [], CircularLinkedQueue()
        q.enqueue((0, self.root))
        while not q.is_empty():
            d, n = q.dequeue()
            out.append((d, n))
            for c in n.children():
                q.enqueue((d + 1, c))
        return out

    def _count(self, n):
        total = 1
        for c in n.children():
            total += self._count(c)
        return total

    def subtree_count(self, node_id):
        n = self.find(node_id)
        if n is None:
            raise KeyError(node_id)
        return self._count(n)

    def leaves_under(self, node_id):
        n = self.find(node_id)
        if n is None:
            raise KeyError(node_id)
        return [x for _, x in self.preorder(n) if x.left is None and x is not n]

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
        return self._size

    def snapshot(self, start=None, max_depth=3):
        def build(n, depth):
            d = {"id": str(n.id), "label": n.label, "count": self._count(n), "children": []}
            if depth < max_depth:
                d["children"] = [build(c, depth + 1) for c in n.children()]
            return d

        s = self.find(start) if start is not None else self.root
        return {"type": "tree", "kind": "nary", "root": build(s, 0)}

    # binary-tree operations (on the left / right pointers) -----------------------------
    def binary_preorder(self):
        """Node, left, right. Iterative with a stack. O(n)."""
        out, st = [], Stack()
        st.push(self.root)
        while not st.is_empty():
            n = st.pop()
            out.append(n.id)
            if n.right is not None:
                st.push(n.right)
            if n.left is not None:
                st.push(n.left)
        return out

    def binary_inorder(self):
        """Left, node, right. O(n)."""
        out, st, cur = [], Stack(), self.root
        while cur is not None or not st.is_empty():
            while cur is not None:
                st.push(cur)
                cur = cur.left
            cur = st.pop()
            out.append(cur.id)
            cur = cur.right
        return out

    def binary_postorder(self):
        """Left, right, node. O(n)."""
        rev, st = Stack(), Stack()
        st.push(self.root)
        while not st.is_empty():
            n = st.pop()
            rev.push(n.id)
            if n.left is not None:
                st.push(n.left)
            if n.right is not None:
                st.push(n.right)
        out = []
        while not rev.is_empty():
            out.append(rev.pop())
        return out

    def binary_levelorder(self):
        """Breadth first over left / right pointers, with the lab queue. O(n)."""
        out, q = [], CircularLinkedQueue()
        q.enqueue(self.root)
        while not q.is_empty():
            n = q.dequeue()
            out.append(n.id)
            if n.left is not None:
                q.enqueue(n.left)
            if n.right is not None:
                q.enqueue(n.right)
        return out

    def binary_height(self):
        """Edges on the longest root-to-leaf path of the binary form. O(n)."""
        best, st = 0, Stack()
        st.push((self.root, 0))
        while not st.is_empty():
            n, d = st.pop()
            if d > best:
                best = d
            for c in (n.left, n.right):
                if c is not None:
                    st.push((c, d + 1))
        return best

    def count_leaves(self):
        """Binary leaves (no left, no right). O(n)."""
        total, st = 0, Stack()
        st.push(self.root)
        while not st.is_empty():
            n = st.pop()
            if n.left is None and n.right is None:
                total += 1
            for c in (n.left, n.right):
                if c is not None:
                    st.push(c)
        return total

    def binary_snapshot(self, max_nodes=120):
        """The tree as the binary tree it is stored as: children [left = first child, right = next sibling]."""
        return {"type": "tree", "kind": "binary", "size": self._size, "height": self.binary_height(),
                "root": binary_snapshot(self.root, max_nodes)}

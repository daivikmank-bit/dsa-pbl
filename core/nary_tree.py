"""NaryTree: zone -> division -> station hierarchy.

Stored as first-child / next-sibling links, so every node has exactly two
pointers however many children it has (a binary tree in disguise).

| Method                       | Time |
| ---------------------------- | ---- |
| add_child(parent_id, id, ..) | O(n) find + O(c) append (c = children) |
| find(id)                     | O(n) |
| preorder / levelorder        | O(n) |
| subtree_count(id)            | O(size of subtree) |
| path_to(id)                  | O(n) |
Space: O(n).
"""

from core.queue import LinkedQueue
from core.stack import Stack
from core.tracer import tracer_or_null


class TreeNode:
    __slots__ = ("id", "label", "data", "first_child", "next_sibling", "parent")

    def __init__(self, node_id, label, data=None):
        self.id = node_id
        self.label = label
        self.data = data
        self.first_child = None
        self.next_sibling = None
        self.parent = None

    def children(self):
        c = self.first_child
        while c is not None:
            yield c
            c = c.next_sibling


class NaryTree:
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
        if parent.first_child is None:
            parent.first_child = node
        else:
            c = parent.first_child
            while c.next_sibling is not None:
                c = c.next_sibling
            c.next_sibling = node
        self._size += 1
        self.tracer.step("add_child", parent=str(parent.id), node=str(node_id))
        return node

    def remove(self, node_id):
        """Detach a node and its subtree. O(n)."""
        n = self.find(node_id)
        if n is None or n is self.root:
            raise KeyError(node_id)
        p = n.parent
        if p.first_child is n:
            p.first_child = n.next_sibling
        else:
            c = p.first_child
            while c.next_sibling is not n:
                c = c.next_sibling
            c.next_sibling = n.next_sibling
        self._size -= self._count(n)
        n.parent = n.next_sibling = None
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
        out, q = [], LinkedQueue()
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
        return [x for _, x in self.preorder(n) if x.first_child is None and x is not n]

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

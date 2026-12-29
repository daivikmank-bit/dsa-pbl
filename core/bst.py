"""BST: binary search tree, the ordered index behind RailFix.

Used for the train-number index, bookings by (journey date, PNR), station-name
search (prefix = a key range), departures by time and platform occupancy.

Inserting sorted keys makes it a linked list of height n. ``build_balanced``
avoids that for data that arrives sorted: it inserts the middle key first, then
the middles of each half (a level-order walk over index ranges, using the
lab queue), giving height floor(log2 n). Written iteratively (explicit Stack)
so a skewed tree of 100k keys does not hit Python's recursion limit.

| Method                               | Average      | Worst (skewed) |
| ------------------------------------ | ------------ | -------------- |
| insert / search / delete             | O(log n)     | O(n)           |
| min / max / floor / ceiling          | O(log n)     | O(n)           |
| range(lo, hi) / prefix(p)            | O(log n + k) | O(n)           |
| inorder / preorder / postorder / levelorder | O(n)  | O(n)           |
| build_balanced (sorted input)        | O(n log n)   | O(n log n)     |
| height                               | O(n)         | O(n)           |
Space: O(n).
"""

from core.circular_queue import CircularLinkedQueue
from core.stack import Stack
from core.tracer import tracer_or_null


class _Node:
    __slots__ = ("key", "value", "left", "right")

    def __init__(self, key, value):
        self.key = key
        self.value = value
        self.left = None
        self.right = None


class BST:
    def __init__(self, tracer=None):
        self.root = None
        self._size = 0
        self.tracer = tracer_or_null(tracer)

    def insert(self, key, value=None):
        """Insert or overwrite. O(h)."""
        if self.root is None:
            self.root = _Node(key, value)
            self._size = 1
            self.tracer.step("insert", key=_s(key), depth=0)
            return
        cur, depth = self.root, 0
        while True:
            self.tracer.count("comparisons")
            self.tracer.step("visit", key=_s(cur.key))
            if key == cur.key:
                cur.value = value
                return
            depth += 1
            if key < cur.key:
                if cur.left is None:
                    cur.left = _Node(key, value)
                    break
                cur = cur.left
            else:
                if cur.right is None:
                    cur.right = _Node(key, value)
                    break
                cur = cur.right
        self._size += 1
        self.tracer.step("insert", key=_s(key), depth=depth)

    def _find(self, key):
        cur = self.root
        while cur is not None:
            self.tracer.count("comparisons")
            self.tracer.step("visit", key=_s(cur.key))
            if key == cur.key:
                return cur
            cur = cur.left if key < cur.key else cur.right
        return None

    def search(self, key, default=None):
        """O(h)."""
        n = self._find(key)
        return default if n is None else n.value

    def contains(self, key):
        return self._find(key) is not None

    __contains__ = contains

    def delete(self, key):
        """Remove key; raises KeyError if missing. O(h)."""
        parent, cur = None, self.root
        while cur is not None and cur.key != key:
            self.tracer.count("comparisons")
            parent = cur
            cur = cur.left if key < cur.key else cur.right
        if cur is None:
            raise KeyError(key)
        value = cur.value
        if cur.left is not None and cur.right is not None:
            # two children: copy in-order successor, then delete it
            sp, s = cur, cur.right
            while s.left is not None:
                sp, s = s, s.left
            cur.key, cur.value = s.key, s.value
            parent, cur = sp, s
        child = cur.left if cur.left is not None else cur.right
        if parent is None:
            self.root = child
        elif parent.left is cur:
            parent.left = child
        else:
            parent.right = child
        self._size -= 1
        self.tracer.step("delete", key=_s(key))
        return value

    def inorder(self):
        """Iterative in-order traversal with an explicit stack. O(n)."""
        out, st, cur = [], Stack(), self.root
        while cur is not None or not st.is_empty():
            while cur is not None:
                st.push(cur)
                cur = cur.left
            cur = st.pop()
            out.append((cur.key, cur.value))
            cur = cur.right
        return out

    def keys(self):
        return [k for k, _ in self.inorder()]

    def values(self):
        return [v for _, v in self.inorder()]

    items = inorder

    @classmethod
    def build_balanced(cls, pairs, tracer=None):
        """BST of height floor(log2 n) from (key, value) pairs already in key order."""
        t = cls(tracer=tracer)
        q = CircularLinkedQueue()
        if pairs:
            q.enqueue((0, len(pairs) - 1))
        while not q.is_empty():
            lo, hi = q.dequeue()
            mid = (lo + hi) // 2
            t.insert(*pairs[mid])
            if lo <= mid - 1:
                q.enqueue((lo, mid - 1))
            if mid + 1 <= hi:
                q.enqueue((mid + 1, hi))
        return t

    def range(self, lo, hi):
        """(key, value) pairs with lo <= key <= hi, in order. Skips subtrees outside. O(h + k)."""
        out, st, cur = [], Stack(), self.root
        while cur is not None or not st.is_empty():
            while cur is not None:
                self.tracer.count("comparisons")
                if cur.key < lo:           # everything on the left is smaller still
                    cur = cur.right
                    continue
                st.push(cur)
                cur = cur.left
            if st.is_empty():
                break
            cur = st.pop()
            if cur.key > hi:
                break
            self.tracer.step("visit", key=_s(cur.key))
            out.append((cur.key, cur.value))
            cur = cur.right
        return out

    range_query = range

    def prefix(self, text, k=None):
        """Keys (strings) starting with text, in order: the range [text, text + max char]."""
        rows = self.range(text, text + "\U0010ffff")
        return rows if k is None else rows[:k]

    def min(self):
        cur = self.root
        if cur is None:
            raise KeyError("min of empty BST")
        while cur.left is not None:
            cur = cur.left
        return cur.key, cur.value

    def max(self):
        cur = self.root
        if cur is None:
            raise KeyError("max of empty BST")
        while cur.right is not None:
            cur = cur.right
        return cur.key, cur.value

    def floor(self, key):
        """Largest (key, value) with key <= given key, or None. O(h)."""
        cur, best = self.root, None
        while cur is not None:
            self.tracer.count("comparisons")
            self.tracer.step("visit", key=_s(cur.key))
            if cur.key == key:
                return cur.key, cur.value
            if cur.key < key:
                best, cur = cur, cur.right
            else:
                cur = cur.left
        return None if best is None else (best.key, best.value)

    def ceiling(self, key):
        """Smallest (key, value) with key >= given key, or None. O(h)."""
        cur, best = self.root, None
        while cur is not None:
            self.tracer.count("comparisons")
            self.tracer.step("visit", key=_s(cur.key))
            if cur.key == key:
                return cur.key, cur.value
            if cur.key > key:
                best, cur = cur, cur.left
            else:
                cur = cur.right
        return None if best is None else (best.key, best.value)

    def preorder(self):
        """Root, left, right (iterative, explicit stack). O(n)."""
        out, st = [], Stack()
        if self.root is not None:
            st.push(self.root)
        while not st.is_empty():
            n = st.pop()
            out.append((n.key, n.value))
            if n.right is not None:
                st.push(n.right)
            if n.left is not None:
                st.push(n.left)
        return out

    def postorder(self):
        """Left, right, root: a reversed root-right-left walk. O(n)."""
        rev, st = Stack(), Stack()
        if self.root is not None:
            st.push(self.root)
        while not st.is_empty():
            n = st.pop()
            rev.push((n.key, n.value))
            if n.left is not None:
                st.push(n.left)
            if n.right is not None:
                st.push(n.right)
        out = []
        while not rev.is_empty():
            out.append(rev.pop())
        return out

    def levelorder(self):
        """Breadth first, using the lab queue. O(n)."""
        out, q = [], CircularLinkedQueue()
        if self.root is not None:
            q.enqueue(self.root)
        while not q.is_empty():
            n = q.dequeue()
            out.append((n.key, n.value))
            if n.left is not None:
                q.enqueue(n.left)
            if n.right is not None:
                q.enqueue(n.right)
        return out

    def height(self):
        """Edges on the longest root-to-leaf path; -1 for empty. O(n)."""
        if self.root is None:
            return -1
        best, st = 0, Stack()
        st.push((self.root, 0))
        while not st.is_empty():
            node, d = st.pop()
            if d > best:
                best = d
            if node.left:
                st.push((node.left, d + 1))
            if node.right:
                st.push((node.right, d + 1))
        return best

    def __len__(self):
        return self._size

    def check_invariants(self):
        ks = self.keys()
        for i in range(1, len(ks)):
            if not ks[i - 1] < ks[i]:
                raise AssertionError("BST order broken")
        if len(ks) != self._size:
            raise AssertionError("size mismatch")
        return True

    def snapshot(self, max_nodes=255):
        return {"type": "tree", "kind": "bst", "height": self.height(), "size": self._size,
                "root": binary_snapshot(self.root, max_nodes)}


def binary_snapshot(root, max_nodes=255, extra=None):
    """Turn a binary tree into nested dicts {id, label, children:[left, right]}.

    Breadth-limited to max_nodes; iterative so deep trees are safe.
    """
    if root is None:
        return None
    counter = [0]

    def make(node):
        counter[0] += 1
        d = {"id": counter[0], "label": _s(node.key), "children": [None, None]}
        if extra:
            d.update(extra(node))
        return d

    top = make(root)
    st = Stack()
    st.push((root, top))
    while not st.is_empty():
        node, d = st.pop()
        for side, child in ((0, node.left), (1, node.right)):
            if child is not None and counter[0] < max_nodes:
                cd = make(child)
                d["children"][side] = cd
                st.push((child, cd))
    return top


def _s(v):
    return v if isinstance(v, (int, float, str, bool)) or v is None else str(v)

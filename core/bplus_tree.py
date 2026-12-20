"""BPlusTree: bookings indexed by journey date, with linked leaves for range scans.

All (key, value) pairs live in the leaves; internal nodes only hold separator
keys. Leaves are linked both ways, so range_query finds the first leaf in
O(log n) and then walks the leaf chain. Default order is 4 (at most 4
children, 3 keys per node) so the tree stays readable in the demo.

The engine uses keys like (date, pnr): unique, and sorted by date first, so
range_query((d1,), (d2, "~")) returns every booking from d1 to d2.

| Method                | Time          |
| --------------------- | ------------- |
| search(key)           | O(log n)      |
| insert(key, value)    | O(log n)      |  (splits propagate upward)
| delete(key)           | O(log n)      |  (borrow from a sibling or merge)
| range_query(lo, hi)   | O(log n + k)  |
Space: O(n). Height is O(log_{order/2} n).
"""

from core.tracer import tracer_or_null


class _Leaf:
    __slots__ = ("keys", "values", "next", "prev", "id")
    leaf = True

    def __init__(self, nid):
        self.keys = []
        self.values = []
        self.next = None
        self.prev = None
        self.id = nid


class _Internal:
    __slots__ = ("keys", "children", "id")
    leaf = False

    def __init__(self, nid):
        self.keys = []
        self.children = []
        self.id = nid


class BPlusTree:
    def __init__(self, order=4, tracer=None):
        if order < 3:
            raise ValueError("order must be >= 3")
        self.order = order
        self.max_keys = order - 1
        self.min_leaf = order // 2            # ceil((order - 1) / 2)
        self.min_internal = (order + 1) // 2 - 1  # ceil(order / 2) - 1
        self._ids = 0
        self.root = self._leaf()
        self._size = 0
        self.tracer = tracer_or_null(tracer)

    def _leaf(self):
        self._ids += 1
        return _Leaf(self._ids)

    def _internal(self):
        self._ids += 1
        return _Internal(self._ids)

    # helpers -------------------------------------------------------------
    def _child_index(self, node, key):
        """Child to follow: number of separators <= key."""
        i = 0
        while i < len(node.keys):
            self.tracer.count("comparisons")
            if key < node.keys[i]:
                break
            i += 1
        return i

    def _leaf_pos(self, leaf, key):
        """First position whose key >= key."""
        i = 0
        while i < len(leaf.keys):
            self.tracer.count("comparisons")
            if not leaf.keys[i] < key:
                break
            i += 1
        return i

    def _find_leaf(self, key):
        node = self.root
        while not node.leaf:
            self.tracer.step("visit", node=node.id)
            node = node.children[self._child_index(node, key)]
        self.tracer.step("visit", node=node.id, leaf=True)
        return node

    # search --------------------------------------------------------------
    def search(self, key, default=None):
        """O(log n)."""
        leaf = self._find_leaf(key)
        i = self._leaf_pos(leaf, key)
        if i < len(leaf.keys) and leaf.keys[i] == key:
            return leaf.values[i]
        return default

    def contains(self, key):
        sentinel = object()
        return self.search(key, sentinel) is not sentinel

    __contains__ = contains

    # insert --------------------------------------------------------------
    def insert(self, key, value=None):
        """Insert or overwrite. O(log n)."""
        split = self._insert(self.root, key, value)
        if split is not None:
            sep, right = split
            new_root = self._internal()
            new_root.keys = [sep]
            new_root.children = [self.root, right]
            self.root = new_root
            self.tracer.step("new_root", node=new_root.id, key=_s(sep))

    def _insert(self, node, key, value):
        if node.leaf:
            i = self._leaf_pos(node, key)
            if i < len(node.keys) and node.keys[i] == key:
                node.values[i] = value
                return None
            node.keys.insert(i, key)
            node.values.insert(i, value)
            self._size += 1
            self.tracer.step("insert_leaf", node=node.id, key=_s(key))
            if len(node.keys) > self.max_keys:
                return self._split_leaf(node)
            return None
        self.tracer.step("visit", node=node.id)
        ci = self._child_index(node, key)
        split = self._insert(node.children[ci], key, value)
        if split is None:
            return None
        sep, right = split
        node.keys.insert(ci, sep)
        node.children.insert(ci + 1, right)
        if len(node.keys) > self.max_keys:
            return self._split_internal(node)
        return None

    def _split_leaf(self, leaf):
        mid = len(leaf.keys) // 2
        right = self._leaf()
        right.keys = leaf.keys[mid:]
        right.values = leaf.values[mid:]
        leaf.keys = leaf.keys[:mid]
        leaf.values = leaf.values[:mid]
        right.next = leaf.next
        if right.next is not None:
            right.next.prev = right
        right.prev = leaf
        leaf.next = right
        self.tracer.count("splits")
        self.tracer.step("split_leaf", node=leaf.id, new=right.id, up=_s(right.keys[0]))
        return right.keys[0], right  # copy up

    def _split_internal(self, node):
        mid = len(node.keys) // 2
        sep = node.keys[mid]
        right = self._internal()
        right.keys = node.keys[mid + 1:]
        right.children = node.children[mid + 1:]
        node.keys = node.keys[:mid]
        node.children = node.children[:mid + 1]
        self.tracer.count("splits")
        self.tracer.step("split_internal", node=node.id, new=right.id, up=_s(sep))
        return sep, right  # push up

    # delete --------------------------------------------------------------
    def delete(self, key):
        """Remove key and return its value; raises KeyError. O(log n)."""
        found = self._delete(self.root, key)
        if found is _MISSING:
            raise KeyError(key)
        if not self.root.leaf and len(self.root.keys) == 0:
            self.root = self.root.children[0]
            self.tracer.step("shrink_root", node=self.root.id)
        self._size -= 1
        return found

    def _delete(self, node, key):
        if node.leaf:
            i = self._leaf_pos(node, key)
            if i < len(node.keys) and node.keys[i] == key:
                node.keys.pop(i)
                self.tracer.step("delete_leaf", node=node.id, key=_s(key))
                return node.values.pop(i)
            return _MISSING
        ci = self._child_index(node, key)
        child = node.children[ci]
        found = self._delete(child, key)
        if found is not _MISSING:
            minimum = self.min_leaf if child.leaf else self.min_internal
            if len(child.keys) < minimum:
                self._fix_underflow(node, ci)
        return found

    def _fix_underflow(self, parent, ci):
        child = parent.children[ci]
        left = parent.children[ci - 1] if ci > 0 else None
        right = parent.children[ci + 1] if ci + 1 < len(parent.children) else None
        minimum = self.min_leaf if child.leaf else self.min_internal
        if left is not None and len(left.keys) > minimum:
            self._borrow_left(parent, ci, left, child)
        elif right is not None and len(right.keys) > minimum:
            self._borrow_right(parent, ci, child, right)
        elif left is not None:
            self._merge(parent, ci - 1)
        else:
            self._merge(parent, ci)

    def _borrow_left(self, parent, ci, left, child):
        if child.leaf:
            child.keys.insert(0, left.keys.pop())
            child.values.insert(0, left.values.pop())
            parent.keys[ci - 1] = child.keys[0]
        else:
            child.keys.insert(0, parent.keys[ci - 1])
            child.children.insert(0, left.children.pop())
            parent.keys[ci - 1] = left.keys.pop()
        self.tracer.count("borrows")
        self.tracer.step("borrow_left", node=child.id, sibling=left.id)

    def _borrow_right(self, parent, ci, child, right):
        if child.leaf:
            child.keys.append(right.keys.pop(0))
            child.values.append(right.values.pop(0))
            parent.keys[ci] = right.keys[0]
        else:
            child.keys.append(parent.keys[ci])
            child.children.append(right.children.pop(0))
            parent.keys[ci] = right.keys.pop(0)
        self.tracer.count("borrows")
        self.tracer.step("borrow_right", node=child.id, sibling=right.id)

    def _merge(self, parent, li):
        """Merge parent.children[li + 1] into parent.children[li]."""
        left, right = parent.children[li], parent.children[li + 1]
        if left.leaf:
            left.keys.extend(right.keys)
            left.values.extend(right.values)
            left.next = right.next
            if right.next is not None:
                right.next.prev = left
        else:
            left.keys.append(parent.keys[li])
            left.keys.extend(right.keys)
            left.children.extend(right.children)
        parent.keys.pop(li)
        parent.children.pop(li + 1)
        self.tracer.count("merges")
        self.tracer.step("merge", node=left.id, removed=right.id)

    # range ---------------------------------------------------------------
    def range_query(self, lo, hi):
        """All (key, value) with lo <= key <= hi, by walking the leaf chain."""
        leaf = self._find_leaf(lo)
        out = []
        i = self._leaf_pos(leaf, lo)
        while leaf is not None:
            self.tracer.step("scan_leaf", node=leaf.id)
            self.tracer.count("leaves_scanned")
            while i < len(leaf.keys):
                k = leaf.keys[i]
                if hi < k:
                    return out
                out.append((k, leaf.values[i]))
                i += 1
            leaf, i = leaf.next, 0
        return out

    def items(self):
        node = self.root
        while not node.leaf:
            node = node.children[0]
        while node is not None:
            for i in range(len(node.keys)):
                yield node.keys[i], node.values[i]
            node = node.next

    def keys(self):
        return [k for k, _ in self.items()]

    def height(self):
        h, node = 0, self.root
        while not node.leaf:
            node, h = node.children[0], h + 1
        return h

    def __len__(self):
        return self._size

    # invariants ----------------------------------------------------------
    def check_invariants(self):
        leaves = []
        depths = []
        self._check(self.root, None, None, 0, leaves, depths, is_root=True)
        for d in depths:
            if d != depths[0]:
                raise AssertionError("leaves at different depths")
        # leaf chain matches left-to-right order, both directions
        for a, b in zip(leaves, leaves[1:]):
            if a.next is not b or b.prev is not a:
                raise AssertionError(f"broken leaf link {a.id} -> {b.id}")
        if leaves and (leaves[0].prev is not None or leaves[-1].next is not None):
            raise AssertionError("leaf chain ends are wrong")
        total = sum(len(l.keys) for l in leaves)
        if total != self._size:
            raise AssertionError(f"size {self._size} but {total} keys")
        ks = self.keys()
        for a, b in zip(ks, ks[1:]):
            if not a < b:
                raise AssertionError("keys out of order")
        return True

    def _check(self, node, lo, hi, depth, leaves, depths, is_root=False):
        for k in node.keys:
            if (lo is not None and k < lo) or (hi is not None and not k < hi):
                raise AssertionError(f"key {k!r} outside [{lo!r}, {hi!r})")
        if len(node.keys) > self.max_keys:
            raise AssertionError(f"node {node.id} overfull")
        if node.leaf:
            if not is_root and len(node.keys) < self.min_leaf:
                raise AssertionError(f"leaf {node.id} underfull")
            if len(node.keys) != len(node.values):
                raise AssertionError("keys/values length mismatch")
            leaves.append(node)
            depths.append(depth)
            return
        if len(node.children) != len(node.keys) + 1:
            raise AssertionError(f"node {node.id}: children != keys + 1")
        if not is_root and len(node.keys) < self.min_internal:
            raise AssertionError(f"internal {node.id} underfull")
        if is_root and len(node.keys) < 1:
            raise AssertionError("internal root with no keys")
        bounds = [lo] + node.keys + [hi]
        for i, c in enumerate(node.children):
            self._check(c, bounds[i], bounds[i + 1], depth + 1, leaves, depths)

    def snapshot(self, max_nodes=120):
        count = [0]

        def build(n):
            count[0] += 1
            d = {"id": n.id, "keys": [_s(k) for k in n.keys], "leaf": n.leaf, "children": []}
            if n.leaf:
                d["next"] = n.next.id if n.next else None
            else:
                for c in n.children:
                    if count[0] < max_nodes:
                        d["children"].append(build(c))
            return d

        return {"type": "tree", "kind": "bplus", "order": self.order, "size": self._size,
                "height": self.height(), "root": build(self.root)}


_MISSING = object()


def _s(v):
    if v is None or isinstance(v, (int, float, str, bool)):
        return v
    if isinstance(v, tuple):
        return " | ".join(str(x) for x in v)
    return str(v)

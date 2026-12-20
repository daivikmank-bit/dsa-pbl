"""Trie: prefix tree for station autocomplete by name or code.

Keys are lower-cased; each node has a fixed array of child slots, one per
allowed character (a-z, 0-9, space, '-', '.'). Other characters are skipped.
Each word end keeps a list of payloads (e.g. station codes), so "Pune" and
"PUNE" (the code) can both lead to the same station.

| Method                          | Time                                  |
| ------------------------------- | ------------------------------------- |
| insert(word, payload)           | O(L)                                  |
| contains(word)                  | O(L)                                  |
| starts_with(prefix, k)          | O(P + nodes visited until k found)    |
| fuzzy(word, max_edits=1)        | O(nodes visited * L), pruned by edits |
Space: O(total characters * A) for alphabet size A = 39.
"""

from core.sorting import merge_sort
from core.stack import Stack
from core.tracer import tracer_or_null

ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789 -."
A = len(ALPHABET)


def _slot(ch):
    o = ord(ch)
    if 97 <= o <= 122:
        return o - 97
    if 48 <= o <= 57:
        return 26 + o - 48
    if ch == " ":
        return 36
    if ch == "-":
        return 37
    if ch == ".":
        return 38
    return -1


def normalise(word):
    out = []
    for ch in word.lower():
        if _slot(ch) >= 0:
            out.append(ch)
    return "".join(out)


class _Node:
    __slots__ = ("children", "payloads", "terminal", "id")

    def __init__(self, node_id):
        self.children = [None] * A
        self.payloads = None  # list, created on first payload
        self.terminal = False
        self.id = node_id


class Trie:
    def __init__(self, tracer=None):
        self._next_id = 0
        self.root = self._new()
        self._words = 0
        self.tracer = tracer_or_null(tracer)

    def _new(self):
        n = _Node(self._next_id)
        self._next_id += 1
        return n

    def insert(self, word, payload=None):
        """O(L)."""
        w = normalise(word)
        if not w:
            return
        n = self.root
        for ch in w:
            s = _slot(ch)
            if n.children[s] is None:
                n.children[s] = self._new()
            n = n.children[s]
        if not n.terminal:
            n.terminal = True
            self._words += 1
        if payload is not None:
            if n.payloads is None:
                n.payloads = []
            if payload not in n.payloads:
                n.payloads.append(payload)

    def _walk(self, prefix):
        """Node reached by prefix, and the ids of nodes on the path."""
        n, path = self.root, [self.root.id]
        for ch in prefix:
            n = n.children[_slot(ch)]
            self.tracer.count("visits")
            if n is None:
                self.tracer.step("miss", char=ch, path=path)
                return None, path
            path.append(n.id)
            self.tracer.step("follow", char=ch, node=n.id)
        return n, path

    def contains(self, word):
        n, _ = self._walk(normalise(word))
        return n is not None and n.terminal

    __contains__ = contains

    def payloads(self, word):
        n, _ = self._walk(normalise(word))
        return list(n.payloads) if n is not None and n.payloads else []

    def starts_with(self, prefix, k=8):
        """Up to k (word, payloads) with this prefix, in alphabetical order."""
        p = normalise(prefix)
        node, path = self._walk(p)
        self.last_path = path
        if node is None:
            return []
        out = []
        # iterative DFS; push children in reverse so they pop in order
        st = Stack()
        st.push((node, p))
        while not st.is_empty() and len(out) < k:
            n, word = st.pop()
            self.tracer.count("visits")
            if n.terminal:
                out.append((word, list(n.payloads) if n.payloads else []))
            for s in range(A - 1, -1, -1):
                c = n.children[s]
                if c is not None:
                    st.push((c, word + ALPHABET[s]))
        self.tracer.step("collect", prefix=p, found=len(out))
        return out

    def fuzzy(self, word, max_edits=1, k=8):
        """Words within max_edits Levenshtein edits of ``word``.

        Walks the trie carrying one row of the edit-distance table per node;
        a branch is pruned as soon as every value in its row exceeds max_edits.
        Results are sorted by (distance, word).
        """
        w = normalise(word)
        first = list(range(len(w) + 1))
        found = []
        for s in range(A):
            c = self.root.children[s]
            if c is not None:
                self._fuzzy(c, ALPHABET[s], ALPHABET[s], w, first, max_edits, found)
        found = merge_sort(found, key=lambda t: (t[1], t[0]))
        return [(wd, d, pl) for wd, d, pl in found[:k]]

    def _fuzzy(self, node, ch, prefix, w, prev_row, max_edits, found):
        self.tracer.count("visits")
        cols = len(w) + 1
        row = [0] * cols
        row[0] = prev_row[0] + 1
        for i in range(1, cols):
            insert_cost = row[i - 1] + 1
            delete_cost = prev_row[i] + 1
            replace_cost = prev_row[i - 1] + (0 if w[i - 1] == ch else 1)
            row[i] = min(insert_cost, delete_cost, replace_cost)
        if row[-1] <= max_edits and node.terminal:
            found.append((prefix, row[-1], list(node.payloads) if node.payloads else []))
        if min(row) <= max_edits:
            for s in range(A):
                c = node.children[s]
                if c is not None:
                    self._fuzzy(c, ALPHABET[s], prefix + ALPHABET[s], w, row, max_edits, found)
        else:
            self.tracer.count("pruned")

    def __len__(self):
        return self._words

    def snapshot(self, prefix="", max_nodes=80):
        """The subtree under ``prefix`` (the path to it is highlighted)."""
        p = normalise(prefix)
        node, path = self._walk(p)
        if node is None:
            return {"type": "tree", "kind": "trie", "root": None, "path": path}
        count = [0]

        def build(n, label):
            count[0] += 1
            d = {"id": n.id, "label": label, "terminal": n.terminal, "children": []}
            for s in range(A):
                c = n.children[s]
                if c is not None and count[0] < max_nodes:
                    d["children"].append(build(c, ALPHABET[s]))
            return d

        return {"type": "tree", "kind": "trie", "prefix": p, "path": path,
                "root": build(node, p[-1] if p else "·")}

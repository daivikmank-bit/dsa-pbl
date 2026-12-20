import json
import math
import random

import pytest

from core.avl_tree import AVLTree
from core.bst import BST
from core.sorting import binary_search, lower_bound, merge_sort, upper_bound
from core.tracer import Tracer
from core.trie import Trie


# ---------------------------------------------------------------- BST
def test_bst_basic_and_delete_cases():
    t = BST()
    for k in [50, 30, 70, 20, 40, 60, 80, 65]:
        t.insert(k, str(k))
        t.check_invariants()
    assert t.search(40) == "40" and t.search(99) is None
    t.delete(20)   # leaf
    t.delete(60)   # one child
    t.delete(50)   # two children (root)
    t.check_invariants()
    assert t.keys() == [30, 40, 65, 70, 80]
    with pytest.raises(KeyError):
        t.delete(50)


def test_bst_skews_on_sorted_input():
    t = BST()
    for k in range(2000):  # iterative: no recursion limit trouble
        t.insert(k)
    assert t.height() == 1999
    json.dumps(t.snapshot(max_nodes=50))


def test_bst_random_vs_set():
    rnd = random.Random(8)
    t, naive = BST(), set()
    for _ in range(5000):
        k = rnd.randrange(500)
        if rnd.random() < 0.6:
            t.insert(k); naive.add(k)
        elif k in naive:
            t.delete(k); naive.discard(k)
        else:
            with pytest.raises(KeyError):
                t.delete(k)
    t.check_invariants()
    assert t.keys() == sorted(naive)


# ---------------------------------------------------------------- AVL
def test_avl_stays_balanced_on_sorted_input():
    tr = Tracer()
    t = AVLTree(tracer=tr)
    n = 2000
    for k in range(n):
        t.insert(k)
    t.check_invariants()
    assert t.height() <= 1.44 * math.log2(n + 2)
    assert tr.drain()["counters"]["rotations"] > 0


def test_avl_rotation_cases_counted():
    # LL, RR, LR, RL each need rotations
    for seq, rotations in [([3, 2, 1], 1), ([1, 2, 3], 1), ([3, 1, 2], 2), ([1, 3, 2], 2)]:
        tr = Tracer()
        t = AVLTree(tracer=tr)
        for k in seq:
            t.insert(k)
        t.check_invariants()
        assert t.root.key == 2
        assert tr.drain()["counters"]["rotations"] == rotations


def test_avl_queries():
    t = AVLTree()
    for k in [12951, 12002, 22691, 12627, 11301, 16526, 12430]:
        t.insert(k, f"T{k}")
    assert t.search(22691) == "T22691"
    assert [k for k, _ in t.range(12000, 13000)] == [12002, 12430, 12627, 12951]
    assert t.min()[0] == 11301 and t.max()[0] == 22691
    assert t.floor(12500)[0] == 12430 and t.ceiling(12500)[0] == 12627
    assert t.floor(1) is None and t.ceiling(99999) is None
    t.insert(12002, "overwritten")
    assert len(t) == 7 and t.search(12002) == "overwritten"
    snap = t.snapshot()
    json.dumps(snap)
    assert "balance" in snap["root"]


def test_avl_random_10k_vs_dict():
    rnd = random.Random(9)
    t, naive = AVLTree(), {}
    for step in range(10_000):
        k = rnd.randrange(3000)
        if rnd.random() < 0.6:
            t.insert(k, step); naive[k] = step
        elif k in naive:
            assert t.delete(k) == naive.pop(k)
        else:
            with pytest.raises(KeyError):
                t.delete(k)
        if step % 1000 == 0:
            t.check_invariants()
    t.check_invariants()
    assert t.inorder() == sorted(naive.items())
    lo, hi = 500, 1500
    assert t.range(lo, hi) == sorted((k, v) for k, v in naive.items() if lo <= k <= hi)


# ---------------------------------------------------------------- Trie
STATIONS = [
    ("NDLS", "New Delhi"), ("SBC", "Bengaluru City"), ("YPR", "Yesvantpur"),
    ("BPL", "Bhopal"), ("PUNE", "Pune"), ("BCT", "Mumbai Central"),
    ("BBS", "Bhubaneswar"), ("BZA", "Vijayawada"),
]


def _station_trie():
    t = Trie()
    for code, name in STATIONS:
        t.insert(name, code)
        t.insert(code, code)
    return t


def test_trie_prefix_search():
    t = _station_trie()
    words = [w for w, _ in t.starts_with("b")]
    assert words == sorted(words)
    assert "bengaluru city" in words and "bhopal" in words and "bbs" in words
    assert t.starts_with("Ben") == [("bengaluru city", ["SBC"])]
    assert t.starts_with("xyz") == []
    assert len(t.starts_with("b", k=2)) == 2
    assert t.contains("PUNE") and not t.contains("pun")
    assert t.payloads("pune") == ["PUNE"]


def test_trie_fuzzy_one_edit():
    t = _station_trie()
    res = t.fuzzy("Bhopla", max_edits=2)  # transposition = 2 edits
    assert res[0][0] == "bhopal"
    res = t.fuzzy("Pume", max_edits=1)
    assert res[0][:2] == ("pune", 1)
    res = t.fuzzy("bengalru city", max_edits=1)  # missing letter
    assert res and res[0][0] == "bengaluru city" and res[0][2] == ["SBC"]
    assert t.fuzzy("qqqqqq", max_edits=1) == []


def test_trie_fuzzy_matches_brute_force():
    rnd = random.Random(10)
    alphabet = "abc"
    words = {"".join(rnd.choice(alphabet) for _ in range(rnd.randint(1, 6))) for _ in range(200)}
    t = Trie()
    for w in words:
        t.insert(w)

    def lev(a, b):
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            cur = [i]
            for j, cb in enumerate(b, 1):
                cur.append(min(cur[-1] + 1, prev[j] + 1, prev[j - 1] + (ca != cb)))
            prev = cur
        return prev[-1]

    for _ in range(50):
        q = "".join(rnd.choice(alphabet) for _ in range(rnd.randint(1, 6)))
        got = {w for w, _, _ in t.fuzzy(q, max_edits=1, k=10_000)}
        assert got == {w for w in words if lev(q, w) <= 1}


def test_trie_snapshot_shows_path():
    t = _station_trie()
    snap = t.snapshot("bh")
    json.dumps(snap)
    assert len(snap["path"]) == 3 and snap["root"]["label"] == "h"


# ---------------------------------------------------------------- sorting
def test_merge_sort_stable_and_reverse():
    rows = [("b", 2), ("a", 1), ("c", 2), ("d", 1)]
    assert merge_sort(rows, key=lambda r: r[1]) == [("a", 1), ("d", 1), ("b", 2), ("c", 2)]
    assert merge_sort(rows, key=lambda r: r[1], reverse=True) == [("b", 2), ("c", 2), ("a", 1), ("d", 1)]
    assert merge_sort([]) == []
    rnd = random.Random(11)
    data = [rnd.randint(-1000, 1000) for _ in range(5000)]
    assert merge_sort(data) == sorted(data)


def test_binary_search_family():
    arr = [1, 3, 3, 3, 7, 9]
    assert lower_bound(arr, 3) == 1 and upper_bound(arr, 3) == 4
    assert lower_bound(arr, 4) == 4 and lower_bound(arr, 100) == 6
    assert binary_search(arr, 7) == 4 and binary_search(arr, 4) == -1
    times = [("06:00", "A"), ("09:30", "B"), ("14:15", "C")]
    assert lower_bound(times, "09:00", key=lambda t: t[0]) == 1


def test_count_inversions_matches_brute_force():
    import random
    from core.sorting import count_inversions
    rnd = random.Random(7)
    assert count_inversions([]) == 0 and count_inversions([5]) == 0
    assert count_inversions([1, 2, 3]) == 0 and count_inversions([3, 2, 1]) == 3
    assert count_inversions([2, 2, 1]) == 2          # equal values are not inversions
    for _ in range(200):
        a = [rnd.randrange(20) for _ in range(rnd.randrange(30))]
        brute = sum(1 for i in range(len(a)) for j in range(i + 1, len(a)) if a[i] > a[j])
        assert count_inversions(a) == brute

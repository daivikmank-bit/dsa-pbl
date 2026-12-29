import json
import random

import pytest

from core.bst import BST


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

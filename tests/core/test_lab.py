"""The lab programmes as RailFix uses them: each checked against a plain Python model."""

import json
import random

import pytest

from core.binary_heap import heap_sort
from core.binary_tree import BinaryTree
from core.bst import BST
from core.circular_queue import CircularLinkedQueue, QueueEmpty, QueueFull, SlidingWindowLimiter
from core.expression_tree import ExpressionTree, FormulaError, evaluate_prefix
from core.hash_table import HashTable
from core.messaging import MessageCenter
from core.tracer import Tracer


# ---------------------------------------------------------------- Lab 5: queue on a circular linked list
def test_queue_fifo_and_tail_points_to_head():
    q = CircularLinkedQueue()
    for x in "abc":
        q.enqueue(x)
    assert q._tail.value == "c" and q._tail.next.value == "a"     # circular: tail.next is the head
    assert q.peek() == "a" and q.peek_back() == "c" and len(q) == 3
    assert [q.dequeue() for _ in range(3)] == ["a", "b", "c"]
    assert q.is_empty() and q._tail is None
    with pytest.raises(QueueEmpty):
        q.dequeue()
    with pytest.raises(QueueEmpty):
        q.peek()


def test_queue_single_node_points_to_itself():
    q = CircularLinkedQueue()
    q.enqueue(1)
    assert q._tail.next is q._tail
    assert q.dequeue() == 1 and q._tail is None


def test_queue_capacity_remove_and_position():
    q = CircularLinkedQueue(capacity=3, key=lambda e: e["id"])
    for i in range(3):
        q.enqueue({"id": f"P{i}"})
    assert q.is_full() and q.try_enqueue({"id": "P9"}) is False
    with pytest.raises(QueueFull):
        q.enqueue({"id": "P9"})
    assert q.position_of("P1") == 1
    assert q.remove("P2")["id"] == "P2"          # removing the tail moves the tail back
    assert q.peek_back()["id"] == "P1" and q._tail.next.value["id"] == "P0"
    assert q.remove("nope") is None
    assert q.front(5) == [{"id": "P0"}, {"id": "P1"}] and q.front(0) == []


def test_queue_random_vs_list():
    rnd = random.Random(11)
    q, naive = CircularLinkedQueue(), []
    for i in range(5000):
        r = rnd.random()
        if r < 0.5:
            q.enqueue(i)
            naive.append(i)
        elif r < 0.8 and naive:
            assert q.dequeue() == naive.pop(0)
        elif naive:
            x = naive[rnd.randrange(len(naive))]
            naive.remove(x)
            assert q.remove(x) == x
        assert len(q) == len(naive) and q.to_list() == naive
    json.dumps(q.snapshot())


def test_sliding_window_limiter():
    lim = SlidingWindowLimiter(limit=3, window=1000)  # 3 requests per second
    assert [lim.allow(t) for t in (0, 100, 200, 300)] == [True, True, True, False]
    assert lim.allow(999) is False
    assert lim.allow(1000) is True   # request at 0 has left the window
    assert lim.allow(1100) is True   # request at 100 has left
    assert lim.allow(1150) is False


# ---------------------------------------------------------------- Lab 6: double hashing / linear probing
@pytest.mark.parametrize("probing", ["double", "linear"])
def test_hash_open_addressing_random_vs_dict(probing):
    rnd = random.Random(3)
    h, naive = HashTable(probing=probing), {}
    for _ in range(20_000):
        k = rnd.randrange(3000)
        r = rnd.random()
        if r < 0.5:
            h[k] = r
            naive[k] = r
        elif r < 0.75:
            assert h.get(k) == naive.get(k)
        else:
            assert h.pop(k, None) == naive.pop(k, None)
        assert h.load_factor() <= 0.6
    assert len(h) == len(naive) and dict(h.items()) == naive


def test_tombstone_keeps_later_keys_findable():
    # three keys forced onto one probe sequence by a tiny table with linear probing
    h = HashTable(capacity=8, probing="linear")
    keys = []
    k = 0
    while len(keys) < 3:
        if h._probe(k).__next__() == 0:
            keys.append(k)
        k += 1
    for key in keys:
        h.put(key, key)
    h.delete(keys[0])                       # leaves a tombstone in front of the others
    assert h.get(keys[1]) == keys[1] and h.get(keys[2]) == keys[2]
    snap = h.snapshot()
    assert snap["tombstones"] == 1 and any(s["state"] == "deleted" for s in snap["slots"])
    h.put(keys[0], "back")                  # re-insert reuses the tombstone
    assert h.snapshot()["tombstones"] == 0 and h.get(keys[0]) == "back"


def test_double_hashing_step_differs_per_key():
    h = HashTable(capacity=64, probing="double")
    paths = {tuple(list(h._probe(k))[:3]) for k in range(200)}
    steps = {(p[1] - p[0]) % 64 for p in paths}
    assert len(steps) > 4 and all(s % 2 == 1 for s in steps)   # odd steps: every slot reachable


def test_probe_trace_shows_each_slot():
    t = Tracer()
    h = HashTable(tracer=t)
    for i in range(30):
        h.put(f"PNR{i}", i)
    t.drain()
    h.get("PNR7")
    ops = [s["op"] for s in t.drain()["steps"]]
    assert ops[0] == "hash" and "probe" in ops


# ---------------------------------------------------------------- Lab 7: priority queue
def test_heap_sort_stable_both_ways():
    rnd = random.Random(5)
    xs = [(rnd.randrange(10), i) for i in range(500)]
    assert heap_sort(xs, key=lambda x: x[0]) == sorted(xs, key=lambda x: x[0])
    assert heap_sort(xs, key=lambda x: x[0], reverse=True) == sorted(xs, key=lambda x: x[0], reverse=True)
    assert heap_sort([]) == [] and heap_sort([3, 1, 2]) == [1, 2, 3]


# ---------------------------------------------------------------- Lab 10: binary search tree
def _random_bst(n=2000, seed=3):
    rnd = random.Random(seed)
    keys = rnd.sample(range(10_000), n)
    t = BST()
    for k in keys:
        t.insert(k, str(k))
    return t, sorted(keys)


def test_bst_range_floor_ceiling_vs_sorted():
    t, ks = _random_bst()
    assert t.range(100, 500) == [(k, str(k)) for k in ks if 100 <= k <= 500]
    assert t.range(20_000, 30_000) == []
    for x in (-5, 0, 4999, 5000, 9999, 20_000):
        below = [k for k in ks if k <= x]
        above = [k for k in ks if k >= x]
        assert t.floor(x) == ((below[-1], str(below[-1])) if below else None)
        assert t.ceiling(x) == ((above[0], str(above[0])) if above else None)
    assert t.min()[0] == ks[0] and t.max()[0] == ks[-1]


def test_bst_traversals():
    t = BST()
    for k in [50, 30, 70, 20, 40, 60, 80]:
        t.insert(k)
    keys = lambda rows: [k for k, _ in rows]  # noqa: E731
    assert keys(t.inorder()) == [20, 30, 40, 50, 60, 70, 80]
    assert keys(t.preorder()) == [50, 30, 20, 40, 70, 60, 80]
    assert keys(t.postorder()) == [20, 40, 30, 60, 80, 70, 50]
    assert keys(t.levelorder()) == [50, 30, 70, 20, 40, 60, 80]


def test_bst_prefix_is_a_key_range():
    t = BST()
    for w in ["bengaluru", "bengal", "belgaum", "pune", "benaulim", "bhopal"]:
        t.insert(w, w)
    assert [k for k, _ in t.prefix("ben")] == ["benaulim", "bengal", "bengaluru"]
    assert t.prefix("ben", k=1) == [("benaulim", "benaulim")]
    assert t.prefix("zz") == []


def test_bst_build_balanced_height():
    for n in (1, 2, 7, 100, 1000):
        t = BST.build_balanced([(k, k) for k in range(n)])
        assert t.keys() == list(range(n))
        assert t.height() == (n.bit_length() - 1)   # floor(log2 n)
    assert len(BST.build_balanced([])) == 0


# ---------------------------------------------------------------- Lab 9: binary tree operations
def _zones():
    t = BinaryTree("IR", "Indian Railways")
    t.add_child("IR", "CR", "Central")
    t.add_child("IR", "WR", "Western")
    t.add_child("CR", "CR/Pune", "Pune")
    t.add_child("CR/Pune", "PUNE", "Pune Jn")
    t.add_child("CR", "CR/Mumbai", "Mumbai")
    t.add_child("WR", "BCT", "Mumbai Central")
    return t


def test_binary_tree_left_child_right_sibling():
    t = _zones()
    cr = t.find("CR")
    assert cr.left.id == "CR/Pune" and cr.left.right.id == "CR/Mumbai" and cr.right.id == "WR"
    assert [c.id for c in t.root.children()] == ["CR", "WR"]
    assert t.path_to("PUNE") == ["IR", "CR", "CR/Pune", "PUNE"]
    assert t.subtree_count("CR") == 4 and len(t) == 7


def test_binary_tree_traversals_height_leaves():
    t = _zones()
    assert t.binary_preorder() == ["IR", "CR", "CR/Pune", "PUNE", "CR/Mumbai", "WR", "BCT"]
    assert t.binary_inorder() == ["PUNE", "CR/Pune", "CR/Mumbai", "CR", "BCT", "WR", "IR"]
    assert t.binary_postorder() == ["PUNE", "CR/Mumbai", "CR/Pune", "BCT", "WR", "CR", "IR"]
    assert t.binary_levelorder() == ["IR", "CR", "CR/Pune", "WR", "PUNE", "CR/Mumbai", "BCT"]
    assert t.binary_height() == 3
    assert t.count_leaves() == 3          # PUNE, CR/Mumbai, BCT: no left, no right
    snap = t.binary_snapshot()
    json.dumps(snap)
    assert snap["kind"] == "binary" and snap["root"]["label"] == "Indian Railways"


# ---------------------------------------------------------------- Labs 1, 2, 8: stack, prefix, expression tree
@pytest.mark.parametrize("formula", [
    "max(min_fare, km * rate) + gst * km",
    "-(a - b) ^ 2 / ceil(c)",
    "round(a * 1.05) - min(b, 3)",
    "a - b - c",
    "2 ^ 3 ^ 2",
])
def test_prefix_evaluation_matches_tree(formula):
    env = dict(min_fare=50, km=120, rate=0.6, gst=0.05, a=7.3, b=2, c=1.5)
    t = ExpressionTree.from_infix(formula)
    assert evaluate_prefix(t.to_prefix(), env) == pytest.approx(t.evaluate(env))


def test_prefix_form_and_errors():
    t = ExpressionTree.from_infix("a + b * c")
    assert t.to_prefix() == ["+", "a", "*", "b", "c"]
    assert evaluate_prefix(["-", "10", "4"], {}) == 6          # first popped is the first argument
    with pytest.raises(FormulaError):
        evaluate_prefix(["+", "1"], {})
    with pytest.raises(FormulaError):
        evaluate_prefix(["1", "2"], {})
    with pytest.raises(FormulaError):
        evaluate_prefix(["x"], {})


# ---------------------------------------------------------------- Lab 3: messaging system
def test_messages_arrive_in_send_order_per_recipient():
    m = MessageCenter()
    m.send("P1", "BOOK", "booked")
    m.send("P2", "BOOK", "booked too")
    m.send("P1", "PROMOTE", "WL -> RAC")
    assert m.pending() == 3 and m.inbox("P1") == []         # nothing delivered yet
    delivered = m.deliver()
    assert [d["id"] for d in delivered] == [1, 2, 3] and m.pending() == 0
    assert [x["kind"] for x in m.inbox("P1")] == ["BOOK", "PROMOTE"]
    assert m.unread("P1") == 2
    m.mark_read("P1")
    assert m.unread("P1") == 0 and m.unread("P2") == 1
    json.dumps(m.snapshot("P1"))


def test_inbox_is_bounded_and_drops_oldest():
    m = MessageCenter(inbox_limit=3)
    for i in range(5):
        m.send("P1", "X", f"m{i}")
    m.deliver()
    assert [x["text"] for x in m.inbox("P1")] == ["m2", "m3", "m4"]

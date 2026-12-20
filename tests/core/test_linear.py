import json
import random

import pytest

from core.array2d import SeatMatrix
from core.bitarray import BitArray
from core.circular_queue import CircularQueue, QueueFull, QueueEmpty as CQEmpty
from core.deque import Deque, DequeEmpty, SlidingWindowLimiter
from core.linked_list import RouteList
from core.queue import LinkedQueue, QueueEmpty
from core.stack import Stack, StackEmpty
from core.tracer import Tracer


# ---------------------------------------------------------------- SeatMatrix
def test_seat_matrix_get_set_row():
    m = SeatMatrix(3, 4, fill=0, coach_labels=["S1", "S2", "S3"])
    m.set(1, 2, "x")
    assert m.get(1, 2) == "x"
    assert m.row(1) == [0, 0, "x", 0]
    assert m.row(0) == [0, 0, 0, 0]
    with pytest.raises(IndexError):
        m.get(3, 0)
    with pytest.raises(IndexError):
        m.set(0, 4, 1)
    snap = m.snapshot()
    assert snap["rows"] == 3 and snap["cells"][1][2] == "x"
    json.dumps(snap)


def test_seat_matrix_rejects_bad_dimensions():
    with pytest.raises(ValueError):
        SeatMatrix(0, 5)


# ---------------------------------------------------------------- BitArray
def test_bitarray_basic():
    b = BitArray(10)
    assert not b.any_in(0, 9)
    b.set_range(3, 5)
    assert b.to_string() == "0001110000"
    assert b.any_in(5, 9) and not b.any_in(6, 9)
    assert b.all_in(3, 5) and not b.all_in(2, 5)
    b.clear(4)
    assert b.to_string() == "0001010000"
    assert b.count() == 2
    with pytest.raises(IndexError):
        b.get(10)
    with pytest.raises(ValueError):
        b.set_range(5, 3)


def test_bitarray_free_gap():
    b = BitArray(10)
    b.set_range(2, 2)
    b.set_range(7, 8)
    # free run around 4..5 is 3..6 -> 4 long
    assert b.free_gap(4, 5) == 4
    assert b.free_gap(0, 0) == 2
    assert b.free_gap(9, 9) == 1


def test_bitarray_random_vs_naive_across_words():
    rnd = random.Random(1)
    n = 200  # spans 4 words
    b, naive = BitArray(n), [False] * n
    for _ in range(3000):
        i = rnd.randrange(n)
        j = rnd.randrange(i, min(n, i + 90))
        op = rnd.randrange(4)
        if op == 0:
            b.set_range(i, j)
            for k in range(i, j + 1):
                naive[k] = True
        elif op == 1:
            b.clear_range(i, j)
            for k in range(i, j + 1):
                naive[k] = False
        elif op == 2:
            assert b.any_in(i, j) == any(naive[i:j + 1])
        else:
            assert b.all_in(i, j) == all(naive[i:j + 1])
    assert b.count() == sum(naive)
    assert b.copy().to_string() == b.to_string()


# ---------------------------------------------------------------- RouteList
def test_route_list_ops():
    r = RouteList(key=lambda s: s["code"])
    for c in ["NDLS", "BPL", "PUNE", "SBC"]:
        r.append_stop({"code": c})
    assert [s["code"] for s in r] == ["NDLS", "BPL", "PUNE", "SBC"]
    n = r.find("BPL")
    r.insert_after(n, {"code": "NGP"})
    assert r.index_of("NGP") == 2
    assert [s["code"] for s in r.slice("BPL", "PUNE")] == ["BPL", "NGP", "PUNE"]
    assert r.slice("PUNE", "BPL") is None  # wrong direction
    assert r.slice("XXX", "BPL") is None
    r.remove(r.find("NDLS"))
    r.remove(r.find("SBC"))
    assert [s["code"] for s in r] == ["BPL", "NGP", "PUNE"]
    assert [s["code"] for s in r.reversed_list()] == ["PUNE", "NGP", "BPL"]
    assert len(r) == 3
    json.dumps(r.snapshot())


def test_route_list_remove_only_node():
    r = RouteList()
    n = r.append_stop("A")
    r.remove(n)
    assert r.head is None and r.tail is None and len(r) == 0
    r.append_stop("B")
    assert r.to_list() == ["B"]


# ---------------------------------------------------------------- Stack
def test_stack_lifo_and_growth():
    t = Tracer()
    s = Stack(capacity=2, tracer=t)
    for i in range(10):
        s.push(i)
    assert len(s) == 10 and s.peek() == 9
    assert [s.pop() for _ in range(10)] == list(range(9, -1, -1))
    assert s.is_empty()
    with pytest.raises(StackEmpty):
        s.pop()
    with pytest.raises(StackEmpty):
        s.peek()
    ops = [st["op"] for st in t.drain()["steps"]]
    assert "grow" in ops and ops.count("push") == 10


# ---------------------------------------------------------------- CircularQueue
def test_circular_queue_wraps_and_fills():
    q = CircularQueue(3)
    q.enqueue("a"); q.enqueue("b"); q.enqueue("c")
    assert q.is_full()
    with pytest.raises(QueueFull):
        q.enqueue("d")
    assert not q.try_enqueue("d")
    assert q.dequeue() == "a"
    q.enqueue("d")  # wraps into slot 0
    assert q.to_list() == ["b", "c", "d"]
    assert q.position_of("d") == 2 and q.position_of("z") == -1
    snap = q.snapshot()
    assert snap["head"] == 1 and snap["tail"] == 1 and snap["size"] == 3
    while not q.is_empty():
        q.dequeue()
    with pytest.raises(CQEmpty):
        q.dequeue()


def test_circular_queue_random_vs_list():
    rnd = random.Random(2)
    q, naive = CircularQueue(7), []
    for i in range(5000):
        if rnd.random() < 0.55:
            ok = q.try_enqueue(i)
            assert ok == (len(naive) < 7)
            if ok:
                naive.append(i)
        elif naive:
            assert q.dequeue() == naive.pop(0)
        assert q.to_list() == naive


# ---------------------------------------------------------------- LinkedQueue
def test_linked_queue_fifo_and_remove():
    q = LinkedQueue(key=lambda p: p["pnr"])
    for p in ["1", "2", "3", "4"]:
        q.enqueue({"pnr": p})
    assert q.position_of("3") == 2
    assert q.remove("4")["pnr"] == "4"  # tail removal
    q.enqueue({"pnr": "5"})
    assert [p["pnr"] for p in q] == ["1", "2", "3", "5"]
    assert q.remove("1")["pnr"] == "1"  # head removal
    assert q.remove("nope") is None
    assert q.remove_first_where(lambda p: p["pnr"] > "2")["pnr"] == "3"
    assert [q.dequeue()["pnr"] for _ in range(2)] == ["2", "5"]
    assert q.is_empty()
    with pytest.raises(QueueEmpty):
        q.dequeue()
    q.enqueue({"pnr": "9"})  # tail was reset correctly
    assert q.peek()["pnr"] == "9"


def test_linked_queue_random_vs_list():
    rnd = random.Random(3)
    q, naive = LinkedQueue(), []
    for i in range(5000):
        r = rnd.random()
        if r < 0.5:
            q.enqueue(i); naive.append(i)
        elif r < 0.8 and naive:
            assert q.dequeue() == naive.pop(0)
        elif naive:
            x = rnd.choice(naive)
            assert q.remove(x) == x
            naive.remove(x)
        assert len(q) == len(naive)
    assert q.to_list() == naive


# ---------------------------------------------------------------- Deque
def test_deque_both_ends_random():
    rnd = random.Random(4)
    d, naive = Deque(capacity=2), []
    for i in range(5000):
        op = rnd.randrange(4)
        if op == 0:
            d.push_back(i); naive.append(i)
        elif op == 1:
            d.push_front(i); naive.insert(0, i)
        elif op == 2 and naive:
            assert d.pop_front() == naive.pop(0)
        elif op == 3 and naive:
            assert d.pop_back() == naive.pop()
        if naive:
            assert d.peek_front() == naive[0] and d.peek_back() == naive[-1]
    assert d.to_list() == naive


def test_deque_empty_errors():
    d = Deque()
    for fn in (d.pop_front, d.pop_back, d.peek_front, d.peek_back):
        with pytest.raises(DequeEmpty):
            fn()


def test_sliding_window_limiter():
    lim = SlidingWindowLimiter(limit=3, window=1000)  # 3 requests per second
    assert [lim.allow(t) for t in (0, 100, 200, 300)] == [True, True, True, False]
    assert lim.allow(999) is False
    assert lim.allow(1000) is True   # request at 0 has left the window
    assert lim.allow(1100) is True   # request at 100 has left
    assert lim.allow(1150) is False


def test_circular_queue_front_and_pointers_after_wrap():
    from core.circular_queue import CircularQueue
    q = CircularQueue(4)
    for x in "abcd":
        q.enqueue(x)
    q.dequeue()
    q.dequeue()
    q.enqueue("e")                       # wraps to slot 0
    assert q.front(2) == ["c", "d"] and q.front(10) == ["c", "d", "e"]
    assert q.pointers() == (2, 1, 3)
    assert q.front(0) == []

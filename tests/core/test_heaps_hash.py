import json
import random

import pytest
from hypothesis import given, strategies as st

from core.binary_heap import HeapEmpty, MaxHeap, MinHeap
from core.hash_table import HashTable, make_pnr, rf_hash
from core.indexed_pq import IndexedPriorityQueue, PQEmpty
from core.tracer import Tracer


# ---------------------------------------------------------------- heaps
def test_min_heap_basic():
    h = MinHeap()
    for x in [5, 3, 8, 1, 9, 2]:
        h.push(x)
        h.check_invariants()
    assert h.peek() == 1
    assert [h.pop() for _ in range(6)] == [1, 2, 3, 5, 8, 9]
    with pytest.raises(HeapEmpty):
        h.pop()


def test_max_heap_with_key():
    h = MaxHeap(key=lambda p: p["priority"])
    for i, pr in enumerate([2, 9, 4, 9, 1]):
        h.push({"id": i, "priority": pr})
    assert [h.pop()["priority"] for _ in range(5)] == [9, 9, 4, 2, 1]


def test_heapify_is_linear_build():
    t = Tracer()
    h = MinHeap(tracer=t)
    data = list(range(1000, 0, -1))
    h.heapify(data)
    h.check_invariants()
    # bottom-up build does fewer than 2n comparisons; n pushes would do ~n log n
    assert t.drain()["counters"]["comparisons"] < 2 * len(data)
    assert h.pop() == 1


def test_decrease_key_and_remove_at():
    h = MinHeap(key=lambda t: t[0])
    for x in [(10, "a"), (20, "b"), (30, "c"), (40, "d")]:
        h.push(x)
    i = h.index_where(lambda t: t[1] == "d")
    h.decrease_key(i, (5, "d"))
    h.check_invariants()
    assert h.peek() == (5, "d")
    with pytest.raises(ValueError):
        h.decrease_key(0, (99, "d"))
    i = h.index_where(lambda t: t[1] == "b")
    assert h.remove_at(i) == (20, "b")
    h.check_invariants()
    assert [h.pop()[1] for _ in range(len(h))] == ["d", "a", "c"]


def test_pushpop():
    h = MinHeap.from_items([4, 6, 8])
    assert h.pushpop(1) == 1
    assert h.pushpop(5) == 4
    assert h.items()[0] == 5


@given(st.lists(st.tuples(st.sampled_from(["push", "pop", "remove"]), st.integers(-50, 50)), max_size=200))
def test_heap_matches_sorted_list(ops):
    h, naive = MinHeap(), []
    for op, x in ops:
        if op == "push":
            h.push(x); naive.append(x)
        elif op == "pop" and naive:
            naive.sort()
            assert h.pop() == naive.pop(0)
        elif op == "remove" and naive:
            i = h.index_where(lambda v: v == x)
            if i >= 0:
                h.remove_at(i); naive.remove(x)
        h.check_invariants()
    naive.sort()
    assert [h.pop() for _ in range(len(h))] == naive


def test_heap_random_10k_vs_naive():
    rnd = random.Random(5)
    h, naive = MaxHeap(), []
    for _ in range(10_000):
        if rnd.random() < 0.6 or not naive:
            x = rnd.randint(0, 10**6)
            h.push(x); naive.append(x)
        else:
            m = max(naive)
            naive.remove(m)
            assert h.pop() == m
    h.check_invariants()


# ---------------------------------------------------------------- indexed PQ
def test_indexed_pq_update_both_ways():
    pq = IndexedPriorityQueue()
    for name, p in [("NDLS", 0), ("BPL", 700), ("PUNE", 1500), ("SBC", 2400)]:
        pq.push(name, p)
    pq.update("SBC", 100)      # decrease
    pq.update("BPL", 2000)     # increase
    pq.check_invariants()
    assert "SBC" in pq and pq.priority_of("SBC") == 100
    assert [pq.pop()[0] for _ in range(4)] == ["NDLS", "SBC", "PUNE", "BPL"]
    with pytest.raises(PQEmpty):
        pq.pop()
    with pytest.raises(KeyError):
        pq.update("NDLS", 1)


def test_indexed_pq_ties_are_fifo():
    pq = IndexedPriorityQueue()
    for x in "abcde":
        pq.push(x, 1)
    assert "".join(pq.pop()[0] for _ in range(5)) == "abcde"


def test_indexed_pq_random_vs_naive():
    rnd = random.Random(6)
    pq, naive = IndexedPriorityQueue(), {}
    for step in range(5000):
        r = rnd.random()
        if r < 0.4:
            k = rnd.randrange(300)
            p = rnd.randrange(1000)
            pq.push_or_update(k, p); naive[k] = p
        elif r < 0.7 and naive:
            k = rnd.choice(list(naive))
            p = rnd.randrange(1000)
            pq.update(k, p); naive[k] = p
        elif naive:
            item, p = pq.pop()
            assert p == min(naive.values()) and naive.pop(item) == p
        if step % 500 == 0:
            pq.check_invariants()
    pq.check_invariants()


# ---------------------------------------------------------------- hash table
def test_hash_table_put_get_delete_resize():
    h = HashTable()
    for i in range(1000):
        h.put(f"PNR{i}", i)
        assert h.load_factor() <= 0.75
    assert len(h) == 1000 and h.resizes >= 7
    assert h.get("PNR500") == 500 and h["PNR999"] == 999
    h.put("PNR500", -1)
    assert h.get("PNR500") == -1 and len(h) == 1000
    assert h.delete("PNR500") == -1
    assert "PNR500" not in h and h.get("PNR500", "none") == "none"
    with pytest.raises(KeyError):
        h.delete("PNR500")
    with pytest.raises(KeyError):
        h["missing"]
    assert sorted(h.keys()) == sorted(f"PNR{i}" for i in range(1000) if i != 500)


def test_hash_table_mixed_keys_and_setdefault():
    h = HashTable()
    h[("12951", "2027-01-15", "3A")] = "train-date-class"
    h[42] = "int"
    h[True] = "bool"
    assert h[("12951", "2027-01-15", "3A")] == "train-date-class"
    assert h[42] == "int" and h[True] == "bool"
    lst = h.setdefault("wl", list)
    lst.append(1)
    assert h.setdefault("wl", list) == [1]
    with pytest.raises(TypeError):
        h.put(["list"], 1)


def test_hash_function_is_deterministic():
    # Must not depend on PYTHONHASHSEED: the demo shows these numbers.
    assert rf_hash("NDLS") == rf_hash("NDLS")
    assert rf_hash("") == 0xCBF29CE484222325


def test_hash_table_random_vs_dict():
    rnd = random.Random(7)
    h, naive = HashTable(), {}
    for _ in range(10_000):
        k = rnd.randrange(2000)
        r = rnd.random()
        if r < 0.5:
            h[k] = r; naive[k] = r
        elif r < 0.75:
            assert h.get(k) == naive.get(k)
        else:
            assert h.pop(k, None) == naive.pop(k, None)
    assert len(h) == len(naive)
    assert dict(h.items()) == naive


def test_pnr_format():
    p = make_pnr("12951", "0115", 7)
    assert len(p) == 10 and p.isdigit() and p[3:7] == "0115" and p.endswith("007")
    assert make_pnr("12951", "0115", 7) == p
    with pytest.raises(ValueError):
        make_pnr("12951", "0115", 1000)


def test_hash_snapshot_is_json():
    h = HashTable()
    for i in range(20):
        h.put(str(i), i)
    snap = h.snapshot()
    json.dumps(snap)
    assert snap["size"] == 20
    focus = h.snapshot(focus_key="7")
    assert "7" in focus["buckets"][0]["chain"]

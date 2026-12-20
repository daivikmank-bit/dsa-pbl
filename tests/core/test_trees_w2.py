import json
import random

import pytest
from hypothesis import given, settings, strategies as st

from core.bplus_tree import BPlusTree
from core.expression_tree import ExpressionTree, FormulaError, to_postfix, tokenize
from core.fenwick_tree import FenwickTree
from core.interval_tree import IntervalTree
from core.nary_tree import NaryTree
from core.segment_tree import SegmentTree
from core.tracer import Tracer


# ---------------------------------------------------------------- B+ tree
def test_bplus_small_inserts_split_and_link():
    tr = Tracer()
    t = BPlusTree(order=4, tracer=tr)
    for k in [10, 20, 5, 6, 12, 30, 7, 17]:
        t.insert(k, f"v{k}")
        t.check_invariants()
    assert t.keys() == [5, 6, 7, 10, 12, 17, 20, 30]
    assert t.search(12) == "v12" and t.search(13) is None
    assert t.height() >= 1
    assert tr.drain()["counters"]["splits"] >= 2
    assert t.range_query(6, 17) == [(6, "v6"), (7, "v7"), (10, "v10"), (12, "v12"), (17, "v17")]
    assert t.range_query(31, 40) == [] and t.range_query(0, 4) == []
    json.dumps(t.snapshot())


def test_bplus_date_keys_range_scan():
    t = BPlusTree()
    for day in range(10, 25):
        for n in range(3):
            t.insert((f"2027-01-{day}", f"PNR{day}{n}"), n)
    got = t.range_query(("2027-01-12",), ("2027-01-14", "~"))
    assert len(got) == 9
    assert got[0][0] == ("2027-01-12", "PNR120") and got[-1][0] == ("2027-01-14", "PNR142")


def test_bplus_delete_borrow_and_merge():
    t = BPlusTree(order=4)
    keys = list(range(1, 41))
    for k in keys:
        t.insert(k, k)
    tr = Tracer()
    t.tracer = tr
    for k in keys[::2] + keys[1::2][:-1]:
        assert t.delete(k) == k
        t.check_invariants()
    c = tr.drain()["counters"]
    assert c.get("merges", 0) > 0 and c.get("borrows", 0) > 0
    assert t.keys() == [40] and t.height() == 0
    with pytest.raises(KeyError):
        t.delete(1)
    t.delete(40)
    assert len(t) == 0 and t.keys() == []
    t.insert(3, "again")
    assert t.search(3) == "again"


@pytest.mark.parametrize("order", [3, 4, 5, 7])
def test_bplus_random_vs_dict(order):
    rnd = random.Random(order)
    t, naive = BPlusTree(order=order), {}
    for step in range(4000):
        k = rnd.randrange(600)
        r = rnd.random()
        if r < 0.55:
            t.insert(k, step); naive[k] = step
        elif r < 0.9:
            if k in naive:
                assert t.delete(k) == naive.pop(k)
            else:
                with pytest.raises(KeyError):
                    t.delete(k)
        else:
            lo, hi = sorted((rnd.randrange(600), rnd.randrange(600)))
            assert t.range_query(lo, hi) == sorted((a, b) for a, b in naive.items() if lo <= a <= hi)
        t.check_invariants()
    assert list(t.items()) == sorted(naive.items())


# ---------------------------------------------------------------- segment tree
def test_segment_tree_booking_example():
    # 5 stations, 4 segments; 2 berths
    s = SegmentTree(4)
    s.range_add(0, 1, 1)   # A->C
    s.range_add(2, 3, 1)   # C->E reuses the berth
    assert s.query_max(0, 3) == 1
    s.range_add(1, 2, 1)   # B->D
    assert s.to_list() == [1, 2, 2, 1]
    assert s.query_max(1, 2) == 2 and s.query_min(0, 3) == 1
    s.range_add(1, 2, -1)  # cancel
    assert s.query_max(0, 3) == 1
    s.check_invariants()
    with pytest.raises(IndexError):
        s.query_max(2, 4)
    json.dumps(s.snapshot(labels=["A-B", "B-C", "C-D", "D-E"]))


def test_segment_tree_build_from_values():
    vals = [3, 1, 4, 1, 5, 9, 2, 6]
    s = SegmentTree(len(vals), vals)
    s.check_invariants()
    assert s.query_max(0, 7) == 9 and s.query_min(2, 4) == 1


@pytest.mark.parametrize("n", [1, 2, 7, 64, 100])
def test_segment_tree_random_10k_vs_array(n):
    rnd = random.Random(n)
    s, naive = SegmentTree(n), [0] * n
    for step in range(10_000 if n == 100 else 2000):
        l = rnd.randrange(n)
        r = rnd.randrange(l, n)
        if rnd.random() < 0.5:
            v = rnd.randint(-3, 3)
            s.range_add(l, r, v)
            for k in range(l, r + 1):
                naive[k] += v
        else:
            assert s.query_max(l, r) == max(naive[l:r + 1])
            assert s.query_min(l, r) == min(naive[l:r + 1])
        if step % 500 == 0:
            s.check_invariants()
    s.check_invariants()


# ---------------------------------------------------------------- Fenwick
def test_fenwick_basic():
    f = FenwickTree(7, values=[5, 0, 3, 0, 0, 2, 1])
    assert f.prefix_sum(2) == 8 and f.range_sum(2, 6) == 6 and f.prefix_sum(-1) == 0
    f.update(3, 10)
    assert f.value(3) == 10 and f.range_sum(0, 6) == 21
    f.update(3, -10)  # refund
    assert f.to_list() == [5, 0, 3, 0, 0, 2, 1]
    with pytest.raises(IndexError):
        f.update(7, 1)
    json.dumps(f.snapshot())


@given(st.lists(st.integers(-100, 100), min_size=1, max_size=60), st.data())
@settings(max_examples=60)
def test_fenwick_build_matches_updates(values, data):
    a = FenwickTree(len(values), values=values)
    b = FenwickTree(len(values))
    for i, v in enumerate(values):
        b.update(i, v)
    assert a.tree == b.tree
    l = data.draw(st.integers(0, len(values) - 1))
    r = data.draw(st.integers(l, len(values) - 1))
    assert a.range_sum(l, r) == sum(values[l:r + 1])


def test_fenwick_random_10k():
    rnd = random.Random(12)
    n = 365
    f, naive = FenwickTree(n), [0] * n
    for _ in range(10_000):
        i = rnd.randrange(n)
        if rnd.random() < 0.5:
            v = rnd.randint(-500, 5000)
            f.update(i, v); naive[i] += v
        else:
            j = rnd.randrange(i, n)
            assert f.range_sum(i, j) == sum(naive[i:j + 1])


# ---------------------------------------------------------------- interval tree
def test_interval_tree_platform_clashes():
    t = IntervalTree()
    h1 = t.insert(600, 615, "12951")    # 10:00-10:15
    t.insert(615, 630, "12627")         # back to back: no clash
    t.insert(700, 760, "22691")
    assert [x[2] for x in t.overlaps(610, 620)] == ["12951", "12627"]
    assert t.overlaps(615, 615 + 1)[0][2] == "12627"
    assert t.overlaps(630, 700) == []
    assert t.any_overlap(605, 606)[2] == "12951"
    assert t.any_overlap(630, 700) is None
    t.delete(h1)
    assert [x[2] for x in t.overlaps(600, 620)] == ["12627"]
    with pytest.raises(KeyError):
        t.delete(h1)
    with pytest.raises(ValueError):
        t.insert(5, 5)
    t.check_invariants()
    json.dumps(t.snapshot())


def test_interval_tree_random_vs_brute_force():
    rnd = random.Random(13)
    t, live = IntervalTree(), []
    for step in range(5000):
        r = rnd.random()
        if r < 0.45 or not live:
            lo = rnd.randrange(1440)
            hi = lo + rnd.randint(1, 90)
            live.append((t.insert(lo, hi, step), lo, hi, step))
        elif r < 0.7:
            h = live.pop(rnd.randrange(len(live)))
            t.delete(h[0])
        else:
            lo = rnd.randrange(1440)
            hi = lo + rnd.randint(1, 120)
            got = sorted(x[2] for x in t.overlaps(lo, hi))
            want = sorted(s for _, a, b, s in live if a < hi and lo < b)
            assert got == want
            assert (t.any_overlap(lo, hi) is None) == (not want)
        if step % 250 == 0:
            t.check_invariants()
    t.check_invariants()
    assert len(t) == len(live)


# ---------------------------------------------------------------- n-ary tree
def test_nary_zone_tree():
    z = NaryTree()
    z.add_child("IR", "CR", "Central Railway")
    z.add_child("IR", "WR", "Western Railway")
    z.add_child("CR", "CR/Pune", "Pune")
    z.add_child("CR", "CR/Mumbai", "Mumbai")
    z.add_child("CR/Pune", "PUNE", "Pune Junction")
    z.add_child("CR/Mumbai", "CSMT", "Mumbai CSMT")
    z.add_child("WR", "WR/Mumbai", "Mumbai Central")
    z.add_child("WR/Mumbai", "BCT", "Mumbai Central")
    assert len(z) == 9
    assert z.subtree_count("CR") == 5
    assert z.path_to("PUNE") == ["IR", "CR", "CR/Pune", "PUNE"]
    assert [n.id for _, n in z.preorder()] == ["IR", "CR", "CR/Pune", "PUNE", "CR/Mumbai", "CSMT", "WR", "WR/Mumbai", "BCT"]
    assert [n.id for d, n in z.levelorder() if d == 1] == ["CR", "WR"]
    assert [n.id for n in z.leaves_under("CR")] == ["PUNE", "CSMT"]
    z.remove("CR/Mumbai")
    assert len(z) == 7 and z.find("CSMT") is None
    with pytest.raises(KeyError):
        z.add_child("nope", "X")
    json.dumps(z.snapshot())


# ---------------------------------------------------------------- expression tree
def test_shunting_yard():
    assert to_postfix("a + b * c") == ["a", "b", "c", "*", "+"]
    assert to_postfix("(a + b) * c") == ["a", "b", "+", "c", "*"]
    assert to_postfix("a ^ b ^ c") == ["a", "b", "c", "^", "^"]
    assert to_postfix("a - b - c") == ["a", "b", "-", "c", "-"]
    assert to_postfix("max(a, b * 2) + -c") == ["a", "b", "2", "*", "max", "c", "neg", "+"]
    assert tokenize("-3 + x") == ["neg", "3", "+", "x"]


def test_expression_evaluate_and_breakdown():
    formula = "max(min_fare, km * rate * class_mult) + reservation + tatkal * surcharge + gst * km * rate * class_mult"
    tree = ExpressionTree.from_infix(formula)
    env = {"min_fare": 100, "km": 1000, "rate": 0.5, "class_mult": 2.0,
           "reservation": 40, "tatkal": 1, "surcharge": 400, "gst": 0.05}
    assert tree.evaluate(env) == 1000 + 40 + 400 + 50
    b = tree.breakdown(env)
    assert [round(x["value"]) for x in b["terms"]] == [1000, 40, 400, 50]
    assert b["terms"][0]["term"] == "max(min_fare, km * rate * class_mult)"
    assert set(tree.variables()) == set(env)
    json.dumps(tree.snapshot())


def test_expression_to_infix_round_trips():
    rnd = random.Random(14)
    env = {"a": 3.0, "b": 2.0, "c": 5.0, "d": 7.0}
    ops = ["+", "-", "*", "/", "^"]
    for _ in range(300):
        # random fully bracketed formula
        def gen(depth):
            if depth == 0 or rnd.random() < 0.3:
                return rnd.choice(["a", "b", "c", "d", "2"])
            op = rnd.choice(ops)
            if op == "^":
                return f"({gen(0)} ^ {rnd.choice(['2', '1'])})"
            if rnd.random() < 0.15:
                return f"max({gen(depth - 1)}, {gen(depth - 1)})"
            return f"({gen(depth - 1)} {op} {gen(depth - 1)})"

        text = gen(4)
        t1 = ExpressionTree.from_infix(text)
        t2 = ExpressionTree.from_infix(t1.to_infix())
        try:
            v1 = t1.evaluate(env)
        except FormulaError:  # random formula divided by zero
            continue
        v2 = t2.evaluate(env)
        assert v1 == pytest.approx(v2), (text, t1.to_infix())
        assert v1 == pytest.approx(eval(text.replace("^", "**"), {"max": max}, dict(env)))


@pytest.mark.parametrize("bad", ["a +", "(a + b", "a + b)", "max(a)", "a $ b", "a, b"])
def test_expression_errors(bad):
    with pytest.raises(FormulaError):
        ExpressionTree.from_infix(bad)


def test_expression_missing_variable_and_div_zero():
    with pytest.raises(FormulaError):
        ExpressionTree.from_infix("a + b").evaluate({"a": 1})
    with pytest.raises(FormulaError):
        ExpressionTree.from_infix("a / 0").evaluate({"a": 1})

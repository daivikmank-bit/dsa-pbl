import json
import random

import pytest

from core.expression_tree import ExpressionTree, FormulaError, to_postfix, tokenize
from core.segment_tree import SegmentTree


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

"""Benchmarks for the complexity slide.

    python scripts/bench.py            # 1k, 10k, 100k items (about a minute)
    python scripts/bench.py --quick    # 1k, 10k only

For each structure: build it with n items, then time q queries on it and the same
queries on a plain-list version written as Python loops (the naive baseline). The
structures are C (core/c/), so the speed-up at one size mixes a better algorithm with
a faster language; the growth between sizes is what shows the Big-O. Times are per operation in microseconds, so the growth from 1k to 100k
can be compared with the Big-O claim: O(log n) grows about 1.7x, O(n) about 100x.

Writes data/bench_results.json (served at GET /bench), docs/benchmarks.md and
docs/complexity_table.md.
"""

import argparse
import datetime
import gc
import json
import math
import pathlib
import platform
import random
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.binary_heap import MinHeap, heap_sort  # noqa: E402
from core.bst import BST  # noqa: E402
from core.circular_queue import CircularLinkedQueue  # noqa: E402
from core.hash_table import HashTable  # noqa: E402
from core.segment_tree import SegmentTree  # noqa: E402
from engine.complexity import rows as complexity_rows  # noqa: E402

SIZES = [1_000, 10_000, 100_000]
QUICK_SIZES = [1_000, 10_000]
SORTED_SIZES = [500, 1_000, 2_000, 4_000]


def clock(fn):
    """Milliseconds for fn(), with the garbage collector paused (as timeit does)."""
    gc.collect()
    gc.disable()
    try:
        t = time.perf_counter()
        out = fn()
        return (time.perf_counter() - t) * 1000.0, out
    finally:
        gc.enable()


def per_op_us(ms, q):
    return round(ms * 1000.0 / q, 3)


# ---- naive baselines: plain lists, plain loops -----------------------------------

def scan_find(keys, x):
    for k in keys:
        if k == x:
            return True
    return False


def scan_pop_min(a):
    best = 0
    for i in range(1, len(a)):
        if a[i] < a[best]:
            best = i
    a[best] = a[-1]
    return a.pop()


def scan_range(keys, lo, hi):
    out = []
    for k in keys:
        if lo <= k <= hi:
            out.append(k)
    return out


def scan_prefix(words, p, k=8):
    out = []
    for w in words:
        if w.startswith(p):
            out.append(w)
    return heap_sort(out)[:k]


def insertion_sort(a):
    a = a[:]
    for i in range(1, len(a)):
        x = a[i]
        j = i - 1
        while j >= 0 and a[j] > x:
            a[j + 1] = a[j]
            j -= 1
        a[j + 1] = x
    return a


# ---- benchmarks ------------------------------------------------------------------
# Each returns (build_ms, op_us, naive_us) for size n with q queries.

def bench_hash(n, q, rng):
    keys = [rng.randrange(10**10) for _ in range(n)]
    looks = [keys[rng.randrange(n)] for _ in range(q)]
    h = HashTable()
    build, _ = clock(lambda: [h.put(k, i) for i, k in enumerate(keys)])
    ms, _ = clock(lambda: [h.get(x) for x in looks])
    nq = max(20, q // 10)
    nms, _ = clock(lambda: [scan_find(keys, x) for x in looks[:nq]])
    return build, per_op_us(ms, q), per_op_us(nms, nq)


def bench_hash_linear(n, q, rng):
    keys = [rng.randrange(10**10) for _ in range(n)]
    looks = [keys[rng.randrange(n)] for _ in range(q)]
    h = HashTable(probing="linear")
    build, _ = clock(lambda: [h.put(k, i) for i, k in enumerate(keys)])
    ms, _ = clock(lambda: [h.get(x) for x in looks])
    nq = max(20, q // 10)
    nms, _ = clock(lambda: [scan_find(keys, x) for x in looks[:nq]])
    return build, per_op_us(ms, q), per_op_us(nms, nq)


def bench_bst(n, q, rng):
    keys = [rng.randrange(10**9) for _ in range(n)]
    looks = [keys[rng.randrange(n)] for _ in range(q)]
    t = BST()
    build, _ = clock(lambda: [t.insert(k) for k in keys])
    ms, _ = clock(lambda: [t.search(x) for x in looks])
    nq = max(20, q // 10)
    nms, _ = clock(lambda: [scan_find(keys, x) for x in looks[:nq]])
    return build, per_op_us(ms, q), per_op_us(nms, nq)


def bench_heap(n, q, rng):
    vals = [rng.random() for _ in range(n)]
    h = MinHeap()
    build, _ = clock(lambda: [h.push(v) for v in vals])
    fresh = [rng.random() for _ in range(q)]
    # pop the earliest, push a new one: the heap stays at n items (like the Tatkal clock)
    ms, _ = clock(lambda: [h.push(fresh[i]) for i in range(q) if h.pop() is not None or True])
    a = vals[:]
    nq = max(20, q // 10)
    nms, _ = clock(lambda: [a.append(fresh[i]) for i in range(nq) if scan_pop_min(a) is not None or True])
    return build, per_op_us(ms, q), per_op_us(nms, nq)


def bench_queue(n, q, rng):
    """Queue of n items: dequeue one, enqueue one (the waitlist / waiting room)."""
    cq = CircularLinkedQueue()
    build, _ = clock(lambda: [cq.enqueue(i) for i in range(n)])
    ms, _ = clock(lambda: [cq.enqueue(cq.dequeue()) for _ in range(q)])
    a = list(range(n))
    nq = max(20, q // 10)

    def naive():
        for _ in range(nq):
            x = a[0]
            for i in range(1, len(a)):   # shift everything left, as list.pop(0) does
                a[i - 1] = a[i]
            a[-1] = x
    nms, _ = clock(naive)
    return build, per_op_us(ms, q), per_op_us(nms, nq)


def bench_bst_range(n, q, rng):
    keys = [rng.randrange(10**9) for _ in range(n)]
    span = 10**9 // n * 20          # about 20 keys in each range
    los = [rng.randrange(10**9 - span) for _ in range(q)]
    t = BST()
    build, _ = clock(lambda: [t.insert(k) for k in keys])
    ms, _ = clock(lambda: [t.range(lo, lo + span) for lo in los])
    nq = max(20, q // 10)
    nms, _ = clock(lambda: [scan_range(keys, lo, lo + span) for lo in los[:nq]])
    return build, per_op_us(ms, q), per_op_us(nms, nq)


def bench_segment(n, q, rng):
    vals = [rng.randrange(100) for _ in range(n)]
    ranges = []
    for _ in range(q):
        a, b = rng.randrange(n), rng.randrange(n)
        ranges.append((a, b) if a <= b else (b, a))
    build, st = clock(lambda: SegmentTree(n, vals))

    def ops():
        for k, (lo, hi) in enumerate(ranges):
            if k % 2:
                st.range_add(lo, hi, 1)
            else:
                st.query_max(lo, hi)
    ms, _ = clock(ops)
    arr = vals[:]
    nq = max(20, q // 10)

    def naive():
        for k, (lo, hi) in enumerate(ranges[:nq]):
            if k % 2:
                for i in range(lo, hi + 1):
                    arr[i] += 1
            else:
                m = arr[lo]
                for i in range(lo, hi + 1):
                    if arr[i] > m:
                        m = arr[i]
    nms, _ = clock(naive)
    return build, per_op_us(ms, q), per_op_us(nms, nq)


def bench_prefix(n, q, rng):
    letters = "abcdefghijklmnopqrstuvwxyz"
    words = ["".join(letters[rng.randrange(26)] for _ in range(rng.randrange(5, 10))) for _ in range(n)]
    prefixes = [words[rng.randrange(n)][:3] for _ in range(q)]
    t = BST()
    build, _ = clock(lambda: [t.insert(w, w) for w in words])
    ms, _ = clock(lambda: [t.prefix(p, k=8) for p in prefixes])
    nq = max(20, q // 10)
    nms, _ = clock(lambda: [scan_prefix(words, p) for p in prefixes[:nq]])
    return build, per_op_us(ms, q), per_op_us(nms, nq)


def bench_sort(n, q, rng):
    """Here the 'operation' is the whole sort, reported per item."""
    vals = [rng.random() for _ in range(n)]
    ms, _ = clock(lambda: heap_sort(vals))
    naive = None
    if n <= 10_000:              # insertion sort at 100k would take minutes
        nms, _ = clock(lambda: insertion_sort(vals))
        naive = per_op_us(nms, n)
    return None, per_op_us(ms, n), naive


BENCHES = [
    ("hash", "Hash table (double hashing)", "get(PNR)", "O(1) average", 0.0, bench_hash, "linear scan of a list", 1.0),
    ("hash_linear", "Hash table (linear probing)", "get(PNR)", "O(1) average", 0.0, bench_hash_linear,
     "linear scan of a list", 1.0),
    ("queue", "Queue (circular linked list)", "dequeue + enqueue", "O(1)", 0.0, bench_queue,
     "array queue that shifts every item left", 1.0),
    ("heap", "Priority queue (min-heap)", "pop min + push", "O(log n)", 1.0, bench_heap, "scan list for the minimum", 1.0),
    ("bst", "Binary search tree", "search(key)", "O(log n) average", 1.0, bench_bst, "linear scan of a list", 1.0),
    ("bst_range", "BST range", "range query (about 20 keys)", "O(log n + k)", 1.0, bench_bst_range,
     "scan every key", 1.0),
    ("prefix", "BST prefix search", "prefix (3 letters, top 8)", "O(log n + k)", 1.0, bench_prefix,
     "scan every word, then sort the matches", 1.0),
    ("segment", "Segment tree (lazy)", "range_add / query_max", "O(log n)", 1.0, bench_segment,
     "loop over the range", 1.0),
    ("sort", "Heap sort", "sort, per item", "O(n log n) total", 1.0, bench_sort,
     "insertion sort (O(n²))", 1.0),
]
NOTES = {
    "prefix": "k grows with n: random 3-letter prefixes have about 1.6 matching words at 10k and "
              "about 6.7 at 100k. The walk still never looks at keys outside the prefix's range.",
    "queue": "Flat: the circular list only touches the node after the tail, whatever the length.",
    "segment": "The tree visits O(log n) nodes however long the range is; the plain loop touches "
               "every position in it, so the gap widens as n grows.",
    "sort": "Insertion sort at 100k would take minutes, so it is only run up to 10k.",
    "hash": "A lookup takes about 1.3 probes at 1k, 10k and 100k. Any extra time at 100k is memory: "
            "the bigger table no longer fits in the CPU's fastest cache.",
}
# The two numbers after the function are the expected growth exponents for the
# structure (in log n) and for the naive version (in n): per-op time ~ (log n)^a
# for the structure and ~ n^b for the naive scan.


def expected_growth(lo, hi, log_power, n_power):
    """How much per-op time should grow from size lo to size hi."""
    return round((math.log2(hi) / math.log2(lo)) ** log_power, 2), round((hi / lo) ** n_power, 1)


def bench_sorted_inserts(sizes):
    """Sorted keys into a BST: inserted in order (skewed) vs build_balanced (middle key first)."""
    out = []
    for n in sizes:
        keys = list(range(n))
        bst = BST()
        a_ms, balanced = clock(lambda: BST.build_balanced([(k, None) for k in keys]))
        b_ms, _ = clock(lambda: [bst.insert(k) for k in keys])
        out.append({"n": n, "balanced_ms": round(a_ms, 2), "bst_ms": round(b_ms, 2),
                    "balanced_height": balanced.height(),
                    "bst_height": bst.height()})
    return out


def run(sizes, q, seed=42, log=print):
    rng = random.Random(seed)
    results = []
    for key, name, op, big_o, log_power, fn, naive_name, n_power in BENCHES:
        rows = []
        for n in sizes:
            build, op_us, naive_us = fn(n, q, rng)
            rows.append({"n": n, "build_ms": None if build is None else round(build, 2), "op_us": op_us, "naive_us": naive_us})
            log(f"  {name:<20} n={n:>7,}  build {build or 0:9.1f} ms   op {op_us:9.3f} us"
                + (f"   naive {naive_us:11.3f} us" if naive_us is not None else ""))
        lo, hi = rows[0], rows[-1]
        exp_s, exp_n = expected_growth(lo["n"], hi["n"], log_power, n_power)
        if key == "sort":            # per-item heap sort grows like log n; naive like n
            exp_s = round(math.log2(hi["n"]) / math.log2(lo["n"]), 2)
        naive_hi = next((r for r in reversed(rows) if r["naive_us"] is not None), None)
        results.append({
            "id": key, "name": name, "op": op, "complexity": big_o, "naive": naive_name,
            "note": NOTES.get(key),
            "rows": rows,
            "growth": {
                "from": lo["n"], "to": hi["n"],
                "measured": round(hi["op_us"] / lo["op_us"], 2) if lo["op_us"] else None,
                "expected": exp_s,
                "naive_to": naive_hi["n"] if naive_hi else None,
                "naive_measured": (round(naive_hi["naive_us"] / lo["naive_us"], 1)
                                   if naive_hi and lo["naive_us"] else None),
                "naive_expected": (round(naive_hi["n"] / lo["n"], 1) if naive_hi else exp_n),
            },
        })
    log("  BST: balanced build vs sorted inserts")
    sorted_rows = bench_sorted_inserts([s for s in SORTED_SIZES if s <= max(sizes) * 4])
    for r in sorted_rows:
        log(f"    n={r['n']:>6,}  balanced {r['balanced_ms']:8.1f} ms (h {r['balanced_height']})"
            f"   BST {r['bst_ms']:9.1f} ms (h {r['bst_height']})")
    return {
        "generated": datetime.date.today().isoformat(),
        "machine": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
        "sizes": sizes, "queries": q, "seed": seed,
        "benchmarks": results,
        "sorted_inserts": sorted_rows,
    }


# ---- docs ------------------------------------------------------------------------

def fmt(x):
    if x is None:
        return "–"
    return f"{x:,.2f}" if x < 100 else f"{x:,.0f}"


def benchmarks_md(res):
    lines = [
        "# Benchmarks",
        "",
        f"Generated by `python scripts/bench.py` on {res['generated']} ({res['machine']}).",
        f"Each structure is built with n items, then {res['queries']:,} queries are timed "
        "(fewer for the naive version). Times are microseconds per operation.",
        "",
        "The structures run in C (`core/c/`) and are called from Python; the naive versions are plain "
        "Python loops. So a speed-up at one size mixes a better algorithm with a faster language. "
        "The growth from one size to the next is the fair test of the Big-O claim.",
        "",
    ]
    for b in res["benchmarks"]:
        g = b["growth"]
        lines += [
            f"## {b['name']}: {b['op']}, {b['complexity']}",
            "",
            f"Naive baseline: {b['naive']}.",
            "",
            "| n | build (ms) | per op (µs) | naive per op (µs) | speed-up |",
            "| ---: | ---: | ---: | ---: | ---: |",
        ]
        for r in b["rows"]:
            sp = f"{r['naive_us'] / r['op_us']:,.0f}×" if r["naive_us"] and r["op_us"] else "–"
            lines.append(f"| {r['n']:,} | {fmt(r['build_ms'])} | {fmt(r['op_us'])} | {fmt(r['naive_us'])} | {sp} |")
        lines += [
            "",
            f"From {g['from']:,} to {g['to']:,} items the per-op time grew {fmt(g['measured'])}× "
            f"(Big-O predicts about {g['expected']}×)."
            + (f" The naive version grew {fmt(g['naive_measured'])}× up to {g['naive_to']:,} "
               f"(predicts about {fmt(g['naive_expected'])}×)." if g["naive_measured"] else ""),
            "",
        ]
        if b.get("note"):
            lines += [b["note"], ""]
    lines += [
        "## BST with sorted keys: balanced build vs inserting in order",
        "",
        "| n | balanced build (ms) | height | sorted inserts (ms) | height |",
        "| ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in res["sorted_inserts"]:
        lines.append(f"| {r['n']:,} | {fmt(r['balanced_ms'])} | {r['balanced_height']} | {fmt(r['bst_ms'])} | {r['bst_height']} |")
    lines += ["", "Doubling n roughly doubles the balanced build (n log n) and quadruples the sorted inserts (n²).", ""]
    return "\n".join(lines)


def complexity_md():
    lines = [
        "# RailFix: complexity table",
        "",
        "Every structure is hand-written in `core/` (no heapq, bisect, collections or built-in sorting).",
        "The lab programmes come first; the supporting structures follow.",
        "n = items stored, k = items returned, h = tree height, t = tokens, V/E = stations/tracks.",
        "",
        "| Structure | Lab | Used for | Operations (time) | Space |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in complexity_rows():
        lines.append(f"| {r['structure']} | {r['lab']} | {r['used_for']} | {r['operations']} | {r['space']} |")
    lines += ["", "Measured times: see `docs/benchmarks.md` (generated by `scripts/bench.py`).", ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--quick", action="store_true", help="1k and 10k only")
    ap.add_argument("--queries", type=int, default=2000)
    ap.add_argument("--out", default=str(ROOT / "data" / "bench_results.json"))
    ap.add_argument("--docs", default=str(ROOT / "docs"))
    args = ap.parse_args(argv)
    sizes = QUICK_SIZES if args.quick else SIZES
    t = time.perf_counter()
    res = run(sizes, args.queries)
    pathlib.Path(args.out).write_text(json.dumps(res, indent=1) + "\n")
    docs = pathlib.Path(args.docs)
    docs.mkdir(exist_ok=True)
    (docs / "benchmarks.md").write_text(benchmarks_md(res))
    (docs / "complexity_table.md").write_text(complexity_md())
    print(f"done in {time.perf_counter() - t:.1f} s -> {args.out}, {docs}/benchmarks.md, {docs}/complexity_table.md")


if __name__ == "__main__":
    main()

"""scripts/bench.py runs end to end on tiny sizes and its claims hold."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_bench():
    spec = importlib.util.spec_from_file_location("bench", ROOT / "scripts" / "bench.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_bench_runs_and_writes_docs(tmp_path):
    bench = load_bench()
    bench.SORTED_SIZES = [50, 100]
    res = bench.run([200, 800], q=50, log=lambda *_: None)
    assert [b["id"] for b in res["benchmarks"]] == [b[0] for b in bench.BENCHES]
    for b in res["benchmarks"]:
        assert [r["n"] for r in b["rows"]] == [200, 800]
        assert all(r["op_us"] > 0 for r in b["rows"])
    # sorted keys: the balanced build stays shallow, inserting in order makes a chain
    for r in res["sorted_inserts"]:
        assert r["bst_height"] == r["n"] - 1
        assert r["balanced_height"] < r["n"].bit_length()
    md = bench.benchmarks_md(res)
    assert "## Binary search tree" in md and "| 800 |" in md
    table = bench.complexity_md()
    assert table.count("\n| ") >= len(bench.complexity_rows()) + 1


def test_files_in_complexity_table_exist():
    bench = load_bench()
    for row in bench.complexity_rows():
        assert (ROOT / row["file"]).exists(), row["file"]

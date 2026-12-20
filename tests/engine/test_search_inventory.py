import json
import random

import pytest

from core.expression_tree import ExpressionTree
from engine.catalog import Catalog
from engine.inventory import InventoryService, SeatClash
from engine.search import SearchService

DEMO = "20601"          # NDLS AGC VGLJ BPL ET BSL PUNE SUR GTL SBC
DATE = "2027-01-15"     # a Friday


@pytest.fixture(scope="module")
def catalog():
    return Catalog()


@pytest.fixture
def services(catalog):
    inv = InventoryService(catalog)
    return SearchService(catalog, inv), inv


# ---------------------------------------------------------------- seed data
def test_trains_follow_tracks_and_times_increase(catalog):
    tracks = {frozenset((t["a"], t["b"])) for t in catalog.tracks}
    trains = catalog.all_trains()
    assert len(trains) == 25
    for tr in trains:
        codes = [s["code"] for s in tr.stops]
        assert len(set(codes)) == len(codes)
        for a, b in zip(tr.stops, tr.stops[1:]):
            assert frozenset((a["code"], b["code"])) in tracks
            assert a["dep_min"] < b["arr_min"] and b["km"] > a["km"]
        assert tr.stops[0]["arr"] is None and tr.stops[-1]["dep"] is None


def test_fare_formulas_parse_and_evaluate(catalog):
    for cls, rule in catalog.fare_rules["classes"].items():
        tree = ExpressionTree.from_infix(rule["formula"])
        env = dict(rule["constants"], km=1000, tatkal=0, superfast=1)
        normal = tree.evaluate(env)
        env["tatkal"] = 1
        tatkal = tree.evaluate(env)
        assert normal > 0 and tatkal >= normal, cls


# ---------------------------------------------------------------- search
def test_suggest_prefix_and_fuzzy(services):
    search, _ = services
    res, insp = search.suggest("Ben")
    assert res["mode"] == "prefix" and res["stations"][0]["code"] == "SBC"
    assert insp["structure"] == "trie" and insp["steps"]
    res, _ = search.suggest("Bengalru")  # typo: one edit from "bengaluru"
    assert res["mode"] == "fuzzy" and res["stations"][0]["code"] == "SBC"
    res, _ = search.suggest("Mumbai")
    assert {s["code"] for s in res["stations"]} == {"CSMT", "BCT"}
    res, _ = search.suggest("Bhopl Junction")
    assert res["mode"] == "fuzzy" and res["stations"][0]["code"] == "BPL"
    res, _ = search.suggest("pune")
    assert res["stations"][0]["code"] == "PUNE"
    json.dumps(insp)


def test_direct_trains_and_sorting(services):
    search, _ = services
    rows, insp = search.direct_trains("NDLS", "BPL", DATE, sort="departure")
    numbers = [r["train"]["number"] for r in rows]
    assert DEMO in numbers and "20618" in numbers
    deps = [r["dep_min_of_day"] for r in rows]
    assert deps == sorted(deps)
    demo = rows[numbers.index(DEMO)]
    assert demo["stops"] == ["NDLS", "AGC", "VGLJ", "BPL"]
    assert demo["availability"][0]["status"].startswith("AVAILABLE")
    by_dur, _ = search.direct_trains("NDLS", "BPL", DATE, sort="duration")
    durs = [r["duration_min"] for r in by_dur]
    assert durs == sorted(durs)
    assert insp["structure"] == "merge_sort"
    idx, _ = search.first_departure_after(rows, "19:00")
    assert all(r["dep_min_of_day"] >= 19 * 60 for r in rows[idx:])
    assert all(r["dep_min_of_day"] < 19 * 60 for r in rows[:idx])


def test_direct_trains_respects_direction_and_run_days(services, catalog):
    search, _ = services
    rows, _ = search.direct_trains("SBC", "PUNE", DATE)
    assert DEMO not in [r["train"]["number"] for r in rows]  # wrong direction
    # 20612 runs Tue/Thu/Sat from SC; GTL is reached the same day it starts
    t = catalog.train("20612")
    for date, expect in [("2027-01-12", True), ("2027-01-13", False)]:  # Tue, Wed
        rows, _ = search.direct_trains("SC", "GTL", date, with_availability=False)
        assert ("20612" in [r["train"]["number"] for r in rows]) == expect
    # boarding on day 2 of the journey maps back to the start date
    rows, _ = search.direct_trains("GTL", "SBC", DATE, with_availability=False)
    demo = [r for r in rows if r["train"]["number"] == DEMO][0]
    assert demo["start_date"] == "2027-01-13"


def test_connecting_routes_three_modes(services):
    search, _ = services
    fast, insp = search.connecting_routes("ASR", "MYS", "fastest")
    few, insp_b = search.connecting_routes("ASR", "MYS", "fewest_changes")
    cheap, _ = search.connecting_routes("ASR", "MYS", "cheapest")
    for r in (fast, few, cheap):
        assert r["path"][0] == "ASR" and r["path"][-1] == "MYS"
        for a, b in zip(r["legs"], r["legs"][1:]):
            assert a["to"] == b["from"] and a["train"] != b["train"]
    assert few["changes"] <= fast["changes"] and few["changes"] <= cheap["changes"]
    assert cheap["est_fare_sl"] <= fast["est_fare_sl"] and cheap["est_fare_sl"] <= few["est_fare_sl"]
    assert insp["structure"] == "dijkstra" and insp_b["structure"] == "bfs"
    assert insp["snapshot"]["visited"][0] == "ASR"
    with pytest.raises(ValueError):
        search.connecting_routes("ASR", "MYS", "scenic")


# ---------------------------------------------------------------- inventory
def test_one_berth_two_tickets(services, catalog):
    """Demo step: S3-12 sold Delhi -> Pune, then Pune -> Bengaluru."""
    _, inv = services
    t = catalog.train(DEMO)
    ndls, pune, sbc = (t.stop_index.get(c) for c in ("NDLS", "PUNE", "SBC"))
    s3 = 2
    inv.hold(DEMO, DATE, "SL", ndls, pune, s3, 12)
    with pytest.raises(SeatClash):
        inv.hold(DEMO, DATE, "SL", t.stop_index.get("BPL"), sbc, s3, 12)
    info = inv.hold(DEMO, DATE, "SL", pune, sbc, s3, 12)
    assert info["coach"] == "S3" and info["berth"] == 12 and info["type"] == "LB"
    view = inv.coach_view(DEMO, DATE, "SL", s3)
    assert view["berths"][11]["bits"] == "1" * t.segments
    inv.check_no_double_booking(DEMO, DATE, "SL")
    inv.release(DEMO, DATE, "SL", ndls, pune, s3, 12)
    with pytest.raises(ValueError):
        inv.release(DEMO, DATE, "SL", ndls, pune, s3, 12)


def test_best_fit_prefers_berth_with_matching_gap(services, catalog):
    _, inv = services
    t = catalog.train(DEMO)
    pune, sbc = t.stop_index.get("PUNE"), t.stop_index.get("SBC")
    inv.hold(DEMO, DATE, "1A", 0, pune, 0, 7)  # H1-7 free only from Pune onward
    got = inv.book_best_fit(DEMO, DATE, "1A", pune, sbc)
    assert (got["coach"], got["berth"]) == ("H1", 7)  # tightest fit, keeps long berths free
    senior = inv.book_best_fit(DEMO, DATE, "1A", 0, sbc, types=("LB",))
    assert senior["type"] == "LB"


def test_sold_out_and_upper_bound(services, catalog):
    _, inv = services
    st = inv.state(DEMO, DATE, "1A")
    n = st.capacity
    for _ in range(n):
        assert inv.book_best_fit(DEMO, DATE, "1A", 0, 3) is not None
    assert inv.book_best_fit(DEMO, DATE, "1A", 0, 3) is None
    assert inv.availability(DEMO, DATE, "1A", 1, 2)["status"] == "WAITLIST"
    assert inv.availability(DEMO, DATE, "1A", 3, 9)["available"] == n  # other stretch untouched
    insp = inv.inspector(DEMO, DATE, "1A")
    assert insp["snapshot"]["leaves"][0] == n
    json.dumps(insp)


def test_fragmentation_is_caught_by_berth_scan(catalog):
    inv = InventoryService(catalog)
    st = inv.state(DEMO, DATE, "1A")
    # every berth sold on alternate halves -> peak count < capacity but no berth free for 0->9
    for c in range(st.coaches):
        for b in range(1, st.layout.berths + 1):
            if b % 2:
                inv.hold(DEMO, DATE, "1A", 0, 4, c, b)
            else:
                inv.hold(DEMO, DATE, "1A", 4, 9, c, b)
    avail = inv.availability(DEMO, DATE, "1A", 0, 9)
    assert avail["upper_bound"] > 0                     # segment tree: upper bound only
    assert avail["available"] == 0                      # berth scan: none really free
    assert avail["status"] == "BERTH CHANGE"            # never shown as AVAILABLE
    assert inv.book_best_fit(DEMO, DATE, "1A", 0, 9) is None
    plan = inv.split_plan(DEMO, DATE, "1A", 0, 9)
    assert [(a, b) for _, a, b in plan] == [(0, 4), (4, 9)]   # one change, at stop 4


def test_split_plan_takes_fewest_berths(catalog):
    inv = InventoryService(catalog)
    st = inv.state(DEMO, DATE, "1A")
    for c in range(st.coaches):
        for b in range(1, st.layout.berths + 1):
            inv.hold(DEMO, DATE, "1A", 0, 9, c, b)
    inv.release(DEMO, DATE, "1A", 0, 9, 0, 1)
    inv.hold(DEMO, DATE, "1A", 6, 9, 0, 1)     # H1-1 free 0..6
    inv.release(DEMO, DATE, "1A", 0, 9, 0, 2)
    inv.hold(DEMO, DATE, "1A", 0, 2, 0, 2)     # H1-2 free 2..9
    inv.release(DEMO, DATE, "1A", 0, 9, 0, 3)
    inv.hold(DEMO, DATE, "1A", 0, 5, 0, 3)     # H1-3 free 5..9 (a worse second leg)
    plan = inv.split_plan(DEMO, DATE, "1A", 0, 9)
    assert [(berth["berth"], a, b) for berth, a, b in plan] == [(1, 0, 6), (2, 6, 9)]
    inv.hold(DEMO, DATE, "1A", 6, 9, 0, 2)
    inv.hold(DEMO, DATE, "1A", 5, 9, 0, 3)
    assert inv.split_plan(DEMO, DATE, "1A", 0, 9) is None     # 6..9 now sold everywhere


def test_randomised_no_double_booking(catalog):
    """The most important test: random books and cancels never share a berth-segment."""
    rnd = random.Random(42)
    inv = InventoryService(catalog)
    t = catalog.train(DEMO)
    live = []
    for step in range(3000):
        if live and rnd.random() < 0.35:
            i, j, info = live.pop(rnd.randrange(len(live)))
            inv.release(DEMO, DATE, "2A", i, j, info["coach_index"], info["berth"])
        else:
            i = rnd.randrange(t.segments)
            j = rnd.randrange(i + 1, t.segments + 1)
            info = inv.book_best_fit(DEMO, DATE, "2A", i, j)
            if info is not None:
                live.append((i, j, info))
        if step % 300 == 0:
            inv.check_no_double_booking(DEMO, DATE, "2A")
    inv.check_no_double_booking(DEMO, DATE, "2A")
    # brute force: no two live tickets overlap on the same berth
    for a in range(len(live)):
        for b in range(a + 1, len(live)):
            i1, j1, x = live[a]
            i2, j2, y = live[b]
            if (x["coach_index"], x["berth"]) == (y["coach_index"], y["berth"]):
                assert j1 <= i2 or j2 <= i1

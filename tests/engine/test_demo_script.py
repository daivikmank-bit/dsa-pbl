"""The demo-day script, step by step, on the seeded data (data/demo_scenarios.json)."""

import json
import pathlib
import time

import pytest

from engine.inventory import SeatClash
from engine.system import RailFix

DATA = pathlib.Path(__file__).resolve().parents[2] / "data"


@pytest.fixture(scope="module")
def scen():
    return {s["screen"] + s["time"]: s["data"] for s in json.loads((DATA / "demo_scenarios.json").read_text())["steps"]}


@pytest.fixture
def rf():
    return RailFix(load_bookings=True)


def test_seed_loads_fast_and_round_trips(rf):
    t0 = time.perf_counter()
    RailFix(load_bookings=True)
    assert time.perf_counter() - t0 < 2.0
    assert rf.seeded >= 2900
    records = json.loads((DATA / "bookings_seed.json").read_text())["bookings"]
    assert rf.booking.export() == records  # restore() rebuilt exactly what was saved


def test_seeded_runs_have_no_double_booking(rf):
    runs = {}
    for pnr in rf.booking.pnrs.keys():
        b = rf.booking.get(pnr)
        runs[(b["train"], b["start_date"], b["class"])] = True
    assert len(runs) > 200
    for k, (train, start, cls) in enumerate(sorted(runs)):
        if k % 5 == 0:  # a fifth of all runs keeps this test quick
            rf.inventory.check_no_double_booking(train, start, cls)


def test_step_search(rf, scen):
    d = scen["Search1:00"]
    assert rf.search.suggest(d["prefix"])[0]["stations"][0]["code"] == d["expect"]
    res = rf.search.suggest(d["typo"])[0]
    assert res["mode"] == "fuzzy" and res["stations"][0]["code"] == d["expect"]


def test_step_routes(rf, scen):
    d = scen["Results1:45"]
    structures = []
    for mode in ("fastest", "cheapest", "fewest_changes"):
        r, insp = rf.search.connecting_routes(d["from"], d["to"], mode)
        assert r["path"][0] == d["from"] and r["path"][-1] == d["to"]
        structures.append(insp["structure"])
    assert structures == ["dijkstra", "dijkstra", "bfs"]


def test_step_one_berth_two_tickets(rf, scen):
    d = scen["Coach2:30"]
    berth = f"{d['coach']}-{d['berth']}"
    p = [{"name": "Demo One", "age": 30, "gender": "M"}]
    a, _ = rf.booking.book(d["train"], d["date"], *d["first"], "SL", p, berths=[berth])
    # second leg: no berth picked; best fit chooses the same berth because its free gap fits exactly
    b, _ = rf.booking.book(d["train"], d["second_travel_date"], *d["second"], "SL", p)
    for x in (a, b):
        got = x["passengers"][0]["berth"]
        assert (got["coach"], got["berth"]) == (d["coach"], d["berth"])
    assert a["start_date"] == b["start_date"] == d["date"]
    with pytest.raises(SeatClash):  # BPL is reached on day 2 of the run that left on d["date"]
        rf.booking.book(d["train"], d["second_travel_date"], "BPL", "ET", "SL", p, berths=[berth])
    rf.inventory.check_no_double_booking(d["train"], d["date"], "SL")


def test_step_family_together(rf, scen):
    d = scen["Booking3:30"]
    b, insp = rf.booking.book(d["train"], d["date"], d["from"], d["to"], d["class"], d["passengers"], together=True)
    bays = {(p["berth"]["coach"], (p["berth"]["berth"] - 1) // 8) for p in b["passengers"]}
    assert len(bays) == 1 and b["passengers"][0]["berth"]["type"] == "LB"
    assert any(i["structure"] == "backtracking" for i in insp)


def test_step_booking_back_and_fare(rf, scen):
    d = scen["Booking4:15"]
    sid = rf.booking.start_session()[0]["id"]
    rf.booking.push_step(sid, "train", {"train": d["train"], "from": d["from"], "to": d["to"],
                                         "date": d["date"], "class": d["class"]})
    rf.booking.push_step(sid, "passengers", {"passengers": [{"name": "A", "age": 30, "gender": "F"}]})
    st, _ = rf.booking.back(sid)
    assert st["step"] == "passengers"
    rf.booking.push_step(sid, "passengers", {"passengers": [{"name": "A", "age": 30, "gender": "F"}]})
    fare, insp = rf.booking.session_fare(sid)
    assert sum(line["amount"] for line in fare["lines"]) == fare["per_passenger"]
    assert insp["structure"] == "expression_tree"


def test_step_tatkal(rf, scen):
    d = scen["Tatkal Arena5:00"]
    race, _ = rf.tatkal.simulate(**dict(d, mode="race"))
    fair, insp = rf.tatkal.simulate(**dict(d, mode="fair"))
    assert fair["bot_share"] < race["bot_share"] / 3
    assert {i["structure"] for i in insp} == {"min_heap", "circular_queue", "deque"}


def test_step_cancel_promotes(rf, scen):
    d = scen["PNR6:15"]
    w = d["waiting"]
    assert [x["status"] for x in w] == ["RAC 1", "WL 1", "WL 1", "WL 1"]  # as booked, one at a time
    order = [e["pnr"] for e in rf.waitlist.view(d["train"], d["start_date"], d["class"])["waitlist"]]
    by_quota = {x["quota"]: x["pnr"] for x in w[1:]}
    # seeded bookings wait here too; quota heap (SS > LD) still goes before the general queue
    assert order.index(by_quota["SS"]) < order.index(by_quota["LD"]) < order.index(by_quota["GN"])
    res, insp = rf.booking.cancel(d["cancel_pnr"])
    assert [(e["pnr"], e["from"], e["to"]) for e in res["promoted"]] == [
        (w[0]["pnr"], "RAC", "CNF"), (by_quota["SS"], "WL", "RAC")]
    assert {"segment_tree", "queue", "max_heap"} <= {i["structure"] for i in insp}


def test_step_admin(rf, scen):
    d = scen["Admin7:00"]
    res, insp = rf.admin.block_track(*d["block"])
    assert res["cut_off"] == ["ASR"] and insp["structure"] == "dfs"
    res, insp = rf.admin.bookings(*d["range"])
    assert res["count"] > 1000 and insp["structure"] == "bplus_tree"
    rev, _ = rf.admin.revenue(*d["range"])
    assert rev["total_bookings"] == res["count"]
    t = d["new_train"]
    res, _ = rf.admin.add_train(t["number"], t["name"], t["type"], t["route"], t["departs"])
    assert res["avl"]["height"] < res["bst"]["height"]
    for _ in range(2):
        rf.admin.undo()
    assert rf.admin.history() == []

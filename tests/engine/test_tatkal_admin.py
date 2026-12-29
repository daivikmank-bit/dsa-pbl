import json

import pytest

from engine.booking import BookingError
from engine.system import RailFix
from engine.tatkal import TatkalSimulator


# ---------------------------------------------------------------- Tatkal
@pytest.fixture(scope="module")
def runs():
    sim = TatkalSimulator()
    race, ri = sim.simulate(users=3000, bots=100, seats=200, mode="race", seed=7)
    fair, fi = sim.simulate(users=3000, bots=100, seats=200, mode="fair", seed=7)
    return sim, race, ri, fair, fi


def test_both_modes_sell_every_seat_once(runs):
    _, race, _, fair, _ = runs
    for r in (race, fair):
        assert r["sold"] == 200 == r["booked_users"] + r["booked_bots"]
        assert sum(h["users"] for h in r["wait_histogram"]) == r["booked_users"]


def test_fair_mode_cuts_bot_share(runs):
    _, race, _, fair, _ = runs
    assert race["bot_share"] > 0.4
    assert fair["bot_share"] < race["bot_share"] / 3
    assert fair["flagged"] > 0 and race["flagged"] == 0
    # flooding bots are blocked; only throttled ("smart") bots can win, one seat each
    assert fair["booked_bots"] <= fair["smart_bots"]


def test_simulation_is_deterministic():
    a, _ = TatkalSimulator().simulate(users=500, bots=20, seats=50, mode="race", seed=3)
    b, _ = TatkalSimulator().simulate(users=500, bots=20, seats=50, mode="race", seed=3)
    c, _ = TatkalSimulator().simulate(users=500, bots=20, seats=50, mode="race", seed=4)
    strip = lambda r: {k: v for k, v in r.items() if k != "run_id"}
    assert strip(a) == strip(b) and strip(a) != strip(c)


def test_frames_and_inspectors(runs):
    sim, _, ri, fair, fi = runs
    f = sim.frames(fair["run_id"])
    assert f["total"] == fair["frames"] and f["frames"][0]["t"] == 0
    assert f["frames"][-1]["seats_left"] == 0
    times = [x["t"] for x in f["frames"]]
    assert times == sorted(times)
    assert len(sim.frames(fair["run_id"], 2, 4)["frames"]) == 2
    assert [i["structure"] for i in fi] == ["min_heap", "circular_queue", "circular_queue"]
    assert [i["structure"] for i in ri] == ["min_heap"]
    json.dumps(fi)
    with pytest.raises(KeyError):
        sim.frames("T9999")


def test_bad_parameters():
    with pytest.raises(ValueError):
        TatkalSimulator().simulate(mode="lottery")
    with pytest.raises(ValueError):
        TatkalSimulator().simulate(users=0)


# ---------------------------------------------------------------- admin
@pytest.fixture
def rf():
    return RailFix()


def test_every_train_has_a_platform_and_no_clashes(rf):
    assert rf.admin.unplaced == []
    for s in rf.catalog.station_list:
        for tree in rf.admin.platforms.get(s["code"]):
            tree.check_invariants()
            items = tree.items()
            for x, y in zip(items, items[1:]):
                assert x[1] <= y[0], f"clash at {s['code']}"


def test_assign_platform_rejects_clash_and_undoes(rf):
    tl, _ = rf.admin.platform_timeline("NDLS")
    busy = next(p for p in tl["platforms"] if p["slots"])
    slot = busy["slots"][0]
    start = slot["from_hhmm"]
    res, insp = rf.admin.assign_platform("NDLS", busy["platform"], "99999", start, _plus(start, 10))
    assert res["ok"] is False and res["clashes"][0]["train"] == slot["train"]
    assert insp["structure"] == "bst"
    free_platform = next(p for p in tl["platforms"] if not p["slots"])["platform"]
    res, _ = rf.admin.assign_platform("NDLS", free_platform, "99999", "23:50", "00:20")  # past midnight
    assert res["ok"]
    assert len(rf.admin.platforms.get("NDLS")[free_platform - 1]) == 2
    rf.admin.undo()
    assert len(rf.admin.platforms.get("NDLS")[free_platform - 1]) == 0
    with pytest.raises(BookingError):
        rf.admin.assign_platform("NDLS", 99, "1", "10:00", "11:00")
    with pytest.raises(BookingError):
        rf.admin.assign_platform("NDLS", 1, "1", "25:00", "11:00")


def test_zone_tree(rf):
    res, insp = rf.admin.zone_tree("PUNE")
    assert res["path"] == ["IR", "CR", "CR/Pune", "PUNE"]
    assert sum(z["stations"] for z in res["zones"]) == 40
    assert insp["structure"] == "binary_tree"
    assert res["traversals"]["preorder"][0] == "IR" == res["traversals"]["levelorder"][0]
    assert res["leaves"] >= 1 and res["binary_height"] > 3


def test_block_track_finds_cut_off_stations(rf):
    res, insp = rf.admin.block_track("ASR", "CDG")
    assert res["cut_off"] == ["ASR"] and res["affected_trains"] == ["20615"]
    res, _ = rf.admin.block_track("CBE", "ERS")
    res, _ = rf.admin.block_track("ERS", "MAS")
    assert sorted(res["cut_off"]) == ["ASR", "ERS"]
    assert insp["structure"] == "dfs" and insp["snapshot"]["visited"]
    with pytest.raises(BookingError):
        rf.admin.block_track("ASR", "CDG")
    with pytest.raises(BookingError):
        rf.admin.block_track("ASR", "SBC")
    rf.admin.undo()
    rf.admin.undo()
    rf.admin.undo()
    assert rf.admin.network_state()[0]["cut_off"] == []
    with pytest.raises(BookingError, match="nothing to undo"):
        rf.admin.undo()


def test_add_train_is_searchable_and_undoable(rf):
    res, insp = rf.admin.add_train("20699", "Test Link", "Express", ["ndls", "agc", "vglj"], "07:00")
    assert res["balanced"]["height"] < res["bst"]["height"]
    assert [i["structure"] for i in insp] == ["bst", "bst"]
    rows, _ = rf.search.direct_trains("NDLS", "VGLJ", "2027-01-15")
    assert "20699" in [r["train"]["number"] for r in rows]
    b, _ = rf.booking.book("20699", "2027-01-15", "NDLS", "VGLJ", "SL", [{"name": "A", "age": 30, "gender": "M"}])
    assert b["status"] == "CONFIRMED"
    rf.admin.undo()
    rows, _ = rf.search.direct_trains("NDLS", "VGLJ", "2027-01-15", with_availability=False)
    assert "20699" not in [r["train"]["number"] for r in rows]
    rf.catalog.trains.check_invariants()
    for bad in [("2069", "X", "Express", ["NDLS", "AGC"], "07:00"),
                ("20601", "X", "Express", ["NDLS", "AGC"], "07:00"),
                ("20698", "X", "Express", ["NDLS", "SBC"], "07:00"),
                ("20698", "X", "Hovercraft", ["NDLS", "AGC"], "07:00")]:
        with pytest.raises(BookingError):
            rf.admin.add_train(*bad)


def test_compare_trees_shows_skew():
    from engine.admin import AdminService
    r = AdminService.compare_trees(500)
    assert r["bst"]["height"] == 499 and r["balanced"]["height"] <= 9
    assert r["bst"]["comparisons"] > 5 * r["balanced"]["comparisons"]


def test_revenue_and_bookings_reports(rf):
    p = [{"name": "A", "age": 30, "gender": "M"}]
    b1, _ = rf.booking.book("20601", "2027-01-15", "NDLS", "SBC", "SL", p)
    b2, _ = rf.booking.book("20601", "2027-01-16", "NDLS", "SBC", "SL", p)
    res, insp = rf.admin.revenue("2027-01-14", "2027-01-16")
    assert [d["bookings"] for d in res["days"]] == [0, 1, 1]
    assert res["total_revenue"] == b1["total_fare"] + b2["total_fare"]
    assert insp["structure"] == "array"
    res, insp = rf.admin.bookings("2027-01-15", "2027-01-15")
    assert res["count"] == 1 and insp["structure"] == "bst"
    with pytest.raises(BookingError):
        rf.admin.revenue("2027-01-16", "2027-01-15")


def _plus(hhmm, minutes):
    h, m = map(int, hhmm.split(":"))
    t = (h * 60 + m + minutes) % 1440
    return f"{t // 60:02d}:{t % 60:02d}"


def test_tatkal_frames_carry_real_snapshots_and_fairness():
    from engine.tatkal import TatkalSimulator
    sim = TatkalSimulator()
    fair, _ = sim.simulate(users=2000, bots=50, seats=100, mode="fair")
    race, _ = sim.simulate(users=2000, bots=50, seats=100, mode="race")
    assert fair["order_fairness"] == 1.0 and race["order_fairness"] < 0.9
    assert fair["wait_ms"]["mean"] > 0
    frames = sim.frames(fair["run_id"])["frames"]
    ring = next(f["ring"] for f in frames if f["ring"] and f["ring"]["size"])
    assert ring["front"][0]["slot"] == ring["head"] and len(ring["front"]) <= 12
    assert (ring["head"] + ring["size"]) % ring["capacity"] == ring["tail"]
    flag = next(f["last_flag"] for f in frames if f["last_flag"])
    assert len(flag["times"]) == flag["limit"] and flag["times"][-1] - flag["times"][0] < flag["window_ms"]
    assert all(f["heap_top"] for f in frames[:-1])
    assert all(f["ring"] is None for f in sim.frames(race["run_id"])["frames"])

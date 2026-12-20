"""Every edge case: the simple model fails, RailFix does not, on the same data."""

import pytest

from engine.edge_cases import CASES, TRAIN, EdgeCaseService
from engine.system import RailFix


@pytest.fixture(scope="module")
def svc():
    return EdgeCaseService(RailFix(load_bookings=True))


def metric(side, name):
    return dict((k, v) for k, v in side["metrics"])[name]


def run(svc, cid):
    out, insp = svc.run(cid)
    assert out["id"] == cid and out["simple"]["outcome"] and out["railfix"]["outcome"]
    assert insp, "every case shows at least one structure"
    return out, insp


def test_list_has_every_case(svc):
    ids = [c["id"] for c in svc.list()]
    assert ids == [c["id"] for c in CASES] and len(set(ids)) == len(ids)


def test_phantom_availability(svc):
    out, insp = run(svc, "phantom-availability")
    assert metric(out["simple"], "Seats shown") == 12
    assert metric(out["simple"], "Berths really free NDLS→SBC") == 0
    assert metric(out["railfix"], "Seats shown") == 0
    assert metric(out["railfix"], "Status") == "BERTH CHANGE"
    assert [(l["from"], l["to"], l["status"]) for l in out["railfix"]["legs"]] == [
        ("NDLS", "BPL", "CONFIRMED"), ("BPL", "SBC", "CONFIRMED")]
    assert insp[0]["structure"] == "segment_tree"


def test_last_berth_race(svc):
    out, insp = run(svc, "last-berth-race")
    assert metric(out["simple"], "Paid") == 2 and metric(out["railfix"], "Paid") == 1
    assert metric(out["railfix"], "Refunds pending") == 0
    assert "would wait 1" in out["railfix"]["timeline"][1]
    assert "CONFIRMED" in out["railfix"]["timeline"][-1]
    assert insp[0]["structure"] == "min_heap"


def test_double_payment(svc):
    out, _ = run(svc, "double-payment")
    assert metric(out["simple"], "Tickets") == 2
    assert metric(out["railfix"], "Tickets") == 1
    assert metric(out["railfix"], "Second click") == "same PNR"


def test_waitlist_blocked(svc):
    out, insp = run(svc, "waitlist-blocked")
    assert metric(out["simple"], "Confirmed from waitlist") == 0
    assert metric(out["railfix"], "Confirmed from waitlist") == 2
    assert metric(out["railfix"], "Berth-km left empty") < metric(out["simple"], "Berth-km left empty")
    assert "(WL 1)" in out["railfix"]["outcome"]
    assert {"queue", "max_heap"} <= {i["structure"] for i in insp}


def test_senior_gets_lower_berth(svc):
    out, insp = run(svc, "senior-upper-berth")
    assert metric(out["simple"], "Dadi").endswith("SU")
    assert metric(out["railfix"], "Dadi") == "A1-43 LB"
    assert insp[0]["structure"] == "min_heap"


def test_family_seated_together(svc):
    out, insp = run(svc, "family-split")
    assert metric(out["simple"], "Bays used") == 4
    assert metric(out["railfix"], "Bays used") == 1
    assert metric(out["railfix"], "Asha's berth").endswith("LB")
    assert insp[0]["structure"] == "backtracking"


def test_tatkal_bots(svc):
    out, _ = run(svc, "tatkal-bots")
    race = int(metric(out["simple"], "Bots' share of seats").rstrip("%"))
    fair = int(metric(out["railfix"], "Bots' share of seats").rstrip("%"))
    assert race > 50 and fair < 15


def test_search_cases(svc):
    out, _ = run(svc, "station-typo")
    assert metric(out["simple"], "Matches") == 0 and metric(out["railfix"], "Matches") >= 1
    out, _ = run(svc, "no-direct-train")
    assert metric(out["simple"], "Options shown") == 0 and metric(out["railfix"], "Fewest changes") >= 1


def test_rerun_is_repeatable_and_leaves_no_double_booking(svc):
    a, _ = svc.run("waitlist-blocked")
    b, _ = svc.run("waitlist-blocked")
    assert a["railfix"]["metrics"] == b["railfix"]["metrics"]
    for k, c in enumerate(CASES):
        if svc._uses_run(c):
            for cls in svc.sys.catalog.train(TRAIN).classes:
                svc.sys.inventory.check_no_double_booking(TRAIN, svc._date(k), cls)


def test_cases_do_not_touch_the_seeded_demo_run(svc):
    before = svc.sys.booking.status("7120115000")[0]["status"]
    for c in CASES:
        if svc._uses_run(c):
            svc.run(c["id"])
    assert svc.sys.booking.status("7120115000")[0]["status"] == before

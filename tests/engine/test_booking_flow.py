import json
import random

import pytest

from engine.booking import BookingError
from engine.system import RailFix

TRAIN, DATE = "20601", "2027-01-15"


@pytest.fixture
def rf():
    return RailFix()


def pax(name="A", age=30, gender="M", **kw):
    return dict(name=name, age=age, gender=gender, **kw)


def fill(rf, cls, n, frm="NDLS", to="SBC"):
    out = []
    for k in range(n):
        b, _ = rf.booking.book(TRAIN, DATE, frm, to, cls, [pax(f"F{k}")])
        out.append(b)
    return out


# ---------------------------------------------------------------- fare
def test_fare_breakdown_adds_up(rf):
    t = rf.catalog.train(TRAIN)
    f = rf.fare.fare_for_trip(t, "3A", 0, t.segments, tatkal=True)
    assert sum(line["amount"] for line in f["lines"]) == f["per_passenger"]
    names = [line["name"] for line in f["lines"]]
    assert names == ["Base fare", "Reservation", "Superfast charge", "Tatkal charge", "GST (5%)"]
    sl = rf.fare.fare("SL", 100)
    assert sl["lines"][0]["amount"] == 150  # minimum fare applies
    insp = rf.fare.inspector("3A", 1000)
    assert insp["structure"] == "expression_tree" and insp["snapshot"]["postfix"]
    json.dumps(insp)


def test_fare_prefix_form_agrees_with_tree(rf):
    insp = rf.fare.inspector("2A", 700, tatkal=True, superfast=True)
    snap = insp["snapshot"]
    assert snap["prefix"][0] == "+" and len(snap["prefix"]) == len(snap["postfix"])
    assert snap["prefix_value"] == snap["tree_value"]


# ---------------------------------------------------------------- allocation
def test_senior_gets_lower_berth_from_heap(rf):
    b, insp = rf.booking.book(TRAIN, DATE, "NDLS", "BPL", "SL", [pax("Old", 72), pax("Young", 25)])
    assert b["passengers"][0]["berth"]["type"] == "LB"
    assert any(i["structure"] == "min_heap" for i in insp)


def test_preference_respected_when_possible(rf):
    b, _ = rf.booking.book(TRAIN, DATE, "NDLS", "BPL", "SL", [pax(pref="SU")])
    assert b["passengers"][0]["berth"]["type"] == "SU"


def test_family_together_in_one_bay(rf):
    fam = [pax("A", 66), pax("B", 40), pax("C", 38), pax("D", 10)]
    b, insp = rf.booking.book(TRAIN, DATE, "NDLS", "SBC", "3A", fam, together=True)
    bays = {(p["berth"]["coach"], (p["berth"]["berth"] - 1) // 8) for p in b["passengers"]}
    assert len(bays) == 1
    assert b["passengers"][0]["berth"]["type"] == "LB"
    assert any(i["structure"] == "backtracking" for i in insp)


# ---------------------------------------------------------------- validation
@pytest.mark.parametrize("people,quota,msg", [
    ([], "GN", "1 to 6"),
    ([pax(name="")], "GN", "name"),
    ([pax(age=0)], "GN", "age"),
    ([pax(age=40)], "SS", "60+"),
    ([pax(gender="M")], "LD", "women"),
    ([pax(pref="MB")], "GN", "no MB"),  # 1A has no middle berths
])
def test_booking_validation(rf, people, quota, msg):
    with pytest.raises(BookingError, match=msg):
        rf.booking.book(TRAIN, DATE, "NDLS", "SBC", "1A", people, quota=quota)


def test_wrong_direction_or_day_rejected(rf):
    with pytest.raises(BookingError, match="does not run"):
        rf.booking.book(TRAIN, DATE, "SBC", "NDLS", "SL", [pax()])
    with pytest.raises(BookingError, match="does not run on"):
        rf.booking.book("20612", "2027-01-13", "SC", "GTL", "SL", [pax()])  # runs Tue/Thu/Sat
    with pytest.raises(BookingError, match="journey date"):
        rf.booking.book(TRAIN, "2030-01-01", "NDLS", "SBC", "SL", [pax()])


# ---------------------------------------------------------------- PNR
def test_pnr_lookup_and_format(rf):
    b, _ = rf.booking.book(TRAIN, DATE, "NDLS", "PUNE", "SL", [pax()])
    pnr = b["pnr"]
    assert len(pnr) == 10 and pnr[3:7] == "0115"
    view, insp = rf.booking.status(pnr)
    assert view["status"] == "CONFIRMED" and insp["structure"] == "hash_table"
    with pytest.raises(KeyError):
        rf.booking.status("0000000000")
    b2, _ = rf.booking.book(TRAIN, DATE, "NDLS", "PUNE", "SL", [pax()])
    assert b2["pnr"] != pnr


# ---------------------------------------------------------------- waitlist + cancel
def test_rac_then_waitlist_then_promotion(rf):
    fill(rf, "2A", 48)  # 2A: 1 coach x 48 berths, RAC limit 1
    r, _ = rf.booking.book(TRAIN, DATE, "NDLS", "SBC", "2A", [pax("R")])
    w1, _ = rf.booking.book(TRAIN, DATE, "NDLS", "SBC", "2A", [pax("W1")])
    w2, _ = rf.booking.book(TRAIN, DATE, "NDLS", "SBC", "2A", [pax("W2")])
    assert r["passengers"][0]["current"] == "RAC 1"
    assert w1["passengers"][0]["current"] == "WL 1" and w2["passengers"][0]["current"] == "WL 2"
    victim = rf.booking.bookings_between(DATE, DATE)[0][0]
    res, insp = rf.booking.cancel(victim["pnr"])
    assert [(e["pnr"], e["from"], e["to"]) for e in res["promoted"]] == [
        (r["pnr"], "RAC", "CNF"), (w1["pnr"], "WL", "RAC")]
    assert rf.booking.status(r["pnr"])[0]["status"] == "CONFIRMED"
    assert rf.booking.status(w1["pnr"])[0]["passengers"][0]["current"] == "RAC 1"
    assert rf.booking.status(w2["pnr"])[0]["passengers"][0]["current"] == "WL 1"
    assert {i["structure"] for i in insp} >= {"segment_tree", "queue", "max_heap"}
    rf.inventory.check_no_double_booking(TRAIN, DATE, "2A")


def test_quota_heap_goes_before_general_queue(rf):
    fill(rf, "2A", 48)
    rf.booking.book(TRAIN, DATE, "NDLS", "SBC", "2A", [pax("RAC")])
    gn, _ = rf.booking.book(TRAIN, DATE, "NDLS", "SBC", "2A", [pax("GN")])
    ld, _ = rf.booking.book(TRAIN, DATE, "NDLS", "SBC", "2A", [pax("LD", gender="F")], quota="LD")
    ss, _ = rf.booking.book(TRAIN, DATE, "NDLS", "SBC", "2A", [pax("SS", 64)], quota="SS")
    order = [w["pnr"] for w in rf.waitlist.view(TRAIN, DATE, "2A")["waitlist"]]
    assert order == [ss["pnr"], ld["pnr"], gn["pnr"]]


def test_segment_wise_promotion_skips_passengers_who_do_not_fit(rf):
    """Only PUNE->SBC frees up: the long waiter (first in line) is skipped, the short one fits."""
    fill(rf, "2A", 47)
    first_half, _ = rf.booking.book(TRAIN, DATE, "NDLS", "PUNE", "2A", [pax("H1")])
    # the train reaches PUNE on day 2 of its run, so that leg is booked for DATE + 1
    second_half, _ = rf.booking.book(TRAIN, "2027-01-16", "PUNE", "SBC", "2A", [pax("H2")])
    assert first_half["start_date"] == second_half["start_date"] == DATE
    assert first_half["passengers"][0]["berth"]["berth"] == second_half["passengers"][0]["berth"]["berth"]
    rf.waitlist.state(TRAIN, DATE, "2A").rac_limit = 0
    long_wait, _ = rf.booking.book(TRAIN, DATE, "NDLS", "SBC", "2A", [pax("Long")])
    short_wait, _ = rf.booking.book(TRAIN, "2027-01-16", "SUR", "SBC", "2A", [pax("Short")])
    assert long_wait["passengers"][0]["current"] == "WL 1"
    assert short_wait["passengers"][0]["current"] == "WL 2"
    res, _ = rf.booking.cancel(second_half["pnr"])
    assert [e["pnr"] for e in res["promoted"]] == [short_wait["pnr"]]
    assert rf.booking.status(short_wait["pnr"])[0]["status"] == "CONFIRMED"
    assert rf.booking.status(long_wait["pnr"])[0]["passengers"][0]["current"] == "WL 1"
    rf.inventory.check_no_double_booking(TRAIN, DATE, "2A")


def test_partial_cancel_and_refunds(rf):
    b, _ = rf.booking.book(TRAIN, DATE, "NDLS", "SBC", "SL", [pax("A"), pax("B")])
    day = rf.booking._day_index(DATE)
    before = rf.booking.daily_revenue.value(day)
    res, _ = rf.booking.cancel(b["pnr"], [2])
    assert res["cancelled"] == [2] and res["booking"]["status"] == "CONFIRMED"
    assert res["refund"] == b["fare"]["per_passenger"] - 60
    assert rf.booking.daily_revenue.value(day) == before - res["refund"]
    assert rf.booking.daily_count.value(day) == 1
    rf.booking.cancel(b["pnr"])
    assert rf.booking.daily_count.value(day) == 0
    assert rf.booking.status(b["pnr"])[0]["status"] == "CANCELLED"
    with pytest.raises(BookingError, match="nothing left"):
        rf.booking.cancel(b["pnr"])


def test_bookings_between_uses_bst_range(rf):
    rf.booking.book(TRAIN, "2027-01-15", "NDLS", "SBC", "SL", [pax()])
    rf.booking.book(TRAIN, "2027-01-16", "NDLS", "SBC", "SL", [pax()])
    rf.booking.book(TRAIN, "2027-01-20", "NDLS", "SBC", "SL", [pax()])
    rows, insp = rf.booking.bookings_between("2027-01-15", "2027-01-16")
    assert [r["date"] for r in rows] == ["2027-01-15", "2027-01-16"]
    assert insp["structure"] == "bst" and insp["steps"]


# ---------------------------------------------------------------- sessions
def test_booking_session_with_back(rf):
    st, insp = rf.booking.start_session()
    sid = st["id"]
    assert st["step"] == "train"
    train = {"train": TRAIN, "from": "NDLS", "to": "PUNE", "date": DATE, "class": "3A"}
    st, _ = rf.booking.push_step(sid, "train", train)
    st, _ = rf.booking.push_step(sid, "passengers", {"passengers": [pax("A", 61)], "tatkal": True})
    assert st["step"] == "review"
    st, insp = rf.booking.back(sid)
    assert st["step"] == "passengers" and "passengers" not in st
    assert insp["steps"][0]["op"] == "pop"
    with pytest.raises(BookingError, match="next step is 'passengers'"):
        rf.booking.push_step(sid, "review", {})
    rf.booking.push_step(sid, "passengers", {"passengers": [pax("A", 61)]})
    fare, finsp = rf.booking.session_fare(sid)
    assert fare["total"] == fare["per_passenger"] and finsp["structure"] == "expression_tree"
    st, _ = rf.booking.push_step(sid, "review", {})
    assert st["review"]["hold"]["held"] and st["review"]["hold"]["waiting"] == 0
    b, _ = rf.booking.confirm(sid)
    assert b["status"] == "CONFIRMED" and b["passengers"][0]["berth"]["type"] == "LB"
    assert b["used_hold"] and not b["duplicate"]
    again, _ = rf.booking.confirm(sid)
    assert again["pnr"] == b["pnr"] and again["duplicate"]
    assert rf.booking.export()[-1]["pnr"] == b["pnr"] and len(rf.booking.pnrs) == 1


def test_seats_shown_before_fare_match_the_hold(rf):
    sid = rf.booking.start_session()[0]["id"]
    rf.booking.push_step(sid, "train", {"train": TRAIN, "from": "NDLS", "to": "SBC", "date": DATE, "class": "3A"})
    family = [pax("Asha", 68, "F"), pax("Ravi", 40), pax("Meera", 38, "F"), pax("Kiran", 9)]
    st, _ = rf.booking.push_step(sid, "passengers", {"passengers": family, "together": True})
    preview = st["passengers"]["seat_preview"]
    assert len(preview["held"]) == 4 and preview["together"] == {"bays": 1, "same_bay": True}
    # the dry run held nothing: a second session sees the same berths
    other = rf.booking.start_session()[0]["id"]
    rf.booking.push_step(other, "train", {"train": TRAIN, "from": "NDLS", "to": "SBC", "date": DATE, "class": "3A"})
    st2, _ = rf.booking.push_step(other, "passengers", {"passengers": family, "together": True})
    assert st2["passengers"]["seat_preview"]["held"] == preview["held"]
    st, _ = rf.booking.push_step(sid, "review", {})
    assert st["review"]["hold"]["held"] == preview["held"]


def test_back_on_empty_session(rf):
    sid = rf.booking.start_session()[0]["id"]
    with pytest.raises(BookingError, match="first step"):
        rf.booking.back(sid)


# ---------------------------------------------------------------- the big one
def test_random_book_cancel_promote_never_double_books(rf):
    """Random bookings, partial cancels and promotions over many stretches.

    After every step: segment tree == berth bits; no two confirmed passengers
    share a berth on a segment; every waiting passenger is on exactly one list.
    """
    rnd = random.Random(2027)
    t = rf.catalog.train(TRAIN)
    codes = [s["code"] for s in t.stops]
    pnrs = []
    for step in range(600):
        if pnrs and rnd.random() < 0.3:
            pnr = rnd.choice(pnrs)
            b = rf.booking.get(pnr)
            live = [k + 1 for k, p in enumerate(b["passengers"]) if p["status"] != "CAN"]
            if live:
                rf.booking.cancel(pnr, rnd.sample(live, rnd.randint(1, len(live))))
        else:
            i = rnd.randrange(len(codes) - 1)
            j = rnd.randrange(i + 1, len(codes))
            people = [pax(f"P{step}{k}", rnd.choice([8, 30, 65]), pref=rnd.choice([None, "LB", "UB"]))
                      for k in range(rnd.randint(1, 4))]
            quota = rnd.choice(["GN", "GN", "LD"])
            if quota == "LD":
                people = [dict(p, gender="F") for p in people]
            b, _ = rf.booking.book(TRAIN, DATE, codes[i], codes[j], "2A", people, quota=quota,
                                   together=rnd.random() < 0.3)
            pnrs.append(b["pnr"])
        if step % 50 == 0 or step == 599:
            _check_consistency(rf)


def _check_consistency(rf):
    """Group bookings by the train run they are on (start_date), then check each run."""
    runs = {}
    for pnr in rf.booking.pnrs.keys():
        b = rf.booking.get(pnr)
        runs.setdefault(b["start_date"], []).append(b)
    for start, bookings in runs.items():
        rf.inventory.check_no_double_booking(TRAIN, start, "2A")
        seen_berths = []
        waiting_ids = set()
        for b in bookings:
            for p in b["passengers"]:
                if p["status"] == "CNF":
                    br = p["berth"]
                    bits = rf.inventory.state(TRAIN, start, "2A").bits(br["coach_index"], br["berth"])
                    assert bits.all_in(b["i"], b["j"] - 1)
                    for other in seen_berths:
                        if other[0] == (br["coach_index"], br["berth"]):
                            assert b["j"] <= other[1] or other[2] <= b["i"], "double booking"
                    seen_berths.append(((br["coach_index"], br["berth"]), b["i"], b["j"]))
                elif p["status"] in ("RAC", "WL"):
                    waiting_ids.add(p["id"])
                    pos = rf.waitlist.position(TRAIN, start, "2A", p["id"])
                    assert pos is not None and pos[0] == p["status"]
        v = rf.waitlist.view(TRAIN, start, "2A")
        listed = [e["id"] for e in v["rac"] + v["waitlist"]]
        assert sorted(listed) == sorted(waiting_ids) and len(listed) == len(set(listed))


# ---------------------------------------------------------------- holds before payment
def _to_review(rf, cls="1A", frm="NDLS", to="SBC", people=None):
    sid = rf.booking.start_session()[0]["id"]
    rf.booking.push_step(sid, "train", {"train": TRAIN, "from": frm, "to": to, "date": DATE, "class": cls})
    rf.booking.push_step(sid, "passengers", {"passengers": people or [pax("A")]})
    st, _ = rf.booking.push_step(sid, "review", {})
    return sid, st["review"]["hold"]


def _fill_but_one(rf, cls="1A"):
    st = rf.inventory.state(TRAIN, DATE, cls)
    for b in range(1, st.layout.berths):
        rf.booking.book(TRAIN, DATE, "NDLS", "SBC", cls, [pax(f"P{b}")], berths=[f"H1-{b}"])


def test_last_berth_is_held_for_the_first_buyer_until_expiry(rf):
    now = [1000.0]
    rf.booking.clock = lambda: now[0]
    _fill_but_one(rf)
    a, hold_a = _to_review(rf)
    b, hold_b = _to_review(rf)
    assert hold_a["held"] == ["H1-24 UB"] and hold_b["held"] == [] and hold_b["waiting"] == 1
    assert rf.inventory.availability(TRAIN, DATE, "1A", 0, 9)["status"] == "WAITLIST"
    # A walks away; ten minutes later the heap releases the berth
    now[0] += 601
    assert [e["session"] for e in rf.booking.expire_holds()] == [a]
    assert rf.booking.session(a)[0]["hold_expired"]
    rf.booking.back(b)
    b_state, _ = rf.booking.push_step(b, "review", {})
    assert b_state["review"]["hold"]["held"] == ["H1-24 UB"]
    tb, _ = rf.booking.confirm(b)
    assert tb["status"] == "CONFIRMED" and tb["used_hold"]
    ta, _ = rf.booking.confirm(a)                 # A comes back after expiry: no berth left
    assert ta["status"] == "WAITING" and ta["hold_expired"]
    rf.inventory.check_no_double_booking(TRAIN, DATE, "1A")


def test_back_from_review_releases_the_hold(rf):
    _fill_but_one(rf)
    a, hold = _to_review(rf)
    assert hold["held"]
    assert rf.inventory.availability(TRAIN, DATE, "1A", 0, 9)["available"] == 0
    rf.booking.back(a)
    assert rf.inventory.availability(TRAIN, DATE, "1A", 0, 9)["available"] == 1


def test_released_hold_goes_to_the_waitlist_first(rf):
    now = [0.0]
    rf.booking.clock = lambda: now[0]
    _fill_but_one(rf)
    a, _ = _to_review(rf)
    w, _ = rf.booking.book(TRAIN, DATE, "AGC", "BPL", "1A", [pax("W")])
    assert w["status"] == "WAITING"
    now[0] += 601
    rf.booking.expire_holds()
    assert rf.booking.status(w["pnr"])[0]["status"] == "CONFIRMED"


def test_expire_holds_only_touches_the_named_sessions(rf):
    now = [0.0]
    rf.booking.clock = lambda: now[0]
    a, hold_a = _to_review(rf, cls="3A")
    b, hold_b = _to_review(rf, cls="3A")
    assert hold_a["held"] and hold_b["held"]
    expired = rf.booking.expire_holds(now=601, only={a})          # fast-forward a's hold only
    assert [e["session"] for e in expired] == [a]
    assert rf.booking.session(b)[0]["review"]["hold"]["held"] == hold_b["held"]
    now[0] += 601                                                  # b's entry went back on the heap
    assert [e["session"] for e in rf.booking.expire_holds()] == [b]


def test_end_session_releases_the_hold_and_forgets_the_session(rf):
    _fill_but_one(rf)
    a, hold = _to_review(rf)
    assert hold["held"] and rf.inventory.availability(TRAIN, DATE, "1A", 0, 9)["available"] == 0
    assert rf.booking.end_session(a) is True
    assert rf.booking.hold_heap.index_where(lambda e: e["sid"] == a) == -1   # no stale entry left
    assert rf.inventory.availability(TRAIN, DATE, "1A", 0, 9)["available"] == 1
    with pytest.raises(KeyError):
        rf.booking.session(a)
    assert rf.booking.end_session(a) is False
    rf.booking.expire_holds(now=rf.booking.clock() + 601)          # its stale heap entry is skipped


def test_purge_run_forgets_bookings_and_seats(rf):
    _fill_but_one(rf)
    a, _ = _to_review(rf)
    revenue = rf.booking.daily_revenue.range_sum(0, 399)
    assert revenue > 0
    assert rf.booking.purge_run(TRAIN, DATE) == 23
    assert len(rf.booking.pnrs) == 0 and rf.booking.daily_revenue.range_sum(0, 399) == 0
    assert rf.inventory.availability(TRAIN, DATE, "1A", 0, 9)["available"] == 24
    b, _ = rf.booking.book(TRAIN, DATE, "NDLS", "SBC", "1A", [pax("Z")])
    assert b["pnr"].endswith("000")

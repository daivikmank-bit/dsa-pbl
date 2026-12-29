"""Bookings survive a restart: restore() and the SQLite store rebuild the exact state,
RAC / waitlist order included."""

import random

from engine.edge_cases import CASES, EdgeCaseService
from engine.system import RailFix

TRAIN, START, CLS = "20601", "2027-01-15", "2A"
CANCEL_PNR = "7120115000"   # confirmed 2A ticket on the seeded demo run


def waiting_ids(rf, train=TRAIN, start=START, cls=CLS):
    v = rf.booking.waitlist.view(train, start, cls)
    return [e["id"] for e in v["rac"]], [e["id"] for e in v["waitlist"]]


def all_waiting(rf):
    """Every run's RAC and waitlist, in order, keyed by run."""
    out = {}
    for r in rf.booking.export():
        b = rf.booking.get(r["pnr"])
        key = (b["train"], b["start_date"], b["class"])
        if key not in out:
            out[key] = waiting_ids(rf, *key)
    return out


def test_restore_after_cancel_keeps_quota_promotion_and_cancellation():
    rf = RailFix(load_bookings=True)
    res, _ = rf.booking.cancel(CANCEL_PNR)
    assert [(p["pnr"], p["from"], p["to"]) for p in res["promoted"]] == [
        ("7120115048", "RAC", "CNF"), ("7120115051", "WL", "RAC")]  # SS jumps LD and GN into RAC
    before = all_waiting(rf)

    again = RailFix()
    again.booking.restore(rf.booking.export())
    assert all_waiting(again) == before
    assert waiting_ids(again)[0] == ["7120115051/1"]
    assert [p["status"] for p in again.booking.get(CANCEL_PNR)["passengers"]] == ["CAN"]
    assert again.booking.export() == rf.booking.export()
    assert again.booking.daily_revenue.range_sum(0, 399) == rf.booking.daily_revenue.range_sum(0, 399)
    assert again.booking.daily_count.range_sum(0, 399) == rf.booking.daily_count.range_sum(0, 399)


def test_database_survives_restart(tmp_path):
    db = tmp_path / "r.db"
    rf = RailFix(load_bookings=True, db_path=db)
    assert rf.source == "seed file" and rf.store.count() == rf.seeded
    rf.booking.cancel(CANCEL_PNR)
    new, _ = rf.booking.book(TRAIN, START, "NDLS", "SBC", CLS, [{"name": "Late", "age": 30, "gender": "F"}])
    assert new["passengers"][0]["status"] == "WL"
    rf.store.close()

    back = RailFix(load_bookings=True, db_path=db)
    assert back.source == "database"
    assert back.booking.export() == rf.booking.export()
    assert all_waiting(back) == all_waiting(rf)
    assert back.booking.status(new["pnr"])[0]["passengers"][0]["current"] == \
        rf.booking.status(new["pnr"])[0]["passengers"][0]["current"]

    kinds = [e["kind"] for e in back.store.events(100)]
    assert {"RESET", "CANCEL", "PROMOTE", "SKIP", "BOOK"} <= set(kinds)
    rows = back.store.waiting(TRAIN, START, CLS)
    assert [r["pnr"] for r in rows if r["status"] == "RAC"] == ["7120115051"]


def test_reset_reseeds_the_database(tmp_path):
    rf = RailFix(load_bookings=True, db_path=tmp_path / "r.db")
    rf.booking.cancel(CANCEL_PNR)
    rf.reset()
    assert rf.store.load() == rf.booking.export()
    assert [p["status"] for p in rf.booking.get(CANCEL_PNR)["passengers"]] == ["CNF"]
    rf.reset(load_bookings=False)
    assert rf.store.count() == 0 and len(rf.booking.pnrs) == 0


def test_hold_expiry_and_back_are_saved(tmp_path):
    rf = RailFix(db_path=tmp_path / "r.db")
    for k in range(rf.catalog.train(TRAIN).classes["1A"] * 24):   # fill 1A NDLS->SBC
        rf.booking.book(TRAIN, START, "NDLS", "SBC", "1A", [{"name": f"F{k}", "age": 30, "gender": "M"}])
    waiter, _ = rf.booking.book(TRAIN, START, "NDLS", "SBC", "1A", [{"name": "W", "age": 30, "gender": "M"}])
    assert waiter["passengers"][0]["status"] == "WL"

    victim = rf.booking.export()[0]["pnr"]
    rf.booking.cancel(victim)          # frees a berth: the waiter is promoted
    assert rf.booking.get(waiter["pnr"])["passengers"][0]["status"] == "CNF"

    sid = rf.booking.start_session()[0]["id"]
    rf.booking.push_step(sid, "train", {"train": TRAIN, "from": "NDLS", "to": "SBC", "date": START, "class": "SL"})
    rf.booking.push_step(sid, "passengers", {"passengers": [{"name": "H", "age": 30, "gender": "F"}]})
    rf.booking.push_step(sid, "review", {})
    out = rf.booking.expire_holds(now=rf.booking.clock() + 10_000)
    assert [o["session"] for o in out] == [sid]
    assert rf.store.events(1)[0]["kind"] == "HOLD_EXPIRED"
    assert rf.store.load() == rf.booking.export()


def test_edge_case_reruns_stay_in_step_with_the_database(tmp_path):
    rf = RailFix(load_bookings=True, db_path=tmp_path / "r.db")
    svc = EdgeCaseService(rf)
    for case in CASES[:6]:
        svc.run(case["id"])
        svc.run(case["id"])          # a re-run purges the run and rebuilds it
    assert rf.store.load() == rf.booking.export()


def test_random_books_and_cancels_round_trip(tmp_path):
    rnd = random.Random(7)
    db = tmp_path / "r.db"
    rf = RailFix(db_path=db)
    stops = [s["code"] for s in rf.catalog.train(TRAIN).stops]
    pnrs = []
    for k in range(300):
        if pnrs and rnd.random() < 0.3:
            pnr = pnrs.pop(rnd.randrange(len(pnrs)))
            rf.booking.cancel(pnr)
            continue
        i = rnd.randrange(len(stops) - 1)
        j = rnd.randrange(i + 1, len(stops))
        quota = rnd.choice(["GN", "GN", "GN", "SS", "LD"])
        p = {"name": f"P{k}", "age": 65 if quota == "SS" else 30, "gender": "F" if quota == "LD" else "M"}
        try:
            b, _ = rf.booking.book(TRAIN, START, stops[i], stops[j], "1A", [p], quota=quota)
        except ValueError:
            continue               # e.g. a stretch starting on the next day
        pnrs.append(b["pnr"])
    rf.store.close()
    back = RailFix(db_path=db)
    assert back.booking.export() == rf.booking.export()
    assert all_waiting(back) == all_waiting(rf)


def test_older_records_without_seq_still_load():
    rf = RailFix(load_bookings=True)
    records = rf.booking.export()
    for r in records:
        for p in r["passengers"]:
            p.pop("seq", None)
    again = RailFix()
    again.booking.restore(records)
    assert all_waiting(again) == all_waiting(rf)


def test_messages_follow_bookings_and_survive_restart(tmp_path):
    db = tmp_path / "r.db"
    rf = RailFix(load_bookings=True, db_path=db)
    rf.booking.cancel(CANCEL_PNR)
    (box, _) = rf.booking.inbox("7120115051")
    assert [m["kind"] for m in box["messages"]] == ["PROMOTE"] and box["unread"] == 1
    assert "WL -> RAC" in box["messages"][0]["text"]
    assert [m["kind"] for m in rf.booking.inbox(CANCEL_PNR)[0]["messages"]] == ["CANCEL"]
    rf.store.close()
    back = RailFix(load_bookings=True, db_path=db)
    assert [m["kind"] for m in back.booking.inbox("7120115051")[0]["messages"]] == ["PROMOTE"]

"""Story mode: the Sharma family from search to ticket, with the edge cases on the way."""

import pytest
from fastapi.testclient import TestClient

from api.main import app
from engine.story import CHAPTERS, StoryService
from engine.system import RailFix


@pytest.fixture(scope="module")
def story():
    return StoryService(RailFix())


def test_every_chapter_runs_and_explains(story):
    for k in range(len(CHAPTERS)):
        r, insp = story.run(k)
        assert r["n"] == k and r["screen"] and insp
        ex = r["explain"]
        assert ex["short"] and ex["problem"] and ex["fix"] and ex["structures"]
        assert r["headline"]
        assert r.get("visual") or r["screen"].get("ticket")         # every chapter has a picture


def test_edge_cases_come_out_as_described(story):
    r, _ = story.run(2)
    rows = {row[0]: row for row in r["screen"]["table"]["rows"]}
    assert rows["1A"][1] == "AVAILABLE 12" and rows["1A"][2] == "BERTH CHANGE"   # phantom availability

    r, _ = story.run(4)                                                           # bay held by Rohan: split
    assert all(h.startswith("B1-") for h in story.ctx["split_hold"])

    cells = {f"{c['coach']}-{b['berth']}": b["state"] for c in r["visual"]["coaches"] for bay in c["bays"] for b in bay}
    assert cells["B3-41"] == "held" and cells["B1-1"] == "family"

    r, _ = story.run(5)                                                           # hold expired: one bay
    held = story.ctx["held"]
    assert all(h.startswith("B3-4") for h in held) and held[0].endswith("LB")     # Asha on a lower berth

    r, _ = story.run(6)                                                           # double click: one PNR
    facts = dict(r["screen"]["facts"])
    assert facts["Second click"] == "same PNR" and facts["Tickets for the Sharmas"] == 1

    r, _ = story.run(7)                                                           # segment-wise promotion
    after = {row[0]: row[3] for row in r["screen"]["table"]["rows"]}
    assert after["Fatima Khan"].startswith("CNF") and after["Joseph D'Souza"].startswith("CNF")
    assert not after["Nikhil Jain"].startswith("CNF")

    r, _ = story.run(8)
    assert r["screen"]["ticket"]["status"] == "CONFIRMED"


def test_replay_is_deterministic(story):
    a, _ = story.run(8)
    b, _ = story.run(8)
    assert a["screen"]["ticket"]["pnr"] == b["screen"]["ticket"]["pnr"]
    assert story.sys.inventory.check_no_double_booking("20601", "2027-03-05", "3A") is True


def test_api():
    c = TestClient(app)
    assert len(c.get("/story").json()["result"]) == len(CHAPTERS)
    d = c.post("/story/6").json()
    assert d["result"]["id"] == "pay" and d["inspector"]


def _hold_elsewhere(system, date="2027-03-12"):
    """A real user's hold on the same train, another date: the story must leave it alone."""
    bk = system.booking
    sid = bk.start_session()[0]["id"]
    bk.push_step(sid, "train", {"train": "20601", "from": "NDLS", "to": "SBC", "date": date, "class": "3A"})
    bk.push_step(sid, "passengers", {"passengers": [{"name": "Real User", "age": 30, "gender": "M", "pref": None}]})
    st, _ = bk.push_step(sid, "review", {})
    assert st["review"]["hold"]["held"]
    return sid


def test_story_expires_only_rohans_hold():
    story = StoryService(RailFix())
    bk = story.sys.booking
    sid = _hold_elsewhere(story.sys)
    r, _ = story.run(5)
    s = bk.sessions.get(sid)
    assert s.hold is not None and not s.expired                   # the other user's hold survives
    assert story.sys.inventory.check_no_double_booking("20601", "2027-03-12", "3A") is True


def test_replays_do_not_leak_sessions():
    story = StoryService(RailFix())
    bk = story.sys.booking
    story.run(8)
    n = len(bk.sessions)
    for k in (8, 3, 5, 0, 8):
        story.run(k)
    story.run(8)
    assert len(bk.sessions) == n


def test_replay_is_fully_deterministic_apart_from_session_ids():
    """Same chapter twice gives the same screen and inspector (heap included: no stale entries)."""
    story = StoryService(RailFix())

    def scrub(x):
        # Global counters keep counting across replays (session ids, hold sequence numbers,
        # B+ tree node ids, booking "created" order) and hold expiry follows the clock.
        # Everything else (screens, PNRs, berths, structure contents) must be identical.
        import re
        x = re.sub(r"S\d{5}", "S?", repr(x))
        x = re.sub(r"\[\d+\.\d+, \d+\]", "[T?, #]", x)
        return re.sub(r"'(id|next|node|created)': \d+", r"'\1': #", x)

    for k in range(len(CHAPTERS)):
        a = story.run(k)
        b = story.run(k)
        assert scrub(a) == scrub(b), f"chapter {k} differs between replays"


def test_reset_does_not_let_the_story_end_a_strangers_session():
    rf = RailFix()
    story = StoryService(rf)
    story.run(5)                       # remembers its session ids (S0000x)
    rf.reset(load_bookings=False)      # new BookingService: ids start again at S00001
    sid = _hold_elsewhere(rf)
    story.run(0)
    assert rf.booking.sessions.get(sid) is not None and rf.booking.sessions.get(sid).hold is not None


def test_api_serialises_story_and_booking_requests():
    """Story replays wipe the run they use; bookings on that run must never interleave with one."""
    from concurrent.futures import ThreadPoolExecutor

    with TestClient(app) as c:
        def story(n):
            return c.post(f"/story/{n}").status_code

        def book(k):
            body = {"train": "20601", "date": "2027-03-05", "from": "NDLS", "to": "SBC", "class": "3A",
                    "passengers": [{"name": f"Racer {k}", "age": 30, "gender": "M"}]}
            return c.post("/booking", json=body).status_code

        with ThreadPoolExecutor(8) as pool:
            jobs = [pool.submit(story, k % 9) for k in range(12)] + [pool.submit(book, k) for k in range(12)]
            codes = [j.result() for j in jobs]
        assert all(code < 500 for code in codes), codes
        from api.state import system
        assert system.inventory.check_no_double_booking("20601", "2027-03-05", "3A") is True

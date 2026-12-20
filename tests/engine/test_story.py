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

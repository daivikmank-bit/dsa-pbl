import pytest
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)
TRAIN, DATE = "20601", "2027-01-15"


@pytest.fixture(autouse=True)
def reset():
    assert client.post("/demo/reset", params={"bookings": False}).status_code == 200


def body(r, status=200):
    assert r.status_code == status, r.text
    data = r.json()
    if status == 200:
        assert set(data) == {"result", "inspector"}
    return data


def inspectors(data):
    i = data["inspector"]
    return i if isinstance(i, list) else [i]


def test_stations_and_suggest():
    d = body(client.get("/stations"))
    assert len(d["result"]["stations"]) == 40 and d["result"]["tracks"]
    d = body(client.get("/stations/suggest", params={"q": "ben"}))
    assert d["result"]["stations"][0]["code"] == "SBC" and d["inspector"]["structure"] == "trie"
    body(client.get("/stations/suggest", params={"q": ""}), 422)


def test_train_search_with_first_after():
    d = body(client.get("/trains/search", params={"from": "ndls", "to": "BPL", "date": DATE,
                                                  "sort": "departure", "after": "19:00"}))
    rows = d["result"]["trains"]
    assert rows and d["result"]["first_after"] is not None
    structures = [i["structure"] for i in inspectors(d)]
    assert structures == ["merge_sort", "binary_search", "segment_tree"]
    body(client.get("/trains/search", params={"from": "NDLS", "to": "XXX", "date": DATE}), 404)
    body(client.get("/trains/search", params={"from": "NDLS", "to": "BPL", "date": DATE, "sort": "x"}), 400)


def test_train_and_coach_view():
    d = body(client.get(f"/trains/{TRAIN}"))
    assert d["result"]["stops"][0]["code"] == "NDLS" and d["inspector"]["structure"] == "linked_list"
    d = body(client.get(f"/trains/{TRAIN}/coach/S3", params={"date": DATE, "from": "NDLS", "to": "PUNE"}))
    v = d["result"]
    assert v["coach"] == "S3" and len(v["berths"]) == 72 and v["free"] == 6 * 72
    assert {i["structure"] for i in inspectors(d)} == {"segment_tree", "seat_matrix"}
    body(client.get(f"/trains/{TRAIN}/coach/Z9", params={"date": DATE, "from": "NDLS", "to": "PUNE"}), 404)
    body(client.get(f"/trains/{TRAIN}/coach/S3", params={"date": DATE, "from": "SBC", "to": "NDLS"}), 400)


def test_routes_modes():
    for mode, structure in [("fastest", "dijkstra"), ("cheapest", "dijkstra"), ("fewest_changes", "bfs")]:
        d = body(client.get("/routes", params={"from": "ASR", "to": "MYS", "mode": mode}))
        assert d["result"]["path"][0] == "ASR" and d["inspector"]["structure"] == structure
    body(client.get("/routes", params={"from": "ASR", "to": "MYS", "mode": "scenic"}), 422)


def test_booking_session_flow():
    sid = body(client.post("/booking/start"))["result"]["id"]
    train = {"train": TRAIN, "from": "NDLS", "to": "PUNE", "date": DATE, "class": "SL"}
    d = body(client.post(f"/booking/{sid}/step", json={"kind": "train", "data": train}))
    assert d["result"]["step"] == "passengers" and d["inspector"]["structure"] == "stack"
    people = {"passengers": [{"name": "Asha", "age": 65, "gender": "F"},
                             {"name": "Ravi", "age": 38, "gender": "M", "pref": "UB"}]}
    body(client.post(f"/booking/{sid}/step", json={"kind": "passengers", "data": people}))
    d = body(client.post(f"/booking/{sid}/back"))
    assert d["result"]["step"] == "passengers"
    body(client.post(f"/booking/{sid}/step", json={"kind": "passengers", "data": people}))
    d = body(client.get(f"/booking/{sid}/fare"))
    assert d["result"]["total"] == 2 * d["result"]["per_passenger"]
    assert d["inspector"]["structure"] == "expression_tree"
    body(client.post(f"/booking/{sid}/step", json={"kind": "review", "data": {}}))
    d = body(client.post(f"/booking/{sid}/confirm"))
    b = d["result"]
    assert b["status"] == "CONFIRMED" and b["passengers"][0]["berth"]["type"] == "LB"
    assert [i["structure"] for i in inspectors(d)][-3:] == ["hash_table", "bplus_tree", "fenwick_tree"]
    again = body(client.post(f"/booking/{sid}/confirm"))["result"]   # double click on Pay
    assert again["pnr"] == b["pnr"] and again["duplicate"] is True
    assert body(client.get(f"/booking/{sid}"))["result"]["pnr"] == b["pnr"]
    body(client.post(f"/booking/{sid}/back"), 400)                       # nothing to undo once paid


def test_booking_validation_errors():
    sid = body(client.post("/booking/start"))["result"]["id"]
    body(client.post(f"/booking/{sid}/step", json={"kind": "passengers", "data": {}}), 400)
    bad = {"train": TRAIN, "from": "SBC", "to": "NDLS", "date": DATE, "class": "SL"}
    body(client.post(f"/booking/{sid}/step", json={"kind": "train", "data": bad}), 400)
    body(client.post(f"/booking/{sid}/back"), 400)
    body(client.get("/booking/S99999"), 404)
    r = client.post("/booking", json={"train": TRAIN, "from": "NDLS", "to": "PUNE", "date": DATE,
                                      "class": "SL", "passengers": [{"name": "X", "age": 200}]})
    assert r.status_code == 422


def test_pnr_cancel_and_waitlist():
    def book(name):
        return body(client.post("/booking", json={
            "train": TRAIN, "from": "NDLS", "to": "SBC", "date": DATE, "class": "1A",
            "passengers": [{"name": name, "age": 40, "gender": "M"}]}))["result"]

    confirmed = [book(f"C{k}") for k in range(24)]
    waiting = book("W")
    assert waiting["passengers"][0]["current"] == "WL 1"  # 1A has no RAC
    d = body(client.get(f"/pnr/{waiting['pnr']}"))
    assert d["inspector"]["structure"] == "hash_table"
    d = body(client.get(f"/waitlist/{TRAIN}/{DATE}/1A"))
    assert [w["pnr"] for w in d["result"]["waitlist"]] == [waiting["pnr"]]
    d = body(client.post(f"/pnr/{confirmed[0]['pnr']}/cancel"))
    assert d["result"]["promoted"] == [{"pnr": waiting["pnr"], "passenger": 1, "from": "WL", "to": "CNF",
                                        "berth": d["result"]["promoted"][0]["berth"]}]
    assert body(client.get(f"/pnr/{waiting['pnr']}"))["result"]["status"] == "CONFIRMED"
    body(client.post(f"/pnr/{confirmed[0]['pnr']}/cancel"), 400)  # already cancelled
    body(client.get("/pnr/0000000000"), 404)


def test_reset_restores_empty_state():
    b = body(client.post("/booking", json={"train": TRAIN, "from": "NDLS", "to": "PUNE", "date": DATE,
                                           "class": "SL", "passengers": [{"name": "X", "age": 30}]}))
    pnr = b["result"]["pnr"]
    d = body(client.post("/demo/reset", params={"bookings": False}))
    assert d["result"]["seconds"] < 2 and d["result"]["seeded_bookings"] == 0
    body(client.get(f"/pnr/{pnr}"), 404)


def test_tatkal_endpoints():
    d = body(client.post("/tatkal/simulate", json={"users": 1000, "bots": 50, "seats": 100, "mode": "fair"}))
    run = d["result"]["run_id"]
    assert d["result"]["sold"] == 100
    f = body(client.get(f"/tatkal/{run}/frames", params={"from": 0, "to": 3}))
    assert len(f["result"]["frames"]) == 3
    body(client.get("/tatkal/T9999/frames"), 404)
    body(client.post("/tatkal/simulate", json={"mode": "lottery"}), 422)


def test_admin_endpoints():
    d = body(client.get("/admin/zones", params={"focus": "pune"}))
    assert d["result"]["path"][-1] == "PUNE"
    d = body(client.get("/admin/platforms/NDLS"))
    assert d["result"]["platforms"]
    d = body(client.post("/admin/platforms/NDLS/assign",
                         json={"platform": 16, "train": "12345", "start": "03:00", "end": "03:30"}))
    assert d["result"]["ok"]
    d = body(client.post("/admin/block-track", json={"a": "asr", "b": "cdg"}))
    assert d["result"]["cut_off"] == ["ASR"]
    body(client.post("/admin/block-track", json={"a": "ASR", "b": "SBC"}), 400)
    d = body(client.post("/admin/trains", json={"number": "20698", "name": "API Link", "type": "Mail",
                                                "route": ["NDLS", "AGC"], "departs": "09:00"}))
    assert [i["structure"] for i in d["inspector"]] == ["avl_tree", "bst"]
    body(client.post("/admin/trains", json={"number": "1", "name": "x", "route": ["A", "B"], "departs": "09:00"}), 422)
    assert body(client.get("/admin/history"))["result"] == [
        "platform 16 at NDLS for 12345", "block ASR-CDG", "add train 20698"]
    assert body(client.post("/admin/undo"))["result"]["undone"] == "add train 20698"
    d = body(client.get("/admin/revenue", params={"from": "2027-01-10", "to": "2027-01-20"}))
    assert len(d["result"]["days"]) == 11
    body(client.get("/admin/bookings", params={"from": "2027-01-10", "to": "2027-01-20"}))
    d = body(client.get("/admin/trees/compare", params={"n": 200}))
    assert d["result"]["bst"]["height"] == 199
    body(client.get("/admin/trains"))
    body(client.get("/admin/network"))


def test_bench_endpoint():
    res = body(client.get("/bench"))["result"]
    names = [r["structure"] for r in res["complexity"]]
    assert "Segment tree (lazy, max/min)" in names and "B+ tree (order 4)" in names
    for row in res["complexity"]:
        assert row["file"].startswith("core/") and row["operations"]
    if res["bench"] is not None:
        assert {b["id"] for b in res["bench"]["benchmarks"]} >= {"hash", "avl", "segment", "fenwick"}


def test_edge_case_endpoints():
    cases = body(client.get("/edge-cases"))["result"]
    assert len(cases) >= 9 and all(c["problem"] and c["fix"] for c in cases)
    d = body(client.post("/edge-cases/senior-upper-berth/run"))
    assert d["result"]["railfix"]["outcome"] and inspectors(d)[0]["structure"] == "min_heap"
    body(client.post("/edge-cases/nope/run"), 404)


def test_coach_has_occupants_and_composition():
    a = body(client.post("/booking", json={"train": TRAIN, "date": DATE, "from": "NDLS", "to": "PUNE", "class": "SL",
                                           "passengers": [{"name": "Ann", "age": 30, "gender": "F"}],
                                           "berths": ["S3-12"]}))["result"]
    v = body(client.get(f"/trains/{TRAIN}/coach/S3", params={"date": DATE, "from": "NDLS", "to": "SBC"}))["result"]
    assert v["occupants"]["12"][0]["pnr"] == a["pnr"] and v["occupants"]["12"][0]["to"] == "PUNE"
    assert [c["coach"] for c in v["composition"]][:2] == ["H1", "A1"] and v["stops"][0] == "NDLS"


def test_group_plan_is_a_dry_run():
    params = {"date": DATE, "class": "3A", "from": "NDLS", "to": "SBC", "ages": "68,38,35,9"}
    d = body(client.get(f"/trains/{TRAIN}/group-plan", params=params))
    r = d["result"]
    assert r["found"] and len(r["placement"]) == 4 and r["seniors"] == [0]
    assert r["types"][0] in ("LB", "SL")                     # the senior is on a lower berth
    assert d["inspector"]["structure"] == "backtracking" and d["inspector"]["steps"]
    v = body(client.get(f"/trains/{TRAIN}/coach/{r['coach']}", params={"date": DATE, "from": "NDLS", "to": "SBC"}))
    assert all(b["free"] for b in v["result"]["berths"] if b["berth"] in r["placement"])   # nothing held
    body(client.get(f"/trains/{TRAIN}/group-plan", params=dict(params, ages="30")), 400)


def test_database_endpoints_follow_a_cancellation():
    body(client.post("/demo/reset"))
    st = body(client.get("/db/status"))["result"]
    assert st["bookings"] == st["bookings_in_memory"] >= 2900
    body(client.post("/pnr/7120115000/cancel"))
    kinds = [e["kind"] for e in body(client.get("/db/events"))["result"]["events"]]
    assert {"CANCEL", "PROMOTE", "SKIP"} <= set(kinds)
    w = body(client.get("/db/waitlist", params={"train": TRAIN, "start_date": DATE, "cls": "2A"}))["result"]
    assert [(r["pnr"], r["status"]) for r in w["database"] if r["status"] == "RAC"] == [("7120115051", "RAC")]
    assert [e["pnr"] for e in w["memory"] if e["list"] == "RAC"] == ["7120115051"]
    c = body(client.get("/db/consistency"))["result"]
    assert c["consistent"] and c["bookings_in_database"] == c["bookings_in_memory"]

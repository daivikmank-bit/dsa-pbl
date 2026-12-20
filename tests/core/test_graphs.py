import itertools
import json
import random

import pytest

from core.backtracking import seat_group
from core.graph import Graph
from core.graph_algos import (
    bfs_fewest_changes, blocked_set, dfs_components, dijkstra, floyd_warshall, unreachable_from,
)
from core.tracer import Tracer


def small_network():
    g = Graph()
    for a, b, km, mins in [("NDLS", "AGC", 195, 120), ("AGC", "BPL", 505, 360), ("NDLS", "KOTA", 465, 300),
                           ("KOTA", "BPL", 360, 300), ("BPL", "ET", 92, 80), ("ET", "NGP", 297, 270)]:
        g.add_edge(a, b, km=km, minutes=mins)
    g.add_vertex("ISLAND")
    return g


def test_graph_basics():
    g = small_network()
    assert g.vertex_count() == 7 and g.edge_count() == 6
    assert g.has_edge("AGC", "NDLS") and not g.has_edge("NDLS", "ET")
    assert g.degree(g.index_of("BPL")) == 3
    with pytest.raises(KeyError):
        g.index_of("XYZ")
    json.dumps(g.snapshot())


def test_dijkstra_by_time_and_km():
    g = small_network()
    tr = Tracer()
    r = dijkstra(g, "NDLS", "NGP", weight="minutes", tracer=tr)
    assert r["path"] == ["NDLS", "AGC", "BPL", "ET", "NGP"] and r["distance"] == 830
    assert any(s["op"] == "settle" for s in tr.drain()["steps"])
    r = dijkstra(g, "NDLS", "BPL", weight="km")
    assert r["path"] == ["NDLS", "AGC", "BPL"] and r["distance"] == 700
    r = dijkstra(g, "NDLS", "BPL", weight=lambda e: e.minutes + 60)  # transfer-style penalty
    assert r["distance"] == 600
    assert dijkstra(g, "NDLS", "ISLAND") is None


def test_dijkstra_with_blocked_track():
    g = small_network()
    r = dijkstra(g, "NDLS", "BPL", weight="km", blocked=blocked_set([("AGC", "BPL")]))
    assert r["path"] == ["NDLS", "KOTA", "BPL"]


def test_bfs_fewest_hops():
    g = small_network()
    g.add_edge("NDLS", "ET", km=800, minutes=900)
    r = bfs_fewest_changes(g, "NDLS", "NGP")
    assert r["hops"] == 2 and r["path"] == ["NDLS", "ET", "NGP"]
    assert bfs_fewest_changes(g, "NDLS", "ISLAND") is None
    assert bfs_fewest_changes(g, "NDLS", "NDLS")["hops"] == 0


def test_dfs_components_and_blocking():
    g = small_network()
    comp, count = dfs_components(g)
    assert count == 2
    assert unreachable_from(g, "NDLS") == ["ISLAND"]
    cut = unreachable_from(g, "NDLS", blocked=blocked_set([("BPL", "ET")]))
    assert sorted(cut) == ["ET", "ISLAND", "NGP"]


def _brute_shortest(g, s, d, w):
    """Try every simple path (small graphs only)."""
    best = float("inf")
    stack = [(g.index_of(s), 0, {g.index_of(s)})]
    target = g.index_of(d)
    while stack:
        u, dist, seen = stack.pop()
        if u == target:
            best = min(best, dist)
            continue
        for e in g.neighbours(u):
            if e.to not in seen:
                stack.append((e.to, dist + w(e), seen | {e.to}))
    return best


def test_dijkstra_and_floyd_vs_brute_force_random():
    rnd = random.Random(15)
    for trial in range(30):
        g = Graph(directed=trial % 2 == 0)
        n = rnd.randint(2, 8)
        for v in range(n):
            g.add_vertex(v)
        for _ in range(rnd.randint(1, 16)):
            a, b = rnd.randrange(n), rnd.randrange(n)
            if a != b:
                g.add_edge(a, b, km=rnd.randint(1, 50))
        fw = floyd_warshall(g, weight="km")
        for s, d in itertools.product(range(n), repeat=2):
            want = _brute_shortest(g, s, d, lambda e: e.km)
            r = dijkstra(g, s, d, weight="km")
            got = float("inf") if r is None else r["distance"]
            assert got == want and fw.distance(s, d) == want
            if r is not None:
                assert sum(e.km for e in r["edges"]) == want
                path = fw.path(s, d)
                assert path[0] == s and path[-1] == d


# ---------------------------------------------------------------- backtracking
SL_BAYS = [[(8 * b + i + 1, t) for i, t in enumerate(["LB", "MB", "UB", "LB", "MB", "UB", "SL", "SU"])]
           for b in range(9)]


def test_family_fits_in_one_bay():
    free = [True] * 73
    r = seat_group(free, SL_BAYS, [{}, {}, {}, {}])
    assert r["scope"] == "same_bay" and r["bays"] == [0] and len(set(r["placement"])) == 4


def test_family_uses_neighbouring_bays_when_split():
    free = [False] * 73
    for b in (5, 6, 7, 9, 10):  # 3 free in bay 0, 2 in bay 1
        free[b] = True
    r = seat_group(free, SL_BAYS, [{}, {}, {}, {}])
    assert r["scope"] == "neighbouring_bays" and r["bays"] == [0, 1]
    assert sorted(r["placement"]) == [5, 6, 7, 9]


def test_senior_gets_lower_berth_with_backtracking():
    free = [False] * 73
    for b in (17, 18, 19, 20):  # bay 2: LB, MB, UB, LB
        free[b] = True
    tr = Tracer()
    people = [{"pref": "LB"}, {}, {"need_lower": True}, {"need_lower": True}]
    r = seat_group(free, SL_BAYS, people, tracer=tr)
    assert r["scope"] == "same_bay"
    assert r["types"][2] == "LB" and r["types"][3] == "LB"
    assert sorted(r["placement"]) == [17, 18, 19, 20]
    assert any(s["op"] == "choose" for s in tr.drain()["steps"])


def test_not_enough_lower_berths_is_pruned():
    free = [False] * 73
    for b in (2, 3, 5, 6):  # no LB free anywhere
        free[b] = True
    r = seat_group(free, SL_BAYS, [{"need_lower": True}, {}])
    assert r["placement"] is None


def test_no_room_returns_none_and_callable_free():
    r = seat_group(lambda b: b in (1, 2), SL_BAYS, [{}, {}, {}])
    assert r["placement"] is None
    assert seat_group(lambda b: True, SL_BAYS, [])["placement"] == []


def test_backtracking_random_placements_are_valid():
    rnd = random.Random(16)
    for _ in range(200):
        free = [False] + [rnd.random() < 0.3 for _ in range(72)]
        people = [{"need_lower": rnd.random() < 0.2, "pref": rnd.choice([None, "UB", "SL"])}
                  for _ in range(rnd.randint(1, 6))]
        r = seat_group(free, SL_BAYS, people)
        types = {b: t for bay in SL_BAYS for b, t in bay}
        if r["placement"] is None:
            free_total = sum(free)
            lowers = sum(1 for b, t in types.items() if free[b] and t == "LB")
            assert free_total < len(people) or lowers < sum(p["need_lower"] for p in people)
            continue
        assert len(set(r["placement"])) == len(people)
        for p, b in zip(people, r["placement"]):
            assert free[b]
            if p["need_lower"]:
                assert types[b] == "LB"

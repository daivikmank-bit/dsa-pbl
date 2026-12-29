"""SearchService: station autocomplete, direct trains, connecting routes.

* suggest:           StationIndex, a BST of name keys: a prefix is the key range
                     [prefix, prefix + max char] (in-order walk); if nothing matches,
                     an in-order scan keeps names within one edit of the query
* direct_trains:     every train (BST in-order) whose RouteList has from before to,
                     running on the right day; heap-sorted; availability from the
                     segment tree
* first_departure_after: BST ceiling over the departure-sorted list
* connecting_routes: a "ride graph" with one edge per train ride (any stop to any
                     later stop of the same train). BFS with the lab queue finds the
                     route with the fewest edges = fewest trains

Connecting routes are planned on typical ride times; they do not yet check
that a connection's timing works on a given date (later week).
"""

from core.binary_heap import heap_sort
from core.bst import BST
from core.graph import Graph
from core.graph_algos import bfs_fewest_changes
from core.hash_table import HashTable
from core.tracer import NULL_TRACER, Tracer
from engine.catalog import hhmm, parse_date
from engine.inspector import payload

ROUGH_FARE_PER_KM = 0.45  # sleeper-class estimate for ranking connecting routes
TICKET_CHARGE = 20        # reservation charge paid once per ticket (per ride)

SORT_KEYS = {
    "departure": lambda r: r["dep_min_of_day"],
    "arrival": lambda r: r["arr_abs_min"],
    "duration": lambda r: r["duration_min"],
    "distance": lambda r: r["km"],
}


def search_keys(name):
    """Keys for one station name, so typing any word finds it.

    "KSR Bengaluru City" -> "ksr bengaluru city", "bengaluru city", "city",
    plus single words of 4+ letters ("bengaluru") for one-typo fuzzy matches.
    """
    words = name.lower().replace(".", "").split()
    keys = [" ".join(words[k:]) for k in range(len(words))]
    for w in words:
        if len(w) >= 4 and w not in keys:
            keys.append(w)
    return keys


def normalise(word):
    """Lower case, letters, digits and spaces only."""
    out = []
    for ch in word.lower():
        if ch.isalnum() or ch == " ":
            out.append(ch)
    return "".join(out)


def within_one_edit(a, b):
    """True if b is a with at most one insert, delete or replace. O(len)."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if la - lb > 1 or lb - la > 1:
        return False
    i = j = 0
    edits = 0
    while i < la and j < lb:
        if a[i] == b[j]:
            i, j = i + 1, j + 1
            continue
        edits += 1
        if edits > 1:
            return False
        if la > lb:
            i += 1
        elif lb > la:
            j += 1
        else:
            i, j = i + 1, j + 1
    return edits + (la - i) + (lb - j) <= 1


def group_codes(pairs):
    """[(key, code)] -> [(key, [codes])]: a HashTable collects the codes of each key."""
    h = HashTable()
    order = []
    for key, code in pairs:
        codes = h.get(key)
        if codes is None:
            codes = []
            h.put(key, codes)
            order.append(key)
        if code not in codes:
            codes.append(code)
    return [(key, h.get(key)) for key in order]


class StationIndex:
    """Station search keys in a BST: key -> list of station codes."""

    def __init__(self, pairs):
        rows = group_codes(pairs)
        self.tree = BST.build_balanced(heap_sort(rows, key=lambda kv: kv[0]))

    @property
    def tracer(self):
        return self.tree.tracer

    @tracer.setter
    def tracer(self, t):
        self.tree.tracer = t

    def starts_with(self, prefix, k=8):
        """(key, codes) whose key starts with prefix, in order: one BST range walk. O(h + k)."""
        p = normalise(prefix)
        return [] if not p else self.tree.prefix(p, k)

    def fuzzy(self, word, k=8):
        """(key, codes) within one edit of word: in-order scan. O(n * L)."""
        w = normalise(word)
        found = []
        for key, codes in self.tree.inorder():
            self.tree.tracer.count("visits")
            if within_one_edit(w, key):
                found.append((key, codes))
        return found[:k]

    def snapshot(self):
        return self.tree.snapshot(max_nodes=63)


class SearchService:
    def __init__(self, catalog, inventory=None):
        self.catalog = catalog
        self.inventory = inventory
        pairs = []
        for s in catalog.station_list:
            for key in search_keys(s["name"]):
                pairs.append((normalise(key), s["code"]))
            pairs.append((normalise(s["code"]), s["code"]))
        self.stations = StationIndex(pairs)
        self.ride_graph = self._build_ride_graph()

    def _build_ride_graph(self):
        g = Graph(directed=True)
        for s in self.catalog.station_list:
            g.add_vertex(s["code"])
        for train in self.catalog.all_trains():
            stops = train.stops
            for i in range(len(stops)):
                for j in range(i + 1, len(stops)):
                    km = stops[j]["km"] - stops[i]["km"]
                    g.add_edge(stops[i]["code"], stops[j]["code"], km=km,
                               minutes=stops[j]["arr_min"] - stops[i]["dep_min"],
                               fare=round(km * ROUGH_FARE_PER_KM), train=train.number, data=(i, j))
        return g

    # autocomplete -----------------------------------------------------------
    def suggest(self, q, k=8):
        t = Tracer()
        self.stations.tracer = t
        hits = self.stations.starts_with(q, k=k * 2)
        mode = "prefix"
        if not hits:
            mode = "fuzzy"
            hits = self.stations.fuzzy(q, k=k * 2)
        snap = self.stations.snapshot()
        self.stations.tracer = NULL_TRACER
        out, seen = [], []
        for word, codes in hits:
            for code in codes:
                if code not in seen and len(out) < k:
                    seen.append(code)
                    s = self.catalog.station(code)
                    out.append({"code": code, "name": s["name"], "zone": s["zone"], "matched": word})
        insp = payload("bst", "prefix = key range (in-order walk)" if mode == "prefix" else "fuzzy: in-order scan, 1 edit",
                       "O(h + k)" if mode == "prefix" else "O(n × L)", snap, t)
        return {"mode": mode, "stations": out}, insp

    # direct trains -----------------------------------------------------------
    def direct_trains(self, from_code, to_code, date, sort="departure", with_availability=True):
        self.catalog.station(from_code)
        self.catalog.station(to_code)
        travel_date = parse_date(date)
        rows = []
        for train in self.catalog.all_trains():  # BST in-order: by train number
            stretch = train.stretch(from_code, to_code)
            if stretch is None:
                continue
            i, j = stretch
            start = train.start_date_for(i, travel_date)
            if not train.runs_from_origin_on(start):
                continue
            a, b = train.stops[i], train.stops[j]
            row = {
                "train": train.summary(),
                "from": from_code, "to": to_code, "i": i, "j": j,
                "start_date": start.isoformat(),
                "dep": a["dep"], "arr": b["arr"],
                "dep_min_of_day": a["dep_min"] % 1440,
                "arr_abs_min": (start - travel_date).days * 1440 + b["arr_min"],
                "arr_day_offset": b["arr_min"] // 1440 - a["dep_min"] // 1440,
                "duration_min": b["arr_min"] - a["dep_min"],
                "km": b["km"] - a["km"],
                "stops": [s["code"] for s in train.route.slice(from_code, to_code)],
            }
            if with_availability and self.inventory is not None:
                row["availability"] = [
                    self.inventory.availability(train.number, start, cls, i, j) for cls in train.classes
                ]
            rows.append(row)
        if sort not in SORT_KEYS:
            raise ValueError(f"sort must be one of {list(SORT_KEYS)}")
        t = Tracer()
        rows = heap_sort(rows, key=SORT_KEYS[sort], tracer=t)
        insp = payload("heap_sort", f"heap sort by {sort}", "O(n log n)",
                       {"type": "array", "cells": [r["train"]["number"] for r in rows]}, t)
        return rows, insp

    def first_departure_after(self, rows_by_departure, time_hhmm):
        """Index of the first train leaving at or after time (rows sorted by departure)."""
        h, m = time_hhmm.split(":")
        t = Tracer()
        tree = BST.build_balanced([((r["dep_min_of_day"], k), k) for k, r in enumerate(rows_by_departure)], tracer=t)
        t.steps.clear()
        hit = tree.ceiling((int(h) * 60 + int(m), -1))
        idx = len(rows_by_departure) if hit is None else hit[1]
        insp = payload("bst", "ceiling(time): first departure at or after", "O(log n)", tree.snapshot(), t)
        return idx, insp

    # connecting routes -------------------------------------------------------
    def connecting_routes(self, from_code, to_code, mode="fewest_changes"):
        self.catalog.station(from_code)
        self.catalog.station(to_code)
        if mode != "fewest_changes":
            raise ValueError("mode must be fewest_changes")
        t = Tracer()
        r = bfs_fewest_changes(self.ride_graph, from_code, to_code, tracer=t)
        structure, op, cx = "bfs", "BFS with a circular-linked-list queue (one edge = one train)", "O(V + E)"
        steps = t.drain()
        visited = [s["node"] for s in steps["steps"] if s["op"] in ("settle", "visit")]
        if r is None:
            route = None
        else:
            legs = []
            for e in r["edges"]:
                train = self.catalog.train(e.train)
                i, j = e.data
                if legs and legs[-1]["train"] == e.train:  # same train: one ticket, not a change
                    i = legs.pop()["_i"]
                a, b = train.stops[i], train.stops[j]
                legs.append({"train": e.train, "name": train.name, "from": a["code"], "to": b["code"],
                             "dep": a["dep"], "arr": b["arr"], "minutes": b["arr_min"] - a["dep_min"],
                             "km": b["km"] - a["km"], "_i": i,
                             "stops": [s["code"] for s in train.stops[i:j + 1]]})
            for leg in legs:
                del leg["_i"]
            route = {
                "mode": mode,
                "legs": legs,
                "changes": len(legs) - 1,
                "ride_minutes": sum(l["minutes"] for l in legs),
                "ride_time": _duration(sum(l["minutes"] for l in legs)),
                "km": sum(l["km"] for l in legs),
                "est_fare_sl": sum(round(l["km"] * ROUGH_FARE_PER_KM) + TICKET_CHARGE for l in legs),
                "path": r["path"],
            }
        insp = {
            "structure": structure, "operation": op, "complexity": cx,
            "snapshot": {"type": "graph_search", "visited": visited,
                         "path": route["path"] if route else []},
            "steps": steps["steps"], "counters": steps["counters"],
        }
        return route, insp


def _duration(minutes):
    return f"{minutes // 60}h {minutes % 60:02d}m"


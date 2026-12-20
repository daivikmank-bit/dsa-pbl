"""SearchService: station autocomplete, direct trains, connecting routes.

* suggest:           Trie prefix search, fuzzy fallback (one edit) when nothing matches
* direct_trains:     every train (AVL in-order) whose RouteList has from before to,
                     running on the right day; merge-sorted; availability from the
                     segment tree
* first_departure_after: binary search over the departure-sorted list
* connecting_routes: a "ride graph" with one edge per train ride (any stop to any
                     later stop of the same train). Fastest/cheapest = Dijkstra with
                     a change penalty; fewest changes = BFS (fewest edges = fewest trains)

Connecting routes are planned on typical ride times; they do not yet check
that a connection's timing works on a given date (later week).
"""

from core.graph import Graph
from core.graph_algos import bfs_fewest_changes, dijkstra
from core.sorting import lower_bound, merge_sort
from core.tracer import NULL_TRACER, Tracer
from core.trie import Trie
from engine.catalog import hhmm, parse_date
from engine.inspector import payload

CHANGE_PENALTY_MIN = 60   # minutes added per train ride when ranking by time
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


class SearchService:
    def __init__(self, catalog, inventory=None):
        self.catalog = catalog
        self.inventory = inventory
        self.trie = Trie()
        for s in catalog.station_list:
            for key in search_keys(s["name"]):
                self.trie.insert(key, s["code"])
            self.trie.insert(s["code"], s["code"])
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
        self.trie.tracer = t
        hits = self.trie.starts_with(q, k=k * 2)
        mode = "prefix"
        if not hits:
            mode = "fuzzy"
            hits = [(w, pl) for w, _, pl in self.trie.fuzzy(q, max_edits=1, k=k * 2)]
        snap = self.trie.snapshot(q if mode == "prefix" else "")
        self.trie.tracer = NULL_TRACER
        out, seen = [], []
        for word, codes in hits:
            for code in codes:
                if code not in seen and len(out) < k:
                    seen.append(code)
                    s = self.catalog.station(code)
                    out.append({"code": code, "name": s["name"], "zone": s["zone"], "matched": word})
        insp = payload("trie", "starts_with" if mode == "prefix" else "fuzzy (1 edit)",
                       "O(L + k)" if mode == "prefix" else "O(nodes × L), pruned", snap, t)
        return {"mode": mode, "stations": out}, insp

    # direct trains -----------------------------------------------------------
    def direct_trains(self, from_code, to_code, date, sort="departure", with_availability=True):
        self.catalog.station(from_code)
        self.catalog.station(to_code)
        travel_date = parse_date(date)
        rows = []
        for train in self.catalog.all_trains():  # AVL in-order: by train number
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
        rows = merge_sort(rows, key=SORT_KEYS[sort], tracer=t)
        insp = payload("merge_sort", f"merge_sort by {sort}", "O(n log n)",
                       {"type": "array", "cells": [r["train"]["number"] for r in rows]}, t)
        return rows, insp

    def first_departure_after(self, rows_by_departure, time_hhmm):
        """Index of the first train leaving at or after time (rows sorted by departure)."""
        h, m = time_hhmm.split(":")
        t = Tracer()
        idx = lower_bound(rows_by_departure, int(h) * 60 + int(m),
                          key=lambda r: r["dep_min_of_day"], tracer=t)
        insp = payload("binary_search", "lower_bound", "O(log n)",
                       {"type": "array", "cells": [r["dep"] for r in rows_by_departure], "found": idx}, t)
        return idx, insp

    # connecting routes -------------------------------------------------------
    def connecting_routes(self, from_code, to_code, mode="fastest"):
        self.catalog.station(from_code)
        self.catalog.station(to_code)
        t = Tracer()
        if mode == "fastest":
            r = dijkstra(self.ride_graph, from_code, to_code,
                         weight=lambda e: e.minutes + CHANGE_PENALTY_MIN, tracer=t)
            structure, op, cx = "dijkstra", "Dijkstra (minutes + change penalty)", "O((V + E) log V)"
        elif mode == "cheapest":
            r = dijkstra(self.ride_graph, from_code, to_code,
                         weight=lambda e: e.fare + TICKET_CHARGE, tracer=t)
            structure, op, cx = "dijkstra", "Dijkstra (fare + ticket charge)", "O((V + E) log V)"
        elif mode == "fewest_changes":
            r = bfs_fewest_changes(self.ride_graph, from_code, to_code, tracer=t)
            structure, op, cx = "bfs", "BFS (one edge = one train)", "O(V + E)"
        else:
            raise ValueError("mode must be fastest, cheapest or fewest_changes")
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


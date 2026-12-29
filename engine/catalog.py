"""Catalog: stations, tracks and trains loaded from data/, shared by every service.

* stations:     HashTable code -> station dict
* trains:       BST keyed by train number -> Train, built middle key first (height ~ log n)
* Train.route:  RouteList of stops; Train.stop_index: HashTable code -> stop number
* track_graph:  undirected Graph of the physical network (for the map and DFS)
"""

import datetime as dt
import json
import pathlib

from core.binary_heap import heap_sort
from core.bst import BST
from core.graph import Graph
from core.hash_table import HashTable
from core.linked_list import RouteList

DATA_DIR = pathlib.Path(__file__).resolve().parents[1] / "data"
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def parse_date(d):
    return d if isinstance(d, dt.date) else dt.date.fromisoformat(d)


def hhmm(minutes):
    m = minutes % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


class Train:
    def __init__(self, raw):
        self.number = raw["number"]
        self.name = raw["name"]
        self.type = raw["type"]
        self.classes = raw["classes"]          # class -> coach count (seed dict)
        self.runs_on = raw["runs_on"]
        self.stops = raw["stops"]              # list of stop dicts, in order
        self.route = RouteList(key=lambda s: s["code"])
        self.stop_index = HashTable()
        for i, s in enumerate(self.stops):
            self.route.append_stop(s)
            self.stop_index.put(s["code"], i)

    @property
    def segments(self):
        return len(self.stops) - 1

    def segment_labels(self):
        return [f"{self.stops[k]['code']}-{self.stops[k + 1]['code']}" for k in range(self.segments)]

    def stretch(self, from_code, to_code):
        """(i, j) stop numbers if the train goes from -> to, else None."""
        i, j = self.stop_index.get(from_code), self.stop_index.get(to_code)
        if i is None or j is None or i >= j:
            return None
        return i, j

    def dep_day(self, i):
        """Day offset (from the train's start) of departure from stop i."""
        return self.stops[i]["dep_min"] // 1440

    def start_date_for(self, i, travel_date):
        """The date the train left its origin, for a passenger boarding at stop i on travel_date."""
        return parse_date(travel_date) - dt.timedelta(days=self.dep_day(i))

    def runs_from_origin_on(self, start_date):
        return DAYS[parse_date(start_date).weekday()] in self.runs_on

    def summary(self):
        return {"number": self.number, "name": self.name, "type": self.type,
                "from": self.stops[0]["code"], "to": self.stops[-1]["code"],
                "classes": list(self.classes), "runs_on": self.runs_on}


class Catalog:
    def __init__(self, data_dir=DATA_DIR):
        data_dir = pathlib.Path(data_dir)
        st = json.loads((data_dir / "stations.json").read_text())
        self.zones = st["zones"]
        self.station_list = st["stations"]
        self.stations = HashTable()
        for s in self.station_list:
            self.stations.put(s["code"], s)
        self.tracks = json.loads((data_dir / "tracks.json").read_text())["tracks"]
        self.track_graph = Graph()
        for s in self.station_list:
            self.track_graph.add_vertex(s["code"], s)
        for t in self.tracks:
            self.track_graph.add_edge(t["a"], t["b"], km=t["km"], minutes=t["minutes"])
        trains = [(raw["number"], Train(raw)) for raw in json.loads((data_dir / "trains.json").read_text())["trains"]]
        self.trains = BST.build_balanced(heap_sort(trains, key=lambda kv: kv[0]))
        fare_path = data_dir / "fare_rules.json"
        self.fare_rules = json.loads(fare_path.read_text()) if fare_path.exists() else None

    def station(self, code):
        s = self.stations.get(code)
        if s is None:
            raise KeyError(f"unknown station {code}")
        return s

    def train(self, number):
        t = self.trains.search(str(number))
        if t is None:
            raise KeyError(f"unknown train {number}")
        return t

    def all_trains(self):
        return self.trains.values()

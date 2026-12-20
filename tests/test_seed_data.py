"""Seed files are consistent: known stations, no duplicate tracks, one connected network."""

import json
import pathlib

DATA = pathlib.Path(__file__).resolve().parents[1] / "data"


def load():
    st = json.loads((DATA / "stations.json").read_text())
    tr = json.loads((DATA / "tracks.json").read_text())
    return st, tr["tracks"]


def test_stations_well_formed():
    st, _ = load()
    codes = [s["code"] for s in st["stations"]]
    assert len(codes) == 40 and len(set(codes)) == 40
    for s in st["stations"]:
        assert s["zone"] in st["zones"]
        assert 6 <= s["lat"] <= 36 and 68 <= s["lon"] <= 98  # inside India
        assert s["platforms"] >= 1


def test_tracks_reference_stations_and_are_unique():
    st, tracks = load()
    codes = {s["code"] for s in st["stations"]}
    pairs = set()
    for t in tracks:
        assert t["a"] in codes and t["b"] in codes and t["a"] != t["b"]
        assert t["km"] > 0 and t["minutes"] > 0
        pair = frozenset((t["a"], t["b"]))
        assert pair not in pairs
        pairs.add(pair)
    assert 60 <= len(tracks) <= 80


def test_network_is_connected():
    st, tracks = load()
    adj = {s["code"]: [] for s in st["stations"]}
    for t in tracks:
        adj[t["a"]].append(t["b"])
        adj[t["b"]].append(t["a"])
    seen, todo = {"NDLS"}, ["NDLS"]
    while todo:
        for n in adj[todo.pop()]:
            if n not in seen:
                seen.add(n)
                todo.append(n)
    assert seen == set(adj)

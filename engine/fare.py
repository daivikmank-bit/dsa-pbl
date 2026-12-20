"""FareService: fares from the infix formulas in data/fare_rules.json.

Each class's formula is parsed once (shunting-yard with a Stack, then an
ExpressionTree). A fare is the tree evaluated with the class constants plus
km, tatkal (0/1) and superfast (0/1). The top-level "+" terms give the
breakdown shown on the fare panel.

Floyd–Warshall on the track graph gives the shortest rail distance between
any two stations; it prices connecting-route legs and the admin fare chart.
"""

from core.expression_tree import ExpressionTree, to_postfix, tokenize
from core.graph_algos import floyd_warshall
from core.hash_table import HashTable
from core.tracer import Tracer
from engine.inspector import payload

TERM_NAMES = ["Base fare", "Reservation", "Superfast", "Tatkal", "GST"]


class FareService:
    def __init__(self, catalog):
        self.catalog = catalog
        self.rules = HashTable()
        for cls, rule in catalog.fare_rules["classes"].items():
            self.rules.put(cls, {
                "name": rule["name"],
                "formula": rule["formula"],
                "constants": rule["constants"],
                "postfix": to_postfix(tokenize(rule["formula"])),
                "tree": ExpressionTree.from_infix(rule["formula"]),
            })
        self.distances = floyd_warshall(catalog.track_graph, weight="km")

    def _rule(self, cls):
        r = self.rules.get(cls)
        if r is None:
            raise KeyError(f"no fare rule for class {cls}")
        return r

    def fare(self, cls, km, tatkal=False, superfast=False):
        """Per-passenger fare and its breakdown."""
        r = self._rule(cls)
        env = dict(r["constants"])
        env.update(km=km, tatkal=1 if tatkal else 0, superfast=1 if superfast else 0)
        b = r["tree"].breakdown(env)
        lines = []
        for k, term in enumerate(b["terms"]):
            name = _term_name(term["term"], k)
            lines.append({"name": name, "formula": term["term"], "amount": round(term["value"])})
        return {"class": cls, "km": km, "tatkal": bool(tatkal), "per_passenger": round(b["total"]),
                "lines": lines}

    def fare_for_trip(self, train, cls, i, j, tatkal=False):
        km = train.stops[j]["km"] - train.stops[i]["km"]
        return self.fare(cls, km, tatkal=tatkal, superfast=train.type in ("Superfast", "Rajdhani", "Shatabdi"))

    def rail_distance(self, a, b):
        return self.distances.distance(a, b)

    def inspector(self, cls, km, tatkal=False, superfast=False):
        """Expression tree with every node's value, and the postfix the stack produced."""
        r = self._rule(cls)
        t = Tracer()
        r["tree"].tracer = t
        env = dict(r["constants"])
        env.update(km=km, tatkal=1 if tatkal else 0, superfast=1 if superfast else 0)
        r["tree"].evaluate(env)
        from core.tracer import NULL_TRACER
        r["tree"].tracer = NULL_TRACER
        snap = r["tree"].snapshot()
        snap["postfix"] = r["postfix"]
        return payload("expression_tree", "evaluate (post-order)", "O(n)", snap, t)


def _term_name(term, k):
    if term.startswith("max(min_fare"):
        return "Base fare"
    if term.startswith("reservation"):
        return "Reservation"
    if term.startswith("superfast"):
        return "Superfast charge"
    if term.startswith("tatkal"):
        return "Tatkal charge"
    if term.startswith("round(gst"):
        return "GST (5%)"
    return TERM_NAMES[k] if k < len(TERM_NAMES) else term

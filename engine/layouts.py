"""Coach layouts per class: bays of berths, berth numbers and types.

LB/MB/UB = lower/middle/upper berth, SL/SU = side lower/upper,
W/M/A = window/middle/aisle seat (chair car).
"""

COACH_PREFIX = {"SL": "S", "3A": "B", "2A": "A", "1A": "H", "CC": "C"}

# (pattern of one bay, number of bays)
_BAYS = {
    "SL": (["LB", "MB", "UB", "LB", "MB", "UB", "SL", "SU"], 9),   # 72 berths
    "3A": (["LB", "MB", "UB", "LB", "MB", "UB", "SL", "SU"], 8),   # 64 berths
    "2A": (["LB", "UB", "LB", "UB", "SL", "SU"], 8),               # 48 berths
    "1A": (["LB", "UB", "LB", "UB"], 6),                           # 24 berths
    "CC": (["W", "M", "A", "A", "W"], 15),                         # 75 seats
}

CLASS_ORDER = ["1A", "2A", "3A", "SL", "CC"]
LOWER_TYPES = ("LB", "SL")  # berths a senior can use without climbing


class CoachLayout:
    def __init__(self, cls):
        if cls not in _BAYS:
            raise KeyError(f"unknown class {cls}")
        pattern, n_bays = _BAYS[cls]
        self.cls = cls
        self.prefix = COACH_PREFIX[cls]
        self.per_bay = len(pattern)
        self.berths = len(pattern) * n_bays
        # bays[b] = [(berth_number, type), ...]; berth numbers start at 1
        self.bays = [[(b * len(pattern) + k + 1, t) for k, t in enumerate(pattern)] for b in range(n_bays)]
        self._types = [None] + [t for bay in self.bays for _, t in bay]

    def type_of(self, berth):
        return self._types[berth]

    def bay_of(self, berth):
        return (berth - 1) // self.per_bay

    def coach_label(self, index):
        return f"{self.prefix}{index + 1}"


_CACHE = {}


def layout(cls):
    if cls not in _CACHE:
        _CACHE[cls] = CoachLayout(cls)
    return _CACHE[cls]

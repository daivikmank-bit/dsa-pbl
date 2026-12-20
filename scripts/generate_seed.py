"""Build data/trains.json and data/fare_rules.json from stations.json and tracks.json.

    python scripts/generate_seed.py

Uses random.seed(42), so everyone on the team gets identical data. Every
route below must follow tracks that exist in tracks.json (checked).
Train numbers, names, timings and fares are made up ("sample data").

Train 20601 is the hand-written demo train: Delhi -> Bengaluru via Bhopal
and Pune, used for the "one berth, two tickets" demo.

    python scripts/generate_seed.py --bookings

also books about 3,000 tickets over 14 days through the real engine and saves
them to bookings_seed.json (loaded by POST /demo/reset), and writes
demo_scenarios.json with the exact train, date, berth and PNR for each step
of the demo script. Coach S3 of the demo train on the demo date is kept empty
so the "one berth, two tickets" step always starts clean, and 2A of that run is
filled with RAC and waitlisted passengers for the cancellation step.
"""

import datetime as dt
import json
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# type -> (speed factor on typical track minutes, halt minutes, coaches per class)
TYPES = {
    "Rajdhani": (0.80, 10, {"3A": 4, "2A": 2, "1A": 1}),
    "Shatabdi": (0.80, 5, {"CC": 4}),
    "Superfast": (0.90, 10, {"SL": 6, "3A": 3, "2A": 1, "1A": 1}),
    "Express": (1.00, 10, {"SL": 6, "3A": 2, "2A": 1}),
    "Mail": (1.05, 15, {"SL": 6, "3A": 2, "2A": 1}),
}

# number, name, type, route, origin departure, runs_on (None = daily)
ROUTES = [
    ("20601", "Garden City Express", "Superfast",
     "NDLS AGC VGLJ BPL ET BSL PUNE SUR GTL SBC", "20:00", None),  # demo train
    ("20602", "Western Rajdhani", "Rajdhani", "BCT ST BRC RTM KOTA NDLS", "17:00", None),
    ("20603", "Grand Trunk Mail", "Mail", "NDLS AGC VGLJ BPL ET NGP SC BZA MAS", "18:40", None),
    ("20604", "Eastern Rajdhani", "Rajdhani", "NDLS CNB PRYJ DDU PNBE HWH", "16:55", None),
    ("20605", "Awadh Link Mail", "Mail", "NDLS LKO DDU HWH", "21:10", None),
    ("20606", "Coastal Superfast", "Superfast", "HWH KGP BBS VSKP BZA MAS", "14:50", None),
    ("20607", "Gitanjali Link Express", "Express", "HWH KGP NGP BSL CSMT", "13:50", None),
    ("20608", "Udyan Link Express", "Express", "CSMT PUNE SUR GTL SBC", "08:05", None),
    ("20609", "Deccan Hills Express", "Express", "CSMT PUNE UBL YPR SBC MYS", "21:15", ["Mon", "Wed", "Fri", "Sun"]),
    ("20610", "Garden Shatabdi", "Shatabdi", "MAS KPD SBC MYS", "06:00", ["Mon", "Tue", "Thu", "Fri", "Sat", "Sun"]),
    ("20611", "Malabar Link Express", "Express", "MAS KPD CBE ERS", "21:30", None),
    ("20612", "Nilgiri Superfast", "Superfast", "SC GTL SBC KPD CBE ERS", "12:30", ["Tue", "Thu", "Sat"]),
    ("20613", "East Coast Express", "Express", "SC BZA VSKP BBS HWH", "16:00", None),
    ("20614", "Golden Temple Link", "Express", "CDG NDLS JP ADI BRC ST BCT", "05:30", None),
    ("20615", "Five Rivers Express", "Express", "ASR CDG NDLS LKO DDU PNBE", "17:45", ["Mon", "Thu", "Sat"]),
    ("20616", "Pink City Superfast", "Superfast", "JP KOTA BPL ET JBP PRYJ PNBE", "14:20", None),
    ("20617", "Sabarmati Link Express", "Express", "ADI RTM BPL ET NGP KGP HWH", "09:40", ["Tue", "Fri"]),
    ("20618", "Narmada Express", "Express", "NDLS AGC VGLJ BPL ET JBP", "22:30", None),
    ("20619", "Tapti Superfast", "Superfast", "BCT ST BSL NGP SC", "19:05", None),
    ("20620", "Godavari Express", "Express", "CSMT SC BZA VSKP BBS", "12:10", None),
    ("20621", "Kerala Link Superfast", "Superfast", "ERS MAS BZA NGP ET BPL VGLJ AGC NDLS", "11:25", None),
    ("20622", "Southern Rajdhani", "Rajdhani", "SBC GTL SC NGP ET BPL VGLJ AGC NDLS", "20:00", None),
    ("20623", "Sahyadri Ganga Express", "Express", "PUNE BSL ET JBP PRYJ DDU PNBE", "15:15", ["Mon", "Wed", "Sat"]),
    ("20624", "Mysuru Mumbai Express", "Express", "MYS UBL PUNE CSMT", "15:00", None),
    ("20625", "Desert Ganga Mail", "Mail", "JP NDLS CNB PRYJ DDU HWH", "06:15", None),
]

# Fare per class: infix formulas evaluated by the expression tree.
# AC classes add 5% GST on the base + charges; SL has none.
BASE = "max(min_fare, round(km * rate))"
CHARGES = "reservation + superfast * sf_charge"
TATKAL = "tatkal * min(tatkal_max, max(tatkal_min, round(km * rate * tatkal_pct)))"
GST = f"round(gst * ({BASE} + {CHARGES}))"
FARE_RULES = {
    "classes": {
        "SL": {"name": "Sleeper", "formula": f"{BASE} + {CHARGES} + {TATKAL}",
               "constants": {"rate": 0.45, "min_fare": 150, "reservation": 20, "sf_charge": 30,
                             "tatkal_pct": 0.10, "tatkal_min": 100, "tatkal_max": 200}},
        "3A": {"name": "AC 3 Tier", "formula": f"{BASE} + {CHARGES} + {TATKAL} + {GST}",
               "constants": {"rate": 1.20, "min_fare": 400, "reservation": 40, "sf_charge": 45,
                             "tatkal_pct": 0.30, "tatkal_min": 300, "tatkal_max": 400, "gst": 0.05}},
        "2A": {"name": "AC 2 Tier", "formula": f"{BASE} + {CHARGES} + {TATKAL} + {GST}",
               "constants": {"rate": 1.70, "min_fare": 600, "reservation": 50, "sf_charge": 45,
                             "tatkal_pct": 0.30, "tatkal_min": 400, "tatkal_max": 500, "gst": 0.05}},
        "1A": {"name": "AC First Class", "formula": f"{BASE} + {CHARGES} + {GST}",
               "constants": {"rate": 2.85, "min_fare": 1000, "reservation": 60, "sf_charge": 75,
                             "gst": 0.05}},
        "CC": {"name": "AC Chair Car", "formula": f"{BASE} + {CHARGES} + {TATKAL} + {GST}",
               "constants": {"rate": 1.05, "min_fare": 250, "reservation": 40, "sf_charge": 45,
                             "tatkal_pct": 0.30, "tatkal_min": 125, "tatkal_max": 225, "gst": 0.05}},
    },
    "inputs": ["km", "tatkal (0 or 1)", "superfast (0 or 1)"],
}


def hhmm(total):
    m = total % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def round5(x):
    return int(5 * round(x / 5))


def build_train(number, name, ttype, route, dep, runs_on, tracks, rnd):
    speed, halt, classes = TYPES[ttype]
    codes = route.split()
    h, m = dep.split(":")
    t = int(h) * 60 + int(m)
    km = 0
    stops = []
    for i, code in enumerate(codes):
        if i > 0:
            key = frozenset((codes[i - 1], code))
            if key not in tracks:
                raise SystemExit(f"{number}: no track {codes[i - 1]}-{code}")
            tr = tracks[key]
            t += max(5, round5(tr["minutes"] * speed * rnd.uniform(0.95, 1.08)))
            km += tr["km"]
        arr_min = None if i == 0 else t
        if 0 < i < len(codes) - 1:
            t += halt
        dep_min = None if i == len(codes) - 1 else t
        stops.append({
            "code": code,
            "arr": None if arr_min is None else hhmm(arr_min),
            "dep": None if dep_min is None else hhmm(dep_min),
            "arr_min": arr_min,
            "dep_min": dep_min,
            "day": (arr_min if arr_min is not None else dep_min) // 1440,
            "km": km,
        })
    return {"number": number, "name": name, "type": ttype, "classes": classes,
            "runs_on": runs_on or DAYS, "stops": stops}


DEMO_TRAIN, DEMO_DATE = "20601", "2027-01-15"
FIRST_DAY, DAYS_SEEDED, TARGET = dt.date(2027, 1, 8), 14, 3000
FIRST = ["Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Krishna", "Ishaan", "Rohan",
         "Ananya", "Diya", "Aadhya", "Saanvi", "Pari", "Myra", "Anika", "Navya", "Kavya", "Meera",
         "Rahul", "Priya", "Suresh", "Lakshmi", "Imran", "Fatima", "Joseph", "Mary", "Gurpreet", "Harpreet"]
LAST = ["Sharma", "Patel", "Reddy", "Iyer", "Nair", "Das", "Singh", "Khan", "Mehta", "Joshi",
        "Kulkarni", "Banerjee", "Menon", "Gupta", "Rao", "Pillai", "Sen", "Verma", "Fernandes", "Gill"]


def person(rnd, female=None):
    age = rnd.choice([rnd.randint(18, 59)] * 6 + [rnd.randint(60, 82), rnd.randint(4, 17)])
    gender = ("F" if female else "M") if female is not None else rnd.choice("MF")
    return {"name": f"{rnd.choice(FIRST)} {rnd.choice(LAST)}", "age": age, "gender": gender,
            "pref": rnd.choice([None, None, None, "LB", "UB", "SL"])}


def generate_bookings():
    sys.path.insert(0, str(ROOT))
    from engine.system import RailFix

    rnd = random.Random(42)
    rf = RailFix(DATA)
    demo = rf.catalog.train(DEMO_TRAIN)
    sbc = demo.stop_index.get("SBC")
    # keep S3 of the demo run empty: hold it while seeding, release afterwards
    s3 = 2
    for b in range(1, 73):
        rf.inventory.hold(DEMO_TRAIN, DEMO_DATE, "SL", 0, sbc, s3, b)

    # the cancellation demo: fill 2A on the demo run, then RAC and waitlist
    two_a = []
    for k in range(48):
        b, _ = rf.booking.book(DEMO_TRAIN, DEMO_DATE, "NDLS", "SBC", "2A", [person(rnd)])
        two_a.append(b["pnr"])
    waiting = []
    for quota, female, age in [("GN", None, None), ("GN", None, None), ("LD", True, None), ("SS", None, 67)]:
        p = person(rnd, female)
        if age:
            p["age"] = age
        b, _ = rf.booking.book(DEMO_TRAIN, DEMO_DATE, "NDLS", "SBC", "2A", [p], quota=quota)
        waiting.append({"pnr": b["pnr"], "status": b["passengers"][0]["current"], "quota": quota})

    trains = rf.catalog.all_trains()
    made = len(two_a) + len(waiting)
    tries = 0
    while made < TARGET and tries < TARGET * 3:
        tries += 1
        day = FIRST_DAY + dt.timedelta(days=rnd.randrange(DAYS_SEEDED))
        train = rnd.choice(trains)
        i = rnd.randrange(train.segments)
        j = rnd.randrange(i + 1, train.segments + 1)
        start = day
        travel = start + dt.timedelta(days=train.dep_day(i))
        if not train.runs_from_origin_on(start):
            continue
        cls = rnd.choice(list(train.classes))
        quota = rnd.choice(["GN"] * 8 + ["SS", "LD"])
        n = rnd.choice([1, 1, 1, 2, 2, 3, 4])
        people = [person(rnd, True if quota == "LD" else None) for _ in range(n)]
        if quota == "SS":
            for p in people:
                p["age"] = max(p["age"], 60 + rnd.randrange(20))
        prefs = {"CC": ["W", "A", None], "1A": ["LB", "UB", None], "2A": ["LB", "UB", "SL", None]}
        if cls in prefs:
            for p in people:
                p["pref"] = rnd.choice(prefs[cls])
        rf.booking.book(train.number, travel, train.stops[i]["code"], train.stops[j]["code"], cls, people,
                        quota=quota, tatkal=rnd.random() < 0.15, together=n > 1 and rnd.random() < 0.5)
        made += 1

    for b in range(1, 73):
        rf.inventory.release(DEMO_TRAIN, DEMO_DATE, "SL", 0, sbc, s3, b)
    records = rf.booking.export()
    (DATA / "bookings_seed.json").write_text(json.dumps({"seed": 42, "first_day": FIRST_DAY.isoformat(),
                                                         "days": DAYS_SEEDED, "bookings": records}) + "\n")
    scenarios = {
        "seed": 42,
        "date": DEMO_DATE,
        "note": "Everything here is reproducible after POST /demo/reset.",
        "steps": [
            {"time": "1:00", "screen": "Search", "action": "Type 'Ben', then the typo 'Bengalru'",
             "data": {"prefix": "Ben", "typo": "Bengalru", "expect": "SBC"}},
            {"time": "1:45", "screen": "Results", "action": "Connecting routes ASR -> MYS: Fastest, Cheapest, Fewest changes",
             "data": {"from": "ASR", "to": "MYS"}},
            {"time": "2:30", "screen": "Coach", "action": "Sell S3-12 NDLS->PUNE, then PUNE->SBC on the same berth",
             "data": {"train": DEMO_TRAIN, "date": DEMO_DATE, "coach": "S3", "berth": 12,
                      "first": ["NDLS", "PUNE"], "second": ["PUNE", "SBC"],
                      "second_travel_date": (dt.date.fromisoformat(DEMO_DATE) + dt.timedelta(days=1)).isoformat()}},
            {"time": "3:30", "screen": "Booking", "action": "Seat my family together (4), one passenger aged 65",
             "data": {"train": DEMO_TRAIN, "date": DEMO_DATE, "from": "NDLS", "to": "SBC", "class": "SL",
                      "passengers": [{"name": "Asha", "age": 65, "gender": "F"}, {"name": "Ravi", "age": 38, "gender": "M"},
                                     {"name": "Meera", "age": 35, "gender": "F"}, {"name": "Kiran", "age": 9, "gender": "M"}]}},
            {"time": "4:15", "screen": "Booking", "action": "Go forward two steps, press Back, show the fare breakdown",
             "data": {"train": DEMO_TRAIN, "class": "3A", "from": "NDLS", "to": "PUNE", "date": DEMO_DATE}},
            {"time": "5:00", "screen": "Tatkal Arena", "action": "10,000 users + 200 bots, both modes",
             "data": {"users": 10000, "bots": 200, "seats": 400, "seed": 42, "server_rps": 50}},
            {"time": "6:15", "screen": "PNR", "action": "Cancel a confirmed 2A ticket on the demo run; RAC and waitlist move up",
             "data": {"cancel_pnr": two_a[0], "waiting": waiting, "train": DEMO_TRAIN, "start_date": DEMO_DATE, "class": "2A"}},
            {"time": "7:00", "screen": "Admin", "action": "Block ASR-CDG; bookings 2027-01-10..2027-01-20; add a train",
             "data": {"block": ["ASR", "CDG"], "range": ["2027-01-10", "2027-01-20"],
                      "new_train": {"number": "20699", "name": "Demo Link Express", "type": "Express",
                                    "route": ["NDLS", "AGC", "VGLJ", "BPL"], "departs": "07:00"}}},
            {"time": "7:45", "screen": "Complexity", "action": "Benchmark charts from scripts/bench.py", "data": {}},
        ],
    }
    (DATA / "demo_scenarios.json").write_text(json.dumps(scenarios, indent=2) + "\n")
    print(f"wrote {len(records)} bookings and {len(scenarios['steps'])} demo steps")


def main():
    rnd = random.Random(42)
    tracks = {frozenset((t["a"], t["b"])): t
              for t in json.loads((DATA / "tracks.json").read_text())["tracks"]}
    trains = [build_train(*r, tracks, rnd) for r in ROUTES]
    (DATA / "trains.json").write_text(json.dumps({"trains": trains}, indent=2) + "\n")
    (DATA / "fare_rules.json").write_text(json.dumps(FARE_RULES, indent=2) + "\n")
    print(f"wrote {len(trains)} trains and {len(FARE_RULES['classes'])} fare rules")
    if "--bookings" in sys.argv:
        generate_bookings()


if __name__ == "__main__":
    main()

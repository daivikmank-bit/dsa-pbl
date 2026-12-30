"""RailFix from the command line.

    python scripts/cli.py suggest ben
    python scripts/cli.py search NDLS BPL 2027-01-15 [--sort duration]
    python scripts/cli.py routes ASR MYS
    python scripts/cli.py demo          # book -> fill up -> waitlist -> cancel -> promote

State lives in memory, so book/cancel/promote are shown together by `demo`.
"""

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from engine.system import RailFix  # noqa: E402


def show_booking(b):
    print(f"  PNR {b['pnr']}  {b['train']} {b['from']}->{b['to']} {b['date']} {b['class']}  "
          f"{b['status']}  Rs {b['total_fare']}")
    for p in b["passengers"]:
        print(f"    {p['name']:<10} {p['age']:>3}  booked {p['booked_as']:<16} now {p['current']}")


def demo(rf):
    train, date = "20601", "2027-01-15"
    print("1. One berth, two tickets: S3-12 Delhi->Pune, then Pune->Bengaluru")
    t = rf.catalog.train(train)
    ndls, pune, sbc = (t.stop_index.get(c) for c in ("NDLS", "PUNE", "SBC"))
    a = rf.inventory.hold(train, date, "SL", ndls, pune, 2, 12)
    b = rf.inventory.hold(train, date, "SL", pune, sbc, 2, 12)
    print(f"   {a['coach']}-{a['berth']} sold NDLS->PUNE and {b['coach']}-{b['berth']} sold PUNE->SBC")
    rf.inventory.release(train, date, "SL", ndls, pune, 2, 12)
    rf.inventory.release(train, date, "SL", pune, sbc, 2, 12)

    print("\n2. Family of 4 seated together, with a 65-year-old")
    fam = [{"name": "Asha", "age": 65, "gender": "F"}, {"name": "Ravi", "age": 38, "gender": "M"},
           {"name": "Meera", "age": 35, "gender": "F"}, {"name": "Kiran", "age": 9, "gender": "M"}]
    family, _ = rf.booking.book(train, date, "NDLS", "SBC", "SL", fam, together=True)
    show_booking(family)

    print("\n3. Fill 1A (24 berths) NDLS->SBC, then three more bookings wait")
    for k in range(24):
        rf.booking.book(train, date, "NDLS", "SBC", "1A", [{"name": f"P{k}", "age": 30, "gender": "M"}])
    rf.waitlist.state(train, date, "1A").rac_limit = 1  # 1A has no RAC normally; 1 for the demo
    waiting = []
    for name, age, g, quota in [("Gita", 40, "F", "GN"), ("Hari", 45, "M", "GN"), ("Uma", 70, "F", "SS")]:
        w, _ = rf.booking.book(train, date, "NDLS", "SBC", "1A", [{"name": name, "age": age, "gender": g}], quota=quota)
        waiting.append(w)
        show_booking(w)

    first = rf.booking.bookings_between(date, date)[0]
    victim = next(b for b in first if b["class"] == "1A" and b["status"] == "CONFIRMED")
    print(f"\n4. Cancel {victim['pnr']} ({victim['passengers'][0]['name']}) and promote")
    res, _ = rf.booking.cancel(victim["pnr"])
    print(f"   refund Rs {res['refund']}")
    for e in res["promoted"]:
        print(f"   {e['pnr']} passenger {e['passenger']}: {e['from']} -> {e['to']}")
    for w in waiting:
        show_booking(rf.booking.status(w["pnr"])[0])

    rows, _ = rf.booking.bookings_between(date, date)
    print(f"\n5. BST date-range query {date}: {len(rows)} bookings; "
          f"revenue that day (daily totals array): Rs {rf.booking.daily_revenue.value((rf.booking._day_index(date)))}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("suggest"); s.add_argument("q")
    s = sub.add_parser("search"); s.add_argument("frm"); s.add_argument("to"); s.add_argument("date")
    s.add_argument("--sort", default="departure")
    s = sub.add_parser("routes"); s.add_argument("frm"); s.add_argument("to")
    s.add_argument("--mode", default="fewest_changes", choices=["fewest_changes"])
    sub.add_parser("demo")
    args = ap.parse_args()
    rf = RailFix()
    if args.cmd == "suggest":
        res, _ = rf.search.suggest(args.q)
        print(f"({res['mode']})")
        for st in res["stations"]:
            print(f"  {st['code']:<5} {st['name']}")
    elif args.cmd == "search":
        rows, _ = rf.search.direct_trains(args.frm, args.to, args.date, sort=args.sort)
        for r in rows:
            av = ", ".join(f"{a['class']} {a['status']}" for a in r["availability"])
            print(f"  {r['train']['number']} {r['train']['name']:<26} {r['dep']} -> {r['arr']}  {av}")
    elif args.cmd == "routes":
        r, _ = rf.search.connecting_routes(args.frm, args.to, args.mode)
        if r is None:
            print("no route")
            return
        print(f"  {r['ride_time']} riding, {r['km']} km, {r['changes']} changes, about Rs {r['est_fare_sl']} (SL)")
        for leg in r["legs"]:
            print(f"    {leg['train']} {leg['name']:<26} {leg['from']} {leg['dep']} -> {leg['to']} {leg['arr']}")
    else:
        demo(rf)


if __name__ == "__main__":
    main()

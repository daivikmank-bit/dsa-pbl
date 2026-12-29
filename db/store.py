"""SQLite store: the durable copy of every booking, plus an event log.

The hand-written structures in core/ stay the working copy: they answer every
search, allocation and promotion. This file only keeps what must survive a
restart. RailFix rebuilds its structures from ``load()`` at start-up, and the
booking service writes each change back through ``save()`` / ``delete()``,
one transaction per change.

Tables
* bookings:   one row per PNR (journey, class, quota, refund, creation order)
* passengers: one row per passenger: status CNF / RAC / WL / CAN, berth, and
              seq (queue order) for RAC and waitlisted passengers
* events:     append-only log: BOOK, CANCEL, PROMOTE, SKIP, HOLD_EXPIRED, PURGE, RESET
"""

import datetime as dt
import pathlib
import sqlite3
import threading

SCHEMA = """
CREATE TABLE IF NOT EXISTS bookings (
    pnr         TEXT PRIMARY KEY,
    created     INTEGER NOT NULL,
    train       TEXT NOT NULL,
    travel_date TEXT NOT NULL,
    start_date  TEXT NOT NULL,
    from_code   TEXT NOT NULL,
    to_code     TEXT NOT NULL,
    class       TEXT NOT NULL,
    quota       TEXT NOT NULL CHECK (quota IN ('GN', 'SS', 'LD')),
    tatkal      INTEGER NOT NULL,
    refunded    INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS passengers (
    pnr         TEXT NOT NULL REFERENCES bookings (pnr) ON DELETE CASCADE,
    idx         INTEGER NOT NULL,
    name        TEXT NOT NULL,
    age         INTEGER NOT NULL,
    gender      TEXT NOT NULL,
    pref        TEXT,
    status      TEXT NOT NULL CHECK (status IN ('CNF', 'RAC', 'WL', 'CAN')),
    coach_index INTEGER,
    berth       INTEGER,
    seq         INTEGER,
    PRIMARY KEY (pnr, idx)
);
CREATE INDEX IF NOT EXISTS bookings_run ON bookings (train, start_date, class);
CREATE INDEX IF NOT EXISTS passengers_status ON passengers (status);
CREATE TABLE IF NOT EXISTS events (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    at     TEXT NOT NULL,
    kind   TEXT NOT NULL,
    pnr    TEXT,
    detail TEXT NOT NULL
);
"""

_UPSERT_BOOKING = """
INSERT INTO bookings (pnr, created, train, travel_date, start_date, from_code, to_code, class, quota,
                      tatkal, refunded, updated_at)
VALUES (:pnr, :created, :train, :date, :start_date, :from, :to, :class, :quota, :tatkal, :refunded, :at)
ON CONFLICT (pnr) DO UPDATE SET refunded = excluded.refunded, updated_at = excluded.updated_at
"""
_INSERT_PASSENGER = """
INSERT INTO passengers (pnr, idx, name, age, gender, pref, status, coach_index, berth, seq)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


def _now():
    return dt.datetime.now().isoformat(timespec="milliseconds")


class Store:
    def __init__(self, path):
        self.path = str(path)
        if self.path != ":memory:":
            pathlib.Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")       # readers (DB Browser) don't block writes
        self.conn.execute("PRAGMA synchronous = NORMAL")
        self.conn.executescript(SCHEMA)
        self.last_sql = []                                   # statements of the latest write, for the UI

    # reads ---------------------------------------------------------------------
    def count(self):
        return self.conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]

    def load(self):
        """Every booking as the record restore() reads, in creation order."""
        with self._lock:
            people = {}
            for p in self.conn.execute("SELECT * FROM passengers ORDER BY pnr, idx"):
                q = {"name": p["name"], "age": p["age"], "gender": p["gender"], "pref": p["pref"],
                     "status": p["status"],
                     "berth": None if p["coach_index"] is None else [p["coach_index"], p["berth"]]}
                if p["seq"] is not None:
                    q["seq"] = p["seq"]
                people.setdefault(p["pnr"], []).append(q)
            out = []
            for b in self.conn.execute("SELECT * FROM bookings ORDER BY created"):
                r = {"pnr": b["pnr"], "train": b["train"], "date": b["travel_date"], "from": b["from_code"],
                     "to": b["to_code"], "class": b["class"], "quota": b["quota"], "tatkal": bool(b["tatkal"]),
                     "passengers": people.get(b["pnr"], [])}
                if b["refunded"]:
                    r["refunded"] = b["refunded"]
                out.append(r)
            return out

    def events(self, limit=40, after=0):
        rows = self.conn.execute("SELECT * FROM events WHERE id > ? ORDER BY id DESC LIMIT ?", (after, limit))
        return [dict(r) for r in rows]

    def notifications(self, kinds):
        """Events that were also messages to a passenger, oldest first (to refill the inboxes)."""
        marks = ", ".join("?" for _ in kinds)
        rows = self.conn.execute(f"SELECT * FROM events WHERE pnr IS NOT NULL AND kind IN ({marks}) ORDER BY id",
                                 tuple(kinds))
        return [dict(r) for r in rows]

    def waiting(self, train, start_date, cls):
        """RAC and waitlisted passengers of one run, straight from the tables."""
        rows = self.conn.execute(
            """SELECT p.pnr, p.idx, p.name, p.status, p.seq, b.quota, b.from_code, b.to_code
               FROM passengers p JOIN bookings b USING (pnr)
               WHERE b.train = ? AND b.start_date = ? AND b.class = ? AND p.status IN ('RAC', 'WL')
               ORDER BY p.status, p.seq""", (str(train), start_date, cls))
        return [dict(r) for r in rows]

    def stats(self):
        c = self.conn
        status = {r[0]: r[1] for r in c.execute("SELECT status, COUNT(*) FROM passengers GROUP BY status")}
        size = pathlib.Path(self.path).stat().st_size if self.path != ":memory:" else 0
        return {"path": self.path, "bytes": size,
                "bookings": self.count(),
                "passengers": c.execute("SELECT COUNT(*) FROM passengers").fetchone()[0],
                "events": c.execute("SELECT COUNT(*) FROM events").fetchone()[0],
                "by_status": status}

    # writes --------------------------------------------------------------------
    def save(self, records, events=()):
        """Upsert bookings (with all their passengers) and append events: one transaction."""
        at = _now()
        sql = []
        with self._lock, self.conn:
            for r in records:
                self.conn.execute(_UPSERT_BOOKING, dict(r, tatkal=int(r["tatkal"]),
                                                        refunded=r.get("refunded", 0), at=at))
                self.conn.execute("DELETE FROM passengers WHERE pnr = ?", (r["pnr"],))
                self.conn.executemany(_INSERT_PASSENGER, [
                    (r["pnr"], k + 1, p["name"], p["age"], p["gender"], p["pref"], p["status"],
                     p["berth"][0] if p["berth"] else None, p["berth"][1] if p["berth"] else None, p.get("seq"))
                    for k, p in enumerate(r["passengers"])])
                sql.append(f"UPSERT bookings {r['pnr']}; REPLACE {len(r['passengers'])} passengers "
                           f"({', '.join(p['status'] for p in r['passengers'])})")
            self._log(events, at)
            sql += [f"INSERT events {k}" for k, _, _ in events]
        self.last_sql = sql

    def delete(self, pnrs, events=()):
        at = _now()
        with self._lock, self.conn:
            self.conn.executemany("DELETE FROM bookings WHERE pnr = ?", [(p,) for p in pnrs])
            self._log(events, at)
        self.last_sql = [f"DELETE bookings ({len(pnrs)} PNRs, passengers cascade)"]

    def replace_all(self, records, note):
        """Wipe bookings and load these (seed or empty) in one transaction."""
        at = _now()
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM passengers")
            self.conn.execute("DELETE FROM bookings")
            self.conn.execute("DELETE FROM events")
            self.conn.execute("DELETE FROM sqlite_sequence WHERE name = 'events'")
        self.save(records, [("RESET", None, note)])
        self.last_sql = [f"DELETE all; INSERT {len(records)} bookings"]

    def _log(self, events, at):
        self.conn.executemany("INSERT INTO events (at, kind, pnr, detail) VALUES (?, ?, ?, ?)",
                              [(at, kind, pnr, detail) for kind, pnr, detail in events])

    def close(self):
        self.conn.close()

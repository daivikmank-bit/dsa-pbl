"""RailFix: builds every service once and rebuilds them all on reset().

With ``db_path`` the bookings live in SQLite (db/store.py): start-up rebuilds every
structure from the database (seeding it from data/bookings_seed.json the first time),
each change is written back as it happens, and reset() reseeds the database.
Without it, everything stays in memory as before.
"""

import json
import pathlib
import time

from engine.admin import AdminService
from engine.allocation import AllocationService
from engine.booking import BookingService
from engine.catalog import DATA_DIR, Catalog
from engine.fare import FareService
from engine.inventory import InventoryService
from engine.search import SearchService
from engine.tatkal import TatkalSimulator
from engine.waitlist import WaitlistService


class RailFix:
    def __init__(self, data_dir=DATA_DIR, load_bookings=False, db_path=None):
        self.data_dir = pathlib.Path(data_dir)
        self.load_bookings = load_bookings
        self.store = None
        self.source = "memory"
        if db_path is not None:
            from db.store import Store
            self.store = Store(db_path)
        self.reset(reseed=False)

    def reset(self, load_bookings=None, reseed=True):
        """Rebuild every structure. Seed bookings load if asked (API default).

        With a database: reseed=False (start-up) restores from it if it has bookings;
        otherwise (or on /demo/reset) the database is rewritten from the seed.
        """
        if load_bookings is not None:
            self.load_bookings = load_bookings
        self.catalog = Catalog(self.data_dir)
        self.inventory = InventoryService(self.catalog)
        self.search = SearchService(self.catalog, self.inventory)
        self.fare = FareService(self.catalog)
        self.allocation = AllocationService(self.inventory)
        self.waitlist = WaitlistService(self.catalog)
        self.booking = BookingService(self.catalog, self.inventory, self.allocation, self.fare, self.waitlist)
        self.admin = AdminService(self.catalog, self.search, self.booking)
        self.tatkal = TatkalSimulator()
        self.seeded = 0
        self.load_seconds = 0.0
        t0 = time.perf_counter()
        if self.store is not None and not reseed and self.store.count() > 0:
            self.seeded = self.booking.restore(self.store.load())
            self.source = "database"
            from engine.booking import NOTIFY
            for e in self.store.notifications(NOTIFY):     # refill the passengers' inboxes
                self.booking.messages.send(e["pnr"], e["kind"], e["detail"], at=e["at"][:19])
            self.booking.messages.deliver()
        else:
            seed = self.data_dir / "bookings_seed.json"
            if self.load_bookings and seed.exists():
                self.seeded = self.booking.restore(json.loads(seed.read_text())["bookings"])
            self.source = "seed file"
            if self.store is not None:
                self.store.replace_all([self.booking.db_record(self.booking.get(r["pnr"]))
                                        for r in self.booking.export()],
                                       f"database loaded from seed: {self.seeded} bookings")
        self.load_seconds = time.perf_counter() - t0
        self.booking.journal = self.store
        scen = self.data_dir / "demo_scenarios.json"
        self.scenarios = json.loads(scen.read_text()) if scen.exists() else None
        return self

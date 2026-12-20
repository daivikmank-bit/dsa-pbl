"""RailFix: builds every service once and rebuilds them all on reset()."""

import json
import pathlib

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
    def __init__(self, data_dir=DATA_DIR, load_bookings=False):
        self.data_dir = pathlib.Path(data_dir)
        self.load_bookings = load_bookings
        self.reset()

    def reset(self, load_bookings=None):
        """Rebuild every structure from data/. Seed bookings load if asked (API default)."""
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
        seed = self.data_dir / "bookings_seed.json"
        if self.load_bookings and seed.exists():
            self.seeded = self.booking.restore(json.loads(seed.read_text())["bookings"])
        scen = self.data_dir / "demo_scenarios.json"
        self.scenarios = json.loads(scen.read_text()) if scen.exists() else None
        return self

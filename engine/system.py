"""RailFix: builds every service once and rebuilds them all on reset()."""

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
    def __init__(self, data_dir=DATA_DIR):
        self.data_dir = data_dir
        self.reset()

    def reset(self):
        self.catalog = Catalog(self.data_dir)
        self.inventory = InventoryService(self.catalog)
        self.search = SearchService(self.catalog, self.inventory)
        self.fare = FareService(self.catalog)
        self.allocation = AllocationService(self.inventory)
        self.waitlist = WaitlistService(self.catalog)
        self.booking = BookingService(self.catalog, self.inventory, self.allocation, self.fare, self.waitlist)
        self.admin = AdminService(self.catalog, self.search, self.booking)
        self.tatkal = TatkalSimulator()
        return self

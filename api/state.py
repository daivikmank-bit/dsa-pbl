"""One RailFix system shared by every router.

Bookings are kept in SQLite at data/railfix.db (override with RAILFIX_DB; set it to
"off" for memory only). Start-up rebuilds every structure from the database;
POST /demo/reset reseeds it.
"""

import os

from engine.catalog import DATA_DIR
from engine.system import RailFix

_db = os.environ.get("RAILFIX_DB", str(DATA_DIR / "railfix.db"))
system = RailFix(load_bookings=True, db_path=None if _db == "off" else _db)


def ok(result, inspector=None):
    """Every response: {"result": ..., "inspector": ...}."""
    return {"result": result, "inspector": inspector}

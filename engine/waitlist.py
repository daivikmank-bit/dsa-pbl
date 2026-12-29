"""WaitlistService: RAC and waitlist per (train, start date, class), promoted on cancellation.

Structures per (train, start date, class)
* rac:      queue on a circular linked list, first come first served, at most rac_limit
* wl_quota: priority queue (max-heap) for quotas (SS senior citizen > LD ladies), ties by arrival
* wl_queue: queue on a circular linked list for the general quota (GN)

Promotion after a cancellation (``promote``):
1. RAC passengers, in order, move to CNF if a berth fits their stretch
2. waitlisted passengers (quota heap first, then the general queue) move to CNF
   if a berth fits their stretch
3. free RAC places are filled from the waitlist (quota heap first, then queue)
A passenger whose stretch does not fit is skipped, not blocked: segment-wise
booking means a later passenger on a shorter stretch may fit.

Every entry carries ``seq``, its place in the list it is on now: arrival order on
the waitlist (the quota heap breaks ties with it), and a fresh number when it moves
up to RAC, so RAC order is seq order too. Saving (status, seq) per passenger is
enough for ``put_back`` to rebuild every queue and heap exactly after a restart.

RAC here is a count of passengers waiting with a guaranteed place on the train
(RailFix does not model two passengers sharing a side-lower berth).
"""

from core.binary_heap import MaxHeap, heap_sort
from core.hash_table import HashTable
from core.circular_queue import CircularLinkedQueue
from engine.catalog import parse_date
from engine.inspector import payload

QUOTAS = ("GN", "SS", "LD")
QUOTA_PRIORITY = {"SS": 2, "LD": 1, "GN": 0}
RAC_PER_COACH = {"SL": 2, "3A": 2, "2A": 1, "1A": 0, "CC": 0}


def _entry_key(e):
    return e["id"]


class WaitState:
    def __init__(self, rac_limit):
        self.rac_limit = rac_limit
        self.rac = CircularLinkedQueue(key=_entry_key)
        self.wl_quota = MaxHeap(key=lambda e: (QUOTA_PRIORITY[e["quota"]], -e["seq"]),
                                label=lambda e: e["id"])
        self.wl_queue = CircularLinkedQueue(key=_entry_key)

    def wl_order(self):
        """Waitlist in promotion order: quota heap by priority, then the queue."""
        heap_sorted = heap_sort(self.wl_quota.items(), key=self.wl_quota.key, reverse=True)
        return heap_sorted + self.wl_queue.to_list()

    def wl_len(self):
        return len(self.wl_quota) + len(self.wl_queue)


class WaitlistService:
    def __init__(self, catalog):
        self.catalog = catalog
        self._states = HashTable()
        self._entries = HashTable()   # entry id -> entry, for passengers waiting now
        self._seq = 0
        self.last_skipped = []

    def state(self, number, start_date, cls):
        key = (str(number), parse_date(start_date).isoformat(), cls)
        st = self._states.get(key)
        if st is None:
            coaches = self.catalog.train(number).classes[cls]
            st = WaitState(RAC_PER_COACH.get(cls, 0) * coaches)
            self._states.put(key, st)
        return st

    def drop(self, number, start_date, cls):
        """Forget one run's RAC and waitlist (used to re-run a demo scenario)."""
        key = (str(number), parse_date(start_date).isoformat(), cls)
        st = self._states.get(key)
        if st is not None:
            for e in st.rac.to_list() + st.wl_order():
                self._forget(e["id"])
            self._states.delete(key)

    def _forget(self, entry_id):
        if entry_id in self._entries:
            self._entries.delete(entry_id)

    def seq_of(self, entry_id):
        """The saved order number of a waiting passenger, or None."""
        e = self._entries.get(entry_id)
        return None if e is None else e["seq"]

    def add(self, number, start_date, cls, entry):
        """Put a passenger on RAC if there is room, else on the waitlist. Returns 'RAC' or 'WL'."""
        if entry["quota"] not in QUOTAS:
            raise ValueError(f"quota must be one of {QUOTAS}")
        st = self.state(number, start_date, cls)
        self._seq += 1
        entry["seq"] = self._seq
        self._entries.put(entry["id"], entry)
        if len(st.rac) < st.rac_limit:
            st.rac.enqueue(entry)
            return "RAC"
        if entry["quota"] == "GN":
            st.wl_queue.enqueue(entry)
        else:
            st.wl_quota.push(entry)
        return "WL"

    def put_back(self, number, start_date, cls, entry, where):
        """Restore a saved waiting passenger onto 'RAC' or 'WL' (call in seq order).

        Unlike add(), the list comes from the saved status, not from free RAC room:
        a quota passenger promoted to RAC ahead of an earlier general one stays there.
        """
        if entry["quota"] not in QUOTAS:
            raise ValueError(f"quota must be one of {QUOTAS}")
        st = self.state(number, start_date, cls)
        if entry["seq"] > self._seq:
            self._seq = entry["seq"]
        self._entries.put(entry["id"], entry)
        if where == "RAC":
            st.rac.enqueue(entry)
        elif entry["quota"] == "GN":
            st.wl_queue.enqueue(entry)
        else:
            st.wl_quota.push(entry)

    def remove(self, number, start_date, cls, entry_id):
        st = self.state(number, start_date, cls)
        self._forget(entry_id)
        if st.rac.remove(entry_id) is not None:
            return "RAC"
        if st.wl_queue.remove(entry_id) is not None:
            return "WL"
        k = st.wl_quota.index_where(lambda e: e["id"] == entry_id)
        if k >= 0:
            st.wl_quota.remove_at(k)
            return "WL"
        return None

    def position(self, number, start_date, cls, entry_id):
        """('RAC', n) or ('WL', n), 1-based, or None."""
        st = self.state(number, start_date, cls)
        k = st.rac.position_of(entry_id)
        if k >= 0:
            return "RAC", k + 1
        for n, e in enumerate(st.wl_order(), 1):
            if e["id"] == entry_id:
                return "WL", n
        return None

    def promote(self, number, start_date, cls, try_seat):
        """Run the promotion rules. try_seat(entry) holds a berth and returns it, or None."""
        st = self.state(number, start_date, cls)
        events = []
        self.last_skipped = []
        # 1. RAC -> CNF
        for e in st.rac.to_list():
            berth = try_seat(e)
            if berth is not None:
                st.rac.remove(e["id"])
                self._forget(e["id"])
                events.append({"id": e["id"], "pnr": e["pnr"], "p": e["p"], "from": "RAC", "to": "CNF", "berth": berth})
            else:
                self.last_skipped.append(_skip(e, "RAC", "no berth free for the whole of their stretch"))
        # 2. WL -> CNF where a berth fits
        for e in st.wl_order():
            berth = try_seat(e)
            if berth is not None:
                self.remove(number, start_date, cls, e["id"])
                events.append({"id": e["id"], "pnr": e["pnr"], "p": e["p"], "from": "WL", "to": "CNF", "berth": berth})
            else:
                self.last_skipped.append(_skip(e, "WL", "freed berths don't cover their stretch; kept their place"))
        # 3. WL -> RAC while there is room
        while len(st.rac) < st.rac_limit and st.wl_len() > 0:
            e = st.wl_quota.pop() if len(st.wl_quota) else st.wl_queue.dequeue()
            self._seq += 1
            e["seq"] = self._seq     # its place in the RAC queue
            st.rac.enqueue(e)
            events.append({"id": e["id"], "pnr": e["pnr"], "p": e["p"], "from": "WL", "to": "RAC", "berth": None})
        return events

    def view(self, number, start_date, cls):
        st = self.state(number, start_date, cls)
        return {
            "rac_limit": st.rac_limit,
            "rac": [_brief(e) for e in st.rac.to_list()],
            "waitlist": [_brief(e) for e in st.wl_order()],
        }

    def inspector(self, number, start_date, cls, operation="promote"):
        st = self.state(number, start_date, cls)
        return [
            payload("queue", f"{operation}: RAC queue", "O(1) enqueue/dequeue", st.rac.snapshot()),
            payload("max_heap", f"{operation}: quota waitlist (SS > LD)", "O(log n) push/pop", st.wl_quota.snapshot()),
            payload("queue", f"{operation}: general waitlist", "O(1) enqueue/dequeue", st.wl_queue.snapshot()),
        ]


def _skip(e, where, reason):
    return {"pnr": e["pnr"], "passenger": e["p"] + 1, "name": e["name"], "from": e["from"], "to": e["to"],
            "quota": e["quota"], "list": where, "reason": reason}


def _brief(e):
    return {"id": e["id"], "pnr": e["pnr"], "name": e.get("name"), "quota": e["quota"],
            "from": e.get("from"), "to": e.get("to")}

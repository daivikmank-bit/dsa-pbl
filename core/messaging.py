"""MessageCenter: the passenger messaging system (booking, cancellation, promotion SMS).

* outbox:  one queue (circular linked list) of messages waiting to go out, in send order
* inboxes: HashTable PNR -> bounded queue of that PNR's messages; when an inbox is
           full the oldest message is dequeued to make room

send() enqueues on the outbox; deliver() dequeues every waiting message and
enqueues it on its recipient's inbox, so messages arrive in the order they were
sent, like an SMS gateway working through its queue.

| Method              | Time |
| ------------------- | ---- |
| send                | O(1) |
| deliver             | O(k) for k waiting messages (O(1) average each) |
| inbox(pnr)          | O(1) average lookup + O(m) to list m messages |
| mark_read(pnr)      | O(m) |
Space: O(total messages kept), at most INBOX_LIMIT per PNR.
"""

from core.circular_queue import CircularLinkedQueue
from core.hash_table import HashTable
from core.tracer import tracer_or_null

INBOX_LIMIT = 20


class MessageCenter:
    def __init__(self, inbox_limit=INBOX_LIMIT, tracer=None):
        self.inbox_limit = inbox_limit
        self.outbox = CircularLinkedQueue(key=_label)
        self._inboxes = HashTable()
        self._next_id = 0
        self.tracer = tracer_or_null(tracer)

    def send(self, to, kind, text, at=None):
        """Queue a message for one recipient (a PNR). O(1). Returns its id."""
        self._next_id += 1
        msg = {"id": self._next_id, "to": str(to), "kind": kind, "text": text, "at": at, "read": False}
        self.outbox.enqueue(msg)
        self.tracer.step("send", id=msg["id"], to=msg["to"], kind=kind)
        return msg["id"]

    def deliver(self):
        """Move every waiting message from the outbox to its inbox, oldest first."""
        delivered = []
        while not self.outbox.is_empty():
            msg = self.outbox.dequeue()
            box = self._inboxes.get(msg["to"])
            if box is None:
                box = CircularLinkedQueue(capacity=self.inbox_limit, key=_label)
                self._inboxes.put(msg["to"], box)
            if box.is_full():
                old = box.dequeue()            # bounded inbox: drop the oldest
                self.tracer.step("drop_oldest", id=old["id"], to=msg["to"])
            box.enqueue(msg)
            self.tracer.step("deliver", id=msg["id"], to=msg["to"])
            delivered.append(msg)
        return delivered

    def inbox(self, to):
        """Messages for one recipient, oldest first."""
        box = self._inboxes.get(str(to))
        return [] if box is None else box.to_list()

    def unread(self, to):
        return sum(1 for m in self.inbox(to) if not m["read"])

    def mark_read(self, to):
        for m in self.inbox(to):
            m["read"] = True

    def pending(self):
        return len(self.outbox)

    def snapshot(self, to=None):
        box = self._inboxes.get(str(to)) if to is not None else None
        return {
            "type": "messaging",
            "outbox": self.outbox.snapshot(),
            "inbox": None if box is None else box.snapshot(),
            "recipients": len(self._inboxes),
            "inbox_limit": self.inbox_limit,
        }


def _label(m):
    return f"#{m['id']} {m['kind']} -> {m['to']}"

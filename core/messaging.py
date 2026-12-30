"""MessageCenter: the passenger messaging system (booking, cancellation, promotion SMS).
C code: core/c/messaging.c

* outbox:  one queue (circular linked list) of messages waiting to go out, in send order
* inboxes: hash table PNR -> bounded queue of that PNR's messages; when an inbox is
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

from core._lib import lib, on
from core.circular_queue import CircularLinkedQueue
from core.tracer import tracer_or_null

INBOX_LIMIT = 20


def _label(m):
    return f"#{m['id']} {m['kind']} -> {m['to']}"


class MessageCenter:
    _c = None

    def __init__(self, inbox_limit=INBOX_LIMIT, tracer=None):
        if inbox_limit <= 0:
            raise ValueError("inbox_limit must be positive")
        self.inbox_limit = inbox_limit
        self._c = lib.post_new(inbox_limit, id(_label))
        self._next_id = 0
        self.tracer = tracer_or_null(tracer)

    def __del__(self, _free=lib.post_free):
        _free(self._c)

    @property
    def outbox(self):
        return CircularLinkedQueue._borrow(lib.post_outbox(self._c), None, _label, self)

    def _box(self, to):
        c = lib.post_inbox(self._c, str(to))
        return None if c is None else CircularLinkedQueue._borrow(c, self.inbox_limit, _label, self)

    def send(self, to, kind, text, at=None):
        """Queue a message for one recipient (a PNR). O(1). Returns its id."""
        self._next_id += 1
        msg = {"id": self._next_id, "to": str(to), "kind": kind, "text": text, "at": at, "read": False}
        lib.post_send(self._c, msg)
        self.tracer.step("send", id=msg["id"], to=msg["to"], kind=kind)
        return msg["id"]

    def deliver(self):
        """Move every waiting message from the outbox to its inbox, oldest first."""
        delivered = []
        lib.post_deliver(self._c, delivered, on(self.tracer))
        return delivered

    def inbox(self, to):
        """Messages for one recipient, oldest first."""
        box = self._box(to)
        return [] if box is None else box.to_list()

    def unread(self, to):
        return sum(1 for m in self.inbox(to) if not m["read"])

    def mark_read(self, to):
        for m in self.inbox(to):
            m["read"] = True

    def pending(self):
        return len(self.outbox)

    def snapshot(self, to=None):
        box = self._box(to) if to is not None else None
        return {
            "type": "messaging",
            "outbox": self.outbox.snapshot(),
            "inbox": None if box is None else box.snapshot(),
            "recipients": lib.post_recipients(self._c),
            "inbox_limit": self.inbox_limit,
        }

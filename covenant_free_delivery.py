"""Free's local round journal. A lost transport reply cannot prove rejection.

Every reservation is committed before a create. A recorded return closes it.
Without that return, a new draft for the same target must wait for review.
The journal stores digests, times and kinds only. It neither makes requests
nor changes grants. Its scope is one local send ledger, like the round lock.
"""
from contextlib import closing
import hashlib
import json
import os
import time


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _key(*parts):
    return _digest(json.dumps(parts, separators=(",", ":")).encode("utf-8"))


def _target(kind, fields, source):
    if kind == "reply":
        return _key(kind, fields.get("post_id"), fields.get("parent_id"))
    if kind == "intro":
        return _key(kind, fields["submolt"])
    # A new title is not a new assignment when the selected source is unchanged.
    src = source or {}
    origin = (src.get("url") or src.get("best_url") or src.get("id")
              or ([src["post_id"], src.get("comment_id")] if src.get("post_id") else None))
    return _key(kind, fields["submolt"], origin or src.get("text") or fields["title"])


def _identifier(key):
    return ((type(key) is int and key > 0)
            or (isinstance(key, str) and bool(key) and key.isprintable() and not any(c.isspace() for c in key)))


def _journal(path):
    import sqlite3
    # Do not silently initialise a corrupt or truncated journal.
    try:
        if os.stat(path).st_size == 0:
            raise ValueError("empty journal")
        fresh = False
    except FileNotFoundError:
        fresh = True
    db = sqlite3.connect(path, timeout=2)
    try:
        db.execute("PRAGMA synchronous=FULL")
        if fresh:
            db.execute("CREATE TABLE IF NOT EXISTS attempt (id INTEGER PRIMARY KEY, kind TEXT NOT NULL,"
                       "target TEXT NOT NULL, wire TEXT NOT NULL, started REAL NOT NULL, returned REAL)")
            db.execute("CREATE INDEX IF NOT EXISTS unresolved ON attempt(target) WHERE returned IS NULL")
        return db
    except BaseException:
        db.close()
        raise


def _hold(why, uncertain):
    return {"sent": False, "review_required": True, "delivery_unknown": uncertain, "why": why}


class Attempt:
    def __init__(self, ledger, kind, fields, source=None):
        self.path = os.fspath(ledger) + ".delivery.sqlite3"
        self.kind = kind
        self.target = _target(kind, fields, source)
        self.ticket = None
        self.review = {}  # in memory only, like the normal emitter's return

    def acknowledged(self, status, payload, kind):
        """A completed create or duplicate, never just an accepted queue item."""
        if not isinstance(status, int) or status not in (200, 201) or not isinstance(payload, dict):
            return False
        item = payload.get(kind)
        if (payload.get("success", True) is not True or payload.get("error") or not isinstance(item, dict)
                or type(payload.get("already_existed", False)) is not bool):
            return False
        if not _identifier(item.get("id")):
            return False
        # A331 handles the visibility of a duplicate. A fresh challenge must
        # still go through the ordinary solver or abstention path.
        return (payload.get("already_existed") is True or bool(item.get("verification"))
                or item.get("verification_status") in (None, "verified"))

    def reserve(self, data):
        """The database write lock covers both the pending check and the claim."""
        wire = _digest(data)
        try:
            with closing(_journal(self.path)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT 1 FROM attempt WHERE returned IS NULL AND "
                              "(target=? OR (kind='own_post' AND ?='own_post' AND wire=?)) LIMIT 1",
                              (self.target, self.kind, wire)).fetchone():
                    return _hold("Delivery unknown. Review the earlier attempt before sending again.", True)
                ticket = db.execute("INSERT INTO attempt(kind,target,wire,started) VALUES(?,?,?,?)",
                                    (self.kind, self.target, wire, time.time())).lastrowid
            self.ticket = ticket
        except Exception:
            return _hold("No send. Review the unavailable delivery journal.", False)
        return None

    def close(self, result):
        """Call only after the round persisted a normal result. No time-based retry."""
        if self.ticket is None or result.get("delivery_unknown") or result.get("review_required"):
            return
        try:
            with closing(_journal(self.path)) as db, db:
                if db.execute("UPDATE attempt SET returned=? WHERE id=? AND target=? AND returned IS NULL",
                              (time.time(), self.ticket, self.target)).rowcount != 1:
                    raise ValueError("missing reservation")
        except Exception:
            result["review_required"] = True


def dispatch(ledger, kind, sender, *args, source=None, **fields):
    """Return (result, attempt). The normal sender reserves only after its checks.

    An injected sender has no internal hook. Its call is the transport boundary.
    A dry run never creates or closes a reservation.
    """
    import covenant_ambassador as A
    attempt = None
    try:
        if not fields["dry_run"]:
            attempt = Attempt(ledger, kind, fields, source)
            if sender is A._ROUND_EMIT or (sender is A._ROUND_INTRODUCE and A.emit is A._ROUND_EMIT):
                fields["_delivery"] = attempt
            else:
                body = A.INTRODUCTION if kind == "intro" else args[0]
                title = A.INTRODUCTION_TITLE if kind == "intro" else fields.get("title")
                data = A.request_data(A.compose(body), title, fields.get("submolt"),
                                      fields.get("post_id"), fields.get("parent_id"))
                held = attempt.reserve(data)
                if held:
                    return held, attempt
        result = sender(*args, **fields)
        if fields["dry_run"]:
            return result, None
        if not isinstance(result, dict) or type(result.get("sent")) is not bool:
            raise ValueError("unknown sender return")
        if result.get("delivery_unknown"):
            result = {**attempt.review, **_hold("Delivery unknown. Review the sender's result.", True)}
        return result, attempt
    except Exception as exc:
        # Do not retain an exception string. It may contain request data.
        if attempt is not None and attempt.ticket is not None:
            return {**attempt.review,
                    **_hold("Delivery unknown after transport error. Review required.", True)}, attempt
        if fields.get("dry_run"):
            return {"sent": False, "delivery_unknown": True, "why": "dry run raised " + type(exc).__name__}, None
        return _hold("Not dispatched. Review the failed preflight.", False), attempt


def review_matches(lookup, self_id, kind, target, wire):
    """Offline comparison only. Caller supplies an independent authenticated
    lookup of this publisher's visible create, never a text-prefix inference.
    No such adapter is enabled. Even a match changes no row and clears no hold.
    """
    import covenant_ambassador as A
    try:
        item = lookup()
        if (not _identifier(self_id) or not _identifier(item["author_id"])
                or item["author_id"] != self_id or item["visible"] is not True):
            return False
        if kind == "reply":
            if not item["post_id"] or _key(kind, item["post_id"], item["parent_id"]) != target:
                return False
            data = A.request_data(item["content"], None, None, item["post_id"], item["parent_id"])
        elif kind in ("intro", "own_post"):
            if not item["submolt"] or not item["title"] or item.get("parent_id") is not None:
                return False
            # An own post also needs independent linkage to the selected source.
            # A bare public post has no such link and is not enough.
            if kind == "own_post" and not item.get("source"):
                return False
            if _target(kind, item, item.get("source")) != target:
                return False
            data = A.request_data(item["content"], item["title"], item["submolt"], None, None)
        else:
            return False
        return _digest(data) == wire
    except Exception:
        return False

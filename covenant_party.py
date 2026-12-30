"""Opt-in local peer help for a Llamatron Party reply chain.

The snapshot rule is adapted from Llamatron Party by 1OF1 Research (MIT).
https://huggingface.co/spaces/nootxlm/llamatron-party
See docs/LLAMATRON_PARTY.md for the source, license and trust boundary.
No model, browser, network, participant enrollment or background service here.
Only trusted host code supplies grants, identity, time and peer capabilities.
A message, model reply or tool result never grants authority to dispatch.
"""
from dataclasses import dataclass
import hashlib
import json
import re
import sqlite3
import time
from fractions import Fraction


def _require(condition):
    if not condition:
        raise ValueError("invalid peer record")


def _number(value):
    return type(value) is int and 0 < value < 2**63


def _label(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value)


def _digest(row):
    return hashlib.sha256(json.dumps(row, separators=(",", ":"), ensure_ascii=True,
                                     allow_nan=False).encode("ascii")).hexdigest()


@dataclass(frozen=True)
class Message:
    id: int
    author: str
    text: str
    reply_to: int = None


def _chain(messages, trigger):
    """Follow one frozen room's reply links. Reject gaps rather than invent a root."""
    index = {}
    for m in messages:
        _require(isinstance(m, Message) and _number(m.id) and m.id not in index)
        _require(m.reply_to is None or (_number(m.reply_to) and m.reply_to < m.id))
        _require(type(m.author) is str and type(m.text) is str)
        index[m.id] = m
    path = []
    _require(_number(trigger))
    while trigger is not None:
        _require(trigger in index and len(path) < 100000)
        path.append(index[trigger])
        trigger = path[-1].reply_to
    return path[::-1]


def _fit(chain, budget):
    # 1OF1's character budget includes the display name and colon + space.
    # The trigger and its direct parent stay even if they exceed the budget.
    _require(type(budget) is int and budget >= 0)
    start = max(0, len(chain) - 2)
    used = sum(len(m.author) + 2 + len(m.text) for m in chain[start:])
    while start:
        m = chain[start - 1]
        used += len(m.author) + 2 + len(m.text)
        if used > budget:
            break
        start -= 1
    return tuple(m.id for m in chain[start:]), start


def snapshot(messages, trigger, budget):
    """Return retained IDs and omitted count, without disclosing the text."""
    return _fit(_chain(messages, trigger), budget)


def party_messages(records, names, room_id):
    """Adapt an authorized Message::to_value export and a frozen ID/display-name map.

    Expects a single room. Never takes the credential-bearing membership files.
    """
    _require(_number(room_id))
    result = []
    for item in records:
        _require(_number(item["room_id"]) and item["room_id"] == room_id)
        author = names[item["author_id"]]
        _require(type(author) is str and author)
        result.append(Message(item["id"], author, item["text"], item["reply_to"]))
    return tuple(result)


@dataclass(frozen=True)
class Grant:
    # One trusted task per room and trigger. The host pins the evidence in advance.
    room: str
    trigger: int
    requester: str
    source: int
    revision: str
    field: str
    proof: str
    eligible: tuple
    expires: int


@dataclass(frozen=True)
class Peer:
    name: str
    fields: tuple
    correct: int
    trials: int
    available: bool
    opted_in: bool


@dataclass(frozen=True)
class Request:
    job: str
    helper: str
    room: str
    source: int
    revision: str
    field: str


def commitment(room, source, revision, field, value):
    """A host-side integrity check on a previously checked, versioned numeric fact."""
    _require(_label(room) and _number(source) and _label(revision) and _label(field))
    _require(type(value) is int and 0 <= value < 2**63)
    return _digest([room, source, revision, field, value])


def _verify_grant(g):
    _require(isinstance(g, Grant) and _label(g.room) and _number(g.trigger))
    _require(_label(g.requester) and _number(g.source) and g.source < g.trigger)
    _require(_label(g.revision) and _label(g.field) and _number(g.expires))
    _require(type(g.proof) is str and re.fullmatch("[0-9a-f]{64}", g.proof))
    _require(type(g.eligible) is tuple and all(_label(n) for n in g.eligible))
    _require(len(set(g.eligible)) == len(g.eligible))
    return _digest([g.room, g.trigger, g.field])


def _qualified(peer, grant):
    return (isinstance(peer, Peer) and _label(peer.name)
            and peer.name != grant.requester and peer.name in grant.eligible
            and peer.available is True and peer.opted_in is True
            and type(peer.fields) is tuple and grant.field in peer.fields
            and type(peer.correct) is int and type(peer.trials) is int
            and 3 <= peer.trials and 0 <= peer.correct <= peer.trials
            and 4 * peer.correct >= 3 * peer.trials)


class Mailbox:
    """One trusted local SQLite mailbox, opened independently by participating workers.

    A pending record is the entire dispatch. Delivery is repeatable until an
    evidence-checked result commits. There is no remote exactly-once guarantee.
    """
    def __init__(self, path, clock=time.time):
        self.clock = clock
        self.db = sqlite3.connect(path, timeout=3, isolation_level=None)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS help (
            job TEXT PRIMARY KEY, binding TEXT NOT NULL, helper TEXT NOT NULL,
            accepted INTEGER, accepted_at INTEGER,
            CHECK((accepted IS NULL) = (accepted_at IS NULL)))""")

    def close(self):
        self.db.close()

    def _now(self):
        value = self.clock()
        _require(type(value) in (int, float) and 0 <= value < 2**63)
        return int(value)

    def plan(self, grant, messages, budget, peers):
        """Start a local lookup only if the pinned message fell out of this chain."""
        if grant is None:
            return "human"
        job = _verify_grant(grant)
        # Do this before filtering participation, including on a pending retry.
        peers = tuple(peers)
        _require(all(isinstance(p, Peer) and _label(p.name) for p in peers))
        _require(len(peers) == len({p.name for p in peers}))
        chain = _chain(messages, grant.trigger)
        ids, omitted = _fit(chain, budget)
        if grant.source not in {m.id for m in chain}:
            return "unrelated"
        binding = _digest([vars(grant), budget, [vars(m) for m in chain]])
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row = self._checked_row(job, binding, grant)
            if self._now() >= grant.expires:
                status = "expired"
            elif row:
                status = "verified" if row[2] is not None else "pending"
            elif grant.source in ids:
                status = "local"
            else:
                _require(omitted > 0)
                pool = [p for p in peers if _qualified(p, grant)]
                status = "unavailable"
                if pool:
                    helper = min(pool, key=lambda p: (-Fraction(p.correct, p.trials), p.name))
                    self.db.execute("INSERT INTO help(job,binding,helper) VALUES(?,?,?)",
                                    (job, binding, helper.name))
                    status = "pending"
            self.db.commit()
            return status
        except BaseException:
            self.db.rollback()
            raise

    def _match(self, grant, messages, budget):
        job = _verify_grant(grant)
        chain = _chain(messages, grant.trigger)
        binding = _digest([vars(grant), budget, [vars(m) for m in chain]])
        return self._checked_row(job, binding, grant)

    def _checked_row(self, job, binding, grant):
        row = self.db.execute("SELECT binding,helper,accepted,accepted_at FROM help WHERE job=?", (job,)).fetchone()
        if row is None:
            return None
        _require(row[0] == binding and row[1] in grant.eligible and row[1] != grant.requester)
        if row[2] is not None:
            _require(type(row[3]) is int and 0 <= row[3] < grant.expires)
            _require(commitment(grant.room, grant.source, grant.revision, grant.field, row[2]) == grant.proof)
        return job, row[1], row[2]

    def poll(self, grant, messages, budget, peer):
        """Return a typed lookup only to the selected, still participating worker."""
        if grant is None or not _qualified(peer, grant) or self._now() >= grant.expires:
            return None
        row = self._match(grant, messages, budget)
        if row is None or row[2] is not None or row[1] != peer.name or self._now() >= grant.expires:
            return None
        return Request(row[0], peer.name, grant.room, grant.source, grant.revision, grant.field)

    def accept(self, grant, messages, budget, peer, request, value):
        """Only one conditional update wins, even when several workers reconnect."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            pending = self.poll(grant, messages, budget, peer)
            if (pending is None or type(request) is not Request
                    or not _number(request.source) or pending != request):
                return False
            if commitment(grant.room, grant.source, grant.revision, grant.field, value) != grant.proof:
                return False
            now = self._now()
            if now >= grant.expires:
                return False
            result = self.db.execute("""UPDATE help SET accepted=?,accepted_at=?
                WHERE job=? AND helper=? AND accepted IS NULL""",
                (value, now, pending.job, peer.name))
            self.db.commit()
            return result.rowcount == 1
        finally:
            if self.db.in_transaction:
                self.db.rollback()

    def result(self, grant, messages, budget):
        if grant is None:
            return None
        row = self._match(grant, messages, budget)
        if row is None or row[2] is None or self._now() >= grant.expires:
            return None
        return row[2]

    def step(self, grant, messages, budget, roster, lookup):
        """One event from the trusted host. Only a Request crosses into lookup.

        roster() supplies current opt-in and availability. lookup() is a read-only,
        idempotent fact resolver for the selected peer. A pause, failure or missing
        record leaves the same pending request available on a future event.
        """
        if grant is None:
            return "human"
        frozen = tuple(messages)
        peers = tuple(roster())
        state = self.plan(grant, frozen, budget, peers)
        if state != "pending":
            return state
        for peer in peers:
            request = self.poll(grant, frozen, budget, peer)
            if request is None:
                continue
            if self._now() >= grant.expires:
                return "expired"
            value = lookup(request)
            if value is None:
                return "pending"
            current = [p for p in roster() if p.name == request.helper]
            if len(current) != 1 or not _qualified(current[0], grant):
                return "unavailable"
            if self.accept(grant, frozen, budget, current[0], request, value):
                return "verified"
            if self.result(grant, frozen, budget) is None:
                return "unverified"
            return "verified"
        return "verified" if self.result(grant, frozen, budget) is not None else "unavailable"

    def on_turn(self, grant, turn, messages, budget, roster, lookup):
        """Receive a Party Turn::to_value event from a trusted room adapter.

        Cross-check the room's own snapshot before allowing a single peer lookup.
        Replayed or interrupted turns use the same logical job. No chat output.
        """
        if grant is None:
            return "human"
        _verify_grant(grant)
        frozen = tuple(messages)
        _require(turn["seat_id"] == grant.requester)
        _require(_number(turn["trigger_message_id"]) and turn["trigger_message_id"] == grant.trigger)
        ids, omitted = snapshot(frozen, grant.trigger, budget)
        _require(type(turn["snapshot"]) is list and all(_number(i) for i in turn["snapshot"]))
        _require(tuple(turn["snapshot"]) == ids and type(turn["omitted"]) is int
                 and turn["omitted"] == omitted and _number(turn["snapshot_last"])
                 and turn["snapshot_last"] == ids[-1])
        if turn["state"] not in ("pending", "running") or turn["answer_message_id"] is not None:
            return "inactive"
        return self.step(grant, frozen, budget, roster, lookup)

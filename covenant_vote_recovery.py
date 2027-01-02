"""Crash recovery for a rehearsal of the existing advisory voter.

No default path and no live transport. One authority owns an append-only SQLite
record OUTSIDE the restore set. Local copies on the same disk do not provide
that property. Never provision on startup or infer currency from the database.
The caller has to supply an independently trusted epoch. A rewind of the
authority itself is outside this model and is a required negative control.
"""
import contextlib
import hashlib
import json
from pathlib import Path
import sqlite3
import uuid

import covenant_idea_vote as vote


class Hold(Exception):
    """Do not resend, reuse, count, or expire an uncertain action."""


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def identity(*names):
    if any(type(s) is not str or not s.strip() for s in names):
        raise Hold("missing identity")
    return encode(names)


class Witness:
    """Stand-in for one authoritative process. Its clients do not supply history."""

    def __init__(self, path, epoch):
        identity(epoch)
        self.path, self.epoch = Path(path).absolute(), epoch

    @classmethod
    def provision_fixture(cls, path, epoch):
        """Explicit test setup only. An existing or missing authority cannot be reset here."""
        w = cls(path, epoch)
        w.path.touch(exist_ok=False)
        with w.transaction(setup=True) as c:
            c.execute("CREATE TABLE root(epoch TEXT PRIMARY KEY)")
            c.execute("INSERT INTO root VALUES(?)", (epoch,))
            c.execute("CREATE TABLE event(pos INTEGER PRIMARY KEY, slot TEXT, binding TEXT, "
                      "ticket TEXT, phase TEXT, body TEXT)")
            c.execute("CREATE UNIQUE INDEX one_claim ON event(slot) WHERE phase='claim'")
            c.execute("CREATE UNIQUE INDEX one_result ON event(slot) WHERE phase='result'")
            c.execute("CREATE TABLE alias(key TEXT PRIMARY KEY, slot TEXT)")
            c.execute("CREATE TABLE member(child TEXT PRIMARY KEY, parent TEXT NOT NULL)")
        return w

    @contextlib.contextmanager
    def transaction(self, setup=False):
        try:
            with contextlib.closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True,
                                                    timeout=3, isolation_level=None)) as c:
                c.execute("PRAGMA synchronous=FULL")
                c.execute("BEGIN IMMEDIATE")
                if not setup and c.execute("SELECT epoch FROM root").fetchall() != [(self.epoch,)]:
                    raise Hold("wrong authority epoch")
                yield c
                c.commit()
        except sqlite3.Error as err:
            raise Hold("witness unavailable or inconsistent") from err

    @staticmethod
    def _disputed(c, slot):
        return c.execute("SELECT 1 FROM event WHERE phase='conflict' AND "
                         "(slot=? OR slot IN (SELECT child FROM member WHERE parent=?))",
                         (slot, slot)).fetchone()

    def claim(self, kind, job, actor, scope, data, aliases=(), parent=None):
        """Commit a unique spend BEFORE dispatch. A collision never grants a second dispatch."""
        slot = identity(kind, job, actor)
        binding = digest([self.epoch, slot, identity(scope), data, sorted(aliases), parent])
        ticket = uuid.uuid4().hex
        with self.transaction() as c:
            if c.execute("SELECT 1 FROM event WHERE slot=?", (slot,)).fetchone():
                raise Hold("already spent or subject to review")
            if parent is not None:
                first = c.execute("SELECT slot,binding,ticket,pos FROM event WHERE slot=? AND phase='claim'",
                                  (parent[0],)).fetchone()
                if (first != parent or self._disputed(c, parent[0])
                        or c.execute("SELECT 1 FROM member WHERE child=?", (parent[0],)).fetchone()
                        or c.execute("SELECT 1 FROM event WHERE slot=? AND phase='result'", (parent[0],)).fetchone()):
                    raise Hold("round absent, disputed or already closed")
                c.execute("INSERT INTO member VALUES(?,?)", (slot, parent[0]))
            for alias in set(aliases):
                c.execute("INSERT INTO alias VALUES(?,?)", (identity(kind, actor, alias), slot))
            pos = c.execute("INSERT INTO event(slot,binding,ticket,phase,body) VALUES(?,?,?,'claim','')",
                            (slot, binding, ticket)).lastrowid
        return (slot, binding, ticket, pos)

    def finish(self, claim, outcome, objection=False):
        """Acknowledge only after commit. Identical retries must also agree on the objection."""
        slot, binding, ticket, pos = claim
        body = encode(outcome)
        with self.transaction() as c:
            match = c.execute("SELECT slot,binding,ticket,pos FROM event WHERE slot=? AND phase='claim'",
                              (slot,)).fetchone() == claim
            prior = c.execute("SELECT body FROM event WHERE slot=? AND phase='result'", (slot,)).fetchone()
            pending = c.execute("SELECT 1 FROM member m WHERE m.parent=? AND NOT EXISTS "
                                "(SELECT 1 FROM event r WHERE r.slot=m.child AND r.phase='result')",
                                (slot,)).fetchone()
            prior_objection = c.execute("SELECT 1 FROM event WHERE slot=? AND phase='objection'",
                                        (slot,)).fetchone() is not None
            repeat_ok = (prior is None and not prior_objection) or (
                prior == (body,) and prior_objection is objection)
            valid = (type(objection) is bool and match and not pending
                     and not self._disputed(c, slot) and repeat_ok)
            if not valid or (objection and prior is None):
                note = body if valid else encode({"answer": outcome, "objection": objection})
                c.execute("INSERT INTO event(slot,binding,ticket,phase,body) VALUES(?,?,?,?,?)",
                          (slot, binding, ticket, "objection" if valid else "conflict", note))
            if valid and prior is None:
                c.execute("INSERT INTO event(slot,binding,ticket,phase,body) VALUES(?,?,?,'result',?)",
                          (slot, binding, ticket, body))
        if not valid:
            raise Hold("disputed claim retained for review")

    def receipt(self, claim):
        slot, binding, ticket, pos = claim
        with self.transaction() as c:
            if self._disputed(c, slot):
                raise Hold("a result in this round is disputed")
            events = c.execute("SELECT slot,binding,ticket,pos,phase,body FROM event "
                               "WHERE slot=? ORDER BY pos", (slot,)).fetchall()
        if (not events or events[0][:4] != claim or events[0][4] != "claim"
                or any(e[:3] != claim[:3] or e[4] == "conflict" for e in events)
                or [e[4] for e in events] not in (["claim", "result"], ["claim", "objection", "result"])):
            raise Hold("no matching confirmed outcome")
        return json.loads(events[-1][5])

    def review(self):
        """Include unresolved attempts even when no answer or notification survived."""
        with self.transaction() as c:
            return c.execute("SELECT slot,phase,body FROM event WHERE phase IN ('conflict','objection') "
                             "OR (phase='claim' AND NOT EXISTS (SELECT 1 FROM event r "
                             "WHERE r.slot=event.slot AND r.phase='result')) ORDER BY pos").fetchall()


class Rehearsal:
    """Local stand-ins, one predeclared operation and roster. Never uses the real picker or notifier.

    Receivers return a receipt only after the authority commits. The optional fault
    callback can interrupt any boundary. Notices have their own claim. No automatic
    retry of notices without a receiver that can collapse duplicates.
    """

    def __init__(self, witness, job, scope, items, answers, fault=lambda phase: None):
        identity(job, scope)
        self.w, self.job, self.scope = witness, job, scope
        self.fault, self.answers = fault, answers
        self.events, self.tickets, self.plan = [], [], None
        self.by_prompt = {}
        for item in items:
            prompt = vote.vote_text(item)
            key = identity(item["id"])
            if prompt in self.by_prompt:
                raise Hold("ambiguous item")
            self.by_prompt[prompt] = (key, identity(item["author"], item["url"]))
        self.voters = tuple((name, "fixture", "fixture-" + name) for name in answers)
        self.batch = digest([scope, self.by_prompt, self.voters])

    def _spend(self, kind, job, actor, data, aliases=()):
        if kind != "round" and self.plan is None:
            raise Hold("no claimed round")
        ticket = self.w.claim(kind, job, actor, self.scope, data, aliases, parent=self.plan)
        self.tickets.append(ticket)
        self.fault(kind + "-intent")
        return ticket

    def ask(self, route, prompt):
        if route not in self.voters or prompt not in self.by_prompt:
            raise Hold("unbound voter, item or picker")
        key, source = self.by_prompt[prompt]
        who = route[0]
        ticket = self._spend("ballot", identity(self.job, key), who,
                             [self.batch, route, prompt], (key, source))
        self.events.append(("ballot", who))
        self.fault("voter-started")
        raw = self.answers[who]
        if type(raw) is not str or not raw.strip():
            raise Hold("no acknowledged answer")
        # Apply the actual parser offline to exactly one retained response.
        record = vote.one_vote(lambda *_: raw, route, {"idea": "fixture"})
        objection = record["vote"] in ("NO-SAFETY", "DECLINE") or bool(record.get("safety_signal"))
        if record["vote"] is None and not objection:
            raise Hold("incomplete answer")
        self.w.finish(ticket, dict(answer=raw, item=key, source=source), objection)
        self.fault("ballot-durable")
        return self.w.receipt(ticket)["answer"]

    def tell(self, message):
        ticket = self._spend("notice", self.job, "operator", [self.batch, message])
        self.events.append(("notice", "operator"))
        self.fault("notice-started")
        self.w.finish(ticket, {"accepted": True, "message": digest(message)})
        self.fault("notice-durable")
        return self.w.receipt(ticket)["accepted"]

    def run(self, *, backlog, log, now):
        import random
        if len(self.by_prompt) > vote.PICKED + vote.DRAWN:
            raise Hold("picker recovery is not exercised in this rehearsal")
        self.plan = self._spend("round", self.job, "coordinator", [self.batch, digest(Path(backlog).read_bytes().hex())])
        result = vote.weekly(ask=self.ask, tell=self.tell, voters=self.voters,
                             backlog=str(backlog), log=str(log), now=now, say=lambda _: None,
                             rng=random.Random(1))
        if result.get("status") == "history-error" or result.get("told") is False:
            raise Hold("incomplete round or notice")
        self.w.finish(self.plan, result)
        return self.w.receipt(self.plan)

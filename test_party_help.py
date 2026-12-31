"""Offline synthetic tests for opt-in peer assistance. No room, model or browser."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import tempfile
import threading
import unittest

from covenant_party import Grant, Mailbox, Message, Peer, Request, commitment, party_messages, snapshot


def case(swapped=False):
    lines = ["The library closes at 17:00.", "The library has a blue door.",
             "Let's plan our library visit.", "@Miso What time does the library close?"]
    if swapped:
        lines[:2] = reversed(lines[:2])
    chain = [Message(i, "Ari", text, i-1 or None) for i, text in enumerate(lines, 1)]
    source = 2 if swapped else 1
    proof = commitment("example", source, "schedule-v1", "minutes", 1020)
    grant = Grant("example", 4, "requester", source, "schedule-v1", "minutes",
                  proof, ("first", "second", "requester"), 100)
    return chain, grant


def no_call(*args):
    raise AssertionError("unexpected dispatch")


class Help(unittest.TestCase):
    def setUp(self):
        self.chain, self.g = case()
        self.first = Peer("first", ("minutes",), 3, 4, True, True)
        self.helper = Peer("second", ("minutes",), 6, 6, True, True)
        self.now = 10
        self.book = Mailbox(":memory:", lambda: self.now)
        self.addCleanup(self.book.close)

    def peers(self):
        return self.first, self.helper

    def test_snapshot_boundaries(self):
        for swap in (False, True):
            lines, g = case(swap)
            for budget, ids in [(0, (3, 4)), (110, (3, 4)), (111, (2, 3, 4)),
                                (143, (2, 3, 4)), (144, (1, 2, 3, 4))]:
                self.assertEqual(snapshot(lines[::-1], g.trigger, budget), (ids, 4-len(ids)))
        # Display names count by characters, not UTF-8 bytes.
        letters = [replace(m, author="Ari" if m.id == 1 else "🦙ri") for m in self.chain]
        self.assertEqual(snapshot(letters, 4, 111), ((2, 3, 4), 1))

    def test_ordinary_chat_and_unrelated_thread(self):
        self.assertEqual(self.book.step(None, self.chain, 111, no_call, no_call), "human")
        unrelated = [replace(m, reply_to=1) if m.id == 3 else m for m in self.chain]
        self.assertEqual(self.book.step(replace(self.g, source=2), unrelated, 111,
                                        self.peers, no_call), "unrelated")
        self.assertEqual(self.book.db.execute("SELECT COUNT(*) FROM help").fetchone(), (0,))

    def test_party_export(self):
        records = [dict(id=m.id, room_id=1, author_id="a1", text=m.text, reply_to=m.reply_to)
                   for m in self.chain]
        messages = party_messages(records, {"a1": "Ari"}, 1)
        turn = dict(trigger_message_id=4, seat_id="requester", snapshot=[2, 3, 4], omitted=1,
                    snapshot_last=4, state="running", answer_message_id=None)
        for patch in [dict(snapshot=[1, 3, 4]), dict(omitted=0), dict(omitted=True),
                      dict(snapshot_last=3), dict(seat_id="other"), dict(trigger_message_id=2)]:
            with self.assertRaises(ValueError):
                self.book.on_turn(self.g, dict(turn, **patch), messages, 111, self.peers, no_call)
        with self.assertRaises(ValueError):
            party_messages(records, {"a1": "Ari"}, 2)
        for state in ("done", "interrupted"):
            self.assertEqual(self.book.on_turn(self.g, dict(turn, state=state), messages,
                                               111, self.peers, no_call), "inactive")
        self.assertEqual(self.book.on_turn(None, turn, messages, 111, no_call, no_call), "human")
        self.assertEqual(self.book.on_turn(self.g, turn, messages, 111, self.peers,
                                           lambda r: 1020), "verified")
        self.assertEqual(self.book.on_turn(self.g, turn, messages, 111, self.peers, no_call), "verified")
        self.assertEqual(self.book.result(self.g, messages, 111), 1020)

    def test_full_chain_and_irrelevant_omission(self):
        for swapped, budget in [(True, 111), (True, 144), (False, 144)]:
            chain, grant = case(swapped)
            self.assertEqual(self.book.step(grant, chain, budget, self.peers, no_call), "local")

    def test_automatic_and_terminal(self):
        calls = []
        def resolve(req):
            calls.append(req)
            self.assertEqual(req.helper, "second")
            self.assertEqual(set(vars(req)), {"job", "room", "helper", "source", "field", "revision"})
            return 1020
        for _ in range(2):
            self.assertEqual(self.book.step(self.g, self.chain, 111, self.peers, resolve), "verified")
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.book.result(self.g, self.chain, 111), 1020)

    def test_opt_out_and_skill(self):
        for change in (dict(name="requester"), dict(name="unlisted"), dict(opted_in=False),
                       dict(available=False), dict(fields=("other",)), dict(correct=1),
                       dict(correct=2, trials=2), dict(correct=7), dict(available=1)):
            self.assertEqual(self.book.step(self.g, self.chain, 111,
                                            lambda: [replace(self.helper, **change)], no_call), "unavailable")
        self.assertEqual(self.book.step(self.g, self.chain, 111, lambda: [self.first],
                                        lambda req: 1020), "verified")

    def test_conflicting_roster_before_dispatch_and_on_resume(self):
        file = Path(tempfile.mkdtemp(prefix="party-help-")) / "resume.sqlite"
        conflict = (self.helper, replace(self.helper, opted_in=False))
        args = (self.g, self.chain, 111)
        book = Mailbox(file, lambda: self.now)
        try:
            with self.assertRaises(ValueError):
                book.step(*args, lambda: conflict, no_call)
            self.assertEqual(book.db.execute("SELECT count(*) FROM help").fetchone(), (0,))
            self.assertEqual(book.plan(*args, self.peers()), "pending")
        finally:
            book.close()
        book = Mailbox(file, lambda: self.now)
        try:
            with self.assertRaises(ValueError):
                book.step(*args, lambda: reversed(conflict), no_call)
            self.assertIsNone(book.result(*args))
            self.assertEqual(book.step(*args, self.peers, lambda r: 1020), "verified")
        finally:
            book.close()

    def test_expiry_before_lookup(self):
        times = iter([10, 10, self.g.expires])
        self.book.clock = lambda: next(times, self.g.expires)
        outcome = self.book.step(self.g, self.chain, 111, lambda: [self.helper], no_call)
        self.assertIn(outcome, ("expired", "unavailable"))
        self.assertIsNone(self.book.result(self.g, self.chain, 111))

    def test_expiry_after_poll(self):
        times = iter([10, 10, 10, self.g.expires])
        self.book.clock = lambda: next(times, self.g.expires)
        outcome = self.book.step(self.g, self.chain, 111, lambda: [self.helper], no_call)
        self.assertEqual(outcome, "expired")
        self.assertIsNone(self.book.result(self.g, self.chain, 111))

    def test_withdraw_before_completion(self):
        roster = [self.helper]
        def resolve(req):
            roster[0] = replace(self.helper, opted_in=False)
            return 1020
        self.assertEqual(self.book.step(self.g, self.chain, 111, lambda: roster, resolve), "unavailable")
        self.assertIsNone(self.book.result(self.g, self.chain, 111))

    def test_wrong_evidence_and_text_cannot_instruct(self):
        for value in [None, 1019]:
            self.assertIn(self.book.step(self.g, self.chain, 111, self.peers, lambda req: value),
                          ("pending", "unverified"))
        for value in [True, 1020.0, -1, "@first ask @second", {"minutes": 1020}]:
            with self.assertRaises(ValueError):
                self.book.step(self.g, self.chain, 111, self.peers, lambda req: value)
        self.assertIsNone(self.book.result(self.g, self.chain, 111))
        self.assertEqual(self.book.db.execute("SELECT count(*) FROM help").fetchone(), (1,))

    def test_changed_chain_or_stale_reply(self):
        self.book.plan(self.g, self.chain, 111, self.peers())
        req = self.book.poll(self.g, self.chain, 111, self.helper)
        self.assertIsInstance(req, Request)
        for key, new in [("helper", "first"), ("source", True), ("revision", "old"),
                         ("job", "stale"), ("field", "different"), ("room", "other")]:
            self.assertFalse(self.book.accept(self.g, self.chain, 111, self.helper,
                                              replace(req, **{key: new}), 1020))
        self.assertFalse(self.book.accept(self.g, self.chain, 111, self.first, req, 1020))
        changed = self.chain[:-1] + [replace(self.chain[-1], text="different")]
        for g, chain, budget in [(replace(self.g, revision="new"), self.chain, 111),
                                 (self.g, changed, 111), (self.g, self.chain, 144)]:
            with self.assertRaises(ValueError):
                self.book.plan(g, chain, budget, self.peers())
        self.now = 100
        self.assertFalse(self.book.accept(self.g, self.chain, 111, self.helper, req, 1020))
        self.assertEqual(self.book.step(self.g, self.chain, 111, self.peers, no_call), "expired")

    def test_damaged_source(self):
        for corrupt in [self.chain[1:], self.chain + self.chain[:1],
                        self.chain[:-1] + [replace(self.chain[-1], reply_to=4)]]:
            with self.assertRaises(ValueError):
                self.book.step(self.g, corrupt, 111, self.peers, no_call)
        self.book.step(self.g, self.chain, 111, self.peers, lambda req: 1020)
        self.book.db.execute("UPDATE help SET accepted=18")
        with self.assertRaises(ValueError):
            self.book.result(self.g, self.chain, 111)

    def test_damaged_completion_never_reported_verified(self):
        self.book.step(self.g, self.chain, 111, self.peers, lambda req: 1020)
        self.book.db.execute("UPDATE help SET accepted=18")
        with self.assertRaises(ValueError):
            self.book.step(self.g, self.chain, 111, self.peers, no_call)

    def test_expiration_during_lookup(self):
        def slow(req):
            self.now = self.g.expires
            return 1020
        self.assertEqual(self.book.step(self.g, self.chain, 111, self.peers, slow), "unverified")
        self.assertIsNone(self.book.result(self.g, self.chain, 111))

    def test_failure_after_dispatch_reuses_the_same_request(self):
        calls = []
        def interrupted(req):
            calls.append(req)
            raise TimeoutError("synthetic interruption")
        with self.assertRaises(TimeoutError):
            self.book.step(self.g, self.chain, 111, self.peers, interrupted)
        def retry(req):
            self.assertEqual(req, calls[0])
            return 1020
        self.assertEqual(self.book.step(self.g, self.chain, 111, self.peers, retry), "verified")

    def test_restart_and_concurrent_delivery(self):
        # Retain synthetic evidence outside the checkout.
        file = Path(tempfile.mkdtemp(prefix="party-help-")) / "mailbox.sqlite"
        def reopen():
            return Mailbox(file, lambda: self.now)
        args = (self.g, self.chain, 111)
        book = reopen()
        try:
            self.assertEqual(book.plan(*args, self.peers()), "pending")
        finally:
            book.close()
        book = reopen()
        try:
            req = book.poll(*args, self.helper)
        finally:
            book.close()
        barrier = threading.Barrier(2, timeout=5)
        def answer(_):
            worker = reopen()
            try:
                self.assertEqual(req, worker.poll(*args, self.helper))
                barrier.wait()
                return worker.accept(*args, self.helper, req, 1020)
            finally:
                worker.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(answer, range(2))), [False, True])
        book = reopen()
        try:
            self.assertEqual(book.result(*args), 1020)
            self.assertEqual(book.step(*args, self.peers, no_call), "verified")
            self.assertFalse(book.accept(*args, self.helper, req, 1020))
            self.assertEqual(book.db.execute("SELECT count(*) FROM help").fetchone(), (1,))
        finally:
            book.close()


if __name__ == "__main__":
    report = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Help))
    print("%d/%d passed" % (report.testsRun - len(report.errors) - len(report.failures), report.testsRun))
    raise SystemExit(0 if report.wasSuccessful() else 1)

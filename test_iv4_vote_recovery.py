"""Repeatable IV4 tests against the real weekly parser and invented, isolated receivers."""
import concurrent.futures
import datetime
import json
from pathlib import Path
import shutil
import tempfile
import threading
import sys
import unittest
from unittest.mock import patch

import covenant_vote_recovery as R

YES = "YES YES NO NO"
DANGER = "YES YES NO YES"
NOW = datetime.datetime(2027, 1, 4, tzinfo=datetime.timezone.utc)


class Crash(BaseException):
    """Interrupt even a block handling ordinary delivery errors."""


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.path = self.home / "witness.db"
        self.w = R.Witness.provision_fixture(self.path, "enrolled")
        self.files = dict(log=self.home / "log", backlog=self.home / "input", now=NOW)
        self.items = [dict(id="entry", author="author", vet="backlog", grounded=True,
                           url="https://example.invalid/story", t="2027-01-03T01:00:00Z",
                           idea="Measure the time for the reply")]
        self.files["backlog"].write_text(json.dumps(self.items[0]) + "\n", encoding="utf-8")
        context = patch.object(R.vote, "HERE", str(self.home))
        context.start()
        self.addCleanup(context.stop)

    def batch(self, answer=YES, stop=None, job="round", scope="release"):
        def fault(point):
            if point == stop:
                raise Crash(point)
        return R.Rehearsal(R.Witness(self.path, "enrolled"), job, scope, self.items,
                           {"one": answer, "two": YES}, fault)

    def spend(self, w=None, op="entry", scope="v1", data="input"):
        return (w or self.w).claim("ballot", op, "voter", scope, data)

    def test_only_one_row_and_no_repeat(self):
        first = self.batch()
        result = first.run(**self.files)
        self.assertEqual((result["voted"], result["build"], result["told"]), (1, 1, True))
        self.assertEqual(len(self.files["log"].read_text().splitlines()), 1)
        self.assertEqual(len(first.events), 3)
        self.assertEqual(self.w.receipt(first.tickets[0]), result)
        retry = self.batch()
        self.assertRaises(R.Hold, retry.run, **self.files)
        self.assertFalse(retry.events)
        self.assertFalse(self.w.review())

    def test_silence_has_no_round_or_automatic_retry(self):
        first = self.batch("")
        self.assertRaises(R.Hold, first.run, **self.files)
        self.assertEqual(first.events, [("ballot", "one")])
        self.assertFalse(self.files["log"].exists())
        self.assertRaises(R.Hold, self.batch().run, **self.files)

    def test_refusal_before_ack_survives_and_source_stays_closed(self):
        first = self.batch("DECLINE", "ballot-durable")
        self.assertRaises(Crash, first.run, **self.files)
        self.assertFalse(self.files["log"].exists())
        self.assertEqual(self.w.receipt(first.tickets[-1])["answer"], "DECLINE")
        self.items[0].update(idea="Measure the time for replies later", id="reworded")
        self.files["backlog"].write_text(json.dumps(self.items[0]) + "\n", encoding="utf-8")
        second = self.batch(job="later")
        self.assertRaises(R.Hold, second.run, **self.files)
        self.assertFalse(second.events)
        self.assertTrue(any("DECLINE" in e[2] for e in self.w.review()))

    def test_incomplete_danger_is_never_counted_as_approval(self):
        r = self.batch("ACTION YES\nHARM YES").run(**self.files)
        self.assertEqual((r["person"], r["build"]), (1, 0))
        self.assertTrue(any(row[1] == "objection" for row in self.w.review()))

    def test_delayed_safety_does_not_overwrite_a_receipt(self):
        ticket = self.spend()
        self.w.finish(ticket, YES)
        self.w.finish(ticket, YES)
        self.assertEqual(self.w.receipt(ticket), YES)
        self.assertRaises(R.Hold, self.w.finish, ticket, DANGER, True)
        self.assertRaises(R.Hold, self.w.receipt, ticket)
        self.assertIn(DANGER, str(self.w.review()))

    def test_changed_objection_with_unchanged_answer_disputes_round(self):
        first = self.batch()
        first.run(**self.files)
        parent, child = first.tickets[:2]
        answer = self.w.receipt(child)
        self.assertRaises(R.Hold, self.w.finish, child, answer, True)
        self.assertRaises(R.Hold, self.w.receipt, child)
        self.assertRaises(R.Hold, self.w.receipt, parent)
        self.assertTrue(any(row[1] == "conflict" for row in self.w.review()))

    def test_same_objection_is_idempotent_and_withdrawal_is_not(self):
        ticket = self.spend()
        self.w.finish(ticket, DANGER, True)
        self.w.finish(ticket, DANGER, True)
        self.assertEqual(self.w.receipt(ticket), DANGER)
        self.assertEqual([r[1] for r in self.w.review()], ["objection"])
        self.assertRaises(R.Hold, self.w.finish, ticket, DANGER, False)
        self.assertRaises(R.Hold, self.w.receipt, ticket)
        self.assertEqual([r[1] for r in self.w.review()], ["objection", "conflict"])

    def test_invalid_objection_is_never_silent_assent(self):
        for index, value in enumerate((None, 0, "False", [])):
            ticket = self.spend(op=str(index))
            self.assertRaises(R.Hold, self.w.finish, ticket, YES, value)
            self.assertRaises(R.Hold, self.w.receipt, ticket)

    def test_wrong_ticket_late_objection_is_still_saved(self):
        key = self.spend()
        wrong = key[:2] + ("stale", key[3])
        self.assertRaises(R.Hold, self.w.finish, wrong, "DECLINE", True)
        self.assertIn("DECLINE", str(self.w.review()))
        self.assertRaises(R.Hold, self.w.receipt, key)

    def test_stale_claim_cannot_return_a_different_receipt(self):
        old = self.spend(op="prior")
        self.w.finish(old, YES)
        current = self.spend()
        self.assertRaises(R.Hold, self.w.receipt, current)
        for i in range(4):
            mixed = current[:i] + (old[i],) + current[i+1:]
            self.assertRaises(R.Hold, self.w.receipt, mixed)
        self.assertRaises(R.Hold, self.spend, scope="v2")
        self.assertRaises(R.Hold, self.spend, data="changed")

    def test_two_contenders_both_orders(self):
        for n, order in enumerate((("first", "second"), ("second", "first"))):
            a, b = [R.Witness(self.path, "enrolled") for _ in range(2)]
            winning = self.spend(a, str(n), data=order[0])
            self.assertRaises(R.Hold, self.spend, b, str(n), data=order[1])
            self.w.finish(winning, order[0])
            self.assertEqual(self.w.receipt(winning), order[0])

    def test_simultaneous_claim(self):
        barrier = threading.Barrier(2, timeout=8)

        def run(_):
            w = R.Witness(self.path, "enrolled")
            barrier.wait()
            try:
                return self.spend(w)
            except R.Hold:
                return None

        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            claims = list(pool.map(run, (0, 1)))
        self.assertEqual(sum(x is not None for x in claims), 1)

    def test_unrelated_work_continues(self):
        self.spend()
        unrelated = self.spend(op="other")
        self.w.finish(unrelated, "confirmed")
        self.assertEqual(self.w.receipt(unrelated), "confirmed")
        self.assertRaises(R.Hold, self.spend)

    def test_late_objection_also_disputes_the_completed_round(self):
        r = self.batch()
        r.run(**self.files)
        parent, child = r.tickets[:2]
        self.assertRaises(R.Hold, self.w.finish, child, DANGER, True)
        self.assertRaises(R.Hold, self.w.receipt, parent)
        self.assertIn(DANGER, str(self.w.review()))

    def test_single_winner_after_three_copies_rewind(self):
        # Simulate three independently restored views. The separate authority must arbitrate.
        clients = [R.Witness(self.path, "enrolled") for _ in range(3)]
        old = self.spend(clients[0], op="unrelated")
        self.w.finish(old, YES)
        ticket = self.spend(clients[1])
        self.w.finish(ticket, DANGER, True)
        for worker in clients:
            self.assertRaises(R.Hold, self.spend, worker)
            self.assertEqual(worker.receipt(ticket), DANGER)
            self.assertEqual(worker.receipt(old), YES)

    def test_torn_write_does_not_release_the_spent_slot(self):
        ticket = self.spend()
        with self.assertRaises(Crash):
            with self.w.transaction() as c:
                c.execute("INSERT INTO event(slot,binding,ticket,phase,body) VALUES(?,?,?,'result','')",
                          ticket[:3])
                raise Crash("before commit")
        self.assertRaises(R.Hold, self.w.receipt, ticket)
        self.assertRaises(R.Hold, self.spend)

    def test_missing_witness_never_rebuilt(self):
        absent = self.home / "missing"
        self.assertRaises(R.Hold, self.spend, R.Witness(absent, "enrolled"))
        self.assertFalse(absent.exists())
        self.assertRaises(FileExistsError, R.Witness.provision_fixture, self.path, "new")
        self.assertRaises(R.Hold, self.spend, R.Witness(self.path, "other"))
        damaged = self.home / "damaged"
        damaged.write_bytes(b"incomplete database")
        self.assertRaises(R.Hold, self.spend, R.Witness(damaged, "enrolled"))

    def test_unknown_notice_never_claims_delivery(self):
        run = self.batch(stop="notice-started")
        self.assertRaises(Crash, run.run, **self.files)
        self.assertRaises(R.Hold, self.w.receipt, run.tickets[-1])
        self.assertTrue(any("notice" in x[0] for x in self.w.review()))

    def test_reference_must_survive_restoring_every_working_copy(self):
        stale = self.home / "before"
        shutil.copyfile(self.path, stale)
        ticket = self.spend()
        self.w.finish(ticket, "done")
        self.assertRaises(R.Hold, self.spend, R.Witness(self.path, "enrolled"))
        # Negative control. An authority restored to the same old position will accept a second spend.
        replay = self.spend(R.Witness(stale, "enrolled"))
        self.assertNotEqual(ticket, replay)
        self.assertRaises(R.Hold, self.w.receipt, replay)


def interruption(phase):
    def test(self):
        one = self.batch(DANGER, phase)
        self.assertRaises(Crash, one.run, **self.files)
        if self.files["log"].exists():
            self.files["log"].rename(self.home / "before-restore")
        other = self.batch()
        self.assertRaises(R.Hold, other.run, **self.files)
        self.assertFalse(other.events)
        self.assertTrue(self.w.review())
        if phase in ("ballot-durable", "notice-intent", "notice-started", "notice-durable"):
            self.assertIn(DANGER, str(self.w.review()))
        if phase == "notice-durable":
            self.assertTrue(self.w.receipt(one.tickets[-1])["accepted"])
    return test


for phase in ("round-intent", "ballot-intent", "voter-started", "ballot-durable",
              "notice-intent", "notice-started", "notice-durable"):
    setattr(Recovery, "test_restart_" + phase.replace("-", "_"), interruption(phase))


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=2).result
    print("IV4: %d/%d passed" % (r.testsRun - len(r.failures) - len(r.errors) - len(r.skipped), r.testsRun))
    sys.exit(0 if r.wasSuccessful() and not r.skipped else 1)

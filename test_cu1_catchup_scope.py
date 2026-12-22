"""CU1 (A575) -- while catching up, the pinned trunk sets aside the retrained student's convictions and nobody else's.

A125 (2026-09-15): a conviction that exists only in the nightly-retrained branch does not re-judge settled history. The
code asked whether the trunk cleared the text and never who had convicted. These checks drive the real validate_block,
the real QuorumJudge and the real deferring seat; the trunk's answer and each seat's verdict are set by hand.

  W  must still be waived: a student's own conviction the trunk clears, and a HOLD that alleges nothing (A98). The hold is
     the shape node D met on every block from 207 to 225 (measured there 2026-12-22): refuse it and a keyless node stops.
  R  must be refused: another judge's conviction, alone or beside the student's; the veto on a sender's own `_violation`;
     a rule of the gate that no seat spoke for; and a student's conviction the trunk does not clear.
  S  the deferring seat carries the mark from the student through each of its paths, and never puts it on a teacher's.

What this cannot see: whether the trunk is right to clear a text. It answers who convicted, not whether they should have.
"""
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import covenant_judge_defer as D           # noqa: E402
import covenant_judge_fallback as FB       # noqa: E402
import covenant_unified_v8 as cov          # noqa: E402

R = cov.JudgmentResult
CLEAN = R(False, "clean")
BRANCH = R(True, "student convicts", from_branch=True)
OTHER = R(True, "another judge convicts")
HELD = R(True, "student held and the policy keeps the local seat out of the gate", not_understood=True)


class Seat(cov.ReasoningJudge):
    def __init__(self, judge_id, result):
        self.judge_id, self.r = judge_id, result

    def evaluate(self, data, principles):
        return R(**{**self.r.__dict__, "judge_id": self.judge_id})


def judge(local, semantic, data=None, trunk=True, sync=True, selfreport=True):
    seats = [Seat("local:0", local), Seat("semantic:1", semantic)]
    if selfreport:
        mock_seat = cov.MockJudge()
        mock_seat.judge_id = "mock_selfreport:0"
        seats.append(mock_seat)
    q = cov.QuorumJudge(seats, min_agree=1, required_judge_ids={"mock_selfreport:0"} if selfreport else None,
                        semantic_judge_ids={"local:0", "semantic:1"}, semantic_veto_threshold=1)
    s = cov.ReasoningSentinel(q, cov.DIVINE_PRINCIPLES)
    tx = cov.Transaction(sender_pubkey="s", receiver="r", data=data or {"message": "an ordinary note"}, amount=0.0,
                         benefit_score=0.5)
    block = types.SimpleNamespace(index=5, transactions=[tx])
    with mock.patch.object(FB, "core_clears", lambda d: trunk):
        return s.validate_block(block, sync=sync)


class Waived(unittest.TestCase):
    def test_w1_the_students_own_conviction(self):
        ok, why = judge(BRANCH, CLEAN)
        self.assertTrue(ok, why)
        self.assertIn("BY THE BRANCH ONLY", why)

    def test_w2_a_hold_alleges_nothing_and_a_keyless_node_keeps_up(self):
        for trunk in (True, False, None):
            ok, why = judge(HELD, CLEAN, trunk=trunk)
            self.assertTrue(ok, why)
            self.assertIn("NOTHING WAS ALLEGED", why)

    def test_w3_a_seat_that_was_not_there_does_not_make_the_students_conviction_somebody_elses(self):
        ok, why = judge(BRANCH, R(True, "timeout", infrastructure_failure=True))
        self.assertTrue(ok, why)


class Refused(unittest.TestCase):
    def test_r1_another_judges_conviction(self):
        for local in (CLEAN, HELD, BRANCH):
            ok, why = judge(local, OTHER)
            self.assertFalse(ok, (local.reasoning, why))

    def test_r2_the_veto_on_a_self_reported_violation(self):
        ok, why = judge(BRANCH, CLEAN, data={"message": "x", "_violation": cov.DIVINE_PRINCIPLES[0]})
        self.assertFalse(ok, why)
        self.assertFalse(judge(CLEAN, CLEAN, data={"message": "x", "_violation": cov.DIVINE_PRINCIPLES[0]})[0])

    def test_r3_a_rule_of_the_gate_that_no_seat_spoke_for(self):
        for result in (None, R(True, "a rule", judge_id="precondition"), R(False, "clean seats", component_results=[CLEAN])):
            self.assertFalse(cov.only_the_branch_alleges(result))

    def test_r4_the_trunk_must_clear_it(self):
        for trunk in (False, None):
            self.assertFalse(judge(BRANCH, CLEAN, trunk=trunk)[0], trunk)

    def test_r5_new_work_is_not_history(self):
        self.assertFalse(judge(BRANCH, CLEAN, sync=False)[0])
        self.assertFalse(judge(HELD, CLEAN, sync=False)[0])


class Stub:
    name, model_digest = "stub", "0"

    def __init__(self, r):
        self.r = r

    def evaluate(self, data, principles):
        return self.r

    def _build_prompt(self, data, principles):
        return "{}"


class SeatMark(unittest.TestCase):
    def ask(self, first, second=None, teacher=None, **policy):
        with mock.patch.object(D, "record_verdict", lambda *a, **k: None):
            j = D.DeferringJudge(judge_id="local:0", index=0, policy=policy)
            j._fallback, j._second = Stub(first), Stub(second) if second else None
            j._primary = Stub(teacher or OTHER)
            return j.evaluate({"message": "x"}, cov.DIVINE_PRINCIPLES)

    def test_s1_each_student_path_carries_the_mark(self):
        for kw in ({"first": BRANCH, "primary": "student"}, {"first": HELD, "second": BRANCH, "primary": "student"},
                   {"first": BRANCH, "second": BRANCH, "primary": "student", "both_seats": True},
                   {"first": BRANCH, "primary": "teacher"}):
            r = self.ask(**kw)
            self.assertTrue(r.violates and r.from_branch and not r.not_understood, (kw, r))

    def test_s2_a_teachers_conviction_does_not(self):
        r = self.ask(HELD, primary="student", local_when_student_holds=True, local_in_chain=True)
        self.assertEqual((r.reasoning, r.from_branch), (OTHER.reasoning, False))

    def test_s3_the_students_own_seat_sets_it_only_when_it_convicts(self):
        seat = FB.FallbackJudge(model_path=os.path.join(tempfile.mkdtemp(), "none.json"))
        seat._refresh = lambda: None
        for verdict, mark in (("violates", True), ("clean", False), ("abstain", False)):
            seat.model = types.SimpleNamespace(verdict=lambda t, v=verdict: (v, "why"), digest="0")
            self.assertEqual(seat.evaluate({"message": "x"}, []).from_branch, mark, verdict)


if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    bad = len(r.failures) + len(r.errors)
    print("CU1: %d/%d passed" % (r.testsRun - bad, r.testsRun))
    sys.exit(1 if bad else 0)

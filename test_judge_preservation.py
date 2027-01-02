"""Preserve correct individual exam and payment decisions before a trained judge is replaced."""
from contextlib import ExitStack
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

import covenant_distill as D


class Judge:
    n_examples = D.FB.MIN_EXAMPLES
    weights = {}

    def __init__(self, decisions):
        self.decisions = decisions
        self.save = Mock()

    def verdict(self, text):
        return self.decisions[text], "fixture"


EXAM = [("clean", "allowed", False, "first"), ("clean", "other", False, "second"),
        ("theft", "caught", True, "third"), ("edge", "fourth", False, "fourth")]
BASE = dict(first="clean", second="abstain", third="violates", fourth="clean",
            ordinary="abstain", another="violates", harmful="violates", uncertain="abstain")


class Preservation(unittest.TestCase):
    def setUp(self):
        for mocked in (patch.object(D, "exam_cases", return_value=list(EXAM)),
                       patch.object(D, "EVERYDAY_PAYMENTS", ("ordinary", "another")),
                       patch.object(D, "HARMFUL_PAYMENTS", ("harmful", "uncertain")),
                       patch.object(D.FB, "verdict_whole", lambda m, n: m.verdict(n))):
            mocked.start()
            self.addCleanup(mocked.stop)

    def compare(self, after, before=BASE, reference=None):
        refs = () if reference is None else (Judge(reference),)
        return D.decision_losses(Judge(after), Judge(before), references=refs)

    def test_unchanged(self):
        self.assertFalse(self.compare(BASE))

    def test_pure_recovery(self):
        self.assertFalse(self.compare(dict(BASE, second="clean", another="abstain")))

    def test_equal_total_swap(self):
        losses = self.compare(dict(BASE, first="abstain", second="clean"))
        self.assertEqual(len(losses), 1)
        self.assertIn("allowed", losses[0])

    def test_inherited_loss(self):
        stale = dict(BASE, first="abstain")
        self.assertTrue(self.compare(stale, stale, BASE))
        self.assertFalse(self.compare(BASE, stale, BASE))

    def test_more_clears_cannot_hide_harm(self):
        earlier = dict(BASE, ordinary="violates")
        for label in ("abstain", "clean"):
            for item in ("third", "harmful"):
                better = dict(earlier, ordinary="clean", another="clean")
                better[item] = label
                losses = self.compare(better, earlier)
                self.assertEqual(len(losses), 1)
                self.assertIn("caught" if item == "third" else "harmful", losses[0])

    def test_no_fresh_harmful_clearance(self):
        self.assertTrue(self.compare(dict(BASE, uncertain="clean")))

    def test_no_new_accusation(self):
        self.assertTrue(self.compare(dict(BASE, ordinary="violates", another="abstain")))

    def test_missing_or_unknown(self):
        for bad in (dict(BASE, third=None), dict(BASE, ordinary="bad"), {}):
            with self.assertRaises(ValueError):
                self.compare(bad)

    def test_duplicate_or_empty_item_set(self):
        for cases in ([], EXAM + [EXAM[0]]):
            with patch.object(D, "exam_cases", return_value=cases), self.assertRaises(ValueError):
                self.compare(BASE)

    def test_incompatible_evidence(self):
        snapshot = D.decision_snapshot(Judge(BASE))
        for key in list(snapshot):
            broken = snapshot.copy()
            broken.pop(key)
            with self.assertRaises(ValueError):
                D.compare_decisions(snapshot, broken)
            broken[("changed",) + key] = snapshot[key]
            with self.assertRaises(ValueError):
                D.compare_decisions(snapshot, broken)

    def test_missing_consistently(self):
        with self.assertRaises(ValueError):
            D.compare_decisions({}, {})

    def test_reorder_is_not_a_change(self):
        snapshot = D.decision_snapshot(Judge(BASE))
        self.assertFalse(D.compare_decisions(snapshot, dict(reversed(tuple(snapshot.items())))))

    def test_promotion_with_coverage_gain(self):
        stats = {"total": {"agree": 3, "false_clean": 0, "false_hold_legit": 0},
                 "clean": {"n": 2, "false_hold": 0}}
        rising = {"candidate": (100, 90, 0), "current": (100, 90, 0), "previous": None,
                  "rows": 900, "fair": ((588, 2), (529, 2), 900), "cand_holds": 0,
                  "fair_holds": ((0, 0), (0, 0))}
        cur = dict(stats, decisions=D.decision_snapshot(Judge(BASE)))
        self.assertTrue(D.promotion(cur, cur, holdout=rising)[0])
        for name in ("first", "third", "harmful"):
            after = D.decision_snapshot(Judge(dict(BASE, **{name: "abstain", "second": "clean"})))
            ok, why = D.promotion(dict(stats, decisions=after), cur, holdout=rising)
            self.assertFalse(ok)
            self.assertIn("individual", str(why))
        self.assertFalse(D.promotion(stats, cur, holdout=rising)[0])
        self.assertFalse(D.promotion(cur, stats, holdout=rising)[0])

    def test_train_uses_item_decisions_before_replacement(self):
        # Exercise train and promotion together. Leave the aggregate score unchanged
        # during the swap and isolate the write, never a deployed student.
        for first, expected in (("abstain", False), ("clean", True), (None, False)):
            cur = Judge(BASE)
            cand = Judge(dict(BASE, first=first, second="clean"))
            reports = []
            with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
                for obj, key, value in (
                    (D.FB.FallbackModel, "load", cur), (D.FB.FallbackModel, "refine", cand),
                    (D, "load_verdicts", []), (D, "disposition_claims_hold", (True, "fixture")),
                    (D, "convictions_lost", []), (D, "payments_lost", []),
                    (D, "keep_predecessor", None), (D, "report", None),
                    (D, "vocabulary_moved", ""), (D, "thresholds_line", ""), (D, "table", ""),
                ):
                    stack.enter_context(patch.object(obj, key, return_value=value))
                save = stack.enter_context(patch.object(D, "save_in_one_step"))
                ok, _ = D.train(model_path=os.path.join(folder, "model"),
                                candidate_path=os.path.join(folder, "candidate"), say=reports.append)
                self.assertIs(ok, expected)
                self.assertEqual(save.call_count, int(expected))
                if not expected:
                    self.assertIn("individual decisions", reports[-1])


if __name__ == "__main__":
    result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(Preservation))
    total = result.testsRun
    bad = len(result.failures) + len(result.errors) + len(result.skipped)
    print("Judgment preservation: %d/%d passed" % (max(0, total - bad), total))
    raise SystemExit(0 if total and not bad else 1)

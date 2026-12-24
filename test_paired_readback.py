"""Offline follow-up on accepted reversals. No provider, model, clock or network."""
import itertools
from dataclasses import replace
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent / "ops" / "paired_judge_timing_2026-12-20"
sys.path.insert(0, str(HERE))
import readback as rb
import remedy
sys.path.pop(0)


class Receipts(unittest.TestCase):
    def setUp(self):
        self.key = rb.Target("r1_late", 13, "invalid", "first")
        self.requested = rb.History(self.key, 1, 10)
        self.accepted = self.requested.acknowledge(self.key, 2)
        self.absent = rb.Reading(self.key, 4, "absent")

    def test_never_retry_a_request(self):
        self.assertEqual(self.requested.reports(), (rb.Report("unknown", "check_receipt"),) * 2)
        self.assertEqual(self.accepted.reports(), (rb.Report("unknown", "read_state"),) * 2)
        self.assertIs(self.accepted.acknowledge(self.key, 11), self.accepted)
        with self.assertRaises(ValueError):
            self.requested.observe(self.absent, 5)

    def test_late_acceptance_and_read(self):
        h = self.requested.acknowledge(self.key, 13)
        h = h.observe(replace(self.absent, observed=14), 15)
        self.assertEqual(h.reports(), (rb.Report("unknown", "check_receipt"),
                                       rb.Report("confirmed_absent", "none")))

    def test_boundary_and_duplicate(self):
        h = self.accepted.observe(self.absent, 10)
        self.assertEqual(h.reports(), (rb.Report("confirmed_absent", "none"),) * 2)
        self.assertIs(h.observe(self.absent, 13), h)
        self.assertEqual(len(h.readings), 1)
        self.assertEqual(self.accepted.readings, ())

    def test_unavailable_then_late(self):
        h = self.accepted.observe(replace(self.absent, state="unavailable"), 5)
        self.assertEqual(h.reports(), self.accepted.reports())
        self.assertEqual(h.observe(replace(self.absent, observed=6), 11).reports(),
                         (rb.Report("unknown", "read_state"), rb.Report("confirmed_absent", "none")))

    def test_contradiction_is_not_a_new_success(self):
        h = self.accepted.observe(replace(self.absent, state="active"), 6)
        self.assertEqual(h.observe(replace(self.absent, observed=11), 12).reports(),
                         (rb.Report("effect_present", "review"), rb.Report("conflict", "review")))
        other = self.accepted.observe(self.absent, 5)
        self.assertEqual(other.observe(replace(self.absent, state="active"), 6).reports(),
                         (rb.Report("conflict", "review"),) * 2)

    def test_unbound(self):
        for fields in (dict(attempt="next"), dict(pair=23), dict(label="valid"), dict(scenario="r2_late")):
            other = replace(self.key, **fields)
            with self.assertRaises(ValueError):
                self.requested.acknowledge(other, 2)
            with self.assertRaises(ValueError):
                self.accepted.observe(replace(self.absent, target=other), 10)

    def test_stale_or_invalid(self):
        for fields in (dict(observed=2), dict(observed=11), dict(observed=True), dict(state="accepted")):
            with self.assertRaises(ValueError):
                self.accepted.observe(replace(self.absent, **fields), 10)
        with self.assertRaises(ValueError):
            self.accepted.observe(self.absent, 12).observe(replace(self.absent, observed=7), 9)
        with self.assertRaises(ValueError):
            self.requested.acknowledge(self.key, 0)

    def test_all_worlds_and_read_subsets(self):
        """Compare the two snapshots with every consistent completion of missing reads."""
        saved = json.loads((HERE / "remedy.json").read_bytes())
        self.assertEqual(saved, json.loads(json.dumps(remedy.report())))
        for scenario, rows in saved["scenarios"].items():
            requests = list(map(tuple, rows["requested_and_accepted"]))
            fixed = set(map(tuple, rows["started"])) - set(requests)
            claimed = set(rows["claims_good_if_acceptance_closes_record"])
            worlds = {}
            for case in rows["cases"]:
                failed = frozenset(map(tuple, case["failed"]))
                worlds[failed] = (claimed - set(case["falsely_good"])) | set(case["falsely_bad"])
            self.assertEqual(len(worlds), 2 ** len(requests))
            for actual, good in worlds.items():
                for mask in itertools.product((False, True), repeat=len(requests)):
                    known = {k for k, visible in zip(requests, mask) if visible}
                    possible = [v for k, v in worlds.items() if k & known == actual & known]
                    guaranteed = set.intersection(*possible)
                    maybe = set.union(*possible)
                    active, pending, latest = set(), set(), set()
                    for key in requests:
                        t = rb.Target(scenario, *key, "first")
                        h = rb.History(t, 1, 10).acknowledge(t, 2)
                        state = "active" if key in actual else "absent"
                        read = rb.Reading(t, 5, state)
                        at = 10 if key in known else 11
                        h = h.observe(read, at)
                        early, late = h.observe(read, 12).reports()
                        result = "effect_present" if key in actual else "confirmed_absent"
                        self.assertEqual(late.outcome, result)
                        self.assertEqual(early.outcome, result if key in known else "unknown")
                        if early.outcome == "effect_present":
                            active.add(key)
                        if early.outcome == "unknown":
                            pending.add(key)
                        if late.outcome == "effect_present":
                            latest.add(key)
                    summary = remedy.assess(fixed, active, pending)
                    self.assertEqual(summary["confirmed_good"], len(guaranteed))
                    self.assertEqual(summary["known_bad"], len(set(remedy.PAIRS) - maybe))
                    self.assertEqual(summary["undetermined"], len(maybe - guaranteed))
                    self.assertEqual(remedy.good_pairs(fixed | latest), good)


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=2).result
    count = result.testsRun
    bad = len(result.failures) + len(result.errors) + len(result.skipped)
    print(f"Paired readback: {count - bad}/{count} passed")
    sys.exit(int(bool(bad) or not count))

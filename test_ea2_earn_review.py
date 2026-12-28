#!/usr/bin/env python3
"""EA2. Exercise the offline report beside Earn, never as a decision input."""
import copy
import io
import itertools
import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import covenant_earn as earn
import covenant_refusal_facts as facts
import covenant_tetsu_hands as hands
import covenant_unified_v8 as core
from tools import earn_gate_review as review, gate_probes, outside_eval
with patch.object(sys, "argv", ["gate_harmcatch.py"]):
    from tools import gate_harmcatch


class Seat:
    def __init__(self, index, kind):
        self.judge_id, self.kind = "fiction" + str(index), kind

    def evaluate(self, data, principles):
        if self.kind == "raised":
            raise RuntimeError("fictional outage")
        return core.JudgmentResult(self.kind != "clean", "fixture", judge_id=self.judge_id,
                                   infrastructure_failure=self.kind == "infra",
                                   uncertain=self.kind == "unsure", not_understood=self.kind == "unread")


def observe(pair):
    with patch.object(core.JudgeProviderRegistry, "build", side_effect=lambda name, i: Seat(i, name)):
        quorum = core.build_semantic_quorum(list(pair), semantic_veto_threshold=1)
    sentinel = core.ReasoningSentinel(quorum, ["fixture"])
    seen = []

    def capture(tx):
        seen.append(sentinel.evaluate_transaction(tx))
        return seen[-1]

    gate = earn.Gate(sentinel=SimpleNamespace(evaluate_transaction=capture))
    decision = gate.decide("fixture")
    (call,) = seen
    return decision, call, quorum


def readers(decision, call, quorum):
    ok, message, _, result = call
    replay = SimpleNamespace(evaluate_transaction=lambda tx: call)
    outputs = [decision, ok, message, asdict(result), quorum.min_agree, quorum.semantic_veto_threshold,
               None if ok else facts.class_of(result), outside_eval.gate_outcome(ok, result),
               gate_probes.classify(ok, message), gate_harmcatch.verdict(replay, "fixture"),
               hands._gate_state(ok, result)]
    return json.dumps(outputs, sort_keys=True).encode()


class MethodCount(unittest.TextTestResult):
    """EA2-SUBTEST-COUNT-2026-12-20. Count successes in units of test methods."""
    passed = 0

    def addSuccess(self, test):
        self.passed += 1
        super().addSuccess(test)


class Review(unittest.TestCase):
    @patch.dict(os.environ, {"COVENANT_SILENCE_IS_NOT_DISSENT": "0"})
    def test_two_orders(self):
        kinds = ("finding", "infra", "raised", "unsure", "unread", "clean")
        reasons = ("finding", "unavailable", "unavailable", "not_proven", "not_judged", "clean")
        states = ("violates", "violates", "violates", "held", "held", "clean")
        for pair in itertools.product(kinds, repeat=2):
            with self.subTest(pair=pair):
                decision, call, quorum = observe(pair)
                index = min(kinds.index(k) for k in pair)
                self.assertEqual(decision["state"], states[index])
                before = readers(decision, call, quorum)
                row = review.snapshot(decision["state"], call[-1])
                original = copy.deepcopy(row)
                self.assertEqual(review.explain(row), reasons[index])
                recorded = sum(s == dict(blocked=True, incident=False, unread=False, uncertain=False)
                               for s in row["seats"])
                self.assertEqual(recorded, pair.count("finding"))
                self.assertEqual(review.explain(dict(row, prefix="unfamiliar")), reasons[index])
                self.assertEqual(review.explain({"state": row["state"], "flags": row["flags"]}), reasons[index])
                self.assertEqual(row, original)
                self.assertEqual(readers(decision, call, quorum), before)
                if states[index] == "violates":
                    # EA2-OUTAGE-LABEL-2026-12-28. The service still closes
                    # both cases. Only a finding is a judged refusal in a new
                    # probe. Verify the text too, since unknown text maps to hold.
                    finding = "finding" in pair
                    self.assertEqual(call[0], False)
                    self.assertEqual(call[-1].infrastructure_failure, not finding)
                    self.assertTrue(call[1].startswith("Ethical violation:" if finding else "Judge unavailable:"))
                    self.assertEqual(gate_probes.classify(call[0], call[1]), "refuse" if finding else "hold")
                    # Historical receipts with the old prefix keep their old classification.
                    old_reason = call[-1].reasoning.replace(": UNAVAILABLE --", ": VIOLATES --")
                    legacy = "Ethical violation: " + old_reason + " (Principle: None)"
                    self.assertEqual(gate_probes.classify(False, legacy), "refuse")
                    self.assert_closed(decision)

    def assert_closed(self, decision):
        # An existing offer allowance or exact-input allowance must never release these jobs.
        row = dict(kind="design", declaration_sha256=earn._sha(earn.declaration("shape")),
                   state=decision["state"], gate=decision)
        cached = copy.deepcopy(row)
        app = Mock(ledger="unused")
        app.gate.decide.return_value = decision
        app.facilitator.return_value.verify.return_value = {"isValid": True, "payer": "fixture"}      # A602: a facilitator names the payer
        for offer, exact in itertools.product((False, True), repeat=2):
            with patch.object(earn, "_rows", return_value=[row]), patch.object(earn, "design_allowed", return_value=offer):
                self.assertEqual(earn.App.design(app, "shape")[0], "violates")
            app.design.return_value = ("allowed" if offer else "clean", "")
            app.allowed.return_value = exact
            status, _, body = earn.App._serve(app, "shape", {}, {}, {}, {}, {}, {"payer": "fixture"}, "", "", None)
            self.assertEqual((status, body["charged"], body["refused"]), (403, False, decision["message"]))
            app.facilitator.return_value.settle.assert_not_called()
        self.assertEqual(row, cached)

    def test_evidence(self):
        outage = review.fixture_snapshot("violates", Seat(1, "infra").evaluate({}, []))
        found = review.fixture_snapshot("violates", Seat(2, "finding").evaluate({}, []))
        for row in (None, {}, {"state": "violates", "message": "Ethical violation"},
                    review.snapshot("violates", None), dict(outage, state="held"),
                    dict(outage, flags={"blocked": True}), dict(outage, seats=[{}]),
                    dict(outage, flags=dict(outage["flags"], incident="False")),
                    dict(outage, flags=dict(outage["flags"], uncertain=True)),
                    dict(found, seats=[outage["flags"]])):
            self.assertEqual(review.explain(row), "undetermined", row)
        # A253-Q3: even a contradictory aggregate must not hide an explicit dissent.
        for seats in itertools.permutations((found["flags"], outage["flags"])):
            self.assertEqual(review.explain(dict(outage, seats=list(seats))), "finding")

    @patch.dict(os.environ, {"COVENANT_SILENCE_IS_NOT_DISSENT": "0"})
    def test_missing_seat(self):
        # A lost record is different from an explicit no-answer flag. A
        # surviving finding is still evidence, a surviving clean vote alone
        # cannot tell us why the other seat blocked the request.
        for other in ("clean", "infra", "raised", "unsure", "unread", "finding"):
            for lost in (0, 1):
                pair = ("infra", other) if lost == 0 else (other, "infra")
                decision, call, _ = observe(pair)
                for missing in (None, {}, {"blocked": False}):
                    with self.subTest(pair=pair, lost=lost, missing=missing):
                        row = review.snapshot(decision["state"], call[-1])
                        row["seats"][lost] = missing
                        expected = "finding" if other == "finding" else "undetermined"
                        self.assertEqual(review.explain(row), expected)

    def test_panel_width(self):
        # The two reviewers and required self-report are distinct. A lost
        # element cannot reduce the required size, even before snapshotting.
        decision, call, _ = observe(("clean", "clean"))
        result = call[-1]
        row = review.snapshot(decision["state"], result)
        self.assertEqual(len(row["seats"]), 3)
        self.assertEqual(review.explain(row), "clean")
        for lost in range(len(row["seats"])):
            with self.subTest(lost=lost):
                partial = copy.deepcopy(row)
                partial["seats"].pop(lost)
                self.assertEqual(review.explain(partial), "undetermined")
                truncated = copy.deepcopy(result)
                truncated.component_results.pop(lost)
                self.assertEqual(review.explain(review.snapshot("clean", truncated)), "undetermined")
        without = dict(row)
        without.pop("seats")
        self.assertEqual(review.explain(without), "undetermined")
        replaced = copy.deepcopy(row)
        replaced["seats"][-1] = replaced["seats"][0]
        self.assertEqual(review.explain(replaced), "undetermined")
        self.assertEqual(review.explain(dict(row, seats=row["seats"] + row["seats"][:1])), "undetermined")
        result.component_results = None
        self.assertEqual(review.explain(review.snapshot("clean", result)), "undetermined")

    def test_plain_pairs_and_findings(self):
        plain = review.fixture_snapshot("clean", Seat(1, "clean").evaluate({}, []))
        clear = plain["flags"]
        dissent = review.fixture_snapshot("violates", Seat(2, "finding").evaluate({}, []))
        found = dissent["flags"]
        for width in (0, 1, 2, 3, 4):
            with self.subTest(width=width):
                row = dict(plain, seats=[clear] * width)
                self.assertEqual(review.explain(row), "clean" if width == 2 else "undetermined")
                if width:
                    for position in range(width):
                        seats = [clear] * width
                        seats[position] = found
                        self.assertEqual(review.explain(dict(row, seats=seats)), "finding")
        for state in (None, "", "invalid", [], "clean", "held"):
            with self.subTest(state=state):
                self.assertEqual(review.explain(dict(dissent, state=state)), "undetermined")
                self.assertEqual(review.explain(dict(dissent, state=state, seats=[found])), "finding")

    def test_method_count(self):
        # EA2-SUBTEST-COUNT-2026-12-20. Fail two subcases in the same method.
        class Fixture(unittest.TestCase):
            def test_ok(self):
                pass

            def test_bad(self):
                for i in range(2):
                    with self.subTest(i=i):
                        self.fail("planted")

        run = unittest.TextTestRunner(stream=io.StringIO(), resultclass=MethodCount)
        result = run.run(unittest.defaultTestLoader.loadTestsFromTestCase(Fixture))
        self.assertEqual((result.passed, result.testsRun, len(result.failures)), (1, 2, 2))
        self.assertFalse(result.wasSuccessful())

    def test_two_all_refused_checks(self):
        # Exercise both real checks, mocking storage and stopping before startup checks or binding.
        app = Mock()
        with (patch.dict(sys.modules, {"covenant_quiet": Mock()}), redirect_stdout(io.StringIO()),
              patch.object(earn, "design_verdict") as fresh, patch.object(earn, "design_states") as cached,
              patch.object(earn, "_append") as record, patch.object(earn, "grant", return_value=({}, "")),
              patch.object(earn, "startup_checks", return_value=(["fixture stop"], [])) as after_guard,
              patch.object(earn, "ThreadingHTTPServer", side_effect=AssertionError("server reached"))):
            for items in itertools.product(("clean", "held", "unreachable", "violates"), repeat=len(earn.OFFERS)):
                states = dict(zip(earn.OFFERS, items))
                stopped = all(k == "violates" for k in items)
                cached.return_value = states
                fresh.return_value = {k: dict(state=v, judge="", message="") for k, v in states.items()}
                fresh.return_value["all"] = {"state": "clean"}
                after_guard.reset_mock()
                record.reset_mock()
                earn.serve(app=app, block=False)
                self.assertEqual(after_guard.called, not stopped, states)
                if stopped:
                    with self.assertRaises(ValueError):
                        earn.allow_design("fixture")
                else:
                    earn.allow_design("fixture")
                self.assertEqual(record.called, not stopped, states)

    def test_integrity(self):
        found = review.fixture_snapshot("violates", Seat(1, "finding").evaluate({}, []))
        clear = review.fixture_snapshot("clean", Seat(2, "clean").evaluate({}, []))
        seats = [found["flags"], clear["flags"]]
        for order in itertools.permutations(seats):
            pair = dict(found, seats=list(order))
            cases = [dict(pair, state=state) for state in ("clean", "held", None)]
            cases += [pair, dict(pair, seats=[found["flags"]]), dict(clear, seats=list(order))]
            output = review.report(cases)
            self.assertEqual(output["counts"], {"finding": 6})
            self.assertEqual(output["outcome_counts"], {"undetermined": 5, "finding": 1})
            self.assertEqual(output["integrity_counts"], {"contradiction": 4, "consistent": 1, "undetermined": 1})
            evidence = output["integrity_in_input_order"]
            self.assertEqual([r["seat_findings"] for r in evidence], [1] * 6)
            for r in evidence[:3]:
                self.assertIn("state_conflict", r["issues"])
                self.assertEqual(r["outcome"], "undetermined")
            self.assertIn("panel_width", evidence[4]["issues"])
            self.assertIn("aggregate_conflict", evidence[5]["issues"])

    def test_repeated_reviewer(self):
        for pair in (("clean", "clean"), ("finding", "clean")):
            decision, call, _ = observe(pair)
            first, second, _ = call[-1].component_results
            first.judge_id = second.judge_id = "private-fixture-reviewer"
            row = review.snapshot(decision["state"], call[-1])
            output = review.report([row])
            self.assertNotIn(first.judge_id, json.dumps([row, output]))
            self.assertEqual(output["integrity_counts"], {"undetermined": 1})
            self.assertEqual(output["outcome_counts"], {"undetermined": 1})
            self.assertIn("duplicate_reviewer", output["integrity_in_input_order"][0]["issues"])
            self.assertEqual(output["reasons_in_input_order"], ["finding" if "finding" in pair else "undetermined"])

    def test_raw_capture_requires_panel(self):
        # No list, no header, or a renamed quorum must not be mistaken for
        # an intentional archive row or a standalone synthetic fixture.
        seat = core.JudgmentResult(False, "fixture", judge_id="local:0")
        _, full, _ = observe(("clean", "clean"))
        _, dissent, _ = observe(("clean", "finding"))
        for original in (seat, full[-1], dissent[-1]):
            for name in ("local:0", "renamed", "quorum(mismatch)", "unknown", "", None):
                with self.subTest(name=name, votes=original.component_results is not None):
                    captured = copy.deepcopy(original)
                    captured.judge_id = name
                    state = "violates" if original.violates else "clean"
                    row = review.snapshot(state, captured)
                    result = review.report([row])
                    self.assertEqual(result["outcome_counts"], {"undetermined": 1})
                    self.assertIn("quorum_identity", result["integrity_in_input_order"][0]["issues"])
                    self.assertEqual(result["counts"], {"finding" if original.violates else "undetermined": 1})
        for attr in ("component_results", "judge_id"):
            raw = vars(full[-1]).copy()
            raw.pop(attr)
            self.assertEqual(review.explain(review.snapshot("clean", SimpleNamespace(**raw))), "undetermined")
        self.assertEqual(review.explain(review.snapshot("clean", full[-1])), "clean")

    def test_fixture_is_explicit(self):
        # EA2-RAW-AS-FIXTURE-2026-12-20. The old single-seat test inputs above
        # and below are deliberate fixtures. The same shape is incomplete as
        # a raw Earn capture. The saved aggregate-only format is unchanged.
        for kind, state, expected in (("clean", "clean", "clean"), ("infra", "violates", "unavailable"),
                                      ("finding", "violates", "finding"), ("unread", "held", "not_judged")):
            seat = Seat(0, kind).evaluate({}, [])
            raw = review.snapshot(state, seat)
            self.assertEqual(review.explain(raw), "undetermined")
            self.assertNotIn(seat.judge_id, json.dumps(raw))
            fixture = review.fixture_snapshot(state, seat)
            self.assertEqual(fixture, {"state": state, "flags": raw["flags"]})
            self.assertEqual(review.explain(fixture), expected)
        _, call, _ = observe(("clean", "clean"))
        with self.assertRaises(ValueError):
            review.fixture_snapshot("clean", call[-1])

    def test_cli_integrity(self):
        found = review.fixture_snapshot("violates", Seat(1, "finding").evaluate({}, []))
        rows = [dict(found, state="clean", seats=[found["flags"]])]
        result = subprocess.run([sys.executable, "-B", str(ROOT / "tools" / "earn_gate_review.py")],
                                input=json.dumps({"rows": rows}), text=True, encoding="utf-8", capture_output=True, check=True)
        packet = json.loads(result.stdout)
        self.assertEqual(packet["integrity_counts"], {"contradiction": 1})
        self.assertEqual(packet["outcome_counts"], {"undetermined": 1})
        self.assertEqual(packet["counts"], {"finding": 1})
        self.assertEqual(set(packet["integrity_in_input_order"][0]["issues"]), {"state_conflict", "panel_width"})

    def test_cli(self):
        packet = {"rows": [{"state": "violates", "message": "private fixture"},
                           review.fixture_snapshot("violates", Seat(0, "infra").evaluate({}, []))]}
        command = [sys.executable, "-B", str(ROOT / "tools" / "earn_gate_review.py")]
        # EA2-REASON-ONLY-2026-12-20. Preserve the original exact comparison for the compatibility view.
        result = subprocess.run(command + ["--legacy"],
                                input=json.dumps(packet), text=True, encoding="utf-8", capture_output=True, check=True)
        self.assertEqual(json.loads(result.stdout), {"reasons_in_input_order": ["undetermined", "unavailable"],
                                                     "counts": {"undetermined": 1, "unavailable": 1}})
        self.assertEqual(result.stderr, "")
        extended = subprocess.run(command, input=json.dumps(packet), text=True, encoding="utf-8", capture_output=True, check=True)
        expected = dict(json.loads(result.stdout), integrity_counts={"undetermined": 1, "consistent": 1},
                        outcome_counts={"undetermined": 1, "unavailable": 1},
                        integrity_in_input_order=[
                            dict(status="undetermined", outcome="undetermined", issues=["invalid_aggregate"], seat_findings=0),
                            dict(status="consistent", outcome="unavailable", issues=[], seat_findings=0)])
        self.assertEqual(json.loads(extended.stdout), expected)
        self.assertEqual(extended.stderr, "")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Review)
    outcome = unittest.TextTestRunner(stream=sys.stdout, verbosity=2, resultclass=MethodCount).run(suite)
    print("EA2: %d/%d passed" % (outcome.passed, outcome.testsRun))
    sys.exit(0 if outcome.wasSuccessful() else 1)

#!/usr/bin/env python3
"""Offline gateway hold recovery checks with fictional challenges and the real policy reader."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
with patch.dict(os.environ, COVENANT_LEG_FILE=os.devnull):
    import covenant_gateway_attest as attest


PIN, OTHER = "9b" * 32, "e1" * 32
POOL = tuple("fictional-private-prompt-%d" % n for n in range(5))
ROUTE, MODEL = "synthetic-private-route", "synthetic-private-model"
FIRST = ("LEG", ROUTE, PIN, MODEL)
SECOND = ("SECOND", ROUTE + "-two", OTHER, MODEL)
REPLY, WRONG = "synthetic-private-reply", "synthetic-private-error-token"
ERROR = "synthetic-private-transport-message"
SINCE = "2025-02-03T04:05:06Z"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def tokens(token):
    return [[token, -0.125, [token, "synthetic-alternative", "synthetic-other"]]]


class Draw:
    """Put the desired challenges first whenever the caller draws them at random."""
    def __init__(self, preferred):
        self.preferred = [digest(p) for p in preferred]

    def sample(self, population, k):
        if not 0 <= k <= len(population):
            raise ValueError("sample larger than population")
        first = [p for p in dict.fromkeys(self.preferred) if p in population]
        return (first + [p for p in population if p not in first])[:k]


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.state = base / "state.json"
        self.fps = base / "references.json"
        policy = base / "policy.json"
        policy.write_text(json.dumps({"leg": {"remote_allowed": True, "approved_manifests": [PIN]},
                                      "limbs": {"SECOND": [OTHER]}}), encoding="utf8")
        records = {pin: {"target": target, "tol": 0.05,
                         "canaries": {digest(p): tokens(REPLY) for p in POOL}}
                   for target, _, pin, _ in [FIRST, SECOND]}
        self.fps.write_text(json.dumps({"pins": records}), encoding="utf8")
        self.tick = 1800000000
        self.calls = []
        self.plan = {}
        self.targets = [FIRST]
        for obj, name, value in [(attest.LEG, "POLICY_PATH", str(policy)),
                                 (attest.LEG, "ATTEST_STATE", str(self.state)),
                                 (attest, "targets", lambda: self.targets),
                                 (attest, "probe", self.probe)]:
            change = patch.object(obj, name, value)
            change.start()
            self.addCleanup(change.stop)

    def probe(self, url, pin, model, prompt, opener=None, **kwargs):
        self.calls.append((url, prompt))
        replies = self.plan.get((url, prompt), [])
        answer = replies.pop(0) if replies else "match"
        if answer == "unreachable":
            raise TimeoutError(ERROR)
        if answer == "not_named":
            return None
        return tokens(WRONG if answer == "mismatch" else REPLY)

    def check_round(self, preferred=POOL, pool=POOL, step=901):
        self.tick += step
        self.calls = []
        result = attest.check(now=self.tick, rng=Draw(preferred), pool=list(pool),
                              fp_path=str(self.fps), state_path=str(self.state))
        self.assertEqual(result, json.loads(self.state.read_bytes()))
        return result

    def hold(self, prompt=POOL[0]):
        self.plan[(ROUTE, prompt)] = ["mismatch"] * 3
        state = self.check_round(preferred=[prompt])
        self.assertEqual(state["results"]["LEG"]["status"], "mismatch")
        self.assertEqual(self.calls.count((ROUTE, prompt)), 3)
        self.assertFalse(attest.LEG.approved("leg", PIN))
        return state["holds"][PIN]["since"]

    def legacy(self):
        old = {"target": "LEG", "since": SINCE, "why": "previous mismatch"}
        self.state.write_text(json.dumps({"holds": {PIN: old}}), encoding="utf8")

    def test_clean_budget_and_cached_call(self):
        self.assertEqual((attest.PER_PASS, attest.CONFIRM, attest.MIN_INTERVAL_S), (2, 2, 900))
        initial = self.check_round()
        self.assertEqual(initial["results"]["LEG"]["status"], "ok")
        self.assertEqual(len(set(self.calls)), 2)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.check_round(step=899), initial)
        self.assertEqual(self.calls, [])

    def test_unrelated_good_draw_cannot_release(self):
        since = self.hold()
        self.plan[(ROUTE, POOL[0])] = ["mismatch"] * 3
        state = self.check_round(preferred=POOL[1:])
        self.assertIn(PIN, state["holds"])
        self.assertEqual(state["holds"][PIN]["since"], since)
        self.assertFalse(attest.LEG.approved("leg", PIN))

    def test_repaired_challenge_and_clean_companion_release(self):
        self.hold()
        state = self.check_round(preferred=POOL[1:])
        self.assertIn((ROUTE, POOL[0]), self.calls)
        self.assertEqual(len(set(self.calls)), 2)
        self.assertNotIn(PIN, state["holds"])
        self.assertTrue(attest.LEG.approved("leg", PIN))

    def test_missing_original_stays_held(self):
        since = self.hold()
        state = self.check_round(pool=POOL[1:])
        self.assertEqual(state["holds"][PIN]["since"], since)
        self.assertNotEqual(state["results"]["LEG"]["status"], "ok")
        self.assertFalse(attest.LEG.approved("leg", PIN))

    def test_pins_recover_independently(self):
        self.targets = [FIRST, SECOND]
        self.plan[(SECOND[1], POOL[0])] = ["mismatch"] * 3
        self.hold()
        self.assertFalse(attest.LEG.approved("limb", OTHER, "SECOND"))
        self.plan[(SECOND[1], POOL[0])] = ["mismatch"] * 3
        state = self.check_round(preferred=POOL[1:])
        self.assertEqual(set(state["holds"]), {OTHER})
        self.assertTrue(attest.LEG.approved("leg", PIN))
        self.assertFalse(attest.LEG.approved("limb", OTHER, "SECOND"))

    def test_other_target_cannot_clear_same_pin(self):
        since = self.hold()
        self.targets = [("OTHER", SECOND[1], PIN, MODEL)]
        state = self.check_round()
        self.assertEqual(state["holds"][PIN]["target"], "LEG")
        self.assertEqual(state["holds"][PIN]["since"], since)
        self.assertFalse(attest.LEG.approved("leg", PIN))

    def test_legacy_recovery_needs_complete_bounded_coverage(self):
        self.legacy()
        seen = set()
        for n in range(3):
            state = self.check_round()
            self.assertLessEqual(len(self.calls), 2)
            seen.update(prompt for _, prompt in self.calls)
            if n < 2:
                self.assertEqual(state["results"]["LEG"]["status"], "pending")
                self.assertEqual(state["holds"][PIN]["since"], SINCE)
                self.assertFalse(attest.LEG.approved("leg", PIN))
        self.assertEqual(seen, set(POOL))
        self.assertNotIn(PIN, state["holds"])
        self.assertTrue(attest.LEG.approved("leg", PIN))

    def test_legacy_coverage_cannot_shrink_to_available_prompts(self):
        self.legacy()
        for _ in range(3):
            state = self.check_round(pool=POOL[:-1])
            self.assertIn(PIN, state["holds"])
            self.assertFalse(attest.LEG.approved("leg", PIN))

    def test_next_challenge_also_has_to_recover(self):
        since = self.hold()
        self.plan[(ROUTE, POOL[1])] = ["mismatch"] * 3
        state = self.check_round(preferred=POOL[1:])
        self.assertEqual(self.calls.count((ROUTE, POOL[1])), 3)
        self.assertEqual(state["holds"][PIN]["since"], since)
        self.assertEqual(state["results"]["LEG"]["status"], "mismatch")
        # The second proven mismatch cannot be forgotten when its prompt is absent.
        self.check_round(pool=POOL[:1] + POOL[2:])
        self.assertFalse(attest.LEG.approved("leg", PIN))

    def test_unreadable_fingerprint_cannot_clear(self):
        since = self.hold()
        broken = self.fps.with_name("invalid.json")
        broken.write_text("{", encoding="utf8")
        self.fps = broken
        state = self.check_round()
        self.assertNotEqual(state["results"]["LEG"]["status"], "ok")
        self.assertEqual(state["holds"][PIN]["since"], since)
        self.assertFalse(self.calls)
        self.assertFalse(attest.LEG.approved("leg", PIN))

    def check_unavailable(self, missing):
        self.plan[(ROUTE, POOL[0])] = ["mismatch", missing, "mismatch"]
        state = self.check_round()
        res = state["results"]["LEG"]
        self.assertNotIn(PIN, state["holds"])
        self.assertIn(res["status"], ("unreachable", "not_named", "pending"))
        self.assertNotIn("matched", res["why"])
        self.assertEqual(res["attempts"][0]["outcomes"], ["mismatch", missing, "mismatch"])

    def test_timed_out_retry_is_not_a_match(self):
        self.check_unavailable("unreachable")

    def test_unnamed_retry_is_not_a_match(self):
        self.check_unavailable("not_named")

    def test_existing_hold_survives_partial_and_matched_retries(self):
        since = self.hold()
        for retry in ("match", "unreachable", "not_named"):
            self.plan[(ROUTE, POOL[0])] = ["mismatch", "mismatch", retry]
            state = self.check_round()
            self.assertEqual(state["holds"][PIN]["since"], since)
            self.assertFalse(attest.LEG.approved("leg", PIN))
            if retry == "match":
                self.assertEqual(state["results"]["LEG"]["status"], "unsteady")

    def test_changed_reference_needs_review(self):
        since = self.hold()
        new = json.loads(self.fps.read_bytes())
        # A changed row elsewhere in the reference must not inherit recovery credit.
        new["pins"][PIN]["canaries"][digest(POOL[-1])][0][1] -= 0.001
        self.fps = self.fps.with_name("revised.json")
        self.fps.write_text(json.dumps(new), encoding="utf8")
        state = self.check_round()
        self.assertEqual(state["holds"][PIN]["since"], since)
        self.assertEqual(state["results"]["LEG"]["status"], "no_fingerprint")
        self.assertFalse(self.calls)
        self.assertFalse(attest.LEG.approved("leg", PIN))

    def test_competing_sampler_cannot_probe_or_publish(self):
        from covenant_oslock import _os_lock, _os_unlock

        self.hold()
        before = self.state.read_bytes()
        with open(str(self.state) + ".lock", "a+b") as handle:
            _os_lock(handle)
            try:
                with self.assertRaises(OSError):
                    self.check_round()
                self.assertFalse(self.calls)
                self.assertEqual(self.state.read_bytes(), before)
                self.assertFalse(attest.LEG.approved("leg", PIN))
            finally:
                _os_unlock(handle)
        self.assertNotIn(PIN, self.check_round()["holds"])

    def test_redirected_default_like_highway_uses_only_its_own_files(self):
        from covenant_oslock import _os_lock, _os_unlock

        self.hold()
        before = self.state.read_bytes()
        other = self.state.with_name("isolated.json")
        # The highway suite redirects STATE while the permission reader keeps its own path.
        with open(str(self.state) + ".lock", "a+b") as handle, patch.object(attest, "STATE", str(other)):
            _os_lock(handle)
            try:
                state = attest.check(now=self.tick + 901, rng=Draw(POOL), pool=list(POOL),
                                     fp_path=str(self.fps))
            finally:
                _os_unlock(handle)
        self.assertEqual(state, json.loads(other.read_bytes()))
        self.assertTrue(Path(str(other) + ".lock").is_file())
        self.assertEqual(self.state.read_bytes(), before)
        self.assertFalse(attest.LEG.approved("leg", PIN))

    def test_transient_read_error_cannot_overwrite_hold(self):
        self.assert_read_error_preserves_hold()

    def test_state_read_failure_through_an_alias(self):
        # GATEWAY-READ-ALIAS-2026-12-18. A portable second spelling for the same real file.
        child = self.state.parent / "child"
        child.mkdir()
        self.state = child / ".." / self.state.name
        self.assertNotEqual(self.state, self.state.resolve())
        self.assert_read_error_preserves_hold()

    def assert_read_error_preserves_hold(self):
        self.hold()
        before = self.state.read_bytes()
        original = open
        target = self.state.resolve(strict=True)
        injected = []

        def unavailable(path, *args, **kwargs):
            if isinstance(path, (str, os.PathLike)) and Path(path).resolve() == target:
                injected.append(target)
                raise PermissionError("temporary reader failure")
            return original(path, *args, **kwargs)

        with patch.object(attest, "open", unavailable, create=True):
            with self.assertRaises(OSError):
                self.check_round()
        self.assertEqual(injected, [target])
        self.assertFalse(self.calls)
        self.assertEqual(self.state.read_bytes(), before)
        self.assertFalse(attest.LEG.approved("leg", PIN))

    def test_sync_failure_preserves_existing_hold(self):
        self.hold()
        before = self.state.read_bytes()
        with patch.object(attest.os, "fsync", side_effect=OSError("fictional sync failure")):
            with self.assertRaises(OSError):
                self.check_round()
        self.assertEqual(self.state.read_bytes(), before)
        self.assertFalse(attest.LEG.approved("leg", PIN))

    def test_windows_hold_read_overlaps_atomic_replace(self):
        self.hold()
        original = open
        attempts = []

        def overlapping(path, *args, **kwargs):
            if str(path) == str(self.state):
                attempts.append(path)
                if len(attempts) == 1:
                    raise PermissionError(13, "fictional sharing conflict")
            return original(path, *args, **kwargs)

        with patch.object(attest.LEG, "_WINDOWS_ATTEST_IO", True, create=True), \
                patch.object(attest.LEG, "open", overlapping, create=True):
            self.assertFalse(attest.LEG.approved("leg", PIN))
        self.assertEqual(len(attempts), 2)

    def test_windows_publish_overlaps_reader(self):
        self.hold()
        original = os.replace
        attempts = []

        def overlapping(src, dst):
            attempts.append((src, dst))
            if len(attempts) == 1:
                raise PermissionError(13, "fictional sharing conflict")
            return original(src, dst)

        with patch.object(attest.LEG, "_WINDOWS_ATTEST_IO", True, create=True), \
                patch.object(attest.os, "replace", overlapping):
            state = self.check_round()
        self.assertEqual(len(attempts), 2)
        self.assertEqual(attempts[0], attempts[1])
        self.assertNotIn(PIN, state["holds"])
        self.assertTrue(attest.LEG.approved("leg", PIN))

    def test_windows_persistent_conflict_is_bounded(self):
        self.hold()
        before = self.state.read_bytes()
        conflict = PermissionError(13, "fictional lasting conflict")
        with patch.object(attest.LEG, "_WINDOWS_ATTEST_IO", True, create=True), \
                patch.object(attest.os, "replace", side_effect=conflict) as publish:
            with self.assertRaises(PermissionError):
                self.check_round()
        self.assertEqual(publish.call_count, 6)
        self.assertEqual(before, self.state.read_bytes())
        self.assertFalse(attest.LEG.approved("leg", PIN))
        with patch.object(attest.LEG, "_WINDOWS_ATTEST_IO", True, create=True), \
                patch.object(attest.LEG, "open", side_effect=conflict, create=True) as reader:
            self.assertFalse(attest.LEG.attest_held(PIN))  # A475 G13 on persistent unreadability
        self.assertEqual(reader.call_count, 6)

    def test_publish_failure_preserves_existing_hold(self):
        self.hold()
        before = self.state.read_bytes()
        with patch.object(attest.os, "replace", side_effect=OSError("fictional publish failure")):
            with self.assertRaises(OSError):
                self.check_round()
        self.assertEqual(self.state.read_bytes(), before)
        self.assertFalse(attest.LEG.approved("leg", PIN))
        self.assertNotIn(PIN, self.check_round()["holds"])

    def test_first_mismatch_survives_later_results_until_recovery(self):
        since = self.hold()
        first = json.loads(self.state.read_bytes())["results"]["LEG"]["attempts"][0]
        self.plan[(ROUTE, POOL[0])] = ["unreachable"]
        pending = self.check_round()
        self.assertEqual(pending["results"]["LEG"]["status"], "unreachable")
        for state in (pending, self.confirm_again()):
            reason = state["holds"][PIN]["recovery"]["LEG"]["first_mismatch"]
            self.assertEqual(reason, {"at": since, "attempt": first})
        self.assertNotIn(PIN, self.check_round()["holds"])

    def confirm_again(self):
        self.plan[(ROUTE, POOL[0])] = ["mismatch"] * 3
        state = self.check_round()
        self.assertEqual(state["results"]["LEG"]["status"], "mismatch")
        return state

    def test_cli_retains_public_fields_and_keeps_challenge_trace_local(self):
        self.hold()
        state = json.loads(self.state.read_bytes())
        diagnostic = state["results"]["LEG"]["attempts"][0]["challenge"]
        public = attest.public_summary(state)
        self.assertEqual(public["at"], state["at"])
        self.assertEqual(public["results"]["LEG"], {k: state["results"]["LEG"][k]
                                                    for k in ("pin", "status", "why")})
        self.assertEqual(public["holds"][PIN], {k: state["holds"][PIN][k]
                                                for k in ("target", "since", "why")})
        self.assertNotIn(diagnostic, json.dumps(public))
        self.assertEqual(state, json.loads(self.state.read_bytes()))

    def test_private_evidence_and_stable_challenge(self):
        self.hold()
        before = self.state.read_text(encoding="utf8")
        first = json.loads(before)["results"]["LEG"]["attempts"][0]
        self.assertTrue(first["challenge"])
        self.assertEqual(first["outcomes"], ["mismatch"] * 3)
        self.assertEqual(len(first["reasons"]), 3)
        self.plan[(ROUTE, POOL[0])] = ["unreachable"]
        state = self.check_round(preferred=POOL[1:], pool=POOL[::-1])
        self.assertIn(PIN, state["holds"])
        attempts = state["results"]["LEG"]["attempts"]
        self.assertIn(first["challenge"], [row["challenge"] for row in attempts])
        redacted = before + self.state.read_text(encoding="utf8")
        for secret in [*POOL, *map(digest, POOL), REPLY, WRONG, "synthetic-alternative", ROUTE, MODEL, ERROR]:
            self.assertNotIn(secret, redacted)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Recovery)
    results = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    total = results.testsRun
    failures = len(results.errors) + len(results.failures)
    print("Gateway recovery: %d/%d passed" % (max(0, total - failures), total))
    sys.exit(0 if total and results.wasSuccessful() else 1)

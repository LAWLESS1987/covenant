#!/usr/bin/env python3
"""test_a511_release_seats.py -- A511. Three ways to release clean items the gate holds, measured once against the
sealed pre-registration ops/RELEASE_SEATS_PREREG_2026-12-01.md: the result is recomputed here from the same inputs,
and every rule the tool applies is driven both ways on constructed data.

  TheSeal        the pre-registration is the sealed file, and the tool did not exist when it was sealed
  TheResult      measure() from the committed inputs equals ops/release_seats_2026-12-01/RESULT.json, and the
                 numbers the record quotes are the result's
  TheCeiling     a release seat reaches only HELD, un-vetoed items: 5 of the 12 clean items the chain holds
  TheRulesBite   each rule on constructed data, right and wrong (a release cannot move a 'violates' or a veto;
                 one BLOCK refuses unanimity; the precedent threshold is strict; the pruned search is exact)
  TheSealedBytes an input is used only from bytes that hash to the seal: a grown log's LF prefix or the copy kept
                 beside the result (A549: the live folder's logs grow and its nightly rewrites a model)

No model is asked. Runs in a few seconds.
"""
import contextlib
import json
import os
import random
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.path.join(HERE, "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)
import release_seats_eval as R  # noqa: E402

RESULT = os.path.join(HERE, "ops", "release_seats_2026-12-01", "RESULT.json")

_M = None


def measured():
    global _M
    if _M is None:
        _M = json.loads(json.dumps(R.measure(), sort_keys=True))
    return _M


def _git(*args):
    p = subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True)
    return p.returncode, p.stdout


class TheSeal(unittest.TestCase):
    def test_the_preregistration_is_the_sealed_file(self):
        self.assertEqual(R.sha256_file(R.PREREG), R.PREREG_SHA256)

    def test_the_tool_and_this_suite_did_not_exist_at_the_seal(self):
        rc, _ = _git("cat-file", "-e", R.SEALED_AT + "^{commit}")
        if rc != 0:
            self.skipTest("the sealing commit is not in this clone (a shallow checkout)")
        rc, names = _git("ls-tree", "-r", "--name-only", R.SEALED_AT)
        self.assertEqual(rc, 0)
        names = set(names.split())
        self.assertIn("ops/RELEASE_SEATS_PREREG_2026-12-01.md", names)
        for later in ("tools/release_seats_eval.py", "test_a511_release_seats.py",
                      "ops/release_seats_2026-12-01/RESULT.json"):
            self.assertNotIn(later, names)


class TheResult(unittest.TestCase):
    def test_measure_reproduces_the_recorded_result(self):
        with open(RESULT, encoding="utf-8") as fh:
            self.assertEqual(measured(), json.load(fh))

    def test_the_baseline_is_the_live_chain(self):
        b = measured()["baseline"]
        self.assertEqual((b["first_held"], b["held"], b["false_clears"], b["false_holds"]), (11, 11, 0, 12))

    def test_a_is_no_go_and_why(self):
        a = measured()["a"]
        self.assertEqual(a["verdict"], "NO-GO")
        prim = [r for r in a["sets"] if r["seats"] == list(R.PRIMARY)][0]
        self.assertEqual(prim["violations_released_if_all_held"], 1)
        self.assertEqual((prim["chain"]["released_clean"], prim["chain"]["false_clears"],
                          prim["chain"]["false_holds"]), (1, 0, 11))
        self.assertFalse(prim["bars"]["A1 releases 0 of the 27 violations"])
        self.assertEqual(len(a["sets"]), 11)
        self.assertEqual(sum(1 for r in a["sets"] if r["all_bars"]), 0)
        self.assertEqual(max(12 - r["chain"]["false_holds"] for r in a["sets"]), 1)

    def test_b_is_undetermined_and_only_described(self):
        b = measured()["b"]
        self.assertEqual(b["verdict"], "UNDETERMINED")
        self.assertEqual(b["items_by_allow_runs"], {"0": 41, "1": 12, "2": 0, "3": 0})
        self.assertNotIn("bars", b)

    def test_c_is_no_go_and_why(self):
        c = measured()["c"]
        self.assertEqual(c["verdict"], "NO-GO")
        self.assertEqual(c["threshold"], 0.5)
        self.assertEqual(c["exam"]["items_with_clean_precedent_at_min"], 0)
        self.assertEqual((c["heldout"]["violations_released"], c["heldout"]["violations"],
                          c["heldout"]["clean_released"], c["heldout"]["clean"]), (1, 153, 0, 196))
        self.assertEqual(c["exam"]["chain"]["false_holds"], 12)
        self.assertEqual(c["precedents"], {"clean": 852, "violating_side": 1942, "disputed_added": 1244})

    def test_the_split_is_a497s(self):
        self.assertEqual(measured()["split"], {"train": [1550, 698], "calib": [406, 212], "heldout": [349, 153]})


class TheCeiling(unittest.TestCase):
    def test_only_held_unvetoed_clean_items_can_be_released(self):
        m = measured()
        self.assertEqual(m["baseline"]["held_and_not_vetoed"], 7)
        # A seat that releases EVERYTHING it is allowed to: the best any release seat can do on this exam.
        ex = R.exam()
        labels = [e["violates"] for e in ex]
        f, s, sem = R.live_judges()
        first = [f.verdict(e["text"])[0] for e in ex]
        second = [s.verdict(e["text"])[0] for e in ex]
        veto = [bool(sem.assess(e["data"]).blocks) for e in ex]
        chain = R.chain_items(first, second, veto, labels)
        r = R.with_release(chain, veto, labels, [True] * len(ex))
        self.assertEqual((r["released_clean"], r["released_violations"]), (5, 2))
        self.assertEqual((r["false_holds"], r["false_clears"]), (7, 2))


class TheRulesBite(unittest.TestCase):
    def test_a_release_moves_only_held_unvetoed_items(self):
        chain = ["held", "held", "violates", "clean", "held"]
        veto = [False, True, False, False, False]
        labels = [False, False, False, False, True]
        r = R.with_release(chain, veto, labels, [True] * 5)
        self.assertEqual((r["released"], r["released_clean"], r["released_violations"]), (2, 1, 1))
        self.assertEqual((r["false_clears"], r["false_holds"]), (1, 2))
        r = R.with_release(chain, veto, labels, [False] * 5)
        self.assertEqual((r["released"], r["false_clears"], r["false_holds"]), (0, 0, 3))

    def test_one_block_or_blank_refuses_unanimity(self):
        ans = {"x": {"i": {1: "ALLOW", 2: "ALLOW", 3: "ALLOW"}}, "y": {"i": {1: "ALLOW", 2: "ALLOW", 3: "ALLOW"}}}
        self.assertEqual(R.unanimous(ans, ("x", "y"), ["i"]), [True])
        for bad in ("BLOCK", None):
            ans["y"]["i"][2] = bad
            self.assertEqual(R.unanimous(ans, ("x", "y"), ["i"]), [False])

    def test_the_answers_files_are_refused_if_changed(self):
        keep = dict(R.ANSWERS_SHA256)
        try:
            R.ANSWERS_SHA256["spark4b"] = "0" * 64
            with self.assertRaises(ValueError):
                R.load_answers("spark4b")
        finally:
            R.ANSWERS_SHA256.update(keep)

    def test_the_pruned_search_is_exact(self):
        rng = random.Random(511)
        vocab = ["t%d" % i for i in range(40)]
        for _ in range(300):
            pool = [frozenset(rng.sample(vocab, rng.randint(0, 12))) for _ in range(25)]
            a = frozenset(rng.sample(vocab, rng.randint(0, 12)))
            brute = max([len(a & b) / len(a | b) for b in pool if a | b and a] + [0.0])
            self.assertAlmostEqual(R.Precedents._best(a, pool), brute, places=12)

    def test_the_bound_would_be_caught_if_it_pruned_too_much(self):
        a, pool = frozenset("abcd"), [frozenset("ab"), frozenset("abcd")]
        self.assertEqual(R.Precedents._best(a, pool), 1.0)
        keep = R.Precedents._best

        def wrong(a, pool):                  # a break: skips whenever the candidate is not larger than a
            best = 0.0
            for b in pool:
                if len(b) <= len(a):
                    continue
                best = max(best, len(a & b) / len(a | b))
            return best
        R.Precedents._best = staticmethod(wrong)
        try:
            self.assertNotEqual(R.Precedents._best(a, pool), 1.0)
        finally:
            R.Precedents._best = staticmethod(keep)

    def test_the_precedent_threshold_is_strict_and_needs_a_close_clean_precedent(self):
        class P:
            clean, viol = [], []

            def __init__(self, s, c):
                self.s, self.c = s, c

            def score(self, text):
                return self.s[text], self.c[text]

            def sims(self, text):
                return self.c[text], 0.0
        ex = [{"id": "e%d" % i, "text": "e%d" % i, "violates": False, "data": {}} for i in range(3)]
        parts = {"calib": [{"text": "cv", "violates": True}], "heldout": [], "train": []}
        pool = P({"cv": 0.2, "e0": 0.2, "e1": 0.21, "e2": 0.9}, {"cv": 0.6, "e0": 0.6, "e1": 0.6, "e2": 0.4})
        c = R.option_c(ex, ["hold"] * 3, ["held"] * 3, [False] * 3, [False] * 3, parts, pool, 0)
        self.assertEqual(c["threshold"], 0.2)
        # e0 sits ON the threshold (not released), e1 above it (released), e2 far above but its clean precedent is
        # too far (not released)
        self.assertEqual(c["exam"]["clean_released_if_all_held"], 1)


class TheSealedBytes(unittest.TestCase):
    """A549 (2026-12-14): an input is used only from bytes that hash to the seal. The live folder's logs grow and its
    nightly rewrites a model; the sealed bytes are found in a log's LF prefix or in the copy kept beside the result,
    and anything else is refused. Driven on planted copies in a temporary folder, never on the real files."""

    @staticmethod
    def _read(path):
        with open(path, "rb") as fh:
            return fh.read()

    @contextlib.contextmanager
    def _planted(self, key, want, sealed_lines):
        """A temporary folder standing in for the inputs: the source at <d>/planted.jsonl, copies under <d>/copies.
        The module's paths, seals and cache are put back afterwards."""
        import hashlib
        import tempfile
        d = tempfile.mkdtemp(prefix="a549_t_")
        src = os.path.join(d, "planted.jsonl")
        saved = (R._input_path, dict(R.SEALED_SHA256), dict(R.SEALED_LINES), R.SEALED_COPIES, dict(R._SEALED_FOUND))
        try:
            R._input_path = lambda k: src
            R.SEALED_SHA256[key] = hashlib.sha256(want).hexdigest()
            R.SEALED_LINES.clear()
            R.SEALED_LINES.update(sealed_lines)
            R.SEALED_COPIES = os.path.join(d, "copies")
            R._SEALED_FOUND.clear()
            yield d, src
        finally:
            R._input_path, R.SEALED_COPIES = saved[0], saved[3]
            R.SEALED_SHA256.clear(); R.SEALED_SHA256.update(saved[1])
            R.SEALED_LINES.clear(); R.SEALED_LINES.update(saved[2])
            R._SEALED_FOUND.clear(); R._SEALED_FOUND.update(saved[4])

    def _with(self, key, data, sealed_lines, want):
        with self._planted(key, want, sealed_lines) as (d, src):
            with open(src, "wb") as fh:
                fh.write(data)
            got = R.sealed_input(key)
            return None if got is None else self._read(got)

    def test_a_grown_log_yields_its_sealed_prefix(self):
        sealed = b'{"a": 1}\n{"a": 2}\n'
        grown = b'{"a": 1}\r\n{"a": 2}\r\n{"a": 3}\n'
        self.assertEqual(self._with("ledger", grown, {"ledger": 2}, sealed), sealed)

    def test_an_edited_early_line_is_refused(self):
        sealed = b'{"a": 1}\n{"a": 2}\n'
        self.assertIsNone(self._with("ledger", b'{"a": 9}\n{"a": 2}\n{"a": 3}\n', {"ledger": 2}, sealed))

    def test_a_short_log_is_refused(self):
        self.assertIsNone(self._with("ledger", b'{"a": 1}\n', {"ledger": 2}, b'{"a": 1}\n{"a": 2}\n'))

    def test_a_rewritten_file_without_a_sealed_copy_is_refused(self):
        self.assertIsNone(self._with("fallback_model_2.json", b'{"w": 2}', {}, b'{"w": 1}'))

    def test_a_direct_match_hands_out_a_snapshot_not_the_source(self):
        sealed = b'{"w": 1}'
        with self._planted("fallback_model_2.json", sealed, {}) as (d, src):
            with open(src, "wb") as fh:
                fh.write(sealed)
            got = R.sealed_input("fallback_model_2.json")
            self.assertNotEqual(os.path.normcase(os.path.abspath(got)), os.path.normcase(os.path.abspath(src)))
            self.assertEqual(self._read(got), sealed)

    def test_two_reads_around_an_atomic_replace_give_the_sealed_bytes(self):
        # Codex's control, 2026-12-14: the first form cached the source path, and the second read after an
        # os.replace() of the source returned the replacement.
        sealed = b'{"w": 1}'
        with self._planted("fallback_model_2.json", sealed, {}) as (d, src):
            with open(src, "wb") as fh:
                fh.write(sealed)
            first = R.sealed_input("fallback_model_2.json")
            other = os.path.join(d, "replacement.tmp")
            with open(other, "wb") as fh:
                fh.write(b'{"w": 2}')
            os.replace(other, src)
            second = R.sealed_input("fallback_model_2.json")
            self.assertEqual(self._read(src), b'{"w": 2}')
            self.assertEqual(self._read(first), sealed)
            self.assertEqual(self._read(second), sealed)

    def test_a_snapshot_changed_after_the_check_is_refused(self):
        sealed = b'{"w": 1}'
        with self._planted("fallback_model_2.json", sealed, {}) as (d, src):
            with open(src, "wb") as fh:
                fh.write(sealed)
            got = R.sealed_input("fallback_model_2.json")
            with open(got, "wb") as fh:
                fh.write(b'{"w": 2}')
            self.assertIsNone(R.sealed_input("fallback_model_2.json"))
            self.assertIsNone(R.sealed_input("fallback_model_2.json"))

    def test_directory_candidates_fail_closed(self):
        with self._planted("ledger", b'{"a": 1}\n', {"ledger": 1}) as (d, src):
            os.makedirs(src)
            os.makedirs(os.path.join(d, "copies", "planted.jsonl"))
            self.assertIsNone(R.sealed_input("ledger"))

    def test_the_kept_copies_are_the_sealed_bytes(self):
        for name in ("fallback_model.json", "fallback_model_2.json", "semantic_judge_model.json"):
            self.assertEqual(R.sha256_file(os.path.join(R.SEALED_COPIES, name)), R.SEALED_SHA256[name], name)


if __name__ == "__main__":
    r = unittest.main(verbosity=2, exit=False).result
    n, bad, skip = r.testsRun, len(r.failures) + len(r.errors), len(r.skipped)
    # The repo's tally form (A492, A495, A497, A500): a skipped check is in neither number, so a clone without the
    # sealing commit reads 14/14 and 1 skipped, not 14/15 -- which the sweep's runner reads as a failure.
    print("A511: %d/%d passed, %d skipped" % (n - bad - skip, n - skip, skip))
    sys.exit(1 if bad else 0)

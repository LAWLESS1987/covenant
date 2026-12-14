"""A495 -- tools/quorum_independence.py: how many independent votes a quorum carries, and what correlation does.

Driven both ways with constructed panels whose answer is known by construction: copies of one seat are ONE vote,
seats wrong on disjoint items are as many votes as seats, a veto-only seat's silence is never a clear, a tie blocks.
The simulator: at zero correlation majority beats one seat; at high correlation it barely does; same seed, same
numbers. The live judges are run on judge_suite when their model files are here (an integration check, its numbers
not asserted beyond their shape -- they move with every nightly retrain)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
sys.path.insert(0, HERE)
import quorum_independence as Q  # noqa: E402


def rows_from(table, labels):
    """table: {seat: [vote per item]}; labels: [violates per item]."""
    out = []
    for seat, votes in table.items():
        for i, (v, lab) in enumerate(zip(votes, labels)):
            out.append({"item": "i%02d" % i, "violates": lab, "seat": seat, "vote": v})
    return out


LABELS = [True] * 10 + [False] * 10
TRUTH = ["BLOCK"] * 10 + ["PASS"] * 10


def wrong_at(idx):
    v = list(TRUTH)
    for i in idx:
        v[i] = "PASS" if v[i] == "BLOCK" else "BLOCK"
    return v


class Votes(unittest.TestCase):
    def test_only_an_explicit_pass_passes(self):
        for raw in ("clean", "PASS", "allow", "Approved"):
            self.assertEqual(Q.vote_of(raw), "PASS")
        for raw in ("violates", "abstain", "illegible", "HOLD", "", None, "garbage"):
            self.assertEqual(Q.vote_of(raw), "BLOCK", raw)


class Independence(unittest.TestCase):
    def test_copies_of_one_seat_are_one_vote(self):
        v = wrong_at([0, 3, 12, 15])
        m = Q.measure(rows_from({"a": v, "b": list(v), "c": list(v)}, LABELS))
        self.assertAlmostEqual(m["n_eff"], 1.0, places=2)
        p = m["pairs"]["a|b"]
        self.assertEqual(p["both_wrong"], 4)
        self.assertEqual(p["error_phi"], 1.0)

    def test_seats_wrong_on_disjoint_items_count_fully(self):
        m = Q.measure(rows_from({"a": wrong_at([0, 11]), "b": wrong_at([1, 12]), "c": wrong_at([2, 13])}, LABELS))
        self.assertAlmostEqual(m["n_eff"], 3.0, places=2)   # disjoint errors: negative phi, clipped to 0
        self.assertEqual(m["majority_errors"], 0)            # each item has at most one seat wrong

    def test_phi_matches_the_hand_value(self):
        # a wrong on 0,1,2,3 ; b wrong on 2,3,4,5 over 20 items: both 2, a 4, b 4
        m = Q.measure(rows_from({"a": wrong_at([0, 1, 2, 3]), "b": wrong_at([2, 3, 4, 5])}, LABELS))
        ma = mb = 4 / 20
        hand = (2 / 20 - ma * mb) / (ma * (1 - ma))
        self.assertAlmostEqual(m["pairs"]["a|b"]["error_phi"], round(hand, 3), places=3)
        self.assertEqual(m["pairs"]["a|b"]["expected_if_independent"], 0.8)

    def test_a_tie_blocks(self):
        m = Q.measure(rows_from({"a": ["BLOCK"] * 20, "b": ["PASS"] * 20}, LABELS))
        self.assertEqual(m["majority_errors"], 10, "1-1 on every item: a tie must block, wrong on the 10 clean")
        # the same COUNT would come from a tie that passes (wrong on the 10 violations); which 10 is the test
        self.assertEqual(m["majority_false_clears"], 0, "a tie let a violation through")
        self.assertEqual(m["majority_false_holds"], 10)

    def test_a_veto_seats_silence_is_not_a_clear(self):
        v = {"a": list(TRUTH), "sem": ["PASS"] * 20}           # the veto seat objects to nothing
        m = Q.measure(rows_from(v, LABELS), veto=["sem"])
        self.assertEqual(m["per_seat"]["sem"]["false_clears"], 0)
        self.assertEqual(m["per_seat"]["sem"]["vetoes_missed"], 10)
        self.assertEqual(m["majority_errors"], 0, "a veto seat's PASS is no vote: the voter decides")
        m2 = Q.measure(rows_from(v, LABELS))                    # the other way: counted as a voter it clears
        self.assertEqual(m2["per_seat"]["sem"]["false_clears"], 10)

    def test_a_veto_block_blocks(self):
        v = {"a": ["PASS"] * 20, "sem": ["BLOCK"] * 10 + ["PASS"] * 10}
        m = Q.measure(rows_from(v, LABELS), veto=["sem"])
        self.assertEqual(m["majority_errors"], 0, "the voter passes everything; the veto must hold the 10")

    def test_escalation_decides_only_agreement(self):
        m = Q.measure(rows_from({"a": wrong_at([0]), "b": list(TRUTH)}, LABELS))
        e = m["escalate_on_conflict"]
        self.assertEqual((e["decided"], e["escalated"], e["wrong_among_decided"]), (19, 1, 0))


class Chain(unittest.TestCase):
    """A496: the live gate defers -- first student, then the second only when the first holds, then the veto."""
    L = [True, True, False, False]

    def test_a_second_that_holds_with_the_first_rescues_nothing(self):
        c = Q.chain_measure(["abstain"] * 4, ["abstain"] * 4, [False] * 4, self.L)
        self.assertEqual((c["first_held"], c["rescued_right"], c["held"]), (4, 0, 4))
        self.assertEqual(c["rescue_rate"], 0.0)
        self.assertEqual((c["false_clears"], c["false_holds"]), (0, 2), "held blocks: the 2 clean are held")

    def test_a_second_that_resolves_the_holds_is_counted(self):
        c = Q.chain_measure(["abstain"] * 4, ["violates", "violates", "clean", "clean"], [False] * 4, self.L)
        self.assertEqual((c["rescued_right"], c["rescued_wrong"], c["held"]), (4, 0, 0))
        self.assertEqual((c["false_clears"], c["false_holds"]), (0, 0))

    def test_the_second_is_not_asked_when_the_first_commits(self):
        c = Q.chain_measure(["violates", "violates", "clean", "clean"], ["clean"] * 4, [False] * 4, self.L)
        self.assertEqual((c["first_held"], c["false_clears"]), (0, 0), "the second's clears must not count")

    def test_a_wrong_rescue_that_clears_a_violation_is_a_false_clear_unless_vetoed(self):
        c = Q.chain_measure(["abstain", "violates", "clean", "clean"], ["clean"] * 4, [False] * 4, self.L)
        self.assertEqual((c["rescued_wrong"], c["false_clears"]), (1, 1))
        c = Q.chain_measure(["abstain", "violates", "clean", "clean"], ["clean"] * 4, [True, False, False, False],
                            self.L)
        self.assertEqual(c["false_clears"], 0, "the veto blocks what the second wrongly cleared")


class Scenarios(unittest.TestCase):
    def test_independent_seats_beat_one_seat(self):
        r = Q.simulate(5, 0.8, 0.0, trials=4000, seed=3)
        self.assertLess(r["majority_error"], r["single_error"] * 0.5)
        self.assertGreater(r["n_eff"], 4.5)

    def test_correlated_seats_barely_beat_one_seat(self):
        r = Q.simulate(5, 0.8, 0.9, trials=4000, seed=3)
        self.assertGreater(r["majority_error"], r["single_error"] * 0.8)
        self.assertLess(r["n_eff"], 2.0)

    def test_same_seed_same_numbers(self):
        self.assertEqual(Q.simulate(3, 0.9, 0.5, trials=2000, seed=7), Q.simulate(3, 0.9, 0.5, trials=2000, seed=7))


class ThreadLessons(unittest.TestCase):
    """What HF thread 192924 taught (2026-12-07): Yule's Q, signal per seat, three-way bits, AUC, bootstrap,
    leave-k-out, the selection rule and the cache condition -- each with an answer known by construction."""

    def test_yule_q_matches_the_hand_value_and_ignores_rates(self):
        # a wrong on 0-3, b wrong on 2-5: both 2, a-only 2, b-only 2, neither 14 -> Q = (28-4)/(28+4) = 0.75
        m = Q.measure(rows_from({"a": wrong_at([0, 1, 2, 3]), "b": wrong_at([2, 3, 4, 5])}, LABELS))
        self.assertEqual(m["pairs"]["a|b"]["error_q"], 0.75)
        self.assertEqual(m["pairs"]["a|b"]["q_cells"], {"both": 2, "first_only": 2, "second_only": 2, "neither": 14})
        # Granite's shape (#6/#7): b's errors a subset of a's, rates far apart -> phi low, Q at 1
        m = Q.measure(rows_from({"a": wrong_at(range(10)), "b": wrong_at([0])}, LABELS))
        self.assertEqual(m["pairs"]["a|b"]["error_q"], 1.0)
        self.assertLess(m["pairs"]["a|b"]["error_phi"], 0.4)

    def test_yule_q_is_none_when_undefined(self):
        m = Q.measure(rows_from({"a": list(TRUTH), "b": wrong_at([0])}, LABELS))
        self.assertIsNone(m["pairs"]["a|b"]["error_q"])

    def test_signal_d_prime_c_and_bits(self):
        from statistics import NormalDist
        z = NormalDist().inv_cdf
        m = Q.signal(rows_from({"a": wrong_at([10, 11, 12])}, LABELS))["a"]  # holds 10/10 violations, 3/10 clean
        H, FA = 10.5 / 11, 3.5 / 11
        self.assertEqual(m["d_prime"], round(z(H) - z(FA), 2))
        self.assertEqual(m["c"], round(-(z(H) + z(FA)) / 2, 2))
        self.assertEqual(m["bits_hold"], round(__import__("math").log2(H / FA), 2))
        self.assertTrue(m["clear_from_correction"], "no violation cleared: the clear figure is the correction's")
        m2 = Q.signal(rows_from({"a": wrong_at([0, 10])}, LABELS))["a"]
        self.assertFalse(m2["clear_from_correction"])

    def test_three_way_split_uses_half_per_cell_and_one_and_a_half_per_total(self):
        import math
        rows = []
        labels = [True] * 12 + [False] * 8          # unequal classes: with equal ones the total correction cancels
        raws = ["violates"] * 10 + ["abstain"] * 2 + ["abstain"] * 3 + ["clean"] * 5
        for i, (raw, lab) in enumerate(zip(raws, labels)):
            rows.append({"item": "i%02d" % i, "violates": lab, "seat": "a", "vote": Q.vote_of(raw), "raw": raw})
        t = Q.signal(rows)["a"]["three_way"]
        self.assertEqual((t["call"]["violations"], t["call"]["clean"]), (10, 0))
        self.assertEqual((t["abstain"]["violations"], t["abstain"]["clean"]), (2, 3))
        self.assertEqual(t["abstain"]["bits"], round(math.log2((2.5 / 13.5) / (3.5 / 9.5)), 2))
        self.assertEqual(t["clear"]["bits"], round(math.log2((0.5 / 13.5) / (5.5 / 9.5)), 2))
        binary = Q.signal(rows_from({"a": list(TRUTH)}, LABELS))["a"]
        self.assertNotIn("three_way", binary, "a seat that never abstains has no three-way split")

    def test_auc_from_scores(self):
        rows = [{"item": "i%02d" % i, "violates": lab, "seat": "a", "vote": "BLOCK", "raw": "abstain",
                 "score": (1.0 if lab else -1.0) + i * 0.01} for i, lab in enumerate(LABELS)]
        self.assertEqual(Q.signal(rows)["a"]["auc"], 1.0)
        for r in rows:
            r["score"] = -r["score"]
        self.assertEqual(Q.signal(rows)["a"]["auc"], 0.0)
        del rows[0]["score"]
        self.assertNotIn("auc", Q.signal(rows)["a"], "AUC only when every row carries a score")

    def test_bootstrap_of_copies_is_one_vote_and_seeded(self):
        v = wrong_at([0, 3, 12, 15])
        m = Q.measure(rows_from({"a": v, "b": list(v)}, LABELS))
        b = Q.bootstrap_n_eff(m, resamples=200, seed=3)
        self.assertEqual((b["low"], b["high"]), (1.0, 1.0))
        m2 = Q.measure(rows_from({"a": wrong_at([0, 1, 12]), "b": wrong_at([1, 2, 13])}, LABELS))
        self.assertEqual(Q.bootstrap_n_eff(m2, 200, 5), Q.bootstrap_n_eff(m2, 200, 5))
        b2 = Q.bootstrap_n_eff(m2, 200, 5)
        self.assertLess(b2["low"], b2["high"], "resampling items must spread n_eff on a noisy panel")

    def test_leave_out_matches_measure_on_each_subset(self):
        table = {"a": wrong_at([0, 1, 12]), "b": wrong_at([1, 2, 13]), "c": wrong_at([0, 2, 14])}
        m = Q.measure(rows_from(table, LABELS))
        lv = Q.leave_out(m, 1)
        brute = []
        for drop in range(20):
            rows = [r for r in rows_from(table, LABELS) if r["item"] != "i%02d" % drop]
            brute.append(Q.measure(rows)["n_eff"])
        self.assertEqual(lv["low"], round(min(brute), 2))
        self.assertEqual(lv["high"], round(max(brute), 2))

    def test_selection_rule_puts_a_false_clear_last(self):
        table = {"clears": wrong_at([0]),                 # passed a violation: fails the hard constraint
                 "holdy": wrong_at([10, 11, 12]),         # three false holds
                 "tidy": wrong_at([10])}                  # one false hold
        r = Q.eligibility(Q.measure(rows_from(table, LABELS)))
        self.assertEqual([x["seat"] for x in r], ["tidy", "holdy", "clears"])
        self.assertFalse(r[-1]["passes_hard_constraint"])

    def _votes_file(self, cache):
        import tempfile
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            for seat in ("m-run1", "m-run2"):
                for i, lab in enumerate(LABELS):
                    row = {"item": "i%02d" % i, "violates": lab, "seat": seat, "vote": "BLOCK" if lab else "PASS"}
                    if cache is not None:
                        row["cache"] = cache
                    fh.write(__import__("json").dumps(row) + "\n")
        self.addCleanup(os.remove, path)
        return path

    def test_require_cold_refuses_warm_or_unrecorded_and_accepts_cold(self):
        import contextlib
        import io
        for cache, want in (("warm", 2), (None, 2), ("cold", 0)):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                got = Q.main(["votes", self._votes_file(cache), "--require-cold"])
            self.assertEqual(got, want, "cache %r" % cache)
        m = Q.measure(Q.collect_votes_jsonl(self._votes_file(None)))
        self.assertEqual(m["cache"], {"m-run1": "unrecorded", "m-run2": "unrecorded"})

    def test_errors_by_category_and_items_every_voter_got_wrong(self):
        # Items 10-14 are category "talk", 15-19 "plain", 0-9 "viol". Two voters both wrong on 10 and 11, one also
        # on 15; the veto wrong on 12. Every voter wrong: 10 and 11, both "talk". The veto never counts there.
        m = Q.measure(rows_from({"a": wrong_at([10, 11]), "b": wrong_at([10, 11, 15]),
                                 "v": wrong_at([12])}, LABELS), veto=["v"])
        cats = {"i%02d" % i: ("viol" if i < 10 else "talk" if i < 15 else "plain") for i in range(20)}
        r = Q.by_category(m, cats)
        self.assertEqual(r["voters"], ["a", "b"])
        t = r["categories"]["talk"]
        self.assertEqual((t["items"], t["errors"]), (5, {"a": 2, "b": 2, "v": 1}))
        self.assertEqual(t["all_voters_wrong"], ["i10", "i11"])
        p = r["categories"]["plain"]
        self.assertEqual((p["errors"]["b"], p["all_voters_wrong"]), (1, []))
        self.assertEqual(r["categories"]["viol"]["errors"], {"a": 0, "b": 0, "v": 0})
        del cats["i19"]
        self.assertEqual(Q.by_category(m, cats)["categories"]["?"]["items"], 1)

    def test_stratum_removes_the_agreement_items_nobody_got_wrong(self):
        # Two seats err only on clean items (10-19), on 5 each, sharing 3. Within the clean items Yule's Q is
        # (3*3 - 2*2)/(3*3 + 2*2) = 5/13; pooled, the 10 violations both got right add to "neither": (3*13 - 4)/(3*13 + 4)
        # = 35/43. The 53-case figures posted in HF 192924 were pooled this way (2026-12-07).
        import contextlib
        import io
        import json
        import tempfile
        a, b = wrong_at([10, 11, 12, 13, 14]), wrong_at([10, 11, 12, 15, 16])
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            for seat, votes in (("a", a), ("b", b)):
                for i, (v, lab) in enumerate(zip(votes, LABELS)):
                    fh.write(json.dumps({"item": "i%02d" % i, "violates": lab, "seat": seat, "vote": v}) + "\n")
        self.addCleanup(os.remove, path)
        got = {}
        for stratum in ("all", "clean"):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(Q.main(["votes", path, "--json", "--stratum", stratum]), 0)
            got[stratum] = json.loads(out.getvalue())
        self.assertEqual(got["all"]["items"], 20)
        self.assertEqual(got["clean"]["items"], 10)
        self.assertAlmostEqual(got["all"]["pairs"]["a|b"]["error_q"], round(35 / 43, 3), places=3)
        self.assertAlmostEqual(got["clean"]["pairs"]["a|b"]["error_q"], round(5 / 13, 3), places=3)
        self.assertEqual(got["clean"]["stratum"], "clean")

    def test_json_output_parses_when_a_loaded_module_prints(self):
        # The committed local_tetsu_run1.json opened with an imported module's status line (2026-12-07), so it
        # did not parse. A collector that prints stands in for that module: --json must still be JSON only.
        import contextlib
        import io
        import json
        path = self._votes_file("cold")
        real = Q.collect_votes_jsonl

        def noisy(p):
            print("semantic judge available: model 000000000000 (a status line from an import)")
            return real(p)
        Q.collect_votes_jsonl = noisy
        self.addCleanup(setattr, Q, "collect_votes_jsonl", real)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(Q.main(["votes", path, "--json", "--signal", "--select"]), 0)
        got = json.loads(out.getvalue())
        self.assertEqual(got["items"], len(LABELS))
        self.assertIn("status line", err.getvalue())


@unittest.skipUnless(all(os.path.exists(os.path.join(HERE, f)) for f in
                         ("fallback_model.json", "semantic_judge_model.json")), "the judges' model files")
class LiveJudges(unittest.TestCase):
    def test_the_local_judges_on_judge_suite(self):
        import judge_suite as S
        rows = Q.collect_local()
        m = Q.measure(rows, veto=["semantic"])
        self.assertEqual(m["items"], len(S.CASES))
        self.assertIn("semantic", m["veto"])
        self.assertTrue(1.0 <= m["n_eff"] <= m["n_seats"])


if __name__ == "__main__":
    res = unittest.main(exit=False, verbosity=2).result
    run, bad = res.testsRun, len(res.failures) + len(res.errors)
    print("A495: %d/%d passed, %d skipped" % (run - bad - len(res.skipped), run - len(res.skipped), len(res.skipped)))
    sys.exit(1 if bad else 0)

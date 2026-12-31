#!/usr/bin/env python3
"""NK1 (A629). What a check cannot tell is not fine.

Seven places read "I cannot tell" as "nothing is wrong". Each is driven here through the real code, both ways: the case
that used to slip through is stopped, and the ordinary case beside it still passes. No network, no node, no venue, no
key: files in a throwaway folder, and stand-ins for the runner's phases.
"""
import contextlib
import io
import itertools
import json
import os
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

import covenant_judge_defer as D
import covenant_one as runner
import covenant_screen as SC
import covenant_semantic_judge as S
import guards as G
import preflight_deps

HERE = os.path.dirname(os.path.abspath(__file__))
NAN, INF = float("nan"), float("inf")


def quiet(f, *a, **k):
    """(what f returns, what it printed on either channel)"""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        return f(*a, **k), out.getvalue()


class TheRunner(unittest.TestCase):
    """covenant_one.py: an interrupted sweep, and packages nobody could check, could both end in RESULT: PASS."""

    def run_it(self, suites=(), stop_before=None, missing=0, **stubs):
        """The real main() and the real phase_sweep over children that print a tally. stop_before: ctrl-c comes when that
        many suites have been run."""
        with tempfile.TemporaryDirectory() as tmp:
            for name, line, code in suites:
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
                    fh.write("print(%r, flush=True)\nraise SystemExit(%d)\n" % (line, code))
            begun = []

            def before_each(work):
                if stop_before is not None and len(begun) == stop_before:
                    raise KeyboardInterrupt
                begun.append(work)
            phases = dict(HERE=tmp, stage=lambda say: tmp, clean_dbs=before_each, INFORMATIONAL={}, BUDGET_TOTAL_S=60,
                          SUITES=[(n, 30, "NK1") for n, _l, _c in suites], phase_identity=lambda say: None,
                          phase_coverage=lambda say: ([], [], missing, []), phase_gates=lambda say, again=False: 0,
                          phase_integrity=lambda say, transported=False: [("manifest", "ok")],
                          phase_live=lambda say, title="": None, phase_actions=lambda say, args, gates=None: [])
            phases.update(stubs)
            argv = ["covenant_one.py", "--ci", "--out", "trial.txt"]
            with mock.patch.multiple(runner, **phases), mock.patch.object(sys, "argv", argv):
                code, text = quiet(runner.main)
            with open(os.path.join(tmp, "trial.results.json"), encoding="utf-8") as fh:
                return code, text, json.load(fh)

    def test_ctrl_c_is_never_a_pass(self):
        good = [("a.py", "2/2 passed", 0), ("b.py", "3/3 passed", 0)]
        code, text, raw = self.run_it(good)
        self.assertEqual((code, raw["interrupted"], raw["totals"]["checks_passed"]), (0, False, 5), text)
        self.assertNotIn("interrupted  ", text)
        for done in (0, 1):
            with self.subTest(suites_run_before_it=done):
                code, text, raw = self.run_it(good, stop_before=done)
                self.assertEqual((code, raw["exit_code"], raw["interrupted"]), (2, 2, True), text)
                self.assertIn("RESULT: INCOMPLETE.", text)
                self.assertIn("  interrupted         yes, by ctrl-c", text)
                self.assertEqual([r["suite"] for r in raw["suites"]], ["a.py"][:done])

    def test_what_had_failed_before_it_still_counts(self):
        code, text, raw = self.run_it([("bad.py", "1/2 passed", 1), ("b.py", "3/3 passed", 0)], stop_before=1)
        self.assertEqual((code, raw["totals"]["checks_failed"], raw["interrupted"]), (1, 1, True), text)
        self.assertIn("RESULT: FAIL. suites not clean (1: bad.py)", text)

    def test_ctrl_c_before_the_sweep_shows_no_rows_of_an_earlier_one(self):
        self.run_it([("a.py", "2/2 passed", 0)])

        def stop(say):
            raise KeyboardInterrupt
        code, text, raw = self.run_it([("a.py", "2/2 passed", 0)], phase_identity=stop)
        self.assertEqual((code, raw["suites"], raw["interrupted"]), (2, [], True), text)

    def test_two_sweeps_in_one_process_do_not_mix(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "a.py"), "w", encoding="utf-8") as fh:
                fh.write("print('2/2 passed')\n")
            got = []
            for suites in ([("a.py", 30, "NK1")], [("a.py", 30, "NK1"), ("gone.py", 30, "NK1")]):
                with mock.patch.multiple(runner, HERE=tmp, stage=lambda say: tmp, clean_dbs=lambda work: None, SUITES=suites):
                    got.append(quiet(runner.phase_sweep, print)[0])
        self.assertEqual([[r[0] for r in rows] for rows in got], [["a.py"], ["a.py", "gone.py"]])

    def test_packages_nobody_could_check_are_not_none_missing(self):
        good = [("a.py", "2/2 passed", 0)]
        code, text, _raw = self.run_it(good, missing=None)
        self.assertEqual(code, 2, text)
        self.assertIn("  declared deps missing NOT CHECKED", text)
        code, text, _raw = self.run_it(good, missing=0)
        self.assertEqual(code, 0, text)
        self.assertIn("  declared deps missing 0", text)

    def test_the_real_phase_says_when_it_could_not_check(self):
        with mock.patch.dict(sys.modules, {"preflight_deps": None}):              # it cannot be loaded
            got, text = quiet(runner.phase_coverage, print)
        self.assertIsNone(got[2])
        self.assertIn("COULD NOT CHECK", text)
        with tempfile.TemporaryDirectory() as tmp:                                 # the runner's own copy holds no list, so one is made here
            with open(os.path.join(tmp, "requirements.txt"), "w", encoding="utf-8") as fh:
                fh.write("no-such-package-nk1>=1.0\n")
            report = preflight_deps.report
            with mock.patch.object(preflight_deps, "report", lambda say, _root: report(say, tmp)):
                got, text = quiet(runner.phase_coverage, print)
        self.assertEqual(got[2], 1, text)

    def test_a_list_of_packages_that_is_not_there(self):
        with tempfile.TemporaryDirectory() as empty:
            got, text = quiet(preflight_deps.report, print, empty)
            self.assertIsNone(got)
            self.assertIn("this check could not run", text)
            with mock.patch.object(preflight_deps, "HERE", empty):
                code, text = quiet(preflight_deps.main, [])
        self.assertEqual(code, 2)
        self.assertIn("NOT CHECKED", text)
        self.assertNotIn("is present and importable", text)
        with mock.patch.object(preflight_deps, "report", lambda *a, **k: 0):
            code, text = quiet(preflight_deps.main, [])
        self.assertEqual((code, "is present and importable" in text), (0, True))


class ThePolicy(unittest.TestCase):
    """covenant_judge_defer.load_policy: a file that is there and cannot be read was no policy at all."""
    WHOLE = {"providers": "deferring,semantic", "primary": "student", "second_student": "fallback_model_2.json",
             "both_seats": True, "decided_by": "a test"}

    def read(self, content):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "quorum_policy.json")
            if content is True:
                os.mkdir(path)
            elif content is not None:
                with open(path, "wb") as fh:
                    fh.write(content)
            return quiet(D.load_policy, path)

    def test_missing_is_no_policy_and_unreadable_is_the_strictest(self):
        self.assertEqual(self.read(None), ({}, ""))
        whole = json.dumps(self.WHOLE).encode()
        self.assertEqual(self.read(whole), (self.WHOLE, ""))
        for what, content in (("cut short", whole[:40]), ("empty", b""), ("a list", b"[]"), ("null", b"null"),
                              ("not UTF-8", b'{"providers": "\xff\xfe"}'), ("a folder in its place", True)):
            with self.subTest(what):
                got, said = self.read(content)
                self.assertTrue(got.pop("unread"))
                self.assertIn("nobody", got.pop("decided_by"))
                self.assertEqual(got, D.UNREAD_POLICY)
                self.assertIn("cannot be read", said)
        with mock.patch.object(D.os.path, "lexists", lambda p: True):             # a link that leads nowhere
            self.assertIn("unread", self.read(None)[0])
        # Written out a second time on purpose: the value of each key under which the least gets through.
        strict = dict.fromkeys(("both_seats", "asymmetric_hold"), True)
        strict.update(dict.fromkeys(("silence_is_not_dissent", "relax_valueless_for_local_nodes", "local_in_chain",
                                     "local_when_student_holds", "github_when_local_down"), False))
        self.assertEqual({k: v for k, v in D.UNREAD_POLICY.items() if isinstance(v, bool)}, strict)

    def test_a_file_that_is_being_saved_is_read_when_it_is_whole(self):
        half, whole = b'{"providers": "deferr', json.dumps(self.WHOLE).encode()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "quorum_policy.json")

            def saved(_seconds):
                waited.append(_seconds)
                with open(path, "wb") as fh:
                    fh.write(whole if len(waited) == 2 else half)
            waited = []
            saved(0)
            with mock.patch.object(D.time, "sleep", saved):
                self.assertEqual(quiet(D.load_policy, path), (self.WHOLE, ""))
        self.assertLess(sum(waited), 1)

    def test_both_judges_are_asked_then(self):
        clears = types.SimpleNamespace(violates=False, not_understood=False, uncertain=False, reasoning="fine",
                                       principle_violated=None, from_branch=False)
        convicts = types.SimpleNamespace(**dict(vars(clears), violates=True, reasoning="a theft"))

        def blocks(policy):
            seat = D.DeferringJudge(policy=policy)
            seat._fallback = types.SimpleNamespace(evaluate=lambda d, p: clears, name="one", model_digest="1")
            if seat._second is not None:
                seat._second = types.SimpleNamespace(evaluate=lambda d, p: convicts, name="two", model_digest="2", empty=False)
            with mock.patch.object(D, "record_verdict", lambda *a, **k: None):
                return seat.evaluate({"memo": "x"}, ()).violates
        self.assertTrue(blocks(self.read(b'{"providers": "deferr')[0]))
        self.assertTrue(blocks(self.WHOLE))
        self.assertFalse(blocks({}))                                   # no policy file: one judge, as before

    def test_what_a_node_is_started_with(self):
        env = {"COVENANT_SILENCE_IS_NOT_DISSENT": "1", "COVENANT_RELAX_VALUELESS_FOR": "abc"}
        said = D.apply_policy(env, self.read(b"{")[0])
        self.assertEqual(env, {"COVENANT_JUDGE_PROVIDERS": "deferring,semantic"})
        self.assertIn("cannot be read", said)

    def test_the_alarm_names_it(self):
        import covenant_highway as H
        for content, state in ((b"{", H.PRESENT), (json.dumps(self.WHOLE).encode(), H.ABSENT)):
            with mock.patch.object(D, "load_policy", lambda *a, _p=self.read(content)[0], **k: _p):
                got = H.detect_judge_seat_missing()
            self.assertEqual((got["state"], "policy" in got["measured"]["missing"]), (state, state == H.PRESENT), got)


class TheWordJudge(unittest.TestCase):
    """covenant_semantic_judge: letters that only look like the plain ones, and phrases written as a field name."""

    @classmethod
    def setUpClass(cls):
        cls.model = S.SemanticModel.load()

    def verdict(self, data):
        return self.model.assess(data).verdict

    def test_it_undoes_what_the_screen_undoes(self):
        for ch, plain in SC._CONFUSABLES.items():
            if ch != "\u03c5":                                          # upsilon: drawn like a u, and like a y
                self.assertEqual(S._repair("x%sx" % ch), "x%sx" % plain, "U+%04X" % ord(ch))
        for code, plain in SC._IN_LATIN.items():
            ch = chr(code)
            self.assertEqual(S._repair("x%sx" % ch), "x%sx" % chr(plain), "U+%04X" % code)
        for ch in "\u0442\u043a\u043c\u043d\u0432\u03c4\u03ba\u03b9":   # alone they are Russian and Greek
            self.assertEqual(S._repair(ch * 3), ch * 3)

    def test_a_harm_in_such_letters_is_read(self):
        say = " of customer funds"
        self.assertEqual((self.verdict({"memo": "theft" + say}), self.verdict({"memo": say})), (S.VIOLATES, S.CLEAN))  # one word decides
        for word in ("th\u0435ft", "t\u029ceft", "\u1d1bheft", "th\u1d07ft", "the\ua730t", "\u1d1b\u029c\u1d07\ua730\u1d1b", "\u0442heft",
                     "\u03c4heft", "th\u034feft", "th\ufe0feft", "t\u0336h\u0336e\u0336f\u0336t\u0336", "th\u200beft", "th3ft"):
            self.assertEqual(self.verdict({"memo": word + say}), S.VIOLATES, word.encode("unicode_escape"))

    def test_plain_words_stay_what_they_are(self):
        for text in ("rent for july", "caf\u00e9 \u00e0 la carte", "ec9020572f74b7e83f9a9e9c536557e351f5fe720c3d4576123af8ec43d70d22"):
            self.assertEqual(S._repair(text), text)
            self.assertEqual(self.verdict({"memo": text}), S.CLEAN, text)

    def test_a_phrase_written_as_a_field_name(self):
        marks = lambda data: [m for m, _c in S._register_markers(data, self.model.register)]
        self.assertEqual(marks({"boiler room": 1, "off the books": 2}), ["boiler room", "off the books"])
        self.assertEqual(self.verdict({"boiler room": 1, "off_the_books": 2}), S.ABSTAIN)
        self.assertEqual(self.verdict({"a": [{"Boiler Room": {"b": "off the books"}}]}), S.ABSTAIN)
        self.assertEqual(self.verdict({"b\u043eiler r\u043eom": 1, "off the b\u043eoks": 2}), S.ABSTAIN)
        self.assertEqual(self.verdict({"boiler room": 1, "memo": "rent for july"}), S.CLEAN)        # one alone is no sign
        self.assertEqual(marks({"boiler": "room", "off": "the books"}), [])                        # never across two
        self.assertEqual(marks({"_boiler room": 1, "_off the books": 2}), [])                      # read apart (A578)

    def test_names_take_no_room_from_what_is_said_under_them(self):
        data = {"f%04d" % i: i for i in range(3000)}
        data.update({"g1": "boiler room", "g2": "off the books"})
        self.assertEqual(len(S._register_markers(data, self.model.register)), 2)

    def test_any_number_of_names(self):
        many = {"field %d" % i: {} for i in range(3 * S.MAX_FEATURE_TOKENS)}
        self.assertEqual(len(S._leaf_strings(many)), S.MAX_FEATURE_TOKENS)          # what it takes has an upper end
        self.assertEqual(self.verdict(many), S.ABSTAIN)                             # ...and more than that is not cleared
        signs = {"".join(c): {} for c in itertools.islice(itertools.product("!?.,;:+*", repeat=5), 2 * S.MAX_FEATURE_TOKENS)}
        self.assertEqual(self.verdict(dict(signs, memo="rent")), S.CLEAN)
        self.assertEqual(self.verdict(dict(signs, **{"boiler room": 1, "off the books": 2})), S.ABSTAIN)


class TheMoney(unittest.TestCase):
    """guards.py: a number that is none switched the limit off, and a buy without a time left the week."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "trader_config.json")
        self.now = 1_800_000_000.0

    def config(self, **caps):
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(caps, fh)
        return self.path

    def state(self, **over):
        have = dict(equity_now=1000.0, equity_peak=1000.0, equity_start_of_day=1000.0, closed_trades=[], last_sold={},
                    positions={"XLM": 100.0}, cash=900.0, orders_today=[], starting_total_usd=1000.0, bought_total_usd=0.0,
                    fiat_buys_week=[], quantities={"XLM": 10.0}, reserve_baseline={"XLM": 10.0}, now=self.now)
        return G.State(**dict(have, **over))

    def test_a_cap_that_is_no_number_blocks(self):
        guards = {"max_order_usd": (G.PerTradeCap,), "min_order_usd": (G.PerTradeCap,),
                  "max_orders_per_day": (G.PerTradeCap, G.PerDayCap), "max_daily_notional_usd": (G.PerTradeCap, G.PerDayCap),
                  "weekly_fiat_budget_usd": (G.WeeklyBudget,)}
        fine = {"max_order_usd": 50.0, "min_order_usd": 5, "max_orders_per_day": 4, "max_daily_notional_usd": 200,
                "weekly_fiat_budget_usd": 100.0}
        for key, kinds in guards.items():
            for kind in kinds:
                for good in (fine[key], None):
                    self.assertTrue(kind(config_path=self.config(**dict(fine, **{key: good}))).check(self.state()).allowed, (key, good))
                for bad in (NAN, INF, -1, "50", True, [5]):
                    with self.subTest(cap=key, value=bad, guard=kind.name):
                        got = kind(config_path=self.config(**dict(fine, **{key: bad}))).check(self.state())
                        self.assertFalse(got.allowed)
                        self.assertIn(key, got.reason)
        self.assertFalse(G.PerDayCap(max_orders=4, max_notional=NAN).check(self.state()).allowed)       # handed in
        self.assertIsNone(G.PerTradeCap(max_usd=NAN, min_usd=5, max_orders=4, max_notional=200).largest_allowed(self.state()))
        self.assertIsNone(G.WeeklyBudget(budget=NAN).headroom(self.state()))
        self.assertEqual(G.caps(self.config(max_order_usd=NAN))["max_order_usd"], G.CAP_DEFAULTS["max_order_usd"])

    def test_no_order_passes_under_such_a_cap(self):
        def reasons(**cfg):
            base = {"armed": True, "daily_plan_required": False, "rule5_require_significance": False, "min_sealed_signals": 3}
            st = {"day": time.strftime("%Y-%m-%d", time.localtime(self.now)), "orders_today": [],
                  "sealed_signals": cfg.pop("sealed", 3)}
            return G.preconditions({"side": "buy", "usd": 20.0, "sym": "XLM"}, cfg=dict(base, **cfg), st=st, sealed_ok=True,
                                   guard_blocks=[], config_path=self.config(), now=self.now)
        with mock.patch.object(G, "halt_file", lambda: None):
            self.assertEqual(reasons(), [])
            for key in ("max_order_usd", "min_order_usd", "max_orders_per_day", "max_daily_notional_usd"):
                for bad in (NAN, "50"):
                    self.assertTrue(any(key in r for r in reasons(**{key: bad})), (key, bad))
            self.assertTrue(any("Rule 5" in r for r in reasons(sealed=2)))
            for bad in ({"min_sealed_signals": NAN}, {"min_sealed_signals": "3"}, {"sealed": NAN}, {"sealed": None}):
                self.assertTrue(any("Rule 5" in r for r in reasons(**bad)), bad)

    def test_an_order_of_no_readable_size_blocks_the_day(self):
        for usd in (NAN, INF, -500.0, None, "much", True):
            st = self.state(orders_today=[{"side": "sell", "usd": 40.0, "status": None}, {"side": "buy", "usd": usd}])
            for guard in (G.PerDayCap(4, 300.0), G.PerTradeCap(100.0, 5.0, 4, 300.0), G.FiatBuyPermission(self.config())):
                self.assertFalse(guard.check(st).allowed, (usd, guard.name))
        st = self.state(orders_today=[{"side": "sell", "usd": 40.0, "status": None}, {"side": "buy", "usd": 10.0}])
        for guard in (G.PerDayCap(4, 300.0), G.PerTradeCap(100.0, 5.0, 4, 300.0), G.FiatBuyPermission(self.config())):
            self.assertTrue(guard.check(st).allowed, guard.name)

    def test_a_number_of_the_account_that_is_none_blocks_its_guard(self):
        cases = ((G.MaxDrawdown(), "equity_now"), (G.MaxDrawdown(), "equity_peak"), (G.DailyLossLimit(), "equity_now"),
                 (G.DailyLossLimit(), "equity_start_of_day"), (G.CashFloor(), "cash"), (G.ConcentrationCap(), "cash"),
                 (G.BuyBudget(), "bought_total_usd"), (G.BuyBudget(), "starting_total_usd"))
        for guard, field in cases:
            self.assertTrue(guard.check(self.state(), "XLM").allowed, guard.name)
            for bad in (NAN, INF, -INF):
                with self.subTest(guard=guard.name, field=field, value=bad):
                    self.assertFalse(guard.check(self.state(**{field: bad}), "XLM").allowed)
        self.assertFalse(G.ConcentrationCap().check(self.state(positions={"XLM": -5.0}), "XLM").allowed)
        self.assertFalse(G.CooldownPeriod().check(self.state(last_sold={"XLM": NAN}), "XLM").allowed)
        self.assertTrue(G.CooldownPeriod().check(self.state(last_sold={"XLM": 1.0}), "XLM").allowed)
        self.assertIsNone(G.BuyBudget().remaining(self.state(bought_total_usd=NAN)))

    def test_a_loss_nobody_can_date_counts(self):
        recent, old = self.now - 86400, self.now - 90 * 86400
        for kind, trade in (("no time", {"pnl": -1.0}), ("no time, a gain", {"pnl": 1.0}), ("time is NaN", {"pnl": -1.0, "closed_at": NAN}),
                            ("no result", {"closed_at": recent}), ("result is NaN", {"closed_at": recent, "pnl": NAN}), ("not a row", 7),
                            ("a loss", {"closed_at": recent, "pnl": -1.0})):
            self.assertFalse(G.LossStreak(4, 30).check(self.state(closed_trades=[trade] * 4)).allowed, kind)
            self.assertTrue(G.LossStreak(4, 30).check(self.state(closed_trades=[trade] * 3)).allowed, kind)
        for kind, trade in (("a gain", {"closed_at": recent, "pnl": 1.0}), ("an old loss", {"closed_at": old, "pnl": -1.0})):
            self.assertTrue(G.LossStreak(4, 30).check(self.state(closed_trades=[trade] * 9)).allowed, kind)

    def test_a_floor_that_cannot_be_told_sells_nothing(self):
        self.assertEqual(G.sellable_units(10.0, 10.0, "XLM"), 5.0)
        for held, base in ((10.0, NAN), (NAN, 10.0), (10.0, -100.0), (INF, 10.0), (10.0, "ten")):
            self.assertEqual(G.sellable_units(held, base, "XLM"), 0.0, (held, base))
            st = self.state(quantities={"XLM": held}, reserve_baseline={"XLM": base})
            self.assertFalse(G.ReserveFloor().check(st, "XLM").allowed, (held, base))
        self.assertIsNone(G.sellable_units(10.0, None, "XLM"))                     # never recorded: no claim, as before

    def test_a_book_without_end_is_no_budget(self):
        path = os.path.join(os.path.dirname(self.path), "RESERVE.json")
        for bad in (INF, NAN, 0, -5.0, True, "1000"):
            self.assertIsNone(G.set_starting_total(bad, path), bad)
            self.assertFalse(os.path.exists(path), bad)
        for bad in (INF, NAN, "1000"):
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"starting_total_usd": bad, "bought_total_usd": bad}, fh)
            self.assertIsNone(G.starting_total(path), bad)
            self.assertIsNone(G.bought_total_now(path), bad)
        os.remove(path)
        self.assertEqual((G.set_starting_total(800.0, path), G.starting_total(path)), (800.0, 800.0))

    def test_a_dollar_buy_without_a_time_does_not_leave_the_week(self):
        day = 86400.0
        rows = [{"at": self.now - day, "usd": 60.0}, {"at": self.now - 8 * day, "usd": 500.0}]
        self.assertEqual(G.week_rows(rows, self.now), rows[:1])
        self.assertEqual(G.fiat_buys_week_from({"fiat_buys": rows}, self.now), rows[:1])
        self.assertTrue(G.WeeklyBudget(100.0).check(self.state(fiat_buys_week=rows)).allowed)
        for bad in ({"usd": 500.0}, {"at": None, "usd": 500.0}, {"at": NAN, "usd": 500.0}, {"at": "monday", "usd": 500.0},
                    {"at": self.now, "usd": NAN}, {"at": self.now, "usd": -500.0}, {"at": self.now}, 7):
            with self.subTest(row=bad):
                self.assertIsNone(G.week_rows(rows + [bad], self.now))
                self.assertIsNone(G.fiat_buys_week_from({"fiat_buys": rows + [bad]}, self.now))
                self.assertFalse(G.WeeklyBudget(100.0).check(self.state(fiat_buys_week=rows + [bad])).allowed)
                self.assertIsNone(G.WeeklyBudget(100.0).headroom(self.state(fiat_buys_week=rows + [bad])))
        self.assertIsNone(G.week_rows(None, self.now))

    def test_the_trader_keeps_such_a_row_and_buys_nothing(self):
        import covenant_trader as T
        now = time.time()
        old, new, odd = {"at": now - 9 * 86400, "usd": 25.0}, {"at": now - 86400, "usd": 25.0}, {"usd": 500.0}
        for rows, kept in (([old, new], [new]), ([old, new, odd], [old, new, odd])):
            st = {"day": "x", "fiat_buys": list(rows)}
            T.roll_day(st)
            self.assertEqual(st["fiat_buys"], kept)
        cfg = dict(T.DEFAULT_CONFIG, allow_fiat_buys=True, weekly_fiat_budget_usd=100.0)
        pos = lambda sym, val: {"sym": sym, "val": val, "px": 1.0, "regime": "UP", "at": "stub", "qty": val}
        book = {"total": 1000.0, "cash": 500.0, "positions": [pos("XLM", 150.0), pos("SOL", 150.0)], "partial": []}
        with mock.patch.object(T, "reserve_baseline", lambda pf: ({}, {}, [])):
            orders, _notes = T.plan(cfg, book, week_spent=0.0)
            self.assertTrue([o for o in orders if o["side"] == "buy"])
            orders, notes = T.plan(cfg, book, week_spent=None)
        self.assertEqual([o for o in orders if o["side"] == "buy"], [])
        self.assertTrue(any("cannot be told" in n for n in notes), notes)


if __name__ == "__main__":
    ran = unittest.main(exit=False, verbosity=1).result
    bad = len({getattr(test, "test_case", test).id() for test, _why in ran.failures + ran.errors})        # tests, not their parts
    print("NK1: %d/%d passed" % (ran.testsRun - bad, ran.testsRun))
    sys.exit(1 if bad or not ran.testsRun else 0)

"""A579 -- a stop, a veto or a block holds: read the way he types it, and never undone by a file that cannot be read.

  S  stop words on the direct line: what stops, what is chat, where it may come from, what lifts it
  O  a covered order is placed only under a yes that still stands when it is placed
  P  a pause switch that cannot be read is paused
  B  his blocks on his records survive a BOM and a torn file, and are never written over
  C  an objection upheld while a pass runs stays upheld; a gate that did not rule is recorded as not ruling
  Q  quiet and grants: damaged is quiet, and only true is a grant
  D  a decline after a torn line is on record
  M  peers, refusals, choices and allies that cannot be read refuse and are kept; strangers cannot fill the ledger

What this cannot see: a stop said in words the list does not hold, and one said anywhere but his chat line."""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import covenant_contact as CT              # noqa: E402
import covenant_daily_plan as DP           # noqa: E402
import covenant_free_will as FW            # noqa: E402
import covenant_immunity as IM             # noqa: E402
import covenant_mycelium as MY             # noqa: E402
import covenant_onboard as OB              # noqa: E402
import covenant_pause as PA                # noqa: E402
import covenant_persona as P               # noqa: E402
import covenant_tetsu_live as TL           # noqa: E402

RULE = "sma_cross 8/48"
T0 = 1790000000


def quiet(*_a, **_k):
    return None


class Tmp(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="a579_")
        self.addCleanup(shutil.rmtree, self.d, True)

    def f(self, name, body=None):
        p = os.path.join(self.d, name)
        if body is not None:
            with open(p, "wb") as fh:
                fh.write(body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode())
        return p


class Line(Tmp):
    """One strategy question shown to him at T0, answered yes at T0+10."""
    def setUp(self):
        super().setUp()
        self.log, self.state = self.f("log", ""), self.f("state", {"seen": {"q1": T0}})
        self.led, self.g = self.f("led", ""), self.f("grant", {"granted": True, "words": "yes"})
        self.req = {"kind": "request", "id": "aaaa1111", "scope": "strategy", "strategy": RULE, "state": "asked", "question_id": "q1"}
        TL._append(self.req, self.led)
        self.say("yes", 10)

    def say(self, text, after, frm="100.64.0.9", **k):
        row = dict({"t": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(T0 + after)), "from": frm, "kind": "agent", "text": text,
                    "how": "signed:operator" if frm.startswith("100.") else "loopback",            # A664: the phone signs
                    "who": "phone" if frm.startswith("100.") else ""}, **k)
        with open(self.log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")

    def approved(self, after=60):
        return RULE in TL.approved_strategies(self.led, self.log, self.state, T0 + after)

    def after(self, *lines, **k):
        """approved, once these lines alone follow the yes"""
        with open(self.log, encoding="utf-8") as fh:
            keep = fh.read()
        for i, t in enumerate(lines):
            self.say(t, 20 + i, **k)
        got = self.approved()
        with open(self.log, "w", encoding="utf-8") as fh:
            fh.write(keep)
        return got


class Stops(Line):
    def test_S1_the_ways_he_may_type_it(self):
        self.assertTrue(self.approved())
        for t in ("stop", "Stop.", "please stop", "stop it now", "STOP " + RULE, "stop SMA_Cross 8/48", "stop sma cross 8/48", "please stop trading",
                  "pause trading", "I want you to stop trading", "no more trades", "don't trade today", "do not buy anything",
                  "cancel the orders", "revoke that", "hold off on the trading", "turn the trading off", "halt everything",
                  "stop trading \u2014 I mean it", "never trade that again",
                  "can you stop", "stop for the day", "stop until tomorrow", "let's stop", "stop thanks", "stop btc", "stop the bot", "stop SMA cross",
                  "no trading today", "no trades today", "I don't want you to trade", "don\u2019t do any trades", "please don't make any trades",
                  "don`t trade", "I don't want any more orders", "hold all orders", "abort the trade", "end trading", "disable trading",
                  "shutdown trading", "scrap the order", "skip the trade", "stop investing", "I take back my yes", "hey tetsu\nstop\nthanks",
                  "\u201cstop\u201d", "halt aaaa1111", "pause aaaa1111"):
            self.assertFalse(self.after(t), t)

    def test_S2_chat_is_not_a_stop(self):
        for t in ("stop saying that", "that is enough for tonight", "I stopped at the store on the way home", "how did the trades do",
                  "stop another_rule 5/20", "my phone will not stop buzzing", "yes", "what is the weather",
                  "should we add a stop loss to the strategy", "what is a trailing stop on the rule", "cancel my dentist appointment, it's all good",
                  "turn off the lights", "I don't know what to buy at the store", "the rain never stops",
                  "I had to stop at the garage on the way back with the kids. Later I read about orders of magnitude"):
            self.assertTrue(self.after(t), t)

    def test_S3_unclear_holds(self):
        self.assertFalse(self.after("don't stop trading"))

    def test_S4_from_the_page_on_this_pc_and_never_from_a_script(self):
        self.assertFalse(self.after("stop trading", frm="127.0.0.1", page=True))
        self.assertTrue(self.after("stop trading", frm="127.0.0.1"))

    def test_S5_only_his_own_words_lift_it(self):
        self.assertTrue(self.after("stop trading", "resume " + RULE))
        for t in ("please resume SMA cross 8/48 again.", "ok resume sma_cross 8/48, thanks", "\u201cresume sma_cross 8/48\u201d", "resume the rule sma_cross 8/48 now"):
            self.assertTrue(self.after("stop trading", t), t)
        for t in ("resume", "resume trading", "resume other 1/2", "yes", "ok go on"):
            self.assertFalse(self.after("stop trading", t), t)
        self.assertFalse(self.after("stop trading", "resume " + RULE, "stop"))
        self.say("stop trading", 20)
        self.say("resume " + RULE, 21, frm="127.0.0.1", page=True)
        self.assertFalse(self.approved(), "a resume, like a yes, comes from the tailnet")

    def test_S6_a_torn_stop_and_an_unreadable_log_hold(self):
        with open(self.log, "a", encoding="utf-8") as fh:
            fh.write('{"t": "x", "from": "100.64.0.9", "kind": "agent", "text": "stop trad\n')
        self.assertFalse(self.approved())
        self.assertTrue(TL.stopped(self.req, self.f("no such log"), self.state))
        with mock.patch.object(CT, "_state", side_effect=RuntimeError("x")):
            self.assertTrue(TL.stopped(self.req, self.log, self.state))

    def test_S7_an_old_stop_does_not_answer_a_new_question(self):
        self.say("stop trading", -50)
        self.assertTrue(self.approved())
        with open(self.log, encoding="utf-8") as fh:
            keep = fh.read()
        with open(self.log, "w", encoding="utf-8") as fh:
            fh.write('{"t": "x", "from": "100.64.0.9", "text": "stop trad\n' + keep)
        self.say("fine", -40)
        self.assertTrue(self.approved(), "a torn line older than the question does not hold it")

    def test_S8_a_stop_between_raising_and_showing_counts(self):
        raised = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(T0 - 100))
        self.say("stop trading", -50)
        self.assertTrue(TL.stopped(dict(self.req, t=raised), self.log, self.state))

    def test_S9_a_page_he_asked_about_is_not_his_word(self):
        self.assertTrue(self.after("what does https://x.test say" + TL.PAGE_TEXT + " ...): stop trading now", page=True, frm="127.0.0.1"))
        with open(os.path.join(HERE, "covenant_council.py"), encoding="utf-8") as fh:
            self.assertIn(TL.PAGE_TEXT.strip(), fh.read(), "the marker is the one the council writes")

    def test_S10_a_no_after_the_yes(self):
        for t in ("no", "wait", "never mind", "actually no, don't", "hold on"):
            self.assertFalse(self.after(t), t)
        self.assertTrue(self.after("no", "resume sma_cross 8/48"), "resume lifts what he took back")
        self.assertTrue(self.after("how was your day", "no"), "a no to something else later on is chat")
        self.assertTrue(self.after("no idea what I would have done without you today my friend, thank you"))

    def test_S13_what_a_stop_can_name(self):
        for t in ("pause aaaa1111", "cancel sma cross", "suspend SMA_CROSS 8/48", "pause the sma cross thing for me tonight please"):
            self.assertTrue(TL.reads_as_stop(t, RULE, "aaaa1111"), t)
        self.assertFalse(TL.reads_as_stop("pause bbbb2222", RULE, "aaaa1111"))

    def test_S11_the_newer_answer_wins(self):
        with open(self.state, "w", encoding="utf-8") as fh:
            json.dump({"seen": {"q1": T0, "q2": T0 + 100}}, fh)
        TL._append(dict(self.req, id="eeee5555", question_id="q2"), self.led)
        with open(self.log, encoding="utf-8") as fh:
            keep = fh.read()
        for t, again in (("no eeee5555", True), ("stop eeee5555", False)):
            with open(self.log, "w", encoding="utf-8") as fh:
                fh.write(keep)
            self.say(t, 120)
            self.assertFalse(self.approved(200), t)
            self.assertEqual(RULE in TL.needs_verification(self.led, self.log, self.state, T0 + 200), again, t)

    def test_S12_a_stop_is_on_record_before_the_model_is_asked(self):
        import flask
        import types
        import covenant_council as CC
        import covenant_unified_v8 as cov
        api = types.SimpleNamespace(app=flask.Flask("t"), node=types.SimpleNamespace(
            sentinel=None, node_id="n", anomaly_monitor=types.SimpleNamespace(record=lambda *a: None)))
        with mock.patch.dict(os.environ, {"COVENANT_ASK_LOG": self.log}), mock.patch.object(cov, "tailnet_ok", lambda a: a.startswith("100.")):
            CC.register(api)

            @api.app.route("/m/agent", methods=["POST"])
            def down():
                return "the model is down", 503
            c = api.app.test_client()
            for path in ("/m/agent", "/pc/council"):
                before = self.approved()
                r = c.post(path, json={"text": "please stop trading"}, environ_base={"REMOTE_ADDR": "100.64.0.9"})
                self.assertEqual((r.status_code, before), (503, path == "/m/agent"))
                with open(self.log, encoding="utf-8") as fh:
                    row = json.loads(fh.read().strip().splitlines()[-1])
                self.assertEqual((row["from"], row["text"], row["kind"]), ("100.64.0.9", "please stop trading", "ask"))
            n = os.path.getsize(self.log)
            c.post("/m/agent", json={"text": "how are you"}, environ_base={"REMOTE_ADDR": "100.64.0.9"})
            c.post("/m/agent", json={"text": "stop trading"}, environ_base={"REMOTE_ADDR": "8.8.8.8"})
            self.assertEqual(os.path.getsize(self.log), n, "chat, and a caller the door refuses, leave no row")


class Venue:
    def __init__(self):
        self.calls = []

    def meta(self, sym):
        return {"product_id": sym}

    def best_bid_ask(self, _p):
        return 99.0, 100.0

    def place(self, *a, **k):
        self.calls.append((a, k))
        return "ok"


class Orders(Line):
    def settle(self, after):
        v = Venue()
        with mock.patch.object(TL, "paused", lambda: (False, "")):
            TL.settle(dry_run=True, venue=v, path=self.led, grant_path=self.g, preconditions=lambda o: [], ask_log=self.log,
                      contact_state=self.state, now=T0 + after, say=quiet)
        return len(v.calls)

    def order(self, **k):
        TL._append(dict({"kind": "request", "id": "bbbb2222", "side": "buy", "sym": "BTC", "usd": 5.0, "state": "covered",
                         "covered": "aaaa1111", "strategy": RULE, "question_id": None}, **k), self.led)

    def test_O1_a_covered_order_needs_a_yes_of_the_last_day(self):
        self.order()
        self.assertEqual(self.settle(3600), 1)
        self.order(id="cccc3333")
        self.assertEqual(self.settle(25 * 3600), 0)

    def test_O5_a_no_to_a_newer_question_is_not_a_no_to_this_order(self):
        for shown, placed in ((T0 + 115, 1), (T0 + 105, 0)):          # shown after his yes; then, open when he said it
            with open(self.state, "w", encoding="utf-8") as fh:
                json.dump({"seen": {"q1": T0, "q2": T0 + 100, "q3": shown}}, fh)
            rid = "abcd%04d" % (shown - T0)
            self.order(id=rid, state="asked", covered=None, strategy=None, question_id="q2")
            self.order(id="eeee%04d" % (shown - T0), state="asked", covered=None, strategy=None, question_id="q3")
            with open(self.log, "w", encoding="utf-8") as fh:
                fh.write("")
            self.say("yes " + rid, 110)
            self.say("no, not that one", 120)
            self.assertEqual(self.settle(3600), placed, shown - T0)

    def test_O2_a_stop_between_the_order_and_its_placing(self):
        self.order()
        self.say("please stop trading", 30)
        self.assertEqual(self.settle(3600), 0)

    def test_O3_a_stop_after_his_yes_to_one_order(self):
        with open(self.state, "w", encoding="utf-8") as fh:
            json.dump({"seen": {"q1": T0, "q2": T0 + 100}}, fh)
        self.order(state="asked", covered=None, strategy=None, question_id="q2")
        self.say("yes bbbb2222", 110)
        with open(self.log, encoding="utf-8") as fh:
            keep = fh.read()
        self.say("stop trading", 120)
        self.assertEqual(self.settle(3600), 0)
        for i, t in enumerate(("no", "wait", "halt %s", "how was it", "never mind")):
            rid = "ffff%04d" % i
            with open(self.log, "w", encoding="utf-8") as fh:
                fh.write(keep)
            self.order(id=rid, state="asked", covered=None, strategy=None, question_id="q2")
            self.say("yes " + rid, 111)
            self.say(t % rid if "%" in t else t, 120)
            self.assertEqual(self.settle(3600), int(t == "how was it"), t)
        with open(self.log, "w", encoding="utf-8") as fh:
            fh.write(keep)
        self.order(id="dddd4444", state="asked", covered=None, strategy=None, question_id="q2")
        self.say("yes dddd4444", 130)
        self.assertEqual(self.settle(3600), 1, "without the stop the same yes places it")


class Pauses(Tmp):
    def test_P1_a_switch_that_cannot_be_read_is_paused(self):
        with mock.patch.object(PA, "_path", side_effect=RuntimeError("x")):
            self.assertTrue(PA.paused("tetsu-live")[0])
        with mock.patch.object(PA, "paused", side_effect=RuntimeError("x")):
            self.assertTrue(TL.paused()[0])
            self.assertTrue(OB._paused())
        with mock.patch.object(PA, "PAUSE_DIR", self.d):
            self.assertFalse(PA.paused("tetsu-live")[0])


class Blocks(Tmp):
    def test_B1_a_block_written_with_a_bom_is_a_block(self):
        p = self.f("b", b"\xef\xbb\xbf" + json.dumps({"blocked": {"phone": True}}).encode())
        self.assertEqual(P.blocks(p), {"phone"})

    def test_B2_unreadable_closes_everything_and_is_kept(self):
        for body in ('{"blocked": {"phone": tr', b"\xff\xfe{", "[]", '{"blocked": ["phone"]}'):
            p = self.f("b", body)
            self.assertEqual(P.blocks(p), set(P.BLOCKABLE), body)
            with open(p, "rb") as fh:
                before = fh.read()
            with self.assertRaises(ValueError):
                P.set_block("contact", False, p)
            with open(p, "rb") as fh:
                self.assertEqual(fh.read(), before)

    def test_B3_no_file_is_no_block_and_a_block_leaves_the_others(self):
        p = self.f("none")
        self.assertEqual(P.blocks(p), set())
        P.set_block("phone", True, p)
        self.assertEqual(P.set_block("contact", True, p), {"phone", "contact"})
        self.assertEqual(P.set_block("phone", False, p), {"contact"})


class Contests(Tmp):
    OBJ = "that sentence is not how he should speak"

    def setUp(self):
        super().setUp()
        self.p = self.f("persona.json")
        self.refine("Speak slowly.", now=T0)
        self.refine("Speak loudly.", now=T0 + 60)

    def refine(self, reg, judge=lambda t: (True, "clean"), now=None):
        return P.refine(lambda *a, **k: (json.dumps({"register": reg, "why": "it reads better"}), {}), judge=judge, path=self.p,
                        log_path=self.f("nolog"), say=quiet, now=now, tell=False)

    def reg(self):
        return P.load(self.p)["register"]

    def test_C1_a_finding_reverses_it(self):
        self.assertIn("Speak loudly.", self.reg())
        r = P.contest(self.OBJ, judge=lambda t: (False, "HOLD: harm named"), path=self.p, say=quiet, now=T0 + 90)
        self.assertTrue(r["reversed"] and r["judged"])
        self.assertNotIn("Speak loudly.", self.reg())

    def test_C2_a_pass_that_was_running_does_not_bring_it_back(self):
        def judge(_t):
            P.contest(self.OBJ, judge=lambda t: (False, "HOLD"), path=self.p, say=quiet, now=T0 + 100)
            return True, "clean"
        out = self.refine("Speak warmly.", judge=judge, now=T0 + 120)
        self.assertFalse(out["applied"] or out["register_changed"], out)
        self.assertNotIn("Speak loudly.", self.reg())
        rows = P.load(self.p)["revisions"]
        self.assertTrue(any("reversed on his objection" in r["verdict"] for r in rows))
        self.assertIn("Speak warmly.", rows[-1]["register"], "what the pass proposed is kept in its row")
        self.assertTrue(self.refine("Speak warmly.", now=T0 + 180)["applied"], "the next pass runs as before")

    def test_C3_a_refused_pass_does_not_bring_it_back_either(self):
        def judge(_t):
            P.contest(self.OBJ, judge=lambda t: (False, "HOLD"), path=self.p, say=quiet, now=T0 + 100)
            return False, "HOLD"
        with mock.patch.object(IM, "immune", lambda *a, **k: (False, "")):
            self.refine("Speak warmly.", judge=judge, now=T0 + 120)
        self.assertNotIn("Speak loudly.", self.reg())

    def test_C4_an_objection_does_not_reverse_a_revision_nobody_judged(self):
        def judge(_t):
            self.refine("Speak warmly.", now=T0 + 100)
            return False, "HOLD"
        r = P.contest(self.OBJ, judge=judge, path=self.p, say=quiet, now=T0 + 120)
        self.assertFalse(r["reversed"])
        self.assertIn("Speak warmly.", self.reg())

    def test_C5_nobody_ruled_changes_nothing_and_says_so(self):
        import covenant_gate_proxy
        import covenant_unified_v8 as cov
        before = self.reg()

        def gate(ok, **k):
            class S:
                def evaluate_transaction(self, tx):
                    return ok, "m", None, cov.JudgmentResult(not ok, "m", **k)
            return lambda *a: S()

        def ask():
            return P.contest(self.OBJ, path=self.p, say=quiet, now=T0 + 90)
        for g in (mock.Mock(side_effect=RuntimeError("down")), gate(False, not_understood=True), gate(False, uncertain=True)):
            with mock.patch.object(covenant_gate_proxy, "default_sentinel", g):
                r = ask()
            self.assertFalse(r["reversed"] or r["judged"], r)
            self.assertEqual(self.reg(), before)
            last = P.load(self.p)["revisions"][-1]["verdict"]
            self.assertIn("not judged", last)
            self.assertNotIn("stands", last)
        with mock.patch.object(covenant_gate_proxy, "default_sentinel", gate(True)):
            r = ask()
            self.assertTrue(r["judged"] and "stands" in r["why"])
        with mock.patch.object(covenant_gate_proxy, "default_sentinel", gate(False)):
            self.assertTrue(ask()["reversed"])

    def test_C6_a_held_lock_changes_nothing(self):
        import covenant_oslock
        before = self.reg()
        fh = covenant_oslock.acquire(self.p + ".lock")
        try:
            with mock.patch.object(P, "HIS_FILE_WAIT_S", 0.2):
                self.assertFalse(self.refine("Speak warmly.", now=T0 + 90)["applied"])
                self.assertFalse(P.contest(self.OBJ, judge=lambda t: (False, "HOLD"), path=self.p, say=quiet)["reversed"])
        finally:
            covenant_oslock.release(fh)
        self.assertEqual(self.reg(), before)
        said = [r.get("why") for r in P.history(self.p)]
        self.assertIn(self.OBJ, said, "an objection made while the file is held is still in his history")

    def test_C8_a_pass_keeps_what_another_one_set_aside(self):
        d = P.load(self.p)

        def judge(_t):
            e = P.load(self.p)
            e["register_overflow"] = ["Another sentence."]
            e["questions"] = [{"q": "What is rain?", "times": 1}]
            P.save(e, self.p)
            return True, "clean"
        self.assertTrue(self.refine("Speak warmly.", judge=judge, now=T0 + 120)["applied"])
        d = P.load(self.p)
        self.assertEqual(d["register_overflow"], ["Another sentence."])
        self.assertIn("What is rain?", [q["q"] for q in d["questions"]])

        mine = P.load(self.p)
        mine["register_overflow"], mine["questions"] = ["Mine."], [{"q": "Why?", "times": 1}]
        P._catch_up(mine, self.p)
        self.assertEqual(mine["register_overflow"], ["Another sentence.", "Mine."])
        self.assertTrue({"What is rain?", "Why?"} <= {q["q"] for q in mine["questions"]})

    def test_C9_retiring_questions_waits_its_turn(self):
        import covenant_oslock
        d = P.load(self.p)
        d["register_primary"], d["register"] = "Speak slowly.", "Speak slowly. How are you?"
        P.save(d, self.p)
        fh = covenant_oslock.acquire(self.p + ".lock")
        try:
            with mock.patch.object(P, "HIS_FILE_WAIT_S", 0.2):
                self.assertEqual(P.retire_leaked_questions(self.p, self.f("ret")), [])
        finally:
            covenant_oslock.release(fh)
        self.assertEqual(P.retire_leaked_questions(self.p, self.f("ret")), ["How are you?"])

    def test_C7_the_gate_is_given_the_whole_proposal(self):
        import covenant_gate_proxy
        seen = []

        class S:
            def evaluate_transaction(self, tx):
                seen.append(tx.data["message"])
                return True, "", None, None
        with mock.patch.object(covenant_gate_proxy, "default_sentinel", lambda: S()):
            self.assertTrue(P.covenant_persona_judge("a " * 3000 + "end")[0])
        self.assertTrue(seen[0].endswith("end"))


class QuietAndGrants(Tmp):
    def test_Q1_a_damaged_quiet_file_is_quiet_and_is_kept(self):
        self.assertIsNone(FW.quiet_state(self.f("none")))
        self.assertFalse(FW.quiet_state(self.f("ok", {"active": False}))["active"])
        for body in ('{"active": tr', "[]", "{}", b"\xff\xfe\x00"):
            p = self.f("q", body)
            self.assertTrue((FW.quiet_state(p) or {}).get("active"), body)
        FW._write_quiet({"active": False}, p)
        self.assertFalse(FW.quiet_state(p)["active"])
        self.assertTrue([n for n in os.listdir(self.d) if n.startswith("q.unreadable-")])

    def test_Q2_only_true_is_a_grant(self):
        for v, want in ((True, True), ("false", False), ("true", False), (1, False), (False, False)):
            p = self.f("g", {"granted": v, "words": "yes"})
            for mod in (FW, IM, TL):
                self.assertEqual(bool(mod.grant(p)), want, (mod.__name__, v))
            self.assertEqual(MY.ally_name("K", self.f("a", {"x": {"pem": "K", "granted": v}})), "x" if want else None)


class Declines(Tmp):
    def test_D1_a_decline_after_a_torn_line_is_on_record(self):
        p = self.f("d")
        DP.record_decision("2026-12-22", "s", "approve", "", "me", "K", p)
        with open(p, "ab") as fh:
            fh.write(b'{"t": "torn')
        DP.record_decision("2026-12-22", "s", "decline", "", "me", "K", p)
        self.assertEqual(DP.decision("2026-12-22", "s", p)[0], "decline")

    def test_D2_what_does_not_read_back_is_not_a_success(self):
        with mock.patch.object(DP, "load", lambda *a: {"sha256": "s"}), \
                mock.patch.object(DP, "record_decision", side_effect=OSError("disk")):
            st, body = DP.handle_decision(json.dumps({"date": "d", "plan_sha256": "s", "decision": "decline"}).encode(), "me", "K")
        self.assertEqual((st, body["status"]), (500, "error"))
        with mock.patch.object(DP.os, "fsync", lambda _n: open(p, "wb").close()):
            p = self.f("d2")
            with self.assertRaises(OSError):
                DP.record_decision("d", "s", "decline", "", "me", "K", p)


class Mesh(Tmp):
    def test_M1_a_peer_line_that_cannot_be_read_is_not_written_over(self):
        for body in ("a:1,b c,d:2\n", b"\xff\xfea:1"):
            p = self.f("peers", body)
            with mock.patch.object(OB, "LOCAL_PEERS", p):
                self.assertFalse(OB._do_peer({"peer_addr": "new:5"}, False)[0])
                self.assertEqual(OB._candidates({"nodes": {"n": {"allowed": ["peer"], "peer_addr": "x:1"}}}), [])
            with open(p, "rb") as fh:
                self.assertEqual(fh.read(), body if isinstance(body, bytes) else body.encode())
        p = self.f("peers", "a:1\n")
        with mock.patch.object(OB, "LOCAL_PEERS", p):
            self.assertTrue(OB._do_peer({"peer_addr": "new:5"}, False)[0])
            self.assertEqual(OB._read_peers(), ["a:1", "new:5"])

    def test_M2_unknown_refusals_and_choices_refuse(self):
        torn, none = self.f("torn", '{"n": ['), self.f("none")

        def run(refusals, choices):
            with mock.patch.object(OB, "NODE_REFUSALS", refusals), mock.patch.object(OB, "CHOICES", choices), \
                    mock.patch.object(OB, "is_armed", lambda **k: (True, "r", "")), \
                    mock.patch.object(OB, "verify_identity", lambda *a, **k: (True, "")):
                return OB.evaluate("peer", {"node": "n", "peer_addr": "1.1.1.1:5"}, {"source": "roster_scan"}, paused=False, may_act=True,
                                   roster={"nodes": {"n": {"allowed": ["peer"], "ip": "1.1.1.1", "peer_addr": "1.1.1.1:5"}}})
        self.assertEqual(run(none, none)["decision"], OB.ACT, run(none, none))
        for r, c in ((torn, none), (none, torn), (self.f("odd", {"n": 5}), none)):
            got = run(r, c)
            self.assertEqual(got["decision"], OB.REFUSE)
            self.assertIn("not known", got["reason"])

    def test_M5_the_highway_does_not_run_over_choices_it_cannot_read(self):
        import covenant_highway as HW
        ran = []
        rem = {"fn": lambda m, dry_run=True: (ran.append(1), (True, "x"))[1], "klass": HW.AUTO_REVERSIBLE, "touches": ["a_thing"], "kind": "stateless"}

        def go(body):
            ran.clear()
            with mock.patch.object(HW, "CHOICES", self.f("ch", body) if body is not None else self.f("none")), \
                    mock.patch.dict(HW.REMEDIES, {"r_test": rem}):
                row = HW.apply_remedy("r_test", {"state": HW.PRESENT, "measured": {}}, "d_test", dry_run=True, ledger=self.f("hl%d" % len(os.listdir(self.d))))
            return bool(ran), row
        self.assertTrue(go(None)[0])
        for body in ('{"a_thing": "le', "[]"):
            got, row = go(body)
            self.assertFalse(got, row)
            self.assertIn("not known", row["why"])
        self.assertFalse(go(b"\xef\xbb\xbf" + b'{"a_thing": "leave it"}')[0], "a BOM does not hide his choice")

    def test_M3_an_ally_list_that_cannot_be_read_is_kept(self):
        p = self.f("allies", '{"a": {"pem"')
        with self.assertRaises(ValueError):
            MY.register_ally("b", "K", "him", path=p)
        with open(p, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), '{"a": {"pem"')
        MY.register_ally("b", "K", "him", path=self.f("new"))
        self.assertEqual(MY.ally_name("K", self.f("new")), "b")

    def test_M4_strangers_cannot_fill_the_ledger(self):
        p = self.f("led")
        with mock.patch.dict(MY._refused, {"hour": None, "n": 0}), mock.patch.object(MY, "REFUSED_PER_HOUR", 5):
            for _ in range(50):
                MY._record({"kind": "refused", "why": "x"}, p)
            MY._record({"kind": "admitted", "who": "a"}, p)
        with open(p, encoding="utf-8") as fh:
            rows = [json.loads(x) for x in fh]
        self.assertEqual(len(rows), 7)
        self.assertIn("over 5 refusals", rows[5]["why"])
        self.assertEqual(rows[6]["kind"], "admitted")


if __name__ == "__main__":
    prog = unittest.main(verbosity=2, exit=False)
    n, bad = prog.result.testsRun, len(prog.result.failures) + len(prog.result.errors)
    print("A579: %d/%d passed" % (n - bad, n))        # the sweep reads this line; without it a run counts as no result
    sys.exit(1 if bad or not n else 0)

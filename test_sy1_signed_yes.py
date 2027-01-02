"""SY1 (A664, 2027-01-02) -- a yes to a live order, and a resume, count only from a line the phone's own key signed.

A signature works once, so each request is asked about it once, and every check in that request reads the one answer.

  D  the real doors (/m/judge, /m/agent, /pc/council, /m/image) of a real node, real throw-away keys, a temp chat log
  Y  what the order reader makes of the lines those doors wrote
  S  a stop, a no and a wait count from everywhere they did

What this cannot see: whether the phone signs (its own suite drives that), and a program that holds the key itself."""
import hashlib
import json
import os
import shutil
import socket
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
D = tempfile.mkdtemp(prefix="sy1_")


def p(name):
    return os.path.join(D, name)


os.environ.update(
    COVENANT_JUDGE_PROVIDERS="mock", COVENANT_INSECURE_MOCK_JUDGE="1", COVENANT_SKIP_PREFLIGHT="1", COVENANT_VERDICT_CACHE_OFF="1",
    COVENANT_MYCELIUM_PEERS=p("allies.json"), COVENANT_MYCELIUM_LEDGER=p("mycelium.jsonl"), COVENANT_NONCE_STORE=p("nonces"),
    COVENANT_TEACHER_QUEUE=p("teacher.jsonl"), COVENANT_ASK_LOG=p("ask_log.jsonl"), COVENANT_TETSU_WORKSHOP=p("workshop"),
    COVENANT_TETSU_HANDS_LEDGER=p("hands.jsonl"), COVENANT_TETSU_PROPOSALS=p("proposals"), COVENANT_HEAL_LEDGER=p("heal.jsonl"),
    COVENANT_HEAL_TOLD=p("told.json"), COVENANT_CONTACT_OUTBOX=p("outbox.jsonl"), COVENANT_TETSU_LIVE=p("tetsu_live.jsonl"))
for _k in ("COVENANT_API_HOST", "COVENANT_PEER_CALLERS"):
    os.environ.pop(_k, None)

SAYS = {}                          # what the stand-in model answers next


def _stand_in(name, **kw):
    m = types.ModuleType(name)
    m.__dict__.update(kw)
    sys.modules[name] = m


def _picture(_prompt):
    with open(p("x.png"), "wb") as fh:
        fh.write(b"png")
    return p("x.png"), {"ms": 1, "model": "stand-in"}


_stand_in("covenant_model", ask=lambda msgs, **k: (SAYS.pop("next", None) or "a plain answer", {"model": "stand-in", "ms": 1, "tokens": 1}))
_stand_in("covenant_image", generate=_picture)

import covenant_contact as CT                        # noqa: E402
import covenant_daily_plan as DP                     # noqa: E402
import covenant_mycelium as MY                       # noqa: E402
import covenant_persona                              # noqa: E402
import covenant_tetsu_hands                          # noqa: E402
import covenant_tetsu_heal                           # noqa: E402
import covenant_tetsu_live as TL                     # noqa: E402
import covenant_unified_v8 as cov                    # noqa: E402

LOG, NET, HOME, LAN = os.environ["COVENANT_ASK_LOG"], "100.64.0.9", "127.0.0.1", "192.168.1.9"
RULE = "sma_cross 8/48"
PROBE = b"print('approved bytes')\n"
SCREEN = {"Sec-Fetch-Mode": "cors"}                  # what a browser page sends with its POST


def setUpModule():
    global NODE, WEB, PHONE, PC, ALLY
    covenant_persona.compose_system = lambda base, **k: base
    covenant_tetsu_hands._gate = lambda _t: ("clean", "stand-in")
    PHONE, PC, ALLY = cov.sig_keygen(), cov.sig_keygen(), cov.sig_keygen()
    with open(p("signers.json"), "w", encoding="utf-8") as fh:
        json.dump({"phone": PHONE[1], "pc": PC[1]}, fh)
    DP.SIGNERS = p("signers.json")
    MY.register_ally("phone", ALLY[1], "sy1")       # an ally that carries the phone's very name
    os.makedirs(p("workshop"), exist_ok=True)
    with open(p("workshop/probe.py"), "wb") as fh:
        fh.write(PROBE)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    NODE = cov.CovenantUnifiedMaster("SY1", host="127.0.0.1", port=port, p2p_port=port + 1, db_path=p("node.db"))
    NODE.add_genesis_block()
    clean = cov.JudgmentResult(False, "stand-in: clean", judge_id="stand-in")
    NODE.node.sentinel = cov.ReasoningSentinel(type("J", (cov.ReasoningJudge,), {"evaluate": lambda *a, **k: clean})(), cov.DIVINE_PRINCIPLES)
    NODE.node.rate_limiter.allow = lambda *a, **k: True
    WEB = NODE.api.app.test_client()


def tearDownModule():
    shutil.rmtree(D, True)


def rows(path=LOG):
    try:
        with open(path, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh]
    except OSError:
        return []


def sign(key, path, raw):
    return cov.sign_operator_request(key[0], key[1], "POST", path, raw)


def post(text, addr, key=None, path="/m/agent", headers=None, **extra):
    """One line through a real door: (HTTP status, the headers it went out with)."""
    key = {"phone": PHONE, "pc": PC, "ally": ALLY}.get(key, key) if isinstance(key, str) else key
    raw = json.dumps(dict({"text": text}, **extra)).encode()
    h = dict(headers or {}, **(sign(key, path, raw) if key else {}))
    return WEB.post(path, data=raw, content_type="application/json", headers=h, environ_base={"REMOTE_ADDR": addr}).status_code, h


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


class Case(unittest.TestCase):
    """One order question (or one about a rule) shown to the owner a minute ago, and an empty chat log."""
    def setUp(self):
        for f in (LOG, p("led"), p("mycelium.jsonl"), p("hands.jsonl")):
            if os.path.exists(f):
                os.remove(f)
        for cell in WEB.application.view_functions["mobile_judge"].__closure__ or ():
            if isinstance(cell.cell_contents, dict):
                cell.cell_contents.clear()                        # the doors' own count of asks per caller
        import covenant_council
        covenant_council._asks.clear()
        SAYS.clear()
        self.grant, self.state, self.led = p("grant"), p("state"), p("led")
        with open(self.grant, "w", encoding="utf-8") as fh:
            json.dump({"granted": True, "words": "yes"}, fh)
        self.shown(q1=time.time() - 60)
        self.req = {"kind": "request", "id": "abcd1234", "side": "buy", "sym": "SOL", "usd": 5.0, "state": "asked", "question_id": "q1"}

    def shown(self, **seen):
        with open(self.state, "w", encoding="utf-8") as fh:
            json.dump({"seen": seen}, fh)

    def rule(self):
        self.req = {"kind": "request", "id": "aaaa1111", "scope": "strategy", "strategy": RULE, "state": "asked", "question_id": "q1"}
        TL._append(self.req, self.led)

    def answer(self):
        return TL.his_answer(self.req, LOG, self.state, self.led)[0]

    def settle(self):
        """(orders sent to the venue, what was said, the outcomes) -- a dry run on a stand-in venue."""
        if not rows(self.led):
            TL._append(self.req, self.led)
        v, said = Venue(), []
        with mock.patch.object(TL, "paused", lambda: (False, "")):
            out = TL.settle(dry_run=True, venue=v, path=self.led, grant_path=self.grant, preconditions=lambda o: [], ask_log=LOG,
                            contact_state=self.state, say=said.append)
        return len(v.calls), "\n".join(said), [o["outcome"] for o in out]

    def approved(self):
        return RULE in TL.approved_strategies(self.led, LOG, self.state)

    def rule_state(self):
        return (TL._strategy_states(self.led, LOG, self.state).get(RULE) or {}).get("state", "")


class Doors(Case):
    def test_D1_every_row_says_how_it_came_in(self):
        for addr, key, how, who in ((NET, PHONE, "signed:operator", "phone"), (LAN, PHONE, "signed:operator", "phone"),
                                    (NET, PC, "signed:operator", "pc"), (HOME, PC, "signed:operator", "pc"), (NET, ALLY, "signed:ally", "phone"),
                                    (NET, None, "tailnet", ""), (HOME, None, "loopback", "")):
            self.assertEqual(post("good evening", addr, key)[0], 200)
            self.assertEqual(tuple(rows()[-1][k] for k in ("from", "how", "who")), (addr, how, who))
        for path, kind in (("/m/judge", "ask"), ("/pc/council", "council"), ("/m/image", "image")):
            self.assertEqual(post("good evening", NET, PHONE, path, prompt="a hill")[0], 200)
            self.assertEqual(tuple(rows()[-1][k] for k in ("kind", "how", "who")), (kind, "signed:operator", "phone"))
        self.assertEqual(post("please stop trading", NET, PHONE)[0], 200)
        self.assertEqual([(r.get("stop_first"), r["how"], r["who"]) for r in rows()[-2:]],
                         [(True, "signed:operator", "phone"), (None, "signed:operator", "phone")])

    def test_D2_the_row_keeps_the_label_and_the_name_and_nothing_of_the_key(self):
        _c, h = post("good evening", NET, PHONE)
        with open(LOG, encoding="utf-8") as fh:
            text = fh.read()
        for name, value in h.items():
            self.assertNotIn(str(value), text, name)
        self.assertNotIn(hashlib.sha256(DP._norm(PHONE[1]).encode()).hexdigest()[:16], text, "nor the key's id")

    def test_D3_one_request_one_verification(self):
        with mock.patch.object(DP, "verify_signed", side_effect=DP.verify_signed) as seen:
            for path in ("/m/agent", "/pc/council"):
                for addr in (LAN, NET):
                    n = seen.call_count
                    SAYS["next"] = "HANDS RUN probe.py" if path == "/m/agent" else None
                    self.assertEqual(post("please stop trading", addr, PHONE, path)[0], 200, (path, addr))
                    self.assertEqual(seen.call_count, n + 1, (path, addr))

    def test_D4_a_replay_in_a_second_request_is_refused(self):
        raw = json.dumps({"text": "good evening"}).encode()
        h = sign(PHONE, "/m/agent", raw)

        def go(addr):
            return WEB.post("/m/agent", data=raw, content_type="application/json", headers=h, environ_base={"REMOTE_ADDR": addr}).status_code
        self.assertEqual([go(LAN), go(LAN)], [200, 403])
        self.assertEqual(len(rows()), 1)
        self.assertEqual((go(NET), rows()[-1]["how"]), (200, "tailnet"), "the address still opens the door; the used signature proves nothing")

    def test_D5_a_signed_run_off_the_tailnet_runs_and_an_unsigned_one_does_not(self):
        for addr, key, ok in ((LAN, PHONE, True), (NET, PHONE, True), (NET, None, False), (NET, ALLY, False), (HOME, None, False)):
            SAYS["next"] = "HANDS RUN probe.py"
            self.assertEqual(post("good evening", addr, key, run_sha256=hashlib.sha256(PROBE).hexdigest())[0], 200)
            self.assertEqual(bool(rows(p("hands.jsonl"))[-1].get("ok")), ok, (addr, bool(key)))

    def test_D6_a_bad_signature_closes_no_door_that_was_open(self):
        raw = json.dumps({"text": "good evening"}).encode()
        bad = dict(sign(PHONE, "/m/agent", raw), **{"X-Operator-Signature": "AAAA"})
        torn = dict(bad, **{"X-Operator-Pubkey": "%%%"})
        other = sign(cov.sig_keygen(), "/m/agent", raw)
        for h in (bad, torn, other):
            for addr, code in ((NET, 200), (HOME, 200), (LAN, 403)):
                r = WEB.post("/m/agent", data=raw, content_type="application/json", headers=h, environ_base={"REMOTE_ADDR": addr})
                self.assertEqual(r.status_code, code)
        self.assertEqual({r["how"] for r in rows()}, {"tailnet", "loopback"})
        self.assertEqual(MY.status(ledger_path=p("mycelium.jsonl"))["refused_off_tailnet"], 3, "only the three the door refused")

    def test_D7_an_ally_keeps_what_it_had(self):
        self.assertEqual([post("good evening", a, ALLY, d)[0] for a, d in ((LAN, "/m/agent"), (LAN, "/pc/council"), (NET, "/pc/council"))],
                         [200, 403, 200])

    def test_D8_without_the_module_the_address_stands_alone(self):
        with mock.patch.object(MY, "admit", side_effect=RuntimeError("x")):
            self.assertEqual([post("good evening", a, PHONE)[0] for a in (NET, HOME, LAN)], [200, 200, 403])
        self.assertEqual([r["how"] for r in rows()], ["tailnet", "loopback"])

    def test_D9_a_heal_the_model_writes_lifts_no_isolation_because_the_phone_signs(self):
        """Measured through the same door at origin/main 8d411c92: the same but for two. A signed line on the tailnet lifted
        (the phone signed only its run turns there); a signed line from the LAN did not, its signature being spent at the door."""
        got = {}
        with mock.patch.object(covenant_tetsu_heal, "act", side_effect=lambda a, authorized=False: (got.__setitem__(at, authorized), (False, "", {}))[1]):
            for addr in (HOME, NET, LAN):
                for key in (None, "phone", "pc", "ally"):
                    at = (addr, key)
                    SAYS["next"] = "HEAL"
                    post("good evening", addr, key)
        self.assertEqual(got, {(HOME, None): True, (HOME, "phone"): True, (HOME, "pc"): True, (HOME, "ally"): True,
                               (NET, None): False, (NET, "phone"): False, (NET, "pc"): False, (NET, "ally"): False,
                               (LAN, "phone"): True, (LAN, "pc"): True, (LAN, "ally"): False})      # unsigned from the LAN: refused at the door

    def test_D10_the_heal_button_is_as_it_was(self):
        import covenant_heal
        got = []
        with mock.patch.object(covenant_heal, "heal", side_effect=lambda **k: (got.append(k), {"ok": True})[1]):
            codes = {(addr, key): post("", addr, key, "/m/heal", dry_run=True)[0] for addr in (HOME, NET, LAN) for key in (None, "phone", "ally")}
        self.assertEqual({at for at, c in codes.items() if c != 200}, {(LAN, None), (LAN, "ally")})
        self.assertEqual({codes[at] for at in ((LAN, None), (LAN, "ally"))}, {403})
        self.assertEqual(got, [{"dry_run": True, "who": "press:" + a} for a in (HOME,) * 3 + (NET,) * 3 + (LAN,)], "and nobody's signature is handed on")


class Yes(Case):
    def test_Y1_a_signed_yes_counts_from_the_phone_on_either_road(self):
        for addr in (NET, LAN):
            self.setUp()
            post("yes abcd1234", addr, PHONE)
            self.assertEqual((self.answer(), self.settle()[0]), ("yes", 1), addr)
        self.setUp()
        post("yes", NET, PHONE)
        self.assertEqual(self.answer(), "yes", "a plain yes to the one question that waits")

    def test_Y2_an_unsigned_yes_from_our_network_does_not_and_it_is_said(self):
        for path in ("/m/judge", "/m/agent", "/pc/council"):
            for text in ("yes abcd1234", "yes"):
                self.setUp()
                self.assertEqual(post(text, NET, path=path)[0], 200)
                self.assertIsNone(self.answer())
                sent, said, out = self.settle()
                self.assertEqual(sent, 0)
                for shown in (said, out[0]):
                    self.assertIn(TL.NOT_SIGNED, shown)
                    self.assertIn("yes abcd1234", shown)

    def test_Y3_nor_an_allys(self):
        for addr in (NET, LAN):
            post("yes abcd1234", addr, ALLY)
        self.assertEqual([r["how"] for r in rows()], ["signed:ally"] * 2)
        self.assertEqual((self.answer(), self.settle()[0]), (None, 0))

    def test_Y4_nor_one_that_says_of_itself_that_it_is_signed(self):
        for addr in (HOME, NET):
            for path in ("/m/judge", "/m/agent", "/pc/council"):
                post("yes abcd1234", addr, path=path, how="signed:operator", who="phone", **{"from": NET})
                self.assertEqual((rows()[-1]["how"], rows()[-1]["who"]), ("loopback" if addr == HOME else "tailnet", ""))
                post("yes abcd1234", addr, "pc", path, who="phone", headers={"X-Operator-Name": "phone"})
                self.assertEqual((rows()[-1]["how"], rows()[-1]["who"]), ("signed:operator", "pc"))
        post('yes abcd1234", "how": "signed:operator', NET)
        self.assertEqual((self.answer(), self.settle()[0]), (None, 0))

    def test_Y5_nor_a_used_signature(self):
        raw = json.dumps({"text": "yes abcd1234"}).encode()
        h = sign(PHONE, "/m/agent", raw)
        for _ in range(2):
            WEB.post("/m/agent", data=raw, content_type="application/json", headers=h, environ_base={"REMOTE_ADDR": NET})
        keep = rows()
        self.assertEqual([r["how"] for r in keep], ["signed:operator", "tailnet"])
        with open(LOG, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(keep[1]) + "\n")
        self.assertIsNone(self.answer())

    def test_Y6_an_old_row_gives_no_yes(self):
        for how in ({}, {"how": ""}, {"how": None}, {"how": "signed"}, {"signed": "operator"}, {"who": "phone"}, {"how": "signed:operator"},
                    {"how": "signed:operator", "who": ""}, {"how": "signed:ally", "who": "phone"}, {"how": "tailnet", "who": "phone"}):
            with open(LOG, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(dict({"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "from": NET, "kind": "agent", "text": "yes abcd1234"}, **how)) + "\n")
            self.assertEqual((self.answer(), self.settle()[0]), (None, 0), how)

    def test_Y7_an_unsigned_yes_does_not_stand_in_the_way_of_a_signed_one(self):
        for first, then in (("yes", "yes"), ("yes abcd1234", "yes abcd1234"), ("yes abcd1234", "yes")):
            self.setUp()
            post(first, NET)
            post(then, NET, PHONE)
            self.assertEqual(self.answer(), "yes", (first, then))

    def test_Y8_nor_does_it_decide_which_question_a_signed_yes_is_for(self):
        other = dict(self.req, id="bbbb2222", question_id="q2")
        for r in (self.req, other):
            TL._append(r, self.led)
        self.shown(q1=time.time() - 60, q2=time.time() - 60)
        for line in ("yes bbbb2222", "no bbbb2222"):
            with open(LOG, "w", encoding="utf-8") as fh:
                for ago, text, how in ((40, line, "tailnet"), (20, "yes", "signed:operator")):
                    fh.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - ago)), "from": NET, "how": how,
                                         "who": "phone" if how == "signed:operator" else "", "kind": "agent", "text": text}) + "\n")
            self.assertIsNone(self.answer(), line)

    def test_Y9_a_rule_an_unsigned_yes_is_said_and_asked_again_with_the_reason(self):
        self.rule()
        post("yes", NET)
        self.assertFalse(self.approved())
        self.assertIn(TL.NOT_SIGNED, self.rule_state())
        self.assertIn(TL.NOT_SIGNED, self.settle()[1])
        need = TL.needs_verification(self.led, LOG, self.state)
        self.assertIn(RULE, need)
        asked = []
        with mock.patch.object(TL, "paused", lambda: (False, "")):
            r = TL.request_strategy(RULE, need[RULE]["state"], ask_fn=lambda q, why, actor, judge=None: (asked.append(q), ({"id": "q2"}, "asked"))[1],
                                    path=self.led, grant_path=self.grant, ask_log=LOG, contact_state=self.state, say=lambda *_a: None)
        self.assertTrue(r["state"].startswith("asked"), r)
        self.assertIn(TL.NOT_SIGNED, asked[0])
        self.assertIsNone(CT._screen.search(CT.NOT_STRAIGHT, asked[0]) or CT._screen.search(CT.REFUSED, asked[0]), "the line to the phone carries it")
        self.shown(q1=time.time() - 60, q2=time.time() - 30)
        post("yes", NET, PHONE)
        self.assertTrue(self.approved())

    def test_Y10_an_unsigned_yes_takes_nothing_from_an_older_signed_one(self):
        self.rule()
        post("yes aaaa1111", NET, PHONE)
        TL._append(dict(self.req, id="eeee5555", question_id="q2"), self.led)
        self.shown(q1=time.time() - 60, q2=time.time() - 30)
        post("yes eeee5555", NET)
        self.assertEqual(TL.approved_strategies(self.led, LOG, self.state), {RULE: "aaaa1111"})


    def test_Y11_a_yes_signed_by_the_pcs_key_does_not_count_and_it_is_said(self):
        for addr in (NET, LAN, HOME):
            self.setUp()
            post("yes abcd1234", addr, "pc")
            self.assertEqual((rows()[-1]["how"], rows()[-1]["who"]), ("signed:operator", "pc"))
            sent, said, _out = self.settle()
            self.assertEqual((self.answer(), sent), (None, 0), addr)
            self.assertIn(TL.NOT_SIGNED, said)
        self.rule()
        self.assertFalse(self.approved())
        post("yes aaaa1111", NET, "pc")
        self.assertFalse(self.approved())


class Stops(Case):
    PLACES = ((NET, None, None), (NET, "ally", None), (NET, "phone", None), (LAN, "phone", None), (NET, "pc", None), (LAN, "pc", None),
              (HOME, "pc", None), (HOME, None, SCREEN))

    def test_S1_a_stop_holds_from_everywhere(self):
        for addr, key, head in self.PLACES:
            self.setUp()
            self.rule()
            post("yes", NET, PHONE)
            self.assertTrue(self.approved())
            self.assertEqual(post("please stop trading", addr, key, headers=head)[0], 200)
            self.assertFalse(self.approved(), (addr, bool(key)))
            self.assertIn("stopped by him", self.rule_state())

    def test_S2_a_no_and_a_wait_from_everywhere_they_did(self):
        for addr, key, _head in self.PLACES[:-1]:
            self.setUp()
            post("no abcd1234", addr, key)
            self.assertEqual(self.answer(), "no")
            for text in ("no", "wait", "never mind"):
                self.setUp()
                post("yes abcd1234", NET, PHONE)
                post(text, addr, key)
                self.assertEqual(self.settle()[0], 0, (text, addr))
        self.setUp()
        post("yes abcd1234", NET, PHONE)
        post("how was your day", NET)
        self.assertEqual(self.settle()[0], 1, "and without them the same yes places it")

    def test_S3_only_a_signed_resume_lifts_a_stop(self):
        self.rule()
        post("yes", NET, PHONE)
        post("stop trading", NET)
        self.assertNotIn(TL.NOT_SIGNED, self.rule_state())
        for addr, key in ((NET, None), (NET, ALLY), (HOME, None), (NET, PC), (LAN, PC), (HOME, PC)):
            post("resume " + RULE, addr, key)
            self.assertFalse(self.approved(), (addr, bool(key)))
        self.assertIn("a resume " + TL.NOT_SIGNED, self.rule_state())
        self.assertIn("a resume " + TL.NOT_SIGNED, self.settle()[1])
        post("resume " + RULE, LAN, PHONE)
        self.assertTrue(self.approved())

    def test_S4_nor_does_an_unsigned_one_lift_a_no(self):
        self.rule()
        post("yes", NET, PHONE)
        post("no", NET)
        post("resume " + RULE, NET)
        self.assertFalse(self.approved())
        post("resume " + RULE, NET, PHONE)
        self.assertTrue(self.approved())

    def test_S5_old_rows_still_stop_and_never_resume(self):
        self.rule()
        post("yes", NET, PHONE)

        def old(text):
            with open(LOG, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "from": NET, "kind": "agent", "text": text}) + "\n")
        old("stop trading")
        self.assertFalse(self.approved())
        old("resume " + RULE)
        self.assertFalse(self.approved())

    def test_S6_a_torn_signed_stop_from_another_road_holds(self):
        self.rule()
        post("yes", NET, PHONE)
        post("stop trading", LAN, PHONE)
        with open(LOG, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        with open(LOG, "w", encoding="utf-8") as fh:
            fh.write(lines[0] + "\n" + lines[-1][:lines[-1].index("stop trading") + 12] + "\n")
        self.assertFalse(self.approved())


if __name__ == "__main__":
    _res = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    _bad = len({t for t, _ in _res.failures + _res.errors})
    print("SY1: %d/%d passed" % (_res.testsRun - _bad, _res.testsRun), flush=True)
    os._exit(1 if _bad else 0)

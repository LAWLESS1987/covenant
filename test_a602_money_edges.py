"""A602 -- the edges of Tetsu's money path and of the earn service: nothing is refused less than before.

  B  a signal is read on a bar of today only, and one bar raises one order
  S  a live order is written down before it is sent; a lost answer is unknown, is never sent again, and holds the rule
  C  an order cap of 0 is a cap of nothing
  O  the overfitting test compares the rules on the same days, and no later day reaches an earlier one
  L  earn: only a definite no is a no; a payment whose answer was lost is never followed by a second charge for the same job
  E  earn: an unread pause is a pause; the payer confirmed is the payer screened; one buyer and one input is one charge;
     a kept result is the result of the offer it was paid for
  R  a receipt is signed with the published key or not at all, and an unsigned one says so
  X  one XRP spend record wherever it is run from; a hold is given back on a named rejection only
  W  a web page cannot seal

Venues, the payment service, the gate and the XRP ledger are stand-ins; keys are made up here; files are temporary. An audit
hook refuses every connection off this machine and every read of the real receipt key, and the last check is that neither was tried.
What this cannot see: what a real venue, payment service or ledger answers."""
import base64
import contextlib
import http.client
import io
import itertools
import json
import os
import random
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
from http.server import HTTPServer
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "sentinel_witness"))

TRIED = []


def _watch(event, args):
    if event == "socket.connect" and str((args[1] or ("",))[0] if isinstance(args[1], tuple) else args[1]) not in ("127.0.0.1", "::1", "localhost"):
        TRIED.append(str(args[1]))
        raise OSError("A602: no connection leaves this test")
    if event == "socket.getaddrinfo" and str(args[0]) not in ("127.0.0.1", "::1", "localhost", "None", ""):
        TRIED.append(str(args[0]))
        raise OSError("A602: no connection leaves this test")
    if event == "open" and isinstance(args[0], str) and os.path.basename(args[0]) == "receipt_signer.key" \
            and os.path.dirname(os.path.abspath(args[0])) == os.path.join(HERE, "ops"):
        TRIED.append("the real receipt key")
        raise PermissionError("A602: the real key is not read here")


sys.addaudithook(_watch)

import covenant_backtest as BT             # noqa: E402
import covenant_earn as E                  # noqa: E402
import covenant_pause as PA                # noqa: E402
import covenant_receipt as R               # noqa: E402
import covenant_tetsu_live as TL           # noqa: E402
import covenant_xrp_mainnet as XM          # noqa: E402
import covenant_xrp_signer as XS           # noqa: E402
import guards                              # noqa: E402
import seal_service as SEAL                # noqa: E402
import strategy_cross_sectional as CS     # noqa: E402
import strategy_lab as L                   # noqa: E402
import strategy_validate as SV             # noqa: E402
import venues                              # noqa: E402

RULE = "sma_cross 8/48"
NOW = 1790000000.0
DAY = 86400.0


def quiet(*_a, **_k):
    return None


class Tmp(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="a602_")
        self.addCleanup(shutil.rmtree, self.d, True)

    def f(self, name, body=None):
        p = os.path.join(self.d, name)
        if body is not None:
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(body if isinstance(body, str) else json.dumps(body))
        return p


class Venue:
    def __init__(self, answer=None, look=None):
        self.calls, self.answer, self.look = [], answer, look

    def meta(self, sym):
        return {"product_id": sym}

    def best_bid_ask(self, _p):
        return 99.0, 100.0

    def place(self, sym, side, qty, live=False):
        if self.look:
            self.look()
        self.calls.append((sym, side, qty, live))
        if self.answer is not None:
            raise self.answer
        return {"txid": "stub"}


class Live(Tmp):
    """A rule he said yes to an hour ago, and a made-up price series."""
    def setUp(self):
        super().setUp()
        self.led, self.g = self.f("led", ""), self.f("grant", {"granted": True, "words": "yes"})
        self.log, self.state = self.f("log", ""), self.f("state", {"seen": {"q1": NOW - 3610}})
        TL._append({"kind": "request", "id": "aaaa1111", "scope": "strategy", "strategy": RULE, "state": "asked", "question_id": "q1"}, self.led)
        TL._append({"kind": "strategy_yes", "request": "aaaa1111", "strategy": RULE}, self.led)
        with open(self.log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(NOW - 3600)), "from": "100.64.0.9", "how": "signed:operator", "who": "phone", "kind": "agent", "text": "yes"}) + "\n")
        for name, fake in (("paused", lambda: (False, "")), ("max_order_usd", lambda: 25.0), ("GRANT", self.g),
                           ("approved_strategies", lambda *a, **k: {RULE: "aaaa1111"})):       # his yes, renewed each night (A579 tests the rest)
            p = mock.patch.object(TL, name, fake)
            p.start()
            self.addCleanup(p.stop)

    def series(self, last, name="SOL"):
        rows = ["timestamp,date,open,high,low,close,vwap,volume,count"] + ["%d,x,10,11,9,10,10,1,1" % (last - DAY * k) for k in range(5, -1, -1)]
        return {name: self.f(name + ".csv", "\n".join(rows) + "\n")}

    def signals(self, last, now=NOW, sig=1, name="SOL"):
        return TL.signals(rules=[(RULE, lambda v, p: sig, [name])], files=self.series(last, name), path=self.led, ask_log=self.log,
                          contact_state=self.state, preconditions=lambda o: [], now=now, say=quiet)

    def settle(self, venue=None, dry_run=False, now=NOW, say=quiet):
        venue = venue or Venue()
        out = TL.settle(dry_run=dry_run, venue=venue, path=self.led, grant_path=self.g, preconditions=lambda o: [], ask_log=self.log,
                        contact_state=self.state, now=now, say=say)
        return venue, out

    def order(self, rid="bbbb2222", side="buy", sym="SOL", **k):
        TL._append(dict({"kind": "request", "id": rid, "side": side, "sym": sym, "usd": 25.0, "state": "covered",
                         "covered": "aaaa1111", "strategy": RULE, "question_id": None}, **k), self.led)
        return rid

    def orders(self):
        return [r for r in TL._rows(self.led) if r.get("kind") == "request" and r.get("scope") != "strategy"]

    def kinds(self, rid):
        return [r["kind"] for r in TL._rows(self.led) if r.get("request") == rid]


class Bars(Live):
    def test_B1_three_nights_on_an_old_bar_raise_nothing(self):
        for night in range(3):
            out = self.signals(NOW - 100 * DAY, NOW + night * DAY)
            self.assertIn("days old", out[0]["note"])
        self.assertEqual(self.orders(), [])

    def test_B2_where_the_line_is(self):
        for age, n in ((2.1, 0), (-1.0, 0), (-20000.0, 0), (1.9, 1)):
            self.signals(NOW - age * DAY)
            self.assertEqual(len(self.orders()), n, age)

    def test_B3_one_bar_one_order_and_a_new_bar_another(self):
        for _ in range(3):
            self.signals(NOW - 3600)
        self.assertEqual(len(self.orders()), 1)
        self.signals(NOW - 3600, sig=-1)
        self.assertEqual(len(self.orders()), 1, "the same bar, whatever the side")
        self.signals(NOW - 1800)
        self.signals(NOW - 1800, name="ADA")
        self.assertEqual([r["sym"] for r in self.orders()], ["SOL", "SOL", "ADA"])

    def test_B4_an_order_whose_bar_has_grown_old_is_not_placed(self):
        self.signals(NOW - 1.9 * DAY)
        v, out = self.settle(now=NOW + 0.5 * DAY)
        self.assertEqual((v.calls, "days old" in out[0]["outcome"]), ([], True))
        self.signals(NOW - 1.8 * DAY)
        self.assertEqual(len(self.settle()[0].calls), 1, "the same order in time")

    def test_B5_a_refused_request_does_not_use_up_the_bar(self):
        with mock.patch.object(TL, "paused", lambda: (True, "x")):
            self.signals(NOW - 3600)
        self.signals(NOW - 3600)
        self.assertEqual([r["state"].split(" ")[0] for r in self.orders()], ["refused:", "covered"])

    def test_B6_a_bar_with_no_date(self):
        for bar in (None, "x", float("nan"), float("inf")):
            self.assertTrue(TL.bar_too_old(bar, NOW), bar)


LOST = [venues.VenueError("no response: TimeoutError: x"), venues.VenueError("unreachable: x"), venues.VenueError("response was not JSON"),
        venues.VenueError("HTTP 502: x"), venues.VenueError("HTTP 408: x"), venues.VenueError("HTTP 409: x"), RuntimeError("HTTP 400: x"), OSError("x")]
NAMED = [venues.VenueRefused("whatever it says"), venues.VenueError("HTTP 400: {}"), venues.VenueError("HTTP 403: x"), venues.VenueError('coinbase refused: {"success": false}'),
         venues.VenueError("SOL: 0.1 is below Coinbase's minimum 1.0"), venues.VenueError("SOL: quantity rounds to zero at the product's base increment 1")]


class Sent(Live):
    def test_S1_written_before_it_is_sent(self):
        rid, seen = self.order(), []
        self.settle(Venue(look=lambda: seen.append(self.kinds(rid)[-1])))
        self.assertEqual((seen, self.kinds(rid)[-1]), (["placing"], "placed"))
        rid2 = self.order("cccc3333", sym="ADA")
        real = TL._append

        def full(row, path=None):
            if row["kind"] == "placing":
                raise OSError("disk full")
            return real(row, path)
        with mock.patch.object(TL, "_append", full):
            v, _ = self.settle()
        self.assertEqual((v.calls, self.kinds(rid2)[-1]), ([], "not_placed"), "what cannot be written is not sent")

    def test_S2_a_lost_answer_is_unknown_and_is_never_sent_again(self):
        for i, e in enumerate(LOST):
            rid = self.order("dddd%04d" % i, sym="S%d" % i)
            v, out = self.settle(Venue(e))
            self.assertEqual((len(v.calls), self.kinds(rid)[-1]), (1, "unknown"), e)
            self.assertTrue(out[-1]["outcome"].startswith("UNKNOWN"), out)
            self.assertEqual(self.settle()[0].calls, [], e)
        self.assertEqual(set(TL.unsure(self.led)), {"dddd%04d" % i for i in range(len(LOST))})

    def test_S3_a_no_by_name_is_a_no(self):
        for i, e in enumerate(NAMED):
            rid = self.order("eeee%04d" % i)
            self.settle(Venue(e))
            self.assertEqual(self.kinds(rid)[-1], "not_placed", e)
        self.assertEqual(TL.unsure(self.led), {})

    def test_S4_a_stop_between_the_order_and_its_row(self):
        rid = self.order()
        with self.assertRaises(KeyboardInterrupt):
            self.settle(Venue(KeyboardInterrupt()))
        said = []
        v, _ = self.settle(say=said.append)
        self.assertEqual((v.calls, self.kinds(rid)[-1]), ([], "placing"))
        self.assertTrue(any(rid in s and "--looked" in s for s in said), "he is told every time until somebody looks")

    def test_S5_the_rule_waits_for_a_look(self):
        rid = self.order()
        self.settle(Venue(LOST[0]))
        out = self.signals(NOW - 3600)
        self.assertEqual((len(self.orders()), "waits for a look" in out[0]["note"]), (1, True))
        self.order("ffff0001")                                    # raised before, still open
        self.order("ffff0002", sym="ADA")
        v, _ = self.settle()
        self.assertEqual([c[0] for c in v.calls], ["ADA"], "the other asset is not held")
        for bad in (("ffff0002", True, "x"), (rid, True, ""), (rid, "yes", "x"), ("nope", False, "x")):
            with self.assertRaises(ValueError):
                TL.looked(*bad, path=self.led)
        self.assertEqual(TL.bought_under(RULE, "SOL", self.led), 0.0)
        TL.looked(rid, True, "it is in the order list, filled", self.led)
        self.assertEqual(TL.bought_under(RULE, "SOL", self.led), 0.25, "what it holds is known again, so it can be sold")
        self.assertEqual(self.settle()[0].calls, [])
        self.order("ffff0003")
        self.assertEqual(len(self.settle()[0].calls), 1)

    def test_S6_not_booked_frees_the_rule_and_not_the_order(self):
        rid = self.order()
        self.settle(Venue(LOST[1]))
        TL.looked(rid, False, "no such order", self.led)
        self.assertEqual((TL.unsure(self.led), TL.bought_under(RULE, "SOL", self.led), self.settle()[0].calls), ({}, 0.0, []))

    def test_S7_a_dry_run_sends_nothing_and_says_nothing_was_sent(self):
        rid = self.order()
        v, _ = self.settle(Venue(), dry_run=True)
        self.assertEqual((v.calls[0][3], self.kinds(rid)), (False, ["yes", "placed"]))
        rid = self.order("abab0001")
        self.settle(Venue(LOST[0]), dry_run=True)
        self.assertEqual((self.kinds(rid)[-1], TL.unsure(self.led)), ("not_placed", {}))

    def test_S8_a_row_after_a_torn_line_is_on_record(self):
        with open(self.led, "a", encoding="utf-8") as fh:
            fh.write('{"kind": "yes", "requ')
        rid = self.order()
        self.assertEqual(len(self.settle()[0].calls), 1)
        self.assertEqual(self.kinds(rid)[-1], "placed")


class Cap(Tmp):
    def test_C1_nought_is_nought(self):
        for cfg, want in (({"max_order_usd": 0}, 0.0), ({"max_order_usd": -5}, 0.0), ({"max_order_usd": float("nan")}, 0.0), ({"max_order_usd": float("inf")}, 0.0),
                          ({"max_order_usd": "x"}, 0.0), ({}, 25.0), ({"max_order_usd": None}, 25.0), ({"max_order_usd": 10}, 10.0)):
            with mock.patch.object(guards, "load_config", lambda c=cfg: c):
                self.assertEqual(TL.max_order_usd(), want, cfg)
        with mock.patch.object(guards, "load_config", side_effect=RuntimeError("x")):
            self.assertEqual(TL.max_order_usd(), 0.0)

    def test_C2_and_nothing_is_raised_under_it(self):
        g, asked = self.f("g", {"granted": True, "words": "w"}), []

        def go(cap, usd):
            with mock.patch.object(guards, "load_config", lambda: {"max_order_usd": cap}), mock.patch.object(TL, "paused", lambda: (False, "")):
                return TL.request("buy", "SOL", usd, "w", ask_fn=lambda *a, **k: (asked.append(a) or {"id": "q"}, "ok"), path=self.f("l"), grant_path=g,
                                  preconditions=lambda o: [], say=quiet)["state"]
        self.assertTrue(go(0, 5).startswith("refused"))
        self.assertTrue(go(25, float("nan")).startswith("refused"))
        self.assertTrue(go(25, float("inf")).startswith("refused"))
        self.assertEqual(asked, [])
        self.assertEqual(go(25, 5), "asked")


class Overfit(unittest.TestCase):
    def setUp(self):
        rnd = random.Random(7)
        self.days = [rnd.gauss(0.0, 0.02) * (1 + i // 60) for i in range(500)]
        self.rules = {n: [x * rnd.gauss(1.0, 1.0) for x in self.days] for n in "abcde"}
        self.late = {n: self.rules[n][s:] for n, s in zip("abcde", (0, 30, 60, 100, 180))}

    def test_O1_one_rule_under_three_start_dates_is_one_rule(self):
        for a, b, c in ((0, 50, 100), (14, 80, 202)):
            self.assertEqual(SV.pbo({"a": self.days[a:], "b": self.days[b:], "c": self.days[c:]})[0], 0.0)

    def test_O2_the_same_answer_as_when_the_days_are_cut_first(self):
        self.assertEqual(SV.pbo(self.late), SV.pbo({n: r[180:] for n, r in self.rules.items()}))
        self.assertEqual(SV.pbo(self.late)[1], 70)

    def test_O3_a_day_only_some_rules_have_changes_nothing(self):
        longer = {n: ([9.0, -0.5] * 90)[:180 - s] + r[180 - s:] for (n, r), s in zip(self.late.items(), (0, 30, 60, 100, 180))}
        self.assertEqual(SV.pbo(longer), SV.pbo(self.late))

    def test_O4_the_real_returns_end_on_one_day_and_no_later_bar_reaches_an_earlier_one(self):
        rnd, px, bars = random.Random(3), 100.0, []
        for i in range(320):
            o, px = px, px * (1 + rnd.gauss(0, 0.03))
            bars.append(BT.Bar(i * DAY, o, max(o, px) * 1.01, min(o, px) * 0.99, px, 1.0))
        bt = BT.Backtester(cost=BT.CostModel(taker_fee_bps=40, spread_bps=5, slippage_bps=5, min_notional=5), capital=25.0)
        for name, strat, warm in (L.build_grid() + SV.risk_grid())[::9]:
            full = bt.run(bars, strat, warmup=warm, label=name).returns
            self.assertEqual(len(full), len(bars) - 1 - warm, "one return a day from the warm-up to the last bar: " + name)
            for k in (250, 300):
                short = bt.run(bars[:k], strat, warmup=warm, label=name).returns
                self.assertEqual(short, full[:len(short)], "a return changed when later bars were added: " + name)


    def test_O5_the_cross_sectional_copy_too(self):
        for a, b, c in ((0, 50, 100), (14, 80, 202)):
            self.assertEqual(CS.pbo({"a": self.days[a:], "b": self.days[b:], "c": self.days[c:]}), 0.0)
        self.assertEqual(CS.pbo(self.late), CS.pbo({n: r[180:] for n, r in self.rules.items()}))
        dates = ["2026-%04d" % i for i in range(300)]
        rnd, series = random.Random(5), {}
        for sym in "ABCDEFG":
            px, series[sym] = 100.0, {}
            for d in dates:
                px *= 1 + rnd.gauss(0, 0.03)
                series[sym][d] = px
        for v in CS.grid()[::23]:
            full = CS.run(series, dates, *v)
            self.assertEqual(len(full), len(dates) - 1 - (v[0] + v[3] + 1), "one return a day to the last day")
            self.assertEqual(CS.run(series, dates[:200], *v), full[:200 - 1 - (v[0] + v[3] + 1)], "a later day reached an earlier one")


PAY_TO, PAYER, OTHER = "0x" + "12" * 20, "0x" + "3a" * 20, "0x" + "56" * 20


class Facilitator:
    def __init__(self, payer="as signed"):
        self.payer, self.settled, self.hold, self.fail, self.says = payer, [], None, 0, None

    def verify(self, payload, _reqs):
        out = {"isValid": True, "payer": payload["payload"]["authorization"]["from"] if self.payer == "as signed" else self.payer}
        return out if self.payer != "absent" else {"isValid": True}

    def settle(self, payload, reqs):
        self.settled.append(payload["payload"]["authorization"]["nonce"])
        if self.hold:
            self.hold.wait(30)
        if isinstance(self.says, BaseException):
            raise self.says
        if self.says is not None:
            return self.says
        if self.fail:
            self.fail -= 1
            return {"success": False, "errorReason": "invalid_transaction_state", "transaction": "", "network": reqs["network"]}
        return {"success": True, "transaction": "0x" + "ab" * 32, "network": reqs["network"], "payer": PAYER}


class Stand(Tmp):
    def setUp(self):
        super().setUp()
        self.g = self.f("grant", {"granted": True, "by": "the test", "pay_to": PAY_TO, "network": "eip155:84532", "facilitator_url": "http://stub.invalid",
                                  "seed_usd": 100, "contact": "t@example.invalid", "rate_per_minute": 1000, "workers": 4, "tetsu_share": {"pct": 50, "words": "stand-in"}})
        self.fac, self.n, self.acts, self.told, self.worked = Facilitator(), itertools.count(1), [], [], []
        self.gate = types.SimpleNamespace(decide=lambda t: (self.acts.append(t) or {"state": "clean", "message": "ok", "judge": "stub:0", "ms": 1}))
        p = mock.patch.object(E, "_sign_receipt", quiet)
        p.start()
        self.addCleanup(p.stop)
        for offer in ("receipt", "shape"):                                                # the work itself is a stand-in, one per offer
            p = mock.patch.dict(E.OFFERS[offer], {"fn": lambda b, c, o=offer: self.worked.append(o) or {"from": o, "checked": "x"}})
            p.start()
            self.addCleanup(p.stop)
        self.app = self.start()
        self.app.design("receipt")
        self.app.design("shape")
        self.acts.clear()

    def start(self):
        """the service, started on the ledger as it is"""
        self.app = E.App(gate=self.gate, facilitator=self.fac, ledger=self.f("ledger"), grant_path=self.g, say=lambda t, w: self.told.append(t), trials_dir=self.f("trials"),
                         paused_=lambda: (False, ""), sanctions_check_=lambda p: ("listed", "") if p == OTHER else ("ok", ""), funnel_path=self.f("funnel"))
        return self.app

    def later(self, hours):
        self.app.now = time.time() + hours * 3600

    def states(self):
        return [r["state"] for r in E._rows(self.app.ledger) if r.get("kind") == "job"]

    def post(self, text="see a.py:1", payer=PAYER, nonce=None, offer="receipt", expires=9999999999):
        g = E.grant(self.g)[0]
        reqs = E.requirements(offer, g)
        auth = {"from": payer, "to": g["pay_to"], "value": reqs["amount"], "validAfter": "1", "validBefore": str(expires), "nonce": nonce or "0x%064x" % next(self.n)}
        head = {"PAYMENT-SIGNATURE": base64.b64encode(json.dumps({"x402Version": 2, "accepted": reqs, "payload": {"signature": "0x", "authorization": auth}}).encode()).decode()}
        self.head = head
        return self.app.handle("POST", "/earn/" + offer, head, json.dumps({"text": text, "files": {"a.py": "x\n"}}).encode(), "http://127.0.0.1:1")

    def together(self, *calls, reach=1):
        """each call in its own thread; the payment service holds every settlement until `reach` of them are there at once"""
        self.fac.hold, out = threading.Event(), [None] * len(calls)

        def run(i, k):
            out[i] = self.post(**k)
        ts = [threading.Thread(target=run, args=(i, k)) for i, k in enumerate(calls)]
        for t in ts:
            t.start()
        end = time.time() + 8
        while len(self.fac.settled) < reach and time.time() < end:
            time.sleep(0.02)
        time.sleep(0.5)
        self.at_once = len(self.fac.settled)
        self.fac.hold.set()
        for t in ts:
            t.join(20)
        self.fac.hold = None
        return out


class Earn(Stand):
    def test_E1_a_pause_that_cannot_be_read_is_a_pause(self):
        with mock.patch.object(PA, "paused", side_effect=RuntimeError("x")):
            self.assertTrue(E.paused()[0])
        with mock.patch.dict(sys.modules, {"covenant_pause": None}):
            self.assertTrue(E.paused()[0])
        with mock.patch.object(PA, "PAUSE_DIR", self.d):
            self.assertFalse(E.paused()[0])

    def test_E2_the_payer_confirmed_is_the_payer_screened(self):
        for named in (OTHER, "", None, "absent"):
            self.fac.payer = named
            st, _h, b = self.post()
            self.assertEqual((st, b.get("code"), b.get("charged")), (403, "payer_mismatch", False), named)
        self.assertEqual((self.fac.settled, self.acts), ([], []), "no work and no settlement")
        self.assertEqual({r.get("state") for r in E._rows(self.app.ledger) if r.get("kind") == "job"}, {"refused_payer"})
        self.fac.payer = PAYER.upper().replace("0X", "0x")
        self.assertEqual(self.post()[0], 200, "the same address in other letters")

    def test_E3_two_signatures_for_one_job_are_one_charge(self):
        out = self.together({}, {}, {"payer": PAYER.upper().replace("0X", "0x")})
        self.assertEqual([r[0] for r in out], [200, 200, 200], out)
        self.assertEqual(len(self.fac.settled), 1)
        self.assertEqual(sum(bool(r[2].get("redelivered")) for r in out), 2)
        self.assertEqual(self.app.jobs, {})

    def test_E4_other_inputs_and_other_buyers_do_not_wait(self):
        out = self.together({"text": "one"}, {"text": "two"}, {"text": "one", "payer": "0x" + "78" * 20}, reach=3)
        self.assertEqual(([r[0] for r in out], self.at_once), ([200] * 3, 3))

    def test_E5_after_a_failed_first_the_second_is_served(self):
        self.fac.fail = 1
        out = self.together({}, {})
        self.assertEqual((sorted(r[0] for r in out), len(self.fac.settled)), ([200, 402], 2))

    def test_E6_waiting_too_long_charges_nothing_and_keeps_the_signature(self):
        with mock.patch.dict(E.TIMEOUT_S, {"receipt": 0.1}):
            out = self.together({"nonce": "0x01"}, {"nonce": "0x02"})
        late = [r for r in out if r[0] == 503]
        self.assertEqual((len(late), late[0][2]["charged"], len(self.fac.settled)), (1, False, 1))
        spare = "0x02" if self.fac.settled == ["0x01"] else "0x01"
        self.assertEqual((self.post(nonce=spare)[0], len(self.fac.settled)), (200, 1), "the unused signature is still good, and is not needed")

    def test_E7_one_input_two_offers_two_jobs(self):
        def ask():
            out = [self.post(offer=o)[2] for o in ("receipt", "shape")]
            return [b["result"]["from"] for b in out], [b["receipt"]["offer"] for b in out], [bool(b.get("redelivered")) for b in out], len(self.fac.settled)
        both = ["receipt", "shape"]
        self.assertEqual(ask(), (both, both, [False, False], 2))
        self.assertEqual(ask(), (both, both, [True, True], 2))
        self.start()
        self.assertEqual(ask(), (both, both, [True, True], 2), "after a restart")

    def old_file(self, change):
        with open(self.app.results_path, encoding="utf-8") as fh:
            rows = [json.loads(x) for x in fh]
        for r in rows:
            r.pop("offer", None)
            change(r)
        with open(self.app.results_path, "w", encoding="utf-8") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in rows))
        self.start()

    def test_E8_results_kept_before_the_offer_was_named(self):
        first, again = self.post()[2], None
        again = self.post()[2]
        self.assertTrue(again["redelivered"])
        ids = [r["id"] for r in E._rows(self.app.ledger) if r.get("kind") == "job"]
        for change in (lambda r: None, lambda r: (r.get("receipt") or {}).pop("offer", None)):        # its receipt names it; only the ledger does
            self.old_file(change)
            b = self.post()[2]
            self.assertEqual((b.get("redelivered"), b["result"]["from"], len(self.fac.settled)), (True, "receipt", 1))
            self.assertEqual([self.app.get("/earn/result/" + i, "")[0] for i in ids], [200, 200], "both ids still answer")
        self.assertEqual((self.post(offer="shape")[2]["result"]["from"], len(self.fac.settled)), ("shape", 2), "the other offer is another job")

        def nameless(r):
            if r.get("receipt"):
                r["receipt"] = {"id": "not-in-the-ledger"}
        self.old_file(nameless)
        st, _h, b = self.post()
        self.assertEqual((st, b.get("charged"), len(self.fac.settled)), (409, False, 2), "no offer anywhere: not guessed, and not charged over")
        self.assertEqual(self.app.get("/earn/result/" + b["id"], "")[0], 200)


TX = "0x" + "cd" * 32
NO_ANSWER = [{"success": False, "errorReason": "facilitator unreachable: TimeoutError: x", "transaction": ""}, {"success": False, "errorReason": "unexpected_settle_error"},
             {"success": False, "errorReason": "settlement_pending", "transaction": ""}, {"success": False, "errorReason": "a word we do not know"}, {},
             {"success": False, "errorReason": "insufficient_funds", "transaction": TX}, {"success": "true", "transaction": TX}, [], RuntimeError("x")]
A_NO = [{"success": False, "errorReason": "insufficient_funds", "transaction": ""}, {"success": False, "errorReason": "invalid_transaction_state", "transaction": TX}]


class Lost(Stand):
    """A settlement whose answer is lost."""
    def lose(self, says=None, **k):
        self.fac.says = NO_ANSWER[0] if says is None else says
        try:
            return self.post(**k)
        finally:
            self.fac.says = None

    def test_L1_not_charged_twice_told_plainly_and_shown_to_the_operator(self):
        for i, says in enumerate(NO_ANSWER):
            text, n = "job %d" % i, len(self.fac.settled)
            st, h, b = self.lose(says, text=text)
            self.assertEqual((st, b.get("charged"), "result" in b, "PAYMENT-REQUIRED" in h), (409, "unknown", False, False), says)
            self.assertIn("may have gone through", b["error"])
            self.assertEqual((self.states()[-1], b["id"] in self.told[-1], "--reconcile" in self.told[-1]), ("unknown", True, True))
            for restart in (False, True):
                if restart:
                    self.start()
                again = self.post(text=text)
                self.assertEqual((again[0], again[2]["id"], again[2]["charged"], "result" in again[2]), (409, b["id"], "unknown", False), says)
                got = self.app.get("/earn/result/" + b["id"], "")
                self.assertEqual((got[0], "result" in got[2]), (409, False))
            self.assertEqual(len(self.fac.settled), n + 1, says)
        st = E.status(self.app.ledger, self.g)
        self.assertEqual((st["unknown_jobs"], st["earned_jobs"], st["by_state"]["unknown"]), (len(NO_ANSWER), 0, len(NO_ANSWER)))
        said = []
        E.daily_report(lambda t, w: said.append(t), self.app.ledger, self.g)
        self.assertIn("%d payment(s) with NO KNOWN OUTCOME" % len(NO_ANSWER), said[0])
        self.assertEqual(self.post(text="job 0", offer="shape")[0], 200, "another offer, another job")
        self.assertTrue(E.chain_ok(self.app.ledger)[0])

    def test_L2_a_definite_no_is_a_no(self):
        for i, says in enumerate(A_NO):
            self.assertEqual((self.lose(says, text="n%d" % i)[0], self.states()[-1]), (402, "unsettled"))
            self.assertEqual((self.post(text="n%d" % i)[0], self.states()[-1]), (200, "earned"), "a fresh signature is charged, as before")
        self.assertEqual((len(self.worked), [t for t in self.told if "NOT KNOWN" in t]), (2, []), "and the work is not done twice")
        self.start()
        self.assertEqual(self.app.unsure, {})

    def test_L3_what_the_real_client_makes_of_a_lost_answer(self):
        def opener(e):
            def go(_req, timeout=None):
                raise e
            return E.Facilitator("http://stub.invalid", opener=go).settle({}, {"network": "n"})
        self.assertEqual(E.settle_outcome(opener(TimeoutError("x"))), "unknown")
        self.assertEqual(E.settle_outcome(opener(E.urllib.error.HTTPError("u", 502, "x", {}, io.BytesIO(b"<html>")))), "unknown")
        self.assertEqual(E.settle_outcome(opener(E.urllib.error.HTTPError("u", 400, "x", {}, io.BytesIO(json.dumps(A_NO[0]).encode())))), "unsettled")

    def test_L4_a_stop_while_it_was_settling(self):
        with self.assertRaises(BaseException):
            self.lose(KeyboardInterrupt())
        self.assertEqual(self.post()[0], 409, "in the same process")
        self.start()
        self.assertEqual((self.post()[0], len(self.fac.settled), "unknown" in self.states()), (409, 1, True))
        self.assertIn("NOT KNOWN", self.told[0])
        n = self.states().count("unknown")
        self.start()
        self.assertEqual((self.states().count("unknown"), n), (1, 1), "said once, not at every start")

    def test_L5_nothing_is_settled_that_could_not_be_written_down(self):
        real = E._append

        def full(row, path):
            if row.get("kind") == "settling":
                raise OSError("disk full")
            return real(row, path)
        with mock.patch.object(E, "_append", full):
            st, _h, b = self.post()
        self.assertEqual((st, b["charged"], self.fac.settled), (503, False, []))
        seen = []
        self.fac.settle = lambda p, r: seen.append(E._rows(self.app.ledger)[-1]["kind"]) or {"success": True, "transaction": TX}
        self.post()
        self.assertEqual(seen, ["settling"])

    def test_L6_his_word_that_it_went_through(self):
        rid = self.lose()[2]["id"]
        with self.assertRaises(ValueError):
            E.reconcile(rid, "earned", "I saw it", self.app.ledger)
        E.reconcile(rid, "earned", "the explorer shows " + TX, self.app.ledger)
        st, _h, b = self.post()
        self.assertEqual((st, b.get("redelivered"), b["result"]["from"], len(self.fac.settled)), (200, True, "receipt", 1))
        st, year = E.status(self.app.ledger, self.g), E.tax_year(time.strftime("%Y", time.gmtime()), self.app.ledger)
        self.assertEqual((st["unknown_jobs"], st["earned_jobs"], st["earned_usd"], year["receipts_count"]), (0, 1, 0.02, 1))
        self.assertEqual(E.tetsu_account(self.app.ledger, self.g)["earned_usd"], 0.02)
        self.start()
        self.assertTrue(self.post()[2].get("redelivered"))
        self.start()
        self.later(25)
        self.assertEqual((self.post()[0], len(self.fac.settled)), (200, 2), "delivered once: after its 24 hours it is a new purchase")

    def test_L7_his_word_that_it_did_not(self):
        rid = self.lose()[2]["id"]
        E.reconcile(rid, "failed", "no such transfer", self.app.ledger)
        self.assertEqual((self.app.get("/earn/result/" + rid, "")[0], self.start() and self.post()[2].get("redelivered"), len(self.fac.settled)), (409, None, 2))
        self.assertEqual(E.status(self.app.ledger, self.g)["earned_jobs"], 1)

    def test_L8_paid_and_never_delivered(self):
        rid = self.lose()[2]["id"]
        E.reconcile(rid, "earned", TX, self.app.ledger)
        self.later(25)
        st, _h, b = self.post()
        self.assertEqual((st, "owes you" in b["error"], len(self.fac.settled)), (409, True, 1))
        rid = self.lose(text="second")[2]["id"]
        E.reconcile(rid, "earned", TX, self.app.ledger)
        got = self.app.get("/earn/result/" + rid, "")
        self.assertEqual((got[0], got[2]["result"]["from"], self.states()[-1]), (200, "receipt", "redelivered"), "the id alone delivers it too")

    def chain(self, used, when, net="0x14a34", url="http://node.invalid"):
        with open(self.g, encoding="utf-8") as fh:
            g = json.load(fh)
        self.f("grant", dict(g, chain_rpc_url=url))
        self.asked = []

        def node(req, timeout=None):
            q = json.loads(req.data)
            self.asked.append((req.full_url, q["method"], q["params"]))
            return io.BytesIO(json.dumps({"result": {"eth_chainId": net, "eth_getBlockByNumber": {"number": "0x10", "timestamp": hex(when)},
                                                     "eth_call": used if isinstance(used, str) else "0x%064x" % used}[q["method"]]}).encode())
        p = mock.patch.object(E.urllib.request, "urlopen", node)
        p.start()
        self.addCleanup(p.stop)

    def test_L9_the_chain_is_asked_where_a_node_is_named(self):
        soon = int(time.time()) + 600
        cases = ((1, soon - 5, {}, 200, 1, "used: delivered, not charged"), (0, soon + 5, {}, 200, 2, "unused and expired: it never can be, so a fresh one is charged"),
                 (0, soon - 5, {}, 409, 1, "unused, and it still could be"), (0, soon + 5, {"net": "0x1"}, 409, 1, "another network"),
                 (0, soon + 5, {"url": ""}, 409, 1, "no node named"), ("0x", soon + 5, {}, 409, 1, "no answer of that shape"))
        for i, (used, when, k, want, charges, why) in enumerate(cases):
            n = len(self.fac.settled)
            self.lose(text="c%d" % i, expires=soon)
            self.chain(used, when, **k)
            st, _h, b = self.post(text="c%d" % i)
            self.assertEqual((st, len(self.fac.settled) - n), (want, charges), why)
            self.assertEqual(bool(b.get("redelivered")), i == 0, why)
            self.assertEqual(bool(self.asked), "url" not in k, why)
        row = [r for r in E._rows(self.app.ledger) if r.get("state") == "unknown"][0]
        self.chain(1, soon)
        self.assertTrue(E.authorization_used(row, "http://node.invalid"))
        self.assertEqual(self.asked[-1][2], [{"to": row["asset"], "data": "0xe94a0102" + "0" * 24 + PAYER[2:] + row["nonce"][2:]}, "0x10"])
        self.assertEqual({m for _u, m, _p in self.asked}, {"eth_chainId", "eth_getBlockByNumber", "eth_call"}, "reads only")
        self.assertEqual(E.status(self.app.ledger, self.g)["unknown_jobs"], 5, "'used' is not yet 'earned': that takes a transaction and his word")


try:
    import eth_account                     # noqa: F401 -- optional; without it no receipt can be signed at all
    CAN_SIGN = True
except ImportError:
    CAN_SIGN = False


@unittest.skipUnless(CAN_SIGN, "eth-account is not installed here: the signing checks did NOT run")
class Receipts(Tmp):
    def setUp(self):
        super().setUp()
        self.k, self.p = self.f("receipt_signer.key"), self.f("receipt_signer.pub.json")

    def signer(self):
        return R.load_or_create_signer(path=self.k, pub_path=self.p)

    def refused(self, *words):
        with self.assertRaises(Exception) as e:
            self.signer()
        self.assertEqual(type(e.exception).__name__, "SignerUnavailable")
        for w in words:
            self.assertIn(w, str(e.exception))
        return str(e.exception)

    def test_R1_a_clone_makes_no_key_of_its_own(self):
        self.f("receipt_signer.pub.json", {"address": PAYER})
        self.refused("not on this machine")
        self.assertFalse(os.path.exists(self.k))

    def test_R2_a_first_machine_makes_one_and_keeps_it(self):
        a = self.signer()
        self.assertEqual((self.signer().address, R.published_signer(pub_path=self.p)), (a.address, a.address))
        rec = {"id": "x"}
        self.assertTrue(R.verify(rec, R.sign(rec, self.signer()), allowed_signers=[a.address])[0])
        self.assertEqual(sorted(os.listdir(self.d)), ["receipt_signer.key", "receipt_signer.pub.json"])

    def test_R3_another_key_an_empty_one_and_a_broken_one(self):
        self.signer()
        self.f("receipt_signer.pub.json", {"address": PAYER})
        self.refused("not the published")
        self.f("receipt_signer.pub.json", "{")
        self.refused("not the published")
        self.f("receipt_signer.key", " \n")
        self.refused("empty")
        self.f("receipt_signer.key", "zz-not-a-key-zz")
        self.assertNotIn("zz-not", self.refused("does not hold a key"))

    def test_R4_a_crash_while_the_key_is_made_leaves_no_empty_file(self):
        with mock.patch.object(os, "replace", side_effect=OSError("power")), self.assertRaises(OSError):
            self.signer()
        self.assertEqual(os.listdir(self.d), [])

    def test_R5_an_unsigned_receipt_says_so_and_the_job_goes_on(self):
        self.f("receipt_signer.pub.json", {"address": PAYER})
        rec, err = {"id": "job1"}, io.StringIO()
        with mock.patch.object(R, "load_or_create_signer", self.signer), contextlib.redirect_stderr(err):
            E._sign_receipt(rec)
        self.assertNotIn("proof", rec)
        self.assertIn("no portable signature", rec["unsigned"])
        self.assertIn("job1 went out UNSIGNED", err.getvalue())


class Xrp(Tmp):
    def test_X1_one_spend_record_from_every_folder(self):
        import inspect
        d = {k: v.default for k, v in inspect.signature(XS.XRPSigner.send_xrp).parameters.items()}
        self.assertEqual((d["spend_ledger_path"], d["policy_path"]), (os.path.join(HERE, "xrp_spend_ledger.jsonl"), os.path.join(HERE, "xrp_mainnet_policy.json")))

    def send(self, result):
        """one mainnet payment of 5 XRP against stand-ins, with the real spend record in a temporary file"""
        led = XM.SpendLedger(self.f("spend%d" % len(os.listdir(self.d))))
        rid = led.reserve(5_000_000, 20_000_000, 50_000_000)
        s = object.__new__(XS.XRPSigner)
        s.network, s.is_mainnet, s.max_payment_xrp, s.client = "mainnet", True, 100.0, None
        s.wallet = types.SimpleNamespace(classic_address="rSELF")
        signed = types.SimpleNamespace(get_hash=lambda: "HASH")
        guard = {"classic_destination": "rDEST", "destination_tag": 1, "reservation_id": rid, "spend_ledger_path": led.path}
        with mock.patch.object(XM, "authorize_mainnet_payment", lambda **k: guard), mock.patch.object(XM, "validate_destination", lambda d: (d, None)), \
                mock.patch.object(XS.XRPSigner, "get_balance_xrp", lambda _s: 100.0), \
                mock.patch.multiple(XS, create=True, Payment=lambda **k: k, xrp_to_drops=lambda x: str(int(x * 1e6)), sign=lambda f, w: signed,
                                    autofill=lambda p, c: types.SimpleNamespace(fee="10", sequence=1),
                                    submit_and_wait=lambda sg, c: types.SimpleNamespace(result=result)):
            try:
                s.send_xrp("rDEST", 5.0, dry_run=False)
                said = ""
            except XS.XRPSignerError as e:
                said = str(e)
        return said, led.spent_today(), [r["state"] for r in led._read_unlocked()]

    def test_X2_no_definite_result_keeps_the_hold(self):
        for r in ({}, {"validated": True}, {"engine_result": "terQUEUED"}, {"engine_result": "tefALREADY", "validated": False}, {"engine_result": "telINSUF_FEE_P"},
                  {"meta": {"TransactionResult": "tecUNFUNDED_PAYMENT"}, "validated": False}, {"meta": "x", "validated": True}):
            said, held, states = self.send(r)
            self.assertEqual((held, "ambiguous" in states, "may have gone out" in said, "Nothing moved" in said), (5.0, True, True, False), r)

    def test_X3_a_named_rejection_gives_it_back(self):
        for r in ({"meta": {"TransactionResult": "tecUNFUNDED_PAYMENT"}, "validated": True}, {"engine_result": "temBAD_AMOUNT"}):
            said, held, _ = self.send(r)
            self.assertEqual((held, "Nothing moved" in said), (0.0, True), r)
        said, held, states = self.send({"meta": {"TransactionResult": "tesSUCCESS"}, "validated": True, "hash": "H"})
        self.assertEqual((said, held, states[-1]), ("", 5.0, "settled"))


class Seal(unittest.TestCase):
    ORDER = json.dumps({"venue": "test", "symbol": "XYZ", "side": "buy", "amountUsd": 5, "note": "a test"})

    def post(self, headers):
        sealed = []
        srv = HTTPServer(("127.0.0.1", 0), SEAL.make_handler(lambda c, r: sealed.append(r) or (True, '"admission": "admitted"'), {}, lambda o, c: []))
        t = threading.Thread(target=srv.serve_forever)
        t.start()
        try:
            c = http.client.HTTPConnection(*srv.server_address, timeout=10)
            c.request("POST", "/seal", self.ORDER, headers)
            r = c.getresponse()
            return r.status, json.load(r), len(sealed)
        finally:
            c.close()
            srv.shutdown()
            t.join()
            srv.server_close()

    def test_W1_a_page_cannot_seal(self):
        js = {"Content-Type": "application/json"}
        for h in ({"Content-Type": "text/plain"}, {}, {"Content-Type": "application/x-www-form-urlencoded"}, dict(js, Origin="https://evil.example"),
                  dict(js, Origin="null"), dict(js, Origin="http://127.0.0.1:9999"), dict(js, **{"Sec-Fetch-Site": "cross-site"}),
                  dict(js, **{"Sec-Fetch-Site": "same-site"})):
            st, b, n = self.post(h)
            self.assertEqual((st, b["ok"], b["verdict"], b["sealed"], n), (403, False, "refuse", False, 0), h)

    def test_W2_the_gate_program_still_can(self):
        for h in ({"Content-Type": "application/json"}, {"Content-Type": "Application/JSON; charset=utf-8", "Sec-Fetch-Mode": "cors"}):
            st, b, n = self.post(h)
            self.assertEqual((st, b["sealed"], n), (200, True, 1), h)


class ZNothingLeft(unittest.TestCase):
    def test_Z1_no_connection_and_no_real_key(self):
        self.assertEqual(TRIED, [])
        with self.assertRaises(OSError):
            http.client.HTTPConnection("192.0.2.1", 9, timeout=1).connect()
        self.assertEqual(TRIED, ["192.0.2.1"], "the watch works")


if __name__ == "__main__":
    prog = unittest.main(verbosity=2, exit=False)
    n, bad = prog.result.testsRun - len(prog.result.skipped), len(prog.result.failures) + len(prog.result.errors)
    print("A602: %d/%d passed" % (n - bad, n))        # the sweep reads this line; without it a run counts as no result
    sys.exit(1 if bad or not n else 0)

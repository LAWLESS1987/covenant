"""A601 -- the trader and its guards refuse when they cannot tell.

  S  a damaged state file refuses the cycle and is kept; a missing one is a first run
  B  only money that came in counts as raised; a buy is charged when it is sent, and given back on a clear refusal
  P  what could not be read or priced orders nothing, says so, and names the trim that waits
  L  one cycle at a time; one call is one signal
  R  "definitely not booked" is its own answer, and still counts against the day
  G  only true arms; a size that is not a number is refused; TRADER_HALT.txt halts
  O  planning sends nothing, seals nothing and does not take Rule 5's reading of the day
  W  the topic is not taken on the command line; a bad byte, a damaged signer list, a repeated profit

Stand-in venues and temporary files only. Every connection is refused and counted, and the last check is that there
were none. What this cannot see: a real venue's answer, and whether an order that was accepted was filled."""
import contextlib
import functools
import io
import json
import math
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

ROOT = tempfile.mkdtemp(prefix="a601_")
# Before any import: no credential can be found, and no real state, ledger or topic is reached.
os.environ.update({"HOME": ROOT, "USERPROFILE": ROOT, "COINBASE_CRED_DIR": os.path.join(ROOT, "none"),
                   "COVENANT_TRADER_STATE": os.path.join(ROOT, "s", "state.json"),
                   "COVENANT_SIGNAL_LEDGER": os.path.join(ROOT, "s", "signals.jsonl")})
for _k in ("NTFY_TOPIC", "COVENANT_NTFY_TOPIC", "COVENANT_EXECUTOR_HOME"):
    os.environ.pop(_k, None)
CALLS = []


def _no_network(*a, **_k):
    CALLS.append(a[-1] if a else None)
    raise OSError("A601: the network is shut")


socket.socket.connect = _no_network
socket.socket.connect_ex = _no_network
socket.create_connection = _no_network
socket.getaddrinfo = _no_network

import covenant_daily_plan as DP            # noqa: E402
import covenant_trader as T                 # noqa: E402
import covenant_trading_bridge as TB        # noqa: E402
import guards as G                          # noqa: E402
import signal_ledger as L                   # noqa: E402
import signal_watch as SW                   # noqa: E402
import venues as V                          # noqa: E402


class Stub:
    """A venue that is only here. `answer` is what place() returns or raises; `held` the same for balances()."""
    def __init__(self, answer=None, held=None, name="stub", seen=None):
        self.name, self.answer, self.held, self.sent, self.seen = name, answer, held or {}, [], seen

    def has_credentials(self):
        return True

    def balances(self):
        if isinstance(self.held, Exception):
            raise self.held
        return dict(self.held)

    def place(self, sym, side, qty, live=False, **_k):
        self.sent.append((sym, side, live))
        if self.seen is not None:
            self.seen()
        a = self.answer.pop(0) if isinstance(self.answer, list) else self.answer
        if isinstance(a, Exception):
            raise a
        return dict(a or {"descr": "ok", "txid": "T1", "resting": True})


TAKEN = {"descr": "ok", "txid": "T1", "resting": False}
WAITING = {"descr": "ok", "txid": "T1", "resting": True}


class Tmp(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="c_", dir=ROOT)
        self.state, self.ledger = self.f("state.json"), self.f("signals.jsonl")
        self.reserve = self.f("RESERVE.json")
        self.cfg = dict(T.DEFAULT_CONFIG, armed=True, node_ports=[], daily_plan_required=False, min_sealed_signals=0,
                        rule5_require_significance=False, max_order_usd=1000.0, max_daily_notional_usd=5000.0,
                        max_orders_per_day=4)
        self.sealed = []

        def seal(_cfg, record):
            self.sealed.append(record)
            return True, "stand-in"
        real_baseline = T.reserve_baseline.func if isinstance(T.reserve_baseline, functools.partial) else T.reserve_baseline
        for target, name, value in (
                (T, "STATE", self.state), (T, "RESERVE_PATH", self.reserve), (G, "RESERVE_PATH", self.reserve),
                (T, "reserve_baseline", functools.partial(real_baseline, path=self.reserve)),
                (G, "TRADER_STATE", self.state), (G, "HALT", self.f("TRADER_HALT")), (T, "HALT", self.f("TRADER_HALT")),
                (G, "CONFIG_PATH", self.f("config.json", self.cfg)), (T, "CONFIG", self.f("config.json")),
                (L, "LEDGER", self.ledger), (T, "seal_decision", seal),
                (T.signal_ledger, "record_cycle", functools.partial(L.record_cycle, path=self.ledger)),
                (T.signal_ledger, "summary", lambda path=self.ledger, _real=L.summary, **k: _real(path, **k))):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def f(self, name, body=None):
        p = os.path.join(self.d, name)
        if body is not None:
            with open(p, "wb") as fh:
                fh.write(body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode())
        return p

    def raw(self, p):
        with open(p, "rb") as fh:
            return fh.read()

    def fresh(self, **k):
        return dict({"day": time.strftime("%Y-%m-%d"), "orders_today": [], "equity_peak": 0.0, "equity_start_of_day": 0.0,
                     "closed_trades": [], "last_sold": {}, "sealed_signals": 0, "bought_total_usd": 0.0}, **k)

    def cycle(self, venues, prices, plan_only=False, fn=None):
        """One real run_once over stand-ins -> (results, printed text)."""
        def prefetch(syms, _source=None):
            return {s: ((prices[s], [prices[s]] * 60, None, [], []) if s in prices else (None, None, "timed out", [], []))
                    for s in syms}
        out = io.StringIO()
        with mock.patch.object(T.V, "all_venues", lambda: list(venues)), mock.patch.object(T.daily, "prefetch", prefetch), \
                contextlib.redirect_stdout(out):
            got = (fn or (lambda: T.run_once(self.cfg, plan_only=plan_only)))()
        return got, out.getvalue()

    def execute(self, st, orders, answer, seen=None):
        stub = Stub(answer, seen=seen)
        with mock.patch.object(T.V, "all_venues", lambda: [stub]), mock.patch.object(T, "venue_for", lambda o, lv: stub):
            return T.execute(self.cfg, st, orders, True, []), stub


def order(side, usd=25.0, sym="AAA"):
    return {"sym": sym, "side": side, "qty": 1.0, "usd": usd, "rule": "t", "at": {"stub": 1.0}}


class State(Tmp):
    HELD, PRICES = {"AAA": 100.0, "USD": 100.0}, {"AAA": 1.0}

    def test_S1_a_missing_file_is_a_first_run(self):
        v = Stub(WAITING, self.HELD)
        got, _ = self.cycle([v], self.PRICES)
        self.assertEqual([r["status"] for r in got], ["PLACED"])
        self.assertEqual(len(json.loads(self.raw(self.state))["orders_today"]), 1)

    def test_S2_a_damaged_file_refuses_and_is_kept(self):
        good = json.dumps(self.fresh(orders_today=[{"usd": 1.0, "side": "sell"}] * 4))
        for body in (b"\xef\xbb\xbf" + good.encode(), good.encode("utf-16"), good[:-9].encode(), b"", b"[]", b"\xff\xfe\x00"):
            self.f("state.json", body)
            v = Stub(WAITING, self.HELD)
            with self.assertRaises(T.StateUnreadable) as e:
                self.cycle([v], self.PRICES)
            self.assertIn("cannot be read", str(e.exception))
            self.assertEqual(v.sent, [], body[:20])
            self.assertEqual(self.raw(self.state), body, "the damaged file was written over")

    def test_S3_the_same_day_whole_blocks_so_the_refusal_is_not_what_blocks_it(self):
        self.f("state.json", self.fresh(orders_today=[{"usd": 1.0, "side": "sell"}] * 4))
        v = Stub(WAITING, self.HELD)
        got, _ = self.cycle([v], self.PRICES)
        self.assertEqual([r["status"] for r in got], ["VALIDATED"])
        self.assertTrue(all(not live for _s, _d, live in v.sent))

    def test_S4_the_command_says_so_and_does_not_claim_a_cycle(self):
        self.f("state.json", b"{")
        for flag in ("--once", "--plan-only"):
            with mock.patch.object(sys, "argv", ["covenant_trader.py", flag]):
                code, text = self.cycle([Stub()], {}, fn=T.main)
            self.assertEqual(code, 4)
            self.assertIn("REFUSING THIS CYCLE", text)
            self.assertNotIn("CYCLE COMPLETE", text)
        _, text = self.cycle([], {}, fn=lambda: T.cmd_status(self.cfg))
        self.assertIn("STATE UNREADABLE", text)
        self.assertEqual(self.raw(self.state), b"{")

    def test_S5_the_days_plan_says_it_was_not_asked(self):
        self.f("state.json", b"{")
        with mock.patch.object(DP, "_run", lambda *a, **k: ""):
            plan, _ = self.cycle([Stub()], {}, fn=lambda: DP.write(plan_dir=self.f("plans"), say=lambda *_: None))
        self.assertIn("NOT ASKED", plan["no_action_reason"])
        self.assertIn("StateUnreadable", plan["planner"])

    def test_S6_a_dollar_buy_without_a_time_stays_and_nothing_is_bought(self):
        """A629: the row was taken for a buy of 1970 and dropped, so the week had $0 on it and the trader bought again."""
        self.cfg.update(allow_fiat_buys=True, weekly_fiat_budget_usd=100.0)
        self.f("config.json", self.cfg)                               # the guards read the file
        fine = [{"at": time.time() - 86400, "usd": 5.0, "sym": "AAA", "unsure": "?"}]
        for rows, says in ((fine, "$5.00 of $100.00 used this week"),
                           (fine + [{"usd": 500.0, "sym": "AAA"}], "an amount that cannot be told of $100.00")):
            self.f("state.json", json.dumps(self.fresh(fiat_buys=rows, day="2026-01-01")))
            _, text = self.cycle([], {}, fn=lambda: T.cmd_status(self.cfg))
            self.assertIn(says, text)
            _, text = self.cycle([Stub(WAITING, State.HELD)], State.PRICES)
            told = "cannot be told from the trader's state" not in text
            self.assertEqual(told, rows is fine, text)
            self.assertEqual("without a readable time or amount" not in text, rows is fine, text)
            self.assertEqual(len(json.loads(self.raw(self.state))["fiat_buys"]), len(rows))


class Budgets(Tmp):
    def room(self, *rows):
        return G.FiatBuyPermission(config_path=self.f("none.json")).headroom(self.guard_state(rows))

    def guard_state(self, rows):
        return G.State(equity_now=0, equity_peak=0, equity_start_of_day=0, closed_trades=[], last_sold={}, positions={},
                       cash=0, orders_today=list(rows))

    def test_B1_only_money_that_came_in(self):
        sale = {"usd": 25.0, "side": "sell"}
        self.assertEqual(self.room(sale), 25.0)                                   # a row from before statuses were kept
        self.assertEqual(self.room(dict(sale, status="PLACED", resting=False)), 25.0)
        for more in ({"status": "PENDING"}, {"status": "UNKNOWN: no response"}, {"status": "REFUSED: small"},
                     {"status": "PLACED", "resting": True}, {"status": "PLACED"}, {"status": "PLACED", "resting": None}):
            self.assertEqual(self.room(dict(sale, **more)), 0.0, more)
        v = G.FiatBuyPermission(config_path=self.f("none.json")).check(self.guard_state([dict(sale, status="PENDING")]))
        self.assertFalse(v.allowed)
        self.assertIn("1 sale(s) today are not counted", v.reason)

    def test_B2_a_buy_after_a_waiting_sale_is_new_money(self):
        for answer, charged in ((WAITING, 25.0), (TAKEN, 0.0), (TimeoutError("lost"), 25.0)):
            st = self.fresh()
            self.execute(st, [order("sell"), order("buy", sym="BBB")], [answer, WAITING])
            self.assertEqual((st["bought_total_usd"], sum(r["usd"] for r in st.get("fiat_buys", []))), (charged, charged))

    def test_B3_a_lost_answer_stays_charged(self):
        for answer in (TimeoutError("lost"), V.VenueError("no response"), V.VenueError("HTTP 502: x"),
                       V.VenueError("HTTP 408: x"), V.VenueError("HTTP 409: x"), V.VenueError("kraken: EService:Unavailable")):
            st = self.fresh(bought_total_usd=10.0)
            got, _ = self.execute(st, [order("buy")], answer)
            self.assertEqual(got[0]["status"], "UNKNOWN")
            self.assertEqual((st["bought_total_usd"], len(st["fiat_buys"])), (35.0, 1), answer)
            self.assertEqual(json.loads(self.raw(self.state))["bought_total_usd"], 35.0)

    def test_B4_a_clear_refusal_gives_it_back(self):
        for answer in (V.VenueRefused("too small"), V.VenueError("HTTP 400: bad")):
            st = self.fresh(bought_total_usd=10.0, fiat_buys=[{"at": 1.0, "usd": 10.0, "sym": "X"}])
            self.execute(st, [order("buy")], answer)
            self.assertEqual((st["bought_total_usd"], [r["sym"] for r in st["fiat_buys"]]), (10.0, ["X"]))
            self.assertEqual(json.loads(self.raw(self.state))["bought_total_usd"], 10.0)
        st = self.fresh()
        del st["bought_total_usd"]
        self.execute(st, [order("buy")], V.VenueRefused("too small"))
        self.assertNotIn("bought_total_usd", st, "an unknown total must not become a number")

    def test_B6_a_lost_buy_does_not_make_the_next_one_smaller(self):
        # $60 lost of a $100 week: the next $60 does not fit the day's $100 and is not cut down to $40 to slip under it
        self.cfg.update(allow_fiat_buys=True, weekly_fiat_budget_usd=100.0, max_order_usd=60.0, max_daily_notional_usd=100.0)
        self.f("config.json", self.cfg)
        v = Stub(V.VenueError("no response"), {"AAA": 100.0, "USD": 900.0})
        for _ in range(2):
            _, text = self.cycle([v], {"AAA": 1.0})
        self.assertEqual(len(v.sent), 1)
        self.assertIn("$60.00 of this week's budget is on buys that may or may not", text)
        st = json.loads(self.raw(self.state))
        self.assertEqual((st["bought_total_usd"], [r["unsure"] for r in st["fiat_buys"]]), (60.0, [60.0]))
        pf = {"total": 1000.0, "cash": 900.0, "positions": [{"sym": s, "qty": 1.0, "px": 10.0, "val": 10.0, "regime": "UP",
                                                              "at": {"stub": 1.0}} for s in "AB"]}
        self.cfg.update(max_order_usd=25.0)
        for spent, unsure, want in ((0, 0, 2), (60, 0, 2), (60, 60, 1), (75, 75, 1), (80, 80, 0), (100, 100, 0)):
            orders, _ = T.plan(self.cfg, pf, week_spent=spent, unsure=unsure)
            self.assertEqual(len(orders), want, (spent, unsure))
            self.assertEqual({o["usd"] for o in orders} - ({25.0} if unsure or not spent else {20.0}), set())
        st = self.fresh()                                                       # a buy paid from a sale still waiting
        self.execute(st, [order("sell", 10.0), order("buy", sym="BBB")], [WAITING, WAITING])
        self.assertEqual([(r["usd"], r["unsure"]) for r in st["fiat_buys"]], [(25.0, 10.0)])

    def test_B5_charged_on_disk_before_the_venue_is_asked(self):
        seen = []
        self.execute(self.fresh(), [order("buy")], WAITING, seen=lambda: seen.append(json.loads(self.raw(self.state))))
        self.assertEqual((seen[0]["bought_total_usd"], seen[0]["orders_today"][0]["status"]), (25.0, "PENDING"))
        self.assertEqual([(r["usd"], r["unsure"]) for r in seen[0]["fiat_buys"]], [(25.0, 25.0)])


class Partial(Tmp):
    # Six equal holdings and cash: nothing is over the 20% cap when all of it is read.
    HELD = dict({s: 100.0 for s in ("AAA", "BBB", "CCC", "DDD", "EEE")}, BIG=1.0, USD=100.0)
    PRICES = dict({s: 1.0 for s in ("AAA", "BBB", "CCC", "DDD", "EEE")}, BIG=100.0)

    def none_sent(self, venues, prices, say):
        got, text = self.cycle(venues, prices)
        self.assertEqual(got, [])
        self.assertEqual([x for v in venues for x in v.sent], [])
        self.assertIn("PARTIAL READ", text)
        self.assertIn(say, text)
        self.assertFalse(os.path.exists(self.reserve) and "baseline" in json.loads(self.raw(self.reserve)),
                         "a floor was set from half a read")
        return text

    def test_P1_all_read_nothing_sold(self):
        got, text = self.cycle([Stub(held=self.HELD)], self.PRICES)
        self.assertEqual(got, [])
        self.assertNotIn("PARTIAL READ", text)

    def test_P2_a_missing_price_sells_nothing_and_names_what_waits(self):
        held = {"AAA": 100.0, "BBB": 100.0, "BIG": 9.0, "USD": 100.0}
        text = self.none_sent([Stub(held=held)], {"AAA": 1.0, "BBB": 1.0}, "BIG has no price")
        self.assertIn("a trim of AAA (33.3% of what was read), BBB", text)

    def test_P3_a_venue_that_did_not_answer(self):
        self.none_sent([Stub(held={"AAA": 100.0, "USD": 100.0}), Stub(held=V.VenueError("unreachable"), name="other")],
                       {"AAA": 1.0}, "other did not answer")

    def pages(self, *replies):
        """A Coinbase whose replies are made up -> (balances, partial, the paths it asked for). It signs nothing."""
        cb, asked, left = V.CoinbaseVenue(), [], list(replies)

        def call(method, path, body=None):
            asked.append((method, path))
            r = left.pop(0) if len(left) > 1 else left[0]
            if isinstance(r, Exception):
                raise r
            return r
        with mock.patch.object(cb, "_call", call):
            return cb.balances(), cb.partial, asked

    def page(self, *accounts, more=False, cursor=""):
        rows = [{"uuid": u, "available_balance": {"value": str(v), "currency": c}, "hold": {"value": str(h)}}
                for u, c, v, h in accounts]
        return {"accounts": rows, "has_next": more, "cursor": cursor, "size": len(rows)}

    def test_P4_every_page_of_accounts(self):
        one = self.page(("1", "AAA", 100, 0), ("2", "USD", 50, 5), more=True, cursor="a+b/c=&x")
        two = self.page(("3", "BBB", 7, 0), ("1", "AAA", 100, 0), more=True, cursor="c3")     # account 1 comes again
        three = self.page(("4", "AAA", 1, 0), ("5", "CCC", 0, 2), ("6", "DDD", 0, 0))
        got, partial, asked = self.pages(one, two, three)
        self.assertEqual((got, partial), ({"AAA": 101.0, "USD": 55.0, "BBB": 7.0, "CCC": 2.0}, ""))
        base = "/api/v3/brokerage/accounts?limit=250"
        self.assertEqual(asked, [("GET", base), ("GET", base + "&cursor=a%2Bb%2Fc%3D%26x"), ("GET", base + "&cursor=c3")])
        last = {"accounts": one["accounts"]}                                    # the last page need not say more
        self.assertEqual(self.pages(last)[1:], ("", [("GET", base)]))

    def test_P8_what_cannot_be_read_to_the_end_is_partial(self):
        one, two = self.page(("1", "AAA", 100, 0), more=True, cursor="c2"), self.page(("2", "BBB", 7, 0), more=True, cursor="c2")
        for second in (V.VenueError("HTTP 500: x"), V.VenueError("no response"), {}, [], {"accounts": None}):
            got, partial, asked = self.pages(one, second)
            self.assertEqual((got, len(asked)), ({"AAA": 100.0}, 2), second)
            self.assertIn("page 2 of the accounts could not be read", partial)
        got, partial, asked = self.pages(one, two)                              # the same cursor again
        self.assertEqual((got, len(asked)), ({"AAA": 100.0, "BBB": 7.0}, 2))
        self.assertIn("no new page", partial)
        got, partial, asked = self.pages(self.page(("1", "AAA", 1, 0), more=True))                       # and none at all
        self.assertEqual((got, len(asked)), ({"AAA": 1.0}, 1))
        self.assertIn("no new page", partial)
        endless = [self.page((str(n), "AAA", 1, 0), more=True, cursor="c%d" % n) for n in range(40)]
        got, partial, asked = self.pages(*endless)
        self.assertEqual((got, len(asked)), ({"AAA": 20.0}, 20))
        self.assertIn("more than 20 pages", partial)
        nameless = self.page((None, "BBB", 7, 0))
        self.assertIn("without its id", self.pages(one, nameless)[1])
        self.assertEqual(self.pages(nameless)[1], "")
        for first in (V.VenueError("HTTP 500: x"), {}, []):
            with self.assertRaises(V.VenueError):
                self.pages(first)

    def coinbase(self, *replies):
        cb, left = V.CoinbaseVenue(), list(replies)
        placed = []

        def call(method, path, body=None):
            r = left.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        cb.has_credentials, cb._call = lambda: True, call
        cb.place = lambda *a, **k: placed.append((a[0], a[1], k.get("live"))) or dict(WAITING)
        return cb, placed

    def test_P9_a_cycle_over_pages(self):
        names = ("AAA", "BBB", "CCC", "DDD", "EEE")
        one = self.page(("1", "AAA", 100, 0), ("9", "USD", 100, 0), more=True, cursor="c2")
        two = self.page(*[(s, s, 100, 0) for s in names[1:]])
        prices = {s: 1.0 for s in names}
        cb, placed = self.coinbase(one, two)                                    # all of it: nothing is over the cap
        _, text = self.cycle([cb], prices)
        self.assertEqual(placed, [])
        self.assertNotIn("PARTIAL READ", text)
        cb, placed = self.coinbase(one, V.VenueError("HTTP 500: x"))            # half of it: AAA looks too big, and waits
        _, text = self.cycle([cb], prices)
        self.assertEqual(placed, [])
        self.assertIn("PARTIAL READ (coinbase: page 2 of the accounts could not be read)", text)
        self.assertIn("a trim of AAA (50.0% of what was read)", text)
        big = self.page(("B", "BIG", 900, 0))                                   # a trim that is due goes, with two pages
        cb, placed = self.coinbase(one, big)
        self.cycle([cb], dict(prices, BIG=1.0))
        self.assertEqual(placed, [("BIG", "sell", True)])

    def test_P10_the_token_is_signed_for_the_path_alone(self):
        import base64
        cb, sent = V.CoinbaseVenue(), []
        cb._cred = ("made-up", base64.b64encode(os.urandom(64)).decode())
        replies = [self.page(("1", "AAA", 1, 0), more=True, cursor="c 2"), self.page(("2", "AAA", 1, 0))]
        with mock.patch.object(V, "_ipv4_only", lambda: None), \
                mock.patch.object(V, "_http", lambda req, timeout=30: sent.append(req) or replies[len(sent) - 1]):
            self.assertEqual(cb.balances(), {"AAA": 2.0})
        for req in sent:
            body = req.get_header("Authorization").split(".")[1]
            claim = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
            self.assertEqual(claim["uri"], "GET api.coinbase.com/api/v3/brokerage/accounts")
        self.assertTrue(sent[1].full_url.endswith("?limit=250&cursor=c%202"))

    def kraken(self, raw, prices):
        k = V.KrakenVenue()
        k.has_credentials, k._private = lambda: True, lambda endpoint, data=None: raw
        k.place = lambda *a, **kw: dict(TAKEN)
        seen = {}

        def prefetch(syms, _source=None):
            return {s: ((prices[s], [prices[s]] * 60, None, [], []) if s in prices else (None, None, "no", [], [])) for s in syms}
        with mock.patch.object(T.V, "all_venues", lambda: [k]), mock.patch.object(T.daily, "prefetch", prefetch):
            pf = T.gather(self.cfg)
        seen.update({p["sym"]: p["at"] for p in pf["positions"]})
        return seen, pf["cash"], pf["partial"]

    def test_P11_krakens_names(self):
        for code, sym in (("XXBT", "BTC"), ("XBT", "BTC"), ("XBT.M", "BTC"), ("XBT.F", "BTC"), ("XXDG", "DOGE"), ("XDG", "DOGE"),
                          ("XETH", "ETH"), ("XETC", "ETC"), ("XLTC", "LTC"), ("XMLN", "MLN"), ("XREP", "REP"), ("XXLM", "XLM"),
                          ("XXMR", "XMR"), ("XXRP", "XRP"), ("XZEC", "ZEC"), ("SOL.S", "SOL"), ("ADA.B", "ADA"), ("SOL", "SOL")):
            self.assertEqual(self.kraken({code: "2.0"}, {sym: 3.0}), ({sym: {"kraken": 2.0}}, 0.0, []), code)
        # one coin under several names is added up, dollars too
        got = self.kraken({"XXBT": "1.0", "XBT.F": "0.5", "XBT.M": "0.25", "ZUSD": "10", "USD.F": "5"}, {"BTC": 3.0})
        self.assertEqual(got, ({"BTC": {"kraken": 1.75}}, 15.0, []))
        # what the documentation does not say is the same coin keeps its whole name, and holds the cycle under it
        everything = {"AAPL": 1.0, "DOT": 1.0, "EUR": 1.0, "DOT28": 1.0}
        for code, name in (("AAPL.T", "AAPL.T"), ("DOT.P", "DOT.P"), ("ZEUR", "ZEUR"), ("USD.HOLD", "USD.HOLD"), ("NEW.X.S", "NEW.X.S")):
            self.assertEqual(self.kraken({code: "2.0"}, everything), ({}, 0.0, ["%s has no price" % name]), code)
        self.assertEqual(self.kraken({"SOL": "1.0", "ADA": None}, {"SOL": 1.0, "ADA": 1.0}),
                         ({"SOL": {"kraken": 1.0}}, 0.0, ["kraken: the amount of ADA is not a number"]))

    def test_P5_a_buy_does_not_take_the_held_sells_place(self):
        self.cfg.update(allow_fiat_buys=True, weekly_fiat_budget_usd=100.0)
        self.f("config.json", self.cfg)
        self.none_sent([Stub(held={"AAA": 500.0, "BBB": 50.0, "BIG": 9.0, "USD": 500.0})], {"AAA": 1.0, "BBB": 1.0}, "BIG has no price")

    def test_P6_a_real_trim_on_a_full_read_is_still_sold(self):
        v = Stub(WAITING, {"AAA": 100.0, "USD": 100.0})
        got, _ = self.cycle([v], {"AAA": 1.0})
        self.assertEqual([(r["sym"], r["side"], r["status"]) for r in got], [("AAA", "sell", "PLACED")])

    def test_P7_an_asset_no_venue_prices_does_not_hold_everything_for_ever(self):
        v = Stub(WAITING, {"AAA": 100.0, "EOS": 3.0, "USD": 100.0})
        got, text = self.cycle([v], {"AAA": 1.0})
        self.assertEqual(len(got), 1)
        self.assertIn("NO PRICE", text)


class Lock(Tmp):
    def test_L1_a_second_cycle_waits_then_refuses(self):
        code = ("import sys; sys.path.insert(0, %r); import covenant_oslock as O; h = O.acquire(%r); print('held', flush=True); "
                "sys.stdin.read(); O.release(h)" % (HERE, self.state + ".lock"))
        p = subprocess.Popen([sys.executable, "-B", "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self.addCleanup(p.stdout.close)
        try:
            self.assertEqual(p.stdout.readline().strip(), "held")
            v = Stub(WAITING, State.HELD)
            with mock.patch.object(T, "LOCK_WAIT_S", 0.3, create=True):
                with self.assertRaises(T.CycleBusy) as e:
                    self.cycle([v], State.PRICES)
                self.assertIn("still running", str(e.exception))
                with mock.patch.object(sys, "argv", ["covenant_trader.py", "--once"]):
                    self.assertEqual(self.cycle([v], State.PRICES, fn=T.main)[0], 4)
            self.assertEqual(v.sent, [])
            self.assertFalse(os.path.exists(self.state))
        finally:
            p.communicate("", timeout=30)
        self.assertEqual(len(self.cycle([v], State.PRICES)[0]), 1)              # free again once its holder is gone

    def test_L2_the_lock_is_held_through_the_cycle_and_dropped_after_a_failure(self):
        import covenant_oslock as O
        seen = []
        v = Stub(WAITING, State.HELD, seen=lambda: seen.append(O.held_by_other(self.state + ".lock")[0]))
        self.cycle([v], State.PRICES)
        self.assertEqual(seen, [True])
        with mock.patch.object(T, "gather", mock.Mock(side_effect=RuntimeError("x"))), self.assertRaises(RuntimeError):
            self.cycle([v], State.PRICES)
        self.assertFalse(O.held_by_other(self.state + ".lock")[0])

    def signals(self, n, ret=0.01):
        rows = []
        for i in range(n):
            s = "S%d" % i
            rows += [{"kind": "open", "open_id": s + ":0", "sym": s}, {"kind": "open", "open_id": s + ":1", "sym": s},
                     {"kind": "settled", "open_id": s + ":1", "sym": s, "ret_after_costs": ret}]
        return rows

    def write(self, rows, tail=b""):
        self.f("signals.jsonl", b"".join((json.dumps(r) + "\n").encode() for r in rows) + tail)

    def test_L3_one_call_is_one_signal(self):
        rows = self.signals(15)
        self.write(rows + [r for r in rows if r["kind"] == "settled"])
        s = L.summary(self.ledger)
        self.assertEqual((s["settled"], s["clears"]), (15, False))
        self.write(self.signals(30))
        s = L.summary(self.ledger)
        self.assertEqual((s["settled"], s["clears"]), (30, True))

    def test_W2_a_bad_byte_is_read_round_and_never_clears(self):
        bad = b'{"kind": "settled", "open_id": "Z:1", "sym": "Z\xff", "ret_after_costs": -0.9}\n'
        self.write(self.signals(30), bad)
        s = L.summary(self.ledger)
        self.assertEqual((s["settled"], s["clears"]), (30, False))
        self.assertIn("1 line(s)", s["why"])
        before = self.raw(self.ledger)
        s = L.record_cycle([{"sym": "AAA", "px": 1.0, "regime": "UP"}], path=self.ledger)
        self.assertEqual((s["clears"], self.raw(self.ledger)), (False, before))
        with mock.patch.object(DP, "_run", lambda *a, **k: ""):
            plan, _ = self.cycle([Stub(held=Partial.HELD)], Partial.PRICES,
                                 fn=lambda: DP.write(plan_dir=self.f("plans"), say=lambda *_: None))
        self.assertIn("cannot be read", plan["rule5"]["why"])


class Refused(Tmp):
    def test_R1_what_is_known_not_to_be_booked(self):
        k, c, r = V.KrakenVenue(), V.CoinbaseVenue(), V.RobinhoodVenue()
        k._pairs = {"AAA": {"pair": "AAAUSD", "lot_decimals": 2, "pair_decimals": 2, "ordermin": 5.0}}
        c._products = {"AAA": {"product_id": "AAA-USD", "base_increment": "0.01", "quote_increment": "0.01", "base_min_size": 5.0}}
        k._key, k._secret = "k", "c2VjcmV0"
        posts = []
        with mock.patch.object(V, "_http", lambda req, timeout=30: posts.append(1) or {"error": self.err}), \
                mock.patch.object(c, "_call", lambda *a: posts.append(1) or {"success": False}), \
                mock.patch.object(r, "meta", lambda s: {"pair": "AAA-USD", "ordermin": 5.0}):
            self.err = []
            for v in (k, c, r):
                with self.assertRaises(V.VenueRefused):
                    v.place("AAA", "sell", 1.0, live=True)                       # under the minimum
            for v in (k, c):
                with self.assertRaises(V.VenueRefused):
                    v.place("AAA", "sell", 0.001, live=True)                     # rounds to nothing
                with self.assertRaises(V.VenueRefused):
                    v.place("NOPE", "sell", 9.0, live=True)
            self.assertEqual(posts, [], "a local refusal was sent")
            with self.assertRaises(V.VenueRefused):
                c.place("AAA", "sell", 9.0, live=True, ordertype="market")
            for err, sure in ((["EOrder:Insufficient funds"], True), (["EGeneral:Permission denied"], True),
                              (["EService:Unavailable"], False), (["EGeneral:Internal error"], False),
                              (["EOrder:Insufficient funds", "EService:Timeout"], False)):
                self.err = err
                with self.assertRaises(V.VenueError) as e:
                    k.place("AAA", "sell", 9.0, live=True)
                self.assertEqual(isinstance(e.exception, V.VenueRefused), sure, err)

    def test_R2_it_is_written_down_as_refused_and_still_counts(self):
        st = self.fresh()
        got, _ = self.execute(st, [order("sell"), order("buy")], [V.VenueRefused("under the minimum"), WAITING])
        self.assertEqual(got[0]["status"], "REFUSED")
        self.assertEqual(st["orders_today"][0]["status"], "REFUSED: under the minimum")
        self.assertEqual(len(st["orders_today"]), 2, "the day's count must not get a place back")
        self.assertEqual(st["bought_total_usd"], 25.0, "a refused sale paid for a buy")
        st = self.fresh(orders_today=[{"usd": 1.0, "side": "sell"}] * 3)
        got, stub = self.execute(st, [order("sell"), order("sell")], [V.VenueRefused("no"), WAITING])
        self.assertEqual([live for _s, _d, live in stub.sent], [True, False])

    def test_R3_accepted_says_whether_it_waits(self):
        k, c = V.KrakenVenue(), V.CoinbaseVenue()
        k._pairs = {"AAA": {"pair": "AAAUSD", "lot_decimals": 2, "pair_decimals": 2, "ordermin": 0}}
        c._products = {"AAA": {"product_id": "AAA-USD", "base_increment": "0.01", "quote_increment": "0.01", "base_min_size": 0}}
        with mock.patch.object(k, "_private", lambda *a: {"txid": "x"}), mock.patch.object(c, "_call", lambda *a: {"success": True}), \
                mock.patch.object(c, "best_bid_ask", lambda p: (1.0, 1.1)):
            self.assertIs(k.place("AAA", "sell", 1.0, live=True)["resting"], False)
            self.assertIs(k.place("AAA", "sell", 1.0, live=True, ordertype="limit", price=1.0)["resting"], True)
            self.assertIs(c.place("AAA", "sell", 1.0, live=True)["resting"], True)
            self.assertIs(c.place("AAA", "sell", 1.0, live=True, ordertype="market")["resting"], False)


class Gate(Tmp):
    def why(self, o=None, **cfg):
        return G.preconditions(o or order("sell"), cfg=dict(self.cfg, **cfg), st=self.fresh(), sealed_ok=True, guard_blocks=[])

    def test_G1_only_true_arms(self):
        self.assertEqual(self.why(), [])
        for v in ("false", "true", "no", 1, [0], False, None, 0, ""):
            self.assertTrue([w for w in self.why(armed=v) if w.startswith("armed")], v)

    def test_G2_a_size_that_is_not_a_number(self):
        for usd in (math.nan, "nan", math.inf, -math.inf):
            self.assertTrue([w for w in self.why(order("sell", usd)) if "not a number" in w], usd)

    def test_G3_a_halt_file_by_the_name_notepad_gives_it(self):
        for name in ("TRADER_HALT", "TRADER_HALT.txt", "trader_halt.TXT"):
            p = self.f(name, "")
            self.assertTrue([w for w in self.why() if w.startswith("TRADER_HALT file present")], name)
            _, text = self.cycle([], {}, fn=lambda: T.cmd_status(self.cfg))
            self.assertIn("halt file present  : True", text)
            os.replace(p, self.f("moved_" + name))
            self.assertEqual(self.why(), [], name)
        self.f("NOT_TRADER_HALT", "")
        self.assertEqual(self.why(), [])
        with mock.patch.object(G, "HALT", os.path.join(self.d, "gone", "TRADER_HALT")):
            self.assertTrue(self.why(), "a folder that cannot be listed must halt")

    def test_G4_the_days_plan_shows_the_same_halt(self):
        self.f("TRADER_HALT.txt", "")
        with mock.patch.object(DP, "_run", lambda *a, **k: ""):
            g, _ = self.cycle([], {}, fn=lambda: DP.gather(say=lambda *_: None))
        self.assertIs(g["halt"], True)


class Plan(Tmp):
    def test_O1_planning_sends_seals_and_reads_nothing(self):
        v = Stub(WAITING, State.HELD)
        got, text = self.cycle([v], State.PRICES, plan_only=True)
        self.assertEqual([r["status"] for r in got], ["PLAN ONLY"])
        self.assertEqual((v.sent, self.sealed, os.path.exists(self.ledger)), ([], [], False))
        self.assertIn("planning only", text)
        with mock.patch.object(sys, "argv", ["covenant_trader.py", "--plan-only"]):
            self.assertEqual(self.cycle([v], State.PRICES, fn=T.main)[0], 0)
        got, _ = self.cycle([v], State.PRICES)                                  # and the day's own cycle still can
        self.assertEqual((len(got), len(self.sealed), len(v.sent)), (1, 1, 1))
        self.assertIn('"kind": "read"', self.raw(self.ledger).decode())

    def test_O2_the_help_does_not_say_it_touches_no_venue(self):
        with mock.patch.object(sys, "argv", ["covenant_trader.py", "--help"]), self.assertRaises(SystemExit):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                T.main()
        text = " ".join(out.getvalue().split())
        self.assertNotIn("touch no venue", text)
        self.assertIn("read balances", text)

    def test_O3_a_failed_seal_still_fails_a_real_cycle(self):
        with mock.patch.object(T, "seal_decision", lambda *_: (False, "held")), \
                mock.patch.object(sys, "argv", ["covenant_trader.py", "--once"]):
            self.assertEqual(self.cycle([Stub(WAITING, State.HELD)], State.PRICES, fn=T.main)[0], 3)


class Small(Tmp):
    def watch(self, *argv, topic=None):
        pushed, err = [], io.StringIO()
        with mock.patch.object(SW, "push", lambda t, *_a, **_k: pushed.append(t) or True), \
                mock.patch.object(sys, "argv", ["signal_watch.py"] + list(argv)), \
                mock.patch.dict(os.environ, {"NTFY_TOPIC": topic} if topic else {}), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            try:
                code = SW.main()
            except SystemExit as e:
                code = e.code
        return code, pushed, err.getvalue()

    def test_W1_the_topic_comes_from_the_environment(self):
        for argv in (("--test-push", "--topic", "stand-in"), ("--topic=stand-in", "--test-push")):
            code, pushed, err = self.watch(*argv)
            self.assertEqual((code, pushed), (2, []))
            self.assertIn("NTFY_TOPIC", err)
            self.assertNotIn("stand-in", err)
        self.assertEqual(self.watch("--test-push", topic="stand-in"), (None, ["stand-in"], ""))
        with open(os.path.join(HERE, "start_alerts.bat"), encoding="utf-8") as fh:
            bat = fh.read()
        self.assertNotIn("--topic", bat)
        self.assertIn("set /p NTFY_TOPIC=", bat)

    def test_W3_a_damaged_signer_list_is_not_written_over(self):
        for body in (b'{"phone": "PEM"', b"\xef\xbb\xbf" + b'{"phone": "PEM"}', b"[]"):
            p = self.f("signers", body)
            with self.assertRaises(ValueError) as e:
                DP.register_signer("new", "K", p)
            self.assertIn("NOT registered", str(e.exception))
            self.assertEqual(self.raw(p), body)
        with mock.patch.object(DP, "SIGNERS", p), contextlib.redirect_stdout(io.StringIO()) as out, \
                mock.patch.object(sys, "argv", ["x", "--register-signer", "new", self.f("pem", "K")]):
            self.assertEqual(DP.main(), 2)
        self.assertIn("NOT registered", out.getvalue())
        p = self.f("signers2")
        DP.register_signer("a", "A", p)
        DP.register_signer("b", "B", p)
        self.assertEqual(DP.signers(p), {"a": "A", "b": "B"})

    def test_W4_the_same_profit_twice_is_one_profit(self):
        db = TB.Database(self.f("n.db"))
        judge = mock.Mock()
        judge.judge.evaluate.return_value = mock.Mock(violates=False, reasoning="r", principle_violated=None, judge_id="j")
        b = TB.TradingBridge(db, judge, None, None)
        now = time.time()

        def report(ref, usd, seq):
            with mock.patch.object(TB, "verify_trading_profit_signature", lambda *a: True), contextlib.redirect_stdout(io.StringIO()):
                return b.report_realized_profit("POOL", "AAA", "x", ref, usd, now, seq, "s")
        self.assertEqual(report("r1", 40.0, 1)["credited"], 40.0)
        again = report("r1", 40.0, 2)
        self.assertEqual((again["credited"], again.get("duplicate"), again["new_balance"]), (0.0, True, 40.0))
        pnl = db.get_net_realized_pnl("POOL")
        self.assertEqual((pnl["total_gains"], pnl["event_count"]), (40.0, 1))
        self.assertNotIn("duplicate", report("r2", 5.0, 3))
        # stopped between the two writes: the repeat completes the record, at the amount that was credited
        db.record_ledger_entry("POOL", 7.0, "trading_profit", ref_id="trading_profit:x:r3")
        self.assertEqual(report("r3", 9.0, 4)["credited"], 0.0)
        report("r3", 9.0, 5)
        pnl = db.get_net_realized_pnl("POOL")
        self.assertEqual((pnl["total_gains"], pnl["event_count"], db.get_balance("POOL")), (52.0, 3, 52.0))


class ZNetwork(unittest.TestCase):
    def test_Z1_no_connection_was_tried(self):
        self.assertEqual(CALLS, [])
        self.assertFalse(any(v.has_credentials() for v in V.all_venues()), "a real credential was in reach")
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", 9))
        self.assertEqual(len(CALLS), 1, "the counter does not count")


if __name__ == "__main__":
    prog = unittest.main(verbosity=2, exit=False)
    n, bad = prog.result.testsRun, len(prog.result.failures) + len(prog.result.errors)
    print("A601: %d/%d passed" % (n - bad, n))        # the sweep reads this line; without it a run counts as no result
    shutil.rmtree(ROOT, ignore_errors=True)
    sys.exit(1 if bad or not n else 0)

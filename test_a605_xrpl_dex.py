"""A605 -- covenant_xrpl_dex.py: priced right, sent once, settled from the ledger, and never on the main network.

  Q  the price: book and pool together, each bit once; fees; expired and unfunded offers; thin, old or odd answers refuse
  T  tokens: a known currency from a known issuer, or nothing
  P  the order: exact numbers, rounded against us, the reserve and the fee kept aside
  S  sending: written first, sent once; filled, part filled, not filled, lost and found, lost and expired
  F  its files: missing or damaged refuses and is left as it is; one at a time; the caps; the halt file
  B  two servers: a price and a final answer need both; no answer from either one is not made up for by the other
  M  the main network, by every route
  C  the command line
  Z  no connection was tried, and no key was written

A stand-in ledger answers, in the shapes of the pages listed in covenant_xrpl_dex.py and of public answers read on
2026-12-24. Keys are made in memory and never written. What this cannot see: a real server taking a real order."""
import contextlib
import io
import json
import os
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from decimal import Decimal as D
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "ops")]
ROOT = tempfile.mkdtemp(prefix="a605_")
os.environ.update({"HOME": ROOT, "USERPROFILE": ROOT})        # before the import: the real folder is out of reach
TRIED = []


def _no_network(*a, **_k):
    TRIED.append(a[-1] if a else None)
    raise OSError("A605: the network is shut")


socket.socket.connect = _no_network
socket.socket.connect_ex = _no_network
socket.create_connection = _no_network
socket.getaddrinfo = _no_network

from xrpl.core.binarycodec import decode    # noqa: E402
from xrpl.wallet import Wallet              # noqa: E402

import covenant_xrpl_dex as X               # noqa: E402
import guards as G                          # noqa: E402
import venues as V                          # noqa: E402

KEY = Wallet.create()                       # in memory, in this process, never on a disk
REAL_POST = X._post
CUR, ISS = X.NETWORKS["testnet"]["tokens"]["RLUSD"]
MAIN_ISS = X.NETWORKS["mainnet"]["tokens"]["RLUSD"][1]
POOL, MAKER, OTHER = "rPoolxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "rMakerxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "rOtherxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
ALIKE = "rQhWct2fv4Vc4KRjRgMrxa8xPN9Zx9iLKV"  # a real test-network account that is not the issuer


def tok(v, iss=ISS, cur=CUR):
    return {"currency": cur, "issuer": iss, "value": str(v)}


def ask_offer(price, xrp, owner=MAKER, funds=None, iss=ISS, **k):
    """Somebody sells XRP for tokens."""
    o = {"Account": owner, "Flags": 0, "LedgerEntryType": "Offer", "TakerGets": str(int(D(xrp) * 10 ** 6)),
         "TakerPays": tok(D(price) * D(xrp), iss), "owner_funds": str(int(D(funds if funds is not None else 10 ** 6) * 10 ** 6))}
    o.update(k)
    return o


def bid_offer(price, xrp, owner=MAKER, funds=None, iss=ISS, **k):
    """Somebody buys XRP with tokens."""
    o = {"Account": owner, "Flags": 0, "LedgerEntryType": "Offer", "TakerGets": tok(D(price) * D(xrp), iss),
         "TakerPays": str(int(D(xrp) * 10 ** 6)), "owner_funds": str(funds if funds is not None else 10 ** 6)}
    o.update(k)
    return o


class Ledger:
    """The stand-in, as two servers over one ledger; `twist2` and `off` change what one of them says. `on_submit`: 'take' answers and books, 'lose' books and never answers, 'drop' never books."""
    def __init__(self, network="testnet"):
        self.network_id = X.NETWORKS[network]["id"]
        self.url2, self.twist2, self.off = X.NETWORKS[network]["second_url"], {}, set()
        self.url, self.iss = X.NETWORKS[network]["url"], X.NETWORKS[network]["tokens"]["RLUSD"][1]
        self.seq, self.age, self.rate, self.fee = 765600 if network == "testnet" else 109215000, 3, None, "10"
        self.asks, self.bids, self.amm = [ask_offer("1.01", 1000, iss=self.iss)], [bid_offer("0.99", 1000, iss=self.iss)], None
        self.drops, self.tokens, self.owned, self.sequence = 100_000_000, "100", 1, 700000
        self.on_submit, self.part, self.code, self.price, self.low = "take", D(1), "tesSUCCESS", None, True
        self.twist, self.calls, self.sent, self.booked, self.after_send = {}, [], [], {}, None
        self.searched = True

    # -- answers
    def __call__(self, url, body):
        q = json.loads(body)
        m, p = q["method"], q["params"][0]
        self.calls.append((url, m, p))
        if url not in (self.url, self.url2) or url in self.off:
            raise V.VenueError("no such server")
        if m == "submit" and url != self.url:
            raise AssertionError("an order went to the second server")
        r = getattr(self, "r_" + m)(p)
        if m in self.twist:
            r = self.twist[m](r)
        if url == self.url2 and m in self.twist2:
            r = self.twist2[m](r)
        if isinstance(r, bytes):
            return r
        return json.dumps({"result": r}).encode()

    def at(self, r):
        return dict(r, status="success", validated=True, ledger_index=self.seq, ledger_hash="%064X" % self.seq)

    def r_server_info(self, _p):
        return {"status": "success", "info": {"network_id": self.network_id, "validated_ledger": {
            "seq": self.seq, "age": 2, "reserve_base_xrp": 1, "reserve_inc_xrp": 0.2}}}

    def r_ledger(self, _p):
        return self.at({"ledger": {"close_time": int(time.time()) - X.RIPPLE_EPOCH - self.age}})

    def r_fee(self, _p):
        return {"status": "success", "drops": {"base_fee": "10", "minimum_fee": "10", "open_ledger_fee": self.fee}}

    def r_account_info(self, p):
        if p["account"] == self.iss:
            d = {"Account": self.iss}
            if self.rate is not None:
                d["TransferRate"] = self.rate
            return self.at({"account_data": d, "account_flags": {"globalFreeze": False, "requireAuthorization": False}})
        return self.at({"account_data": {"Account": p["account"], "Balance": str(self.drops), "OwnerCount": self.owned,
                                         "Sequence": self.sequence}})

    def r_account_lines(self, p):
        return self.at({"account": p["account"], "lines": [] if self.tokens is None else [
            {"account": self.iss, "currency": CUR, "balance": self.tokens, "limit": "0"}]})

    def r_account_offers(self, p):
        return self.at({"account": p["account"], "offers": []})

    def r_amm_info(self, _p):
        if self.amm is None:
            return dict(self.at({}), status="error", error="actNotFound")
        xrp, tokens, fee = self.amm
        return self.at({"amm": {"account": POOL, "amount": str(int(D(xrp) * 10 ** 6)), "amount2": tok(tokens, self.iss),
                                "asset2_frozen": False, "trading_fee": fee}})

    def r_book_offers(self, p):
        return self.at({"offers": self.asks if p["taker_gets"] == {"currency": "XRP"} else self.bids})

    def r_submit(self, p):
        self.sent.append(p["tx_blob"])
        if self.after_send:
            self.after_send()
        if self.on_submit != "drop":
            self.book(p["tx_blob"])
        if self.on_submit != "take":
            raise V.VenueError("no answer from the ledger server (TimeoutError)")
        return {"status": "success", "engine_result": "tesSUCCESS", "tx_json": {"hash": X._hash(p["tx_blob"])}}

    def book(self, blob):
        tx, h = decode(blob), X._hash(blob)
        buying, fee = isinstance(tx["TakerPays"], str), int(tx["Fee"])
        xrp = int(D(int(tx["TakerPays"] if buying else tx["TakerGets"])) * self.part)
        whole = D((tx["TakerGets"] if buying else tx["TakerPays"])["value"])
        t = (D(xrp) / 10 ** 6 * D(self.price) if self.price else whole * self.part).quantize(D("1e-9"))
        if buying and self.rate:
            t = t * self.rate / 10 ** 9
        if not self.code.startswith("tes"):
            xrp, t = 0, D(0)
        before, had = self.drops, D(self.tokens or 0)
        self.drops += (xrp if buying else -xrp) - fee
        now = had + (-t if buying else t)
        meta = {"TransactionResult": self.code, "AffectedNodes": [
            {"ModifiedNode": {"LedgerEntryType": "AccountRoot", "FinalFields": {"Account": tx["Account"], "Balance": str(self.drops)},
                              "PreviousFields": {"Balance": str(before)}}},
            {"ModifiedNode": {"LedgerEntryType": "AccountRoot", "FinalFields": {"Account": MAKER, "Balance": "77"},
                              "PreviousFields": {"Balance": "99"}}},
            {"DeletedNode": {"LedgerEntryType": "Offer", "FinalFields": {"Account": MAKER}}}]}
        if t:
            sign = 1 if self.low else -1
            me, them = {"currency": CUR, "issuer": tx["Account"], "value": "0"}, {"currency": CUR, "issuer": self.iss, "value": "0"}
            f = {"Balance": tok(now * sign), "LowLimit": me if self.low else them, "HighLimit": them if self.low else me}
            meta["AffectedNodes"].append(
                {"CreatedNode": {"LedgerEntryType": "RippleState", "NewFields": f}} if self.tokens is None else
                {"ModifiedNode": {"LedgerEntryType": "RippleState", "FinalFields": f, "PreviousFields": {"Balance": tok(had * sign)}}})
            other = dict(f, LowLimit=dict(me, issuer=MAKER), HighLimit=dict(them), Balance=tok("5"))
            meta["AffectedNodes"].append({"ModifiedNode": {"LedgerEntryType": "RippleState", "FinalFields": other,
                                                           "PreviousFields": {"Balance": tok("500")}}})
            self.tokens = str(now)
        self.sequence += 1
        self.booked[h] = dict(tx, hash=h, meta=meta, ledger_index=self.seq + 2, validated=True, status="success")

    def r_tx(self, p):
        r = self.booked.get(p["transaction"])
        if r and r["ledger_index"] <= self.seq:
            return dict(r)
        if r:
            return dict(r, validated=False)
        return {"status": "error", "error": "txnNotFound", "searched_all": self.searched and self.seq >= p["max_ledger"]}

    def tick(self, _s=0):
        self.seq += 1

    def methods(self):
        return [m for _u, m, _p in self.calls]


class Case(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="c_", dir=ROOT)
        self.folder = os.path.join(self.d, "own")
        self.net = Ledger()
        for target, name, value in ((X, "FOLDER", self.folder), (X, "_post", lambda u, b: self.net(u, b)),
                                    (X, "_wallet", lambda: KEY), (G, "HALT", os.path.join(self.d, "TRADER_HALT")),
                                    (X.time, "sleep", lambda s: self.net.tick(s))):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(X._TICKET.clear)
        X.init()
        self.venue = X.XrplDexTestnet()

    def refused(self, needle, fn, *a, kind=V.VenueRefused, **k):
        with self.assertRaises(V.VenueError) as c:
            fn(*a, **k)
        self.assertIn(needle, str(c.exception))
        self.assertEqual(type(c.exception), kind, str(c.exception))

    def unsure(self, needle, fn, *a, **k):
        self.refused(needle, fn, *a, kind=V.VenueError, **k)

    def path(self, name):
        return os.path.join(self.folder, name)

    def raw(self, name):
        with open(self.path(name), "rb") as fh:
            return fh.read()

    def write(self, name, body):
        with open(self.path(name), "wb") as fh:
            fh.write(body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode())

    def config(self, **k):
        self.write("config.json", dict({"network": "testnet"}, **k))

    def rows(self):
        return [json.loads(x) for x in self.raw("orders.jsonl").splitlines()][1:]

    def live(self, side="sell", qty="5", **k):
        return self.venue.place("XRP", side, qty, dry_run=False, **k)

    def near(self, a, b, tol="1e-9"):
        self.assertLessEqual(abs(D(a) - D(b)), D(tol), "%s is not %s" % (a, b))


class QPrice(Case):
    def test_Q01_book_alone_walks_the_offers(self):
        self.net.asks = [ask_offer("1.01", 10), ask_offer("1.02", 10, OTHER), ask_offer("1.03", 10, "rThird")]
        q = X.quote("buy", "15")
        self.assertEqual(q["tokens"], D("15.2"))                    # 10 at 1.01 and 5 at 1.02
        self.assertEqual(q["middle_price"], D(1))
        self.near(q["cost_pct"], D("15.2") / 15 * 100 - 100)
        self.near(q["edge_price"], "1.02")
        self.assertEqual((q["pool_share_pct"], q["pool_fee_pct"], q["network_fee_drops"]), (0, None, 10))
        q = X.quote("sell", "10")
        self.assertEqual(q["tokens"], D("9.9"))
        self.near(q["cost_pct"], 1)

    def test_Q02_pool_alone_is_the_constant_product_with_its_fee(self):
        self.net.asks, self.net.bids, self.net.amm = [], [], (1000, 1000, 500)          # 0.5%
        q = X.quote("buy", "10")
        self.near(q["tokens"], D(1000) * 10 / 990 / D("0.995"), "1e-12")
        self.assertEqual((q["pool_share_pct"], q["pool_fee_pct"]), (100, D("0.5")))
        self.near(X.quote("sell", "10")["tokens"], D(1000) - D(10 ** 6) / (1000 + 10 * D("0.995")), "1e-12")
        # the middle holds the fee on both sides
        self.near(q["middle_price"], (1 / D("0.995") + D("0.995")) / 2, "1e-15")
        self.near(X.quote("buy", q["tokens"], unit="token")["xrp"], 10, "0.000001")
        self.net.amm = (4000, 1000, 0)                              # a pool that is not the same on both sides
        self.near(X.quote("buy", "40")["tokens"], D(1000) * 40 / 3960, "1e-12")
        self.near(X.quote("sell", "40")["tokens"], D(1000) * 40 / 4040, "1e-12")

    def test_Q03_pool_and_book_together_each_bit_once(self):
        """Against a slow, separate method: buy in 4000 small steps, each from whichever is cheaper at that moment."""
        rnd = random.Random(605)
        for _ in range(6):
            keep = 1 - D(rnd.choice([0, 100, 300])) / 100000
            px = [D(1) + D(rnd.randint(1, 300)) / 10000 for _ in range(4)]
            self.net.asks = [ask_offer(p, 20, "rMaker%d" % i) for i, p in enumerate(px)]
            self.net.bids, self.net.amm = [bid_offer("0.99", 50)], (2000, 2000, int((1 - keep) * 100000))
            left, pin, pout, step, paid = [[p, D(20)] for p in sorted(px)], D(2000), D(2000), D("0.015"), D(0)
            for _i in range(4000):
                pool_cost = pin * step / (pout - step) / keep
                if left and left[0][0] * step < pool_cost:
                    paid += left[0][0] * step
                    left[0][1] -= step
                    if left[0][1] <= 0:
                        left.pop(0)
                else:
                    paid, pin, pout = paid + pool_cost, pin * pout / (pout - step), pout - step
            q = X.quote("buy", "60")
            self.near(q["tokens"] / paid, 1, "0.00002")
            self.assertGreater(q["pool_share_pct"], 0)
            self.assertLess(q["pool_share_pct"], 100)
            self.near(X.quote("buy", q["tokens"], unit="token")["xrp"], 60, "0.000001")       # the same, told the other way

    def test_Q04_what_the_pool_owns_in_the_book_is_not_counted_again(self):
        self.net.amm = (1000, 1000, 0)
        want = X.quote("buy", "40")
        self.net.asks.insert(0, ask_offer("1.0001", 500, POOL))
        self.assertEqual(X.quote("buy", "40"), want)
        self.assertGreater(want["pool_share_pct"], 0)

    def test_Q05_expired_offers_are_not_there(self):
        now = int(time.time()) - X.RIPPLE_EPOCH
        want = X.quote("buy", "5")
        self.net.asks.insert(0, ask_offer("0.995", 500, OTHER, Expiration=now - 30))
        self.assertEqual(X.quote("buy", "5"), want)
        self.net.asks[0]["Expiration"] = now + 600
        self.assertLess(X.quote("buy", "5")["tokens"], want["tokens"])
        self.net.asks[0]["Expiration"] = "soon"
        self.unsure("an offer's expiry", X.quote, "buy", "5")

    def test_Q06_an_owner_can_pay_only_once(self):
        second = ask_offer("1.01", 10)
        del second["owner_funds"]                                   # only an owner's best offer says what they have
        self.net.asks = [ask_offer("1.01", 10, funds=12), second, ask_offer("1.04", 100, OTHER)]
        self.near(X.quote("buy", "15")["tokens"], 12 * D("1.01") + 3 * D("1.04"))
        self.net.asks[0]["owner_funds"] = str(10 ** 9)
        self.net.asks[1]["taker_gets_funded"] = "1000000"           # and the server's own word counts too
        self.near(X.quote("buy", "15")["tokens"], 11 * D("1.01") + 4 * D("1.04"))
        del self.net.asks[0]["owner_funds"]
        self.unsure("what its owner can pay", X.quote, "buy", "15")

    def test_Q07_the_issuers_fee_is_on_top_for_the_one_who_sends_the_token(self):
        plain = X.quote("buy", "10")
        self.net.rate = 1_001_500_000
        q = X.quote("buy", "10")
        self.near(q["tokens"], plain["tokens"] * D("1.0015"))
        self.near(q["book_price"], plain["book_price"])
        self.assertEqual((q["issuer_fee_pct"], q["issuer_fee_paid_by_you"]), (D("0.15"), True))
        self.near(X.quote("buy", q["tokens"], unit="token")["xrp"], 10, "0.000001")
        s = X.quote("sell", "10")
        self.assertEqual((s["tokens"], s["issuer_fee_paid_by_you"]), (D("9.9"), False))
        # the buyer of XRP on the book pays it from what they have: 9.9 is not enough for 9.9
        self.net.bids = [bid_offer("0.99", 10, funds="9.9"), bid_offer("0.98", 50, OTHER)]
        self.near(X.quote("sell", "10")["tokens"], D("9.9") / D("1.0015") + (10 - 10 / D("1.0015")) * D("0.98"))
        for bad in (999_999_999, 2_000_000_001, "x", -5, True, 1.5):
            self.net.rate = bad
            self.unsure("transfer fee", X.quote, "buy", "10")
        self.net.rate = 0
        self.assertEqual(X.quote("buy", "10")["tokens"], plain["tokens"])

    def test_Q08_too_thin_refuses(self):
        self.net.asks = [ask_offer("1.01", 10)]
        self.refused("too thin", X.quote, "buy", "10.000001")
        X.quote("buy", "10")
        self.net.asks.append(ask_offer("1.2", 100, OTHER))
        self.refused("pushes the price more than 5%", X.quote, "buy", "11")
        self.net.asks = []
        self.refused("no middle price", X.quote, "sell", "1")
        self.net.asks, self.net.bids = [ask_offer("1.01", 10)], [bid_offer("0.99", 10), bid_offer("0.8", 100, OTHER)]
        self.refused("pushes the price more than 5%", X.quote, "sell", "11")
        self.net.asks, self.net.bids, self.net.amm = [], [], (100, 100, 0)
        self.refused("too thin", X.quote, "buy", "100")
        self.net.asks = [ask_offer("1.01", "0.1", "rM%d" % i) for i in range(60)]
        self.net.bids = [bid_offer("1", 50)]
        self.net.amm = None
        self.refused("in the part of the order book that was read", X.quote, "buy", "7")

    def test_Q09_a_cut_list_is_not_filled_up_from_the_pool_unsaid(self):
        """Behind the last offer that was read there may be better ones, so the pool's price is then an upper bound."""
        self.net.amm = (10 ** 6, 10 ** 6, 0)
        self.net.asks = [ask_offer("1.0001", 1, "rM%d" % i) for i in range(100)]
        q = X.quote("buy", "1000")
        self.assertGreater(q["pool_share_pct"], 80)
        self.assertLess(q["cost_pct"], D("0.2"))

    def test_Q10_a_missing_old_or_odd_answer_refuses(self):
        def cut(key):
            return lambda r: {k: v for k, v in r.items() if k != key}
        cases = {
            "server_info": [cut("info"), lambda r: {"status": "error", "error": "tooBusy"}, lambda r: b"<html>", lambda r: b"[]",
                            lambda r: b'{"result": 5}', lambda r: {"info": r["info"]},
                            lambda r: {"status": "success", "info": dict(r["info"], amendment_blocked=True)},
                            lambda r: {"status": "success", "info": {"network_id": 1}}],
            "ledger": [cut("ledger"), cut("ledger_index"), cut("validated"), cut("ledger_hash"), lambda r: dict(r, ledger={}),
                       lambda r: dict(r, validated=False)],
            "fee": [cut("drops"), lambda r: dict(r, drops={"base_fee": "10"}), lambda r: dict(r, drops={"base_fee": "10", "open_ledger_fee": "NaN"})],
            "account_info": [cut("account_data"), cut("account_flags"), cut("validated"), lambda r: dict(r, ledger_index=r["ledger_index"] - 1),
                             lambda r: dict(r, ledger_hash="00"), lambda r: dict(r, account_data={"Account": ALIKE})],
            "amm_info": [cut("amm"), lambda r: dict(r, status="error", error="tooBusy"), lambda r: dict(r, ledger_index=1),
                         lambda r: dict(r, amm=dict(r["amm"], trading_fee=1001)), lambda r: dict(r, amm=dict(r["amm"], trading_fee=None)),
                         lambda r: dict(r, amm=dict(r["amm"], amount=5)), lambda r: dict(r, amm=dict(r["amm"], amount2=tok(5, ALIKE)))],
            "book_offers": [cut("offers"), cut("validated"), lambda r: dict(r, offers=[5]), lambda r: dict(r, ledger_hash="00"),
                            lambda r: dict(r, offers=[dict(r["offers"][0], TakerGets=5)]),
                            lambda r: dict(r, offers=[dict(r["offers"][0], TakerPays={"currency": CUR, "issuer": ISS, "value": "-1"})]),
                            lambda r: dict(r, offers=[dict(r["offers"][0], owner_funds="many")])],
        }
        self.net.amm = (1000, 1000, 0)
        X.quote("buy", "5")
        for method, twists in cases.items():
            for i, t in enumerate(twists):
                with self.subTest(method=method, i=i):
                    self.net.twist = {method: t}
                    with self.assertRaises(V.VenueError):
                        X.quote("buy", "5")
        for method, t in (("amm_info", lambda r: dict(r, amm=dict(r["amm"], amount2=tok(-5)))),
                          ("book_offers", lambda r: dict(r, offers=[dict(r["offers"][0], owner_funds="-1")]))):
            self.net.twist = {method: t}
            self.unsure("could not be read" if method == "amm_info" else "", X.quote, "sell", "5")
        self.net.twist = {}
        for age, ok in ((55, True), (70, False), (-25, True), (-40, False)):
            self.net.age = age
            if ok:
                X.quote("buy", "5")
            else:
                self.unsure("by this machine's clock", X.quote, "buy", "5")
        self.net.age, self.net.fee = 3, "1001"
        self.refused("network fee", X.quote, "buy", "5")
        self.net.fee = "900"
        self.assertEqual(X.quote("buy", "5")["network_fee_drops"], 900)

    def test_Q11_frozen_or_closed_tokens_refuse(self):
        for flag in ("globalFreeze", "requireAuthorization"):
            self.net.twist = {"account_info": lambda r, f=flag: dict(r, account_flags=dict(r["account_flags"], **{f: True}))}
            self.refused("frozen this token", X.quote, "buy", "5")
        self.net.amm = (1000, 1000, 0)
        self.net.twist = {"amm_info": lambda r: dict(r, amm=dict(r["amm"], asset2_frozen=True))}
        self.refused("frozen in the pool", X.quote, "buy", "5")

    def test_Q12_a_market_that_crosses_itself_is_not_believed(self):
        self.net.bids = [bid_offer("1.05", 10)]
        self.unsure("cross", X.quote, "buy", "5")

    def test_Q13_the_pool_may_name_its_sides_in_either_order(self):
        self.net.amm = (1000, 1000, 100)
        want = X.quote("buy", "50")
        self.net.twist = {"amm_info": lambda r: dict(r, amm=dict(r["amm"], amount=r["amm"]["amount2"], amount2=r["amm"]["amount"]))}
        self.assertEqual(X.quote("buy", "50"), want)

    def test_Q14_round_trip(self):
        r = X.round_trip("10.1")
        self.assertEqual((r["there"]["xrp"], r["returned"]), (10, D("9.9")))
        self.near(r["cost_pct"], (1 - D("9.9") / D("10.1")) * 100)
        self.assertEqual(r["network_fee_drops"], 20)
        self.assertEqual(self.net.methods().count("ledger"), 1)     # one ledger for both ways


class TToken(Case):
    def test_T1_only_a_known_issuer(self):
        for name in ("USD", "", None, "rlusd2", CUR, ISS, ("RLUSD", ALIKE)):
            self.refused("is not a known token", X.quote, "buy", "5", token=name)
        self.assertEqual(self.net.calls, [])                        # not even asked
        for p in (dict(token="USD.BITSTAMP"), dict(token="USD.BITSTAMP", network="testnet")):
            self.refused("is not a known token", X.quote, "buy", "5", **p)

    def test_T2_a_look_alike_in_the_answers(self):
        for o in (ask_offer("0.5", 100, iss=ALIKE), ask_offer("0.5", 100, iss=MAIN_ISS)):
            self.net.asks = [o]
            self.unsure("not in the token that was asked for", X.quote, "buy", "5")

    def test_T3_a_look_alike_is_not_signed(self):
        tx = dict(X.plan_order("sell", "5")["tx"], Account=KEY.address, Sequence=1, LastLedgerSequence=765604)
        X._sign(tx, KEY)
        for bad in (tok(5, ALIKE), tok(5, MAIN_ISS), tok(5, cur="USD"), "5000000"):
            self.refused("issuer is not a known one", X._sign, dict(tx, TakerPays=bad), KEY)


class POrder(Case):
    def test_P1_a_sale(self):
        p = X.plan_order("sell", "5", slippage_pct="0.5")
        self.assertEqual(p["tx"], {"TransactionType": "OfferCreate", "Fee": "10", "Flags": 0x00020000 | 0x00080000,
                                   "TakerGets": "5000000", "TakerPays": tok("4.92525")})     # 5 * 0.99 * 0.995
        self.assertNotIn("submit", self.net.methods())

    def test_P2_a_purchase(self):
        p = X.plan_order("buy", "5", slippage_pct="0.5", fill="fok")
        self.assertEqual(p["tx"], {"TransactionType": "OfferCreate", "Fee": "10", "Flags": 0x00040000,
                                   "TakerPays": "5000000", "TakerGets": tok("5.07525")})     # 5 * 1.01 * 1.005
        self.assertEqual(p["most_tokens"], D("5.07525"))
        self.net.rate = 1_001_500_000
        self.refused("over the middle price, and the cap is 1%", X.plan_order, "buy", "5")       # the fee is part of the cost
        self.config(max_cost_pct="2")
        self.assertEqual(X.plan_order("buy", "5", slippage_pct="0.5")["most_tokens"], D("5.07525") * D("1.0015"))

    def test_P3_rounding_never_makes_the_worst_price_worse(self):
        for price in ("1.0033333333333", "1.0077777777777"):
            for qty in ("0.000001", "0.333333", "1.234567", "9.999999"):
                self.net.asks, self.net.bids = [ask_offer(price, 1000)], [bid_offer("0.9966666666666", 1000)]
                for side in ("buy", "sell"):
                    p = X.plan_order(side, qty, slippage_pct="0.1")
                    t = D((p["tx"]["TakerGets"] if side == "buy" else p["tx"]["TakerPays"])["value"])
                    self.assertLessEqual(len(t.as_tuple().digits), 15)
                    (self.assertLessEqual if side == "buy" else self.assertGreaterEqual)(t / D(qty), p["limit"])
                    self.near(t / D(qty) / p["limit"], 1, "1e-13")

    def test_P4_amounts_are_exact_or_refused(self):
        for bad in (0.1, 5.0, True, None, [5], b"5"):
            self.refused("must be text", X.plan_order, "sell", bad)
        for bad in ("0.0000001", "1.2345678"):
            self.refused("finer than one drop", X.plan_order, "sell", bad)
        for bad in ("0", "-5", "NaN", "Infinity", "five", ""):
            with self.assertRaises(V.VenueRefused):
                X.plan_order("sell", bad)
        for bad in ("0", "-5"):
            self.refused("must be above 0", X.plan_order, "sell", bad)
        self.assertEqual(X.plan_order("sell", D("0.1"))["drops"], 100000)
        self.assertEqual(X.plan_order("sell", 5)["drops"], 5000000)
        self.refused("'buy' or 'sell'", X.plan_order, "BUY", "5")
        self.refused("none waits on the book", X.plan_order, "buy", "5", fill="gtc")

    def test_P5_slippage_and_cost_have_a_ceiling(self):
        for bad in ("0.6", "-0.1", "50"):
            self.refused("is not between 0 and the cap", X.plan_order, "buy", "5", slippage_pct=bad)
        self.net.asks = [ask_offer("1.03", 100)]
        self.refused("over the middle price, and the cap is", X.plan_order, "buy", "5")
        self.net.asks = [ask_offer("1.00", 9), ask_offer("1.006", 100, OTHER)]
        self.refused("the last part of this size is outside it", X.plan_order, "buy", "10", slippage_pct="0.1")
        X.plan_order("buy", "9", slippage_pct="0.1")
        self.net.asks, self.net.bids = [ask_offer("1.00", 9)], [bid_offer("1.00", 9), bid_offer("0.994", 100, OTHER)]
        self.refused("the last part of this size is outside it", X.plan_order, "sell", "10", slippage_pct="0.1")

    def test_P6_the_reserve_and_the_fee_stay_aside(self):
        # one object owned and a trust line: 1 + 0.2 reserve, 10 drops of fee, 5 to sell
        self.net.drops = 6_200_010
        self.assertEqual(self.venue.place("XRP", "sell", "5")["live"], False)
        self.net.drops -= 1
        self.refused("not enough test XRP", self.venue.place, "XRP", "sell", "5")
        self.net.tokens, self.net.drops = None, 6_400_010           # no line yet: the trade makes one, and it costs 0.2
        self.venue.place("XRP", "sell", "5")
        self.net.drops -= 1
        self.refused("not enough test XRP", self.venue.place, "XRP", "sell", "5")
        self.net.drops, self.net.tokens = 1_200_010, "5.07525"
        self.venue.place("XRP", "buy", "5")
        self.net.tokens = "5.07524"
        self.refused("not enough RLUSD", self.venue.place, "XRP", "buy", "5")
        self.net.tokens, self.net.drops = "50", 1_200_009
        self.refused("not enough test XRP", self.venue.place, "XRP", "buy", "5")

    def test_P7_the_wallet_must_be_there_and_free(self):
        real = self.net.r_account_info
        self.net.r_account_info = lambda p: real(p) if p["account"] == ISS else {"status": "error", "error": "actNotFound"}
        self.refused("never received test XRP", self.venue.place, "XRP", "sell", "5")
        self.net.r_account_info = real
        for k in ("freeze", "freeze_peer"):
            self.net.twist = {"account_lines": lambda r, k=k: dict(r, lines=[dict(r["lines"][0], **{k: True})])}
            self.refused("is frozen", self.venue.place, "XRP", "sell", "5")
        self.net.twist = {"account_lines": lambda r: dict(r, lines=[dict(r["lines"][0], account=ALIKE)])}
        self.refused("not enough RLUSD", self.venue.place, "XRP", "buy", "5")            # a look-alike's token is not RLUSD
        self.net.twist = {"account_lines": lambda r: dict(r, lines=[dict(r["lines"][0], balance="-5")])}
        self.unsure("could not be read", self.venue.place, "XRP", "sell", "5")
        for t in (lambda r: dict(r, marker="x"), lambda r: dict(r, lines=None), lambda r: dict(r, validated=False)):
            self.net.twist = {"account_lines": t}
            self.unsure("", self.venue.place, "XRP", "sell", "5")


class SSend(Case):
    def test_S01_dry_is_the_default_and_sends_nothing(self):
        for k in ({}, {"dry_run": True}, {"dry_run": None}, {"dry_run": 0}, {"dry_run": "False"}):
            r = self.venue.place("XRP", "sell", "5", **k)
            self.assertEqual((r["live"], r["txid"]), (False, None))
        self.assertEqual((self.net.sent, self.rows()), ([], []))
        with mock.patch.object(X, "_sign", side_effect=AssertionError("signed")):
            self.venue.place("XRP", "sell", "5")
        self.refused("only XRP", self.venue.place, "BTC", "sell", "5")

    def test_S02_filled_and_what_was_sent(self):
        seen = []
        self.net.after_send = lambda: seen.append(self.rows())
        r = self.live()
        self.assertEqual((r["status"], r["qty"], r["live"], r["resting"]), ("FILLED", 5, True, False))
        self.assertEqual(r["tokens"], D("4.92525"))
        tx = decode(self.net.sent[0])
        self.assertEqual((len(self.net.sent), tx["LastLedgerSequence"], tx["Sequence"], tx["Account"], tx["Flags"], tx["TakerGets"]),
                         (1, 765604, 700000, KEY.address, 0x000A0000, "5000000"))
        self.assertNotIn("NetworkID", tx)
        # written before it was sent, with its hash and its last ledger
        self.assertEqual([(x["state"], x["hash"], x["last_ledger"]) for x in seen[0]], [("PENDING", X._hash(self.net.sent[0]), 765604)])
        self.assertEqual([x["state"] for x in self.rows()], ["PENDING", "FILLED"])
        self.assertTrue([p for u, m, p in self.net.calls if m == "submit"][0]["fail_hard"])

    def test_S03_what_is_reported_is_the_ledgers_word_not_the_first_answer(self):
        self.net.twist = {"submit": lambda r: dict(r, engine_result="tecKILLED")}
        self.assertEqual(self.live()["status"], "FILLED")
        self.net.twist, self.net.code = {}, "tecKILLED"             # the first answer says tesSUCCESS, the ledger does not
        r = self.live()
        self.assertEqual((r["status"], r["qty"], r["result"]), ("NOT_FILLED", 0, "tecKILLED"))

    def test_S04_part_filled(self):
        self.net.part = D("0.4")
        r = self.live()
        self.assertEqual((r["status"], r["qty"], r["tokens"]), ("PARTIAL", 2, D("1.9701")))
        r = self.live("buy", "5")
        self.assertEqual((r["status"], r["qty"], r["tokens"]), ("PARTIAL", 2, D("2.0301")))
        self.assertNotIn("WORSE", r["descr"])

    def test_S04b_the_default_can_fill_in_part_and_all_or_nothing_is_asked_for(self):
        self.live(qty="1")
        self.live(qty="1", fill="fok")
        self.assertEqual([decode(b)["Flags"] for b in self.net.sent], [0x000A0000, 0x000C0000])
        for text in (X.__doc__, X.XrplDexTestnet.place.__doc__):
            self.assertIn("part", text.lower())

    def test_S05_nothing_filled(self):
        for code, part in (("tecKILLED", 1), ("tecUNFUNDED_OFFER", 1), ("tesSUCCESS", 0)):
            self.net.code, self.net.part = code, D(part)
            r = self.live()
            self.assertEqual((r["status"], r["qty"], r["tokens"]), ("NOT_FILLED", 0, 0))
        self.assertEqual(X._used(X.load_orders(), int(time.time())), (0, 3))      # three orders, no XRP

    def test_S06_read_from_either_side_of_the_trust_line_and_a_new_line(self):
        for low in (True, False):
            for had in ("50", None):
                self.net.low, self.net.tokens = low, had
                self.assertEqual(self.live(qty="1")["tokens"], D("0.98505"))
                self.assertEqual(self.live("buy", "0.5")["tokens"], D("0.507525"))

    def test_S07_lost_then_found(self):
        self.net.on_submit = "lose"
        self.assertEqual(self.live()["status"], "FILLED")           # found while it still waited
        self.net.r_tx, real = (lambda p: (_ for _ in ()).throw(V.VenueError("no answer"))), self.net.r_tx
        self.unsure("UNKNOWN", self.live)
        self.assertEqual(self.rows()[-1]["state"], "UNKNOWN")
        self.refused("no final answer yet", self.live)              # nothing new, and nothing again
        self.assertEqual(len(self.net.sent), 2)
        self.assertEqual(X._used(X.load_orders(), int(time.time())), (10_000_000, 2))    # counted whole while open
        [(o, why)] = X.look()
        self.assertEqual((o["state"], bool(why)), ("UNKNOWN", True))
        self.net.r_tx = real
        [(o, why)] = X.look()
        self.assertEqual((o["state"], o["moved_drops"], why), ("FILLED", 5_000_000, ""))
        self.assertEqual(X.look(), [])                              # settled once
        self.assertEqual((len(self.net.sent), X._used(X.load_orders(), int(time.time()))), (2, (10_000_000, 2)))

    def test_S08_lost_then_expired(self):
        self.net.on_submit = "drop"
        self.refused("definitely not booked", self.live)
        self.assertEqual([x["state"] for x in self.rows()], ["PENDING", "EXPIRED"])
        self.assertEqual((len(self.net.sent), X._used(X.load_orders(), int(time.time()))), (1, (0, 1)))

    def test_S09_not_found_is_not_expired_until_every_ledger_was_searched(self):
        self.net.on_submit = "drop"
        with mock.patch.object(X, "WAIT_S", 4):                     # one look, and the last ledger has not come
            self.unsure("not in a validated ledger yet", self.live)
        last = self.rows()[0]["last_ledger"]
        self.net.seq = last
        self.assertEqual(X.look()[0][0]["state"], "UNKNOWN")        # it could still be in that one
        self.net.twist = {"account_info": lambda r: dict(r, ledger_index=last + 1)}
        self.assertEqual(X.look()[0][0]["state"], "UNKNOWN")        # also when only one answer is ahead
        self.net.twist = {}
        self.net.seq, self.net.searched = last + 1, False
        self.assertEqual(X.look()[0][0]["state"], "UNKNOWN")        # the server has a gap
        self.net.searched, self.net.sequence = True, 700001
        o, why = X.look()[0]
        self.assertEqual(o["state"], "UNKNOWN")
        self.assertIn("somebody must look", why)                    # something else used the number
        self.net.sequence = 700000
        self.net.twist = {"account_info": lambda r: dict(r, ledger_index=last)}
        self.assertEqual(X.look()[0][0]["state"], "UNKNOWN")
        self.net.twist = {}
        self.assertEqual(X.look()[0][0]["state"], "EXPIRED")
        q = [p for _u, m, p in self.net.calls if m == "tx"][-1]
        self.assertEqual((q["min_ledger"], q["max_ledger"]), (765600, 765604))

    def test_S10_a_result_that_does_not_add_up_settles_nothing(self):
        def nodes(r, f):
            return dict(r, meta=dict(r["meta"], AffectedNodes=f(r["meta"]["AffectedNodes"])))
        self.net.r_tx, real = (lambda p: {"status": "error", "error": "tooBusy"}), self.net.r_tx
        self.unsure("UNKNOWN", self.live)
        self.net.r_tx = real
        for i, t in enumerate((
                lambda r: dict(r, hash="00"), lambda r: dict(r, Account=ALIKE), lambda r: dict(r, Sequence=5), lambda r: dict(r, Fee="11"),
                lambda r: dict(r, validated=False), lambda r: dict(r, validated="true"), lambda r: dict(r, ledger_index=10 ** 6),
                lambda r: dict(r, meta="1200"), lambda r: dict(r, meta=dict(r["meta"], TransactionResult="terQUEUED")),
                lambda r: dict(r, meta=dict(r["meta"], TransactionResult="tecKILLED")), lambda r: nodes(r, lambda n: n[1:]),
                lambda r: nodes(r, lambda n: n[:3]), lambda r: nodes(r, lambda n: None), lambda r: nodes(r, lambda n: n + [5]))):
            with self.subTest(i=i):
                self.net.twist = {"tx": t}
                self.assertEqual(X.look()[0][0]["state"], "UNKNOWN")
        self.net.twist = {}
        # the newer answer shape, with the transaction in tx_json
        self.net.twist = {"tx": lambda r: {"tx_json": {k: r[k] for k in ("Account", "Sequence", "Fee")}, "hash": r["hash"], "meta": r["meta"],
                                           "validated": True, "ledger_index": r["ledger_index"], "status": "success"}}
        self.assertEqual(X.look()[0][0]["state"], "FILLED")

    def test_S10b_a_failure_that_does_not_add_up_settles_nothing_either(self):
        self.net.r_tx, real = (lambda p: {"status": "error", "error": "tooBusy"}), self.net.r_tx
        self.net.code = "tecKILLED"
        self.unsure("UNKNOWN", self.live)
        self.net.r_tx = real
        for change in ({"AffectedNodes": []}, {"TransactionResult": "tefFAILURE"}, {"TransactionResult": None}):
            self.net.twist = {"tx": lambda r, c=change: dict(r, meta=dict(r["meta"], **c))}
            self.assertEqual(X.look()[0][0]["state"], "UNKNOWN")
        self.net.twist = {}
        self.assertEqual(X.look()[0][0]["state"], "NOT_FILLED")

    def test_S11_worse_than_the_order_allowed_is_said(self):
        self.net.price = "0.9"
        self.assertIn("WORSE THAN THE ORDER ALLOWED", self.live()["descr"])
        self.net.price = "1.1"
        self.assertIn("WORSE THAN THE ORDER ALLOWED", self.live("buy", "5")["descr"])
        self.net.price = "1.0"
        self.assertNotIn("WORSE", self.live()["descr"])
        self.net.price, self.net.rate = None, 1_001_500_000          # the issuer's fee is not a worse price
        self.config(max_cost_pct="2")
        self.assertNotIn("WORSE", self.live("buy", "5")["descr"])

    def test_S12_an_old_price_is_not_signed_for(self):
        real, n = self.net.r_server_info, []

        def later(p):
            n.append(1)
            if len(n) == 3:                                         # the price, the second server, and right before signing
                self.net.seq += 4
            return real(p)
        self.net.r_server_info = later
        self.refused("ledgers old", self.live)
        self.assertEqual((self.net.sent, self.rows()), ([], []))

    def test_S13_not_written_is_not_sent(self):
        with mock.patch.object(X.os, "fsync", side_effect=OSError("disk full")):
            self.refused("not sent", self.live)
        self.assertEqual(self.net.sent, [])
        self.net.seq += 9
        self.assertEqual(X.look()[0][0]["state"], "EXPIRED")        # the line that did get there is settled like any other
        os.remove(self.path("orders.jsonl"))
        self.unsure("could not be written", X._append, {"id": "x"})
        self.assertFalse(os.path.exists(self.path("orders.jsonl")))

    def test_S14_stopped_after_writing_it_down(self):
        with mock.patch.object(X, "_submit", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.live()
        self.refused("no final answer yet", self.live)
        self.net.seq += 9
        self.assertEqual(X.look()[0][0]["state"], "EXPIRED")
        self.assertEqual(self.live()["status"], "FILLED")           # and the lock was given back

    def test_S15_only_the_written_order_can_be_sent_and_only_once(self):
        self.live()
        blob = self.net.sent[0]
        self.refused("only once", X._submit, blob)
        X._TICKET["hash"] = "00"
        self.refused("only once", X._submit, blob)
        self.assertEqual(len(self.net.sent), 1)

    def test_S16_the_signed_order_is_the_planned_one(self):
        tx = dict(X.plan_order("sell", "5")["tx"], Account=KEY.address, Sequence=1, LastLedgerSequence=765604)
        import xrpl.transaction as XT
        real = XT.sign
        with mock.patch.object(XT, "sign", lambda t, w: real(type(t).from_xrpl(dict(t.to_xrpl(), TakerGets="50000000")), w)):
            self.refused("not what was planned", X._sign, tx, KEY)
        for bad in (dict(tx, TransactionType="Payment"), dict(tx, Flags=0x00080000), dict(tx, Account=ALIKE)):
            self.refused("own immediate OfferCreate", X._sign, bad, KEY)
        from xrpl.models.transactions.transaction import Transaction
        blob, h = X._sign(tx, KEY)
        self.assertEqual(h, Transaction.from_xrpl(decode(blob)).get_hash())       # the same as xrpl-py's own


class FFiles(Case):
    def everything(self):
        return ((X.plan_order, ("sell", "5")), (self.venue.place, ("XRP", "sell", "5")), (self.live, ()))

    def test_F1_a_missing_file_refuses_and_is_not_made(self):
        for name in ("config.json", "orders.jsonl"):
            kept = self.raw(name)
            os.remove(self.path(name))
            for fn, a in self.everything():
                self.refused("Nothing is traded without it", fn, *a)
            self.refused("already there", X.init)                   # not half of the pair again: the day's count is gone
            self.assertFalse(os.path.exists(self.path(name)))
            self.write(name, kept)
        with mock.patch.object(X, "FOLDER", os.path.join(self.d, "none")):
            self.refused("run --init first", self.live)
            self.assertFalse(os.path.exists(X.FOLDER))
        self.assertEqual(self.net.sent, [])

    def test_F2_a_damaged_config_refuses_and_is_left(self):
        for bad in ("", "{", "[]", '{"max_order_xrp": "NaN"}', '{"max_order_xrp": "101"}', '{"max_order_xrp": 0}', '{"max_order_xrp": true}',
                    '{"max_orders_per_day": "2.5"}', '{"max_ordr_xrp": "5"}', '{"max_order_xrp": "1", "max_order_xrp": "9"}',
                    '{"max_slippage_pct": "5.1"}', '{"max_cost_pct": null}', '{"max_day_xrp": "501"}', b"\xff\xfe"):
            with self.subTest(bad=bad):
                self.write("config.json", bad)
                before = self.raw("config.json")
                for fn, a in self.everything():
                    self.refused("left as it is", fn, *a)
                self.assertEqual(self.raw("config.json"), before)
        self.write("config.json", "{}")                             # a cap left out is the default
        self.assertEqual(X.load_config(), {k: v[0] for k, v in X.CAPS.items()})
        self.config(max_order_xrp=2.5)
        self.assertEqual(X.load_config()["max_order_xrp"], D("2.5"))

    def test_F3_a_damaged_record_refuses_and_is_left(self):
        self.live()
        good = self.raw("orders.jsonl")
        head, first, second = good.splitlines()
        p, f = json.loads(first), json.loads(second)

        def lines(*rows):
            return b"".join((r if isinstance(r, bytes) else json.dumps(r).encode()) + b"\n" for r in rows)
        bads = [b"", b"\n", good[:-1], good[:-9], good + b"{}\n", good + b"x\n", b"\xff" + good, first + b"\n", lines(first, second),
                lines(head, second), lines(head, first, first), good + second + b"\n", lines(head, first, dict(f, state="GONE")),
                lines(head, first, second, dict(p, id="other")), lines(head, first, dict(f, moved_drops=None)),
                lines(dict(X.HEADER, network="mainnet"), first), lines(head, dict(p, limit="cheap")), lines(head, dict(p, at="now"))]
        bads += [lines(head, {k: v for k, v in p.items() if k != gone}) for gone in ("hash", "last_ledger", "xrp_drops", "account", "at")]
        for i, bad in enumerate(bads):
            with self.subTest(i=i):
                self.write("orders.jsonl", bad)
                for fn, a in self.everything() + ((X.look, ()),):
                    self.refused("left as it is", fn, *a)
                self.assertEqual(self.raw("orders.jsonl"), bad)
        self.assertEqual(len(self.net.sent), 1)
        self.write("orders.jsonl", good)
        self.assertEqual(self.live()["status"], "FILLED")

    def test_F4_two_at_once(self):
        go = ("import sys,time,os; sys.path.insert(0, sys.argv[1]); import covenant_oslock as L\n"
              "h = L.acquire(sys.argv[2]); print('held' if h else 'no', flush=True); sys.stdin.read()")
        other = subprocess.Popen([sys.executable, "-c", go, HERE, self.path(X.LOCK_NAME)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 text=True, encoding="utf-8")
        try:
            self.assertEqual(other.stdout.readline().strip(), "held")
            self.refused("another run is in progress", self.live)
            self.refused("another run is in progress", X.look)
            self.assertEqual((self.net.calls, self.rows()), ([], []))
        finally:
            other.communicate("")
        self.assertEqual(self.live()["status"], "FILLED")
        inner = []
        self.net.after_send = lambda: inner.append(self.assertRaises(V.VenueRefused, self.live))
        self.live()                                                 # and it is held right through the sending
        self.assertEqual((len(inner), len(self.net.sent)), (1, 2))

    def test_F5_the_caps(self):
        self.config(max_order_xrp="5", max_day_xrp="12", max_orders_per_day="4")
        for fn, a in ((X.plan_order, ("sell", "5.000001")), (self.live, ("sell", "5.000001"))):
            self.refused("over the cap of 5 XRP for one order", fn, *a)
        self.live()
        self.live("buy")
        self.refused("would pass the cap of 12 XRP", self.live, "sell", "2.000001")
        self.live("sell", "1")
        self.live("sell", "1")
        self.refused("and the cap is 4", self.live, "sell", "0.000001")
        self.assertEqual(len(self.net.sent), 4)
        old = [json.loads(x) for x in self.raw("orders.jsonl").splitlines()]
        for ago, n in ((86300, 4), (86500, 0), (-5000, 4)):         # 24 hours, and a clock set back frees nothing
            self.write("orders.jsonl", "".join(json.dumps(dict(r, at=int(time.time()) - ago) if "at" in r else r) + "\n" for r in old))
            self.assertEqual(X._used(X.load_orders(), int(time.time())), (12_000_000 if n else 0, n))

    def test_F6_only_what_moved_is_counted_once_it_is_known(self):
        self.net.part = D("0.4")
        self.live()
        self.assertEqual(X._used(X.load_orders(), int(time.time())), (2_000_000, 1))

    def test_F7_the_halt_file(self):
        for name in ("TRADER_HALT", "TRADER_HALT.txt"):
            p = os.path.join(self.d, name)
            open(p, "w").close()
            self.refused("halted", self.live)
            self.refused("halted", self.venue.place, "XRP", "sell", "5")
            os.remove(p)
        self.assertEqual(self.net.calls, [])
        real = X._sign

        def halt_now(*a):
            open(os.path.join(self.d, "TRADER_HALT"), "w").close()  # dropped while the order is being signed
            return real(*a)
        with mock.patch.object(X, "_sign", halt_now):
            self.refused("halted", self.live)
        self.assertEqual((self.net.sent, self.rows()), ([], []))
        self.assertEqual(X.look(), [])                              # looking is not ordering

    def test_F8_its_own_wallet_file_and_no_other(self):
        mock.patch.stopall()
        with mock.patch.object(X, "FOLDER", self.folder), mock.patch.object(X, "_post", self.net):
            self.refused("no test wallet", X._wallet)
            self.assertFalse(self.venue.has_credentials())
            self.write(X.WALLET_NAME, "not a seed, only words")
            import owner_only as O
            with mock.patch.object(O, "require_owner_only", side_effect=O.OwnerOnlyError("x")):
                self.refused("others can read", X._wallet)
            with mock.patch.object(O, "require_owner_only", lambda p: True):
                with self.assertRaises(V.VenueRefused) as c:
                    X._wallet()
                self.assertNotIn("only words", str(c.exception))
                self.assertIsNone(c.exception.__cause__)
                asked = []
                with mock.patch.object(X, "_read", lambda n, w: asked.append(n) or KEY.seed + "\n"):      # the key stays in memory
                    self.assertEqual(X._wallet().address, KEY.address)
                self.assertEqual(asked, ["wallet_testnet.seed"])
            with mock.patch.object(X, "FOLDER", os.path.join(HERE, "ops")):
                self.refused("inside the code folder", X._wallet)
            elsewhere = os.path.join(self.d, "elsewhere.seed")
            open(elsewhere, "w").close()
            os.remove(self.path(X.WALLET_NAME))
            try:
                os.symlink(elsewhere, self.path(X.WALLET_NAME))
            except (OSError, NotImplementedError):
                return                                              # Windows may not allow a link to be made here
            self.refused("points somewhere else", X._wallet)


class BBoth(Case):
    def off_by(self, method, change):
        self.net.twist2 = {method: change}

    def test_B1_who_is_asked(self):
        for n in X.NETWORKS.values():
            self.assertNotEqual(n["run_by"], n["second_run_by"])
            hosts = [n[k].split("/")[2].split(":")[0].split(".")[-2] for k in ("url", "second_url")]
            self.assertNotEqual(hosts[0], hosts[1])
        plan = X.plan_order("sell", "5")
        self.assertEqual(plan["quote"]["servers_asked"], ["Ripple", "XRPL Labs"])
        both = [m for u, m, _p in self.net.calls if u == self.net.url2]
        self.assertEqual(sorted(both), sorted(m for u, m, _p in self.net.calls if u == self.net.url))       # everything, not a sample
        self.assertEqual([p["ledger_index"] for u, m, p in self.net.calls if u == self.net.url2 and "ledger_index" in p], [765600] * 5)
        self.net.calls.clear()
        self.assertEqual(self.live()["plan"]["quote"]["servers_asked"], ["Ripple", "XRPL Labs"])
        self.assertIn((self.net.url2, "book_offers"), [(u, m) for u, m, _p in self.net.calls])

    def test_B2_a_second_server_that_says_something_else(self):
        self.net.amm = (1000, 1000, 100)

        def info(**k):
            return lambda r: dict(r, info=dict(r["info"], **k))
        cases = [
            ("server_info", info(network_id=0), "wrong network"), ("server_info", info(network_id=None), "wrong network"),
            ("ledger", lambda r: dict(r, ledger_hash="AB" * 32), "it has another ledger"),
            ("ledger", lambda r: dict(r, ledger_index=r["ledger_index"] + 1), "it has another ledger"),
            ("ledger", lambda r: dict(r, validated=False), "not validated"),
            ("book_offers", lambda r: dict(r, ledger_hash="AB" * 32), "not from validated ledger"),
            ("book_offers", lambda r: {k: v for k, v in r.items() if k != "validated"}, "not from validated ledger"),
            ("book_offers", lambda r: dict(r, offers=[]), "does not agree about ledger 765600"),
            ("amm_info", lambda r: dict(r, amm=dict(r["amm"], amount="1000000001")), "does not agree about ledger 765600"),
            ("amm_info", lambda r: dict(r, amm=dict(r["amm"], trading_fee=101)), "does not agree about ledger 765600"),
            ("amm_info", lambda r: dict(r, status="error", error="actNotFound"), "does not agree about ledger 765600"),
            ("account_info", lambda r: dict(r, account_data=dict(r["account_data"], TransferRate=1_000_000_001)), "does not agree about ledger 765600"),
        ]
        for i, (method, change, says) in enumerate(cases):
            with self.subTest(i=i):
                self.net.twist2 = {}
                X.plan_order("sell", "5", slippage_pct="0.5")
                self.off_by(method, change)
                for fn, a in ((X.plan_order, ("sell", "5")), (self.venue.place, ("XRP", "sell", "5")), (self.live, ()), (self.live, ("buy",))):
                    self.refused(says, fn, *a)
                self.refused("the second server (XRPL Labs)", self.live)
        self.assertEqual((self.net.sent, self.rows()), ([], []))

    def test_B3_the_smallest_difference_counts_and_only_for_this_size(self):
        self.net.bids = [bid_offer("0.99", 10), bid_offer("0.98", 100, OTHER)]
        self.off_by("book_offers", lambda r: r if isinstance(r["offers"][0]["TakerGets"], str) else dict(
            r, offers=[r["offers"][0], dict(r["offers"][1], TakerPays="100000001")]))
        X.plan_order("sell", "9", slippage_pct="0.5")                # the difference is further down than this goes
        self.config(max_order_xrp="50", max_cost_pct="3", max_slippage_pct="2")
        self.refused("does not agree", X.plan_order, "sell", "20", slippage_pct="2")
        self.net.twist2 = {}
        X.plan_order("sell", "20", slippage_pct="2")

    def test_B4_no_answer_is_not_made_up_for(self):
        for off, kind in ((self.net.url2, V.VenueRefused), (self.net.url, V.VenueError)):
            self.net.off, self.net.calls = {off}, []
            for fn, a in ((X.plan_order, ("sell", "5")), (self.live, ())):
                self.refused("no such server", fn, *a, kind=kind)
            if off == self.net.url:
                self.assertEqual({u for u, _m, _p in self.net.calls}, {off})        # the other does not step in
        self.net.off = set()
        for method in ("server_info", "ledger", "book_offers", "amm_info", "account_info", "fee"):
            for bad in (b"<html>", b"[]", b""):
                self.off_by(method, lambda r, b=bad: b)
                self.refused("could not be read", self.live)
            self.off_by(method, lambda r: {"status": "error", "error": "tooBusy"})
            self.refused("tooBusy", self.live)
        self.assertEqual((self.net.sent, self.rows()), ([], []))

    def test_B5_a_first_server_that_is_stuck(self):
        def ahead(by):
            return lambda r: dict(r, info=dict(r["info"], validated_ledger=dict(r["info"]["validated_ledger"], seq=self.net.seq + by)))
        self.off_by("server_info", ahead(3))
        self.venue.place("XRP", "sell", "5")
        self.off_by("server_info", ahead(4))
        self.refused("may be stuck", self.live)
        self.assertEqual(self.net.sent, [])

    def test_B6_a_quote_says_how_many_were_asked(self):
        q = X.quote("sell", "5")
        self.assertEqual((q["servers_asked"], {u for u, _m, _p in self.net.calls}), (["Ripple"], {self.net.url}))
        self.assertEqual(X.round_trip("5")["there"]["servers_asked"], ["Ripple"])
        self.assertEqual(X.quote("sell", "5", both=True)["servers_asked"], ["Ripple", "XRPL Labs"])
        self.net.off = {self.net.url2}
        self.refused("does not confirm the price", X.quote, "sell", "5", both=True)
        self.net = Ledger("mainnet")
        self.assertEqual(X.quote("sell", "5", network="mainnet")["servers_asked"], ["InFTF"])

        def unmarked(r):
            return {k: v for k, v in r.items() if k != "validated"}
        self.off_by("book_offers", unmarked)                        # as Ripple's main network server answers this one question
        self.assertEqual(X.quote("sell", "5", network="mainnet", both=True)["servers_asked"], ["InFTF", "Ripple"])
        self.off_by("book_offers", lambda r: dict(r, validated=False))
        self.refused("not from validated ledger", X.quote, "sell", "5", network="mainnet", both=True)
        self.off_by("book_offers", lambda r: dict(unmarked(r), ledger_hash="AB" * 32))
        self.refused("not from validated ledger", X.quote, "sell", "5", network="mainnet", both=True)
        self.off_by("amm_info", unmarked)
        self.refused("not from validated ledger", X.quote, "sell", "5", network="mainnet", both=True)
        self.net.twist2, self.net.twist = {}, {"book_offers": unmarked}
        self.unsure("not from validated ledger", X.quote, "sell", "5", network="mainnet")

    def still_open(self, says):
        o, why = X.look()[0]
        self.assertIn("the second server (XRPL Labs)", why)
        self.assertIn(says, why)
        self.assertIn(o["state"], ("PENDING", "UNKNOWN"))
        self.assertEqual(X._used(X.load_orders(), int(time.time())), (5_000_000, 1))        # and the cap is still taken
        self.refused("no final answer yet", self.live)

    def test_B7_one_server_does_not_end_an_order(self):
        gone = {"status": "error", "error": "txnNotFound", "searched_all": True}

        def meta(**k):
            return lambda r: dict(r, meta=dict(r["meta"], **k))
        for code, state in (("tesSUCCESS", "FILLED"), ("tecKILLED", "NOT_FILLED")):
            with self.subTest(state=state):
                self.write("orders.jsonl", json.dumps(X.HEADER) + "\n")
                self.net.code = code
                self.off_by("tx", lambda r: dict(gone, searched_all=False))
                self.unsure("the second server (XRPL Labs) cannot tell yet", self.live)
                self.net.seq += 20
                self.still_open("cannot tell yet")
                self.off_by("tx", lambda r: dict(r, validated=False))
                self.still_open("cannot tell yet")
                self.off_by("tx", lambda r: dict(gone))
                self.still_open("somebody must look")                # it says never booked, but the sequence number is used
                self.off_by("tx", lambda r: dict(r, ledger_index=r["ledger_index"] - 1))
                self.still_open("gives another result")
                self.off_by("tx", lambda r: b"<html>")
                self.still_open("could not be read")
                self.off_by("server_info", lambda r: dict(r, info=dict(r["info"], network_id=0)))
                self.still_open("wrong network")
                self.off_by("tx", meta(TransactionResult="tecKILLED" if code == "tesSUCCESS" else "tesSUCCESS", **(
                    {"AffectedNodes": []} if code == "tesSUCCESS" else {})))
                self.still_open("does not confirm it" if code == "tesSUCCESS" else "gives another result")
                self.net.twist2, self.net.off = {}, {self.net.url2}
                self.still_open("no such server")
                self.net.off = set()
                self.assertEqual(X.look()[0][0]["state"], state)
                self.assertEqual([x["state"] for x in self.rows()], ["PENDING", "UNKNOWN", state])

    def test_B8_a_first_server_that_makes_up_a_fill_or_an_end(self):
        self.net.on_submit = "drop"
        self.net.twist = {"tx": lambda r: dict(r, searched_all=False)}
        self.unsure("UNKNOWN", self.live)
        o = self.rows()[0]
        self.net.twist = {}
        fake = Ledger()                                             # the same order, booked on a ledger of its own
        fake.book(self.net.sent[0])
        fake.seq = self.net.seq
        real = self.net.r_tx
        self.net.r_tx = fake.r_tx
        self.off_by("tx", lambda r: real({"transaction": o["hash"], "max_ledger": o["last_ledger"]}))
        self.still_open("gives another result")                     # a fill that never was
        self.net.r_tx = real
        self.off_by("tx", lambda r: fake.r_tx({"transaction": o["hash"], "max_ledger": o["last_ledger"]}))
        self.still_open("gives another result")                     # a fill kept quiet: "expired", and the order booked
        self.off_by("account_info", lambda r: dict(r, account_data=dict(r["account_data"], Sequence=700001)))
        self.still_open("somebody must look")
        self.net.twist2 = {}
        self.assertEqual(X.look()[0][0]["state"], "EXPIRED")


class MMain(Case):
    def test_M1_the_server_is_asked_which_network_it_is(self):
        for wrong in (0, 2, None, "1", True, 1.0, 21338):
            self.net.network_id = wrong
            for fn, a in ((self.live, ()), (X.plan_order, ("sell", "5")), (X.quote, ("sell", "5")), (self.venue.balances, ()),
                          (self.venue.open_orders, ())):
                self.refused("wrong network", fn, *a)
        self.assertEqual((self.net.sent, self.rows()), ([], []))

    def test_M2_the_address_changes_to_the_main_network_between_the_price_and_the_order(self):
        real, n = self.net.r_server_info, []

        def swap(p):
            n.append(1)
            if len(n) == 3:
                self.net.network_id = 0
            return real(p)
        self.net.r_server_info = swap
        self.refused("wrong network", self.live)
        self.assertEqual((self.net.sent, self.rows()), ([], []))

    def test_M3_a_main_network_server_that_says_it_is_the_test_network(self):
        self.net.seq = 109_215_000
        self.refused("could be used on the main network", self.live)
        self.assertEqual((self.net.sent, self.rows()), ([], []))

    def test_M4_nothing_is_signed_that_the_main_network_could_take(self):
        tx = dict(X.plan_order("sell", "5")["tx"], Account=KEY.address, Sequence=1)
        for last in (None, 0, -1, True, "5", 5.0, 100_000_000, 109_215_004):
            self.refused("not signed", X._sign, dict(tx, LastLedgerSequence=last), KEY)
        self.refused("not signed", X._sign, tx, KEY)
        X._sign(dict(tx, LastLedgerSequence=99_999_999), KEY)

    def test_M5_config_and_arguments(self):
        for value in ("mainnet", "", None, 0, "TESTNET"):
            self.config(network=value)
            self.refused("trades on the test network only", self.live)
        self.config(allow_mainnet=True)
        self.refused("unknown name allow_mainnet", self.live)
        self.config()
        for k in ({"network": "mainnet"}, {"allow_mainnet": True}, {"live": True}):
            with self.assertRaises(TypeError):
                self.venue.place("XRP", "sell", "5", dry_run=False, **k)
            with self.assertRaises(TypeError):
                X.plan_order("sell", "5", **k)
        with self.assertRaises(TypeError):
            X.XrplDexTestnet("mainnet")
        self.assertEqual(self.net.calls, [])

    def test_M6_a_main_network_price_does_not_become_an_order(self):
        self.net = Ledger("mainnet")
        snap = X.snapshot("mainnet", "RLUSD")
        self.refused("test network only", X._build, snap, "sell", "5", X.load_config(), None, "ioc")
        self.assertEqual(X.quote("sell", "5", network="mainnet")["tokens"], D("4.95"))
        self.assertEqual({u for u, _m, _p in self.net.calls}, {X.NETWORKS["mainnet"]["url"]})
        self.assertLessEqual(set(self.net.methods()), set(X.READS))
        self.refused("unknown network", X.quote, "sell", "5", network="devnet")

    def test_M7_the_questions_cannot_send(self):
        for network in ("mainnet", "testnet"):
            for m in ("submit", "submit_multisigned", "sign", "sign_for", "simulate", "wallet_propose"):
                self.refused("only reads", X.ask, network, m, {})
        self.refused("only once", X._submit, "1200")
        self.assertEqual(self.net.calls, [])

    def test_M8_orders_go_to_one_address_and_a_look_asks_there_too(self):
        self.live()
        self.assertEqual({u for u, m, _p in self.net.calls if m == "submit"}, {"https://s.altnet.rippletest.net:51234/"})
        self.assertEqual({u for u, m, _p in self.net.calls}, {"https://s.altnet.rippletest.net:51234/", "https://testnet.xrpl-labs.com/"})
        self.assertEqual((X.NETWORKS["testnet"]["id"], X.NETWORKS["mainnet"]["id"], X.MAIN_LEDGER_FLOOR), (1, 0, 100_000_000))
        self.assertFalse(set(X.NETWORKS["testnet"]["tokens"].values()) & set(X.NETWORKS["mainnet"]["tokens"].values()))
        # A full-history main network server has searched those old ledgers, and would call any lost order expired.
        self.net.on_submit = "lose"
        self.net.twist = {"tx": lambda r: {"status": "error", "error": "tooBusy"}}
        self.unsure("UNKNOWN", self.live)
        self.net.twist, self.net.booked, self.net.network_id, self.net.seq, self.net.sequence = {}, {}, 0, 109_215_000, 700001
        o, why = X.look()[0]
        self.assertEqual(o["state"], "UNKNOWN")
        self.assertIn("wrong network", why)

    def test_M9_nobody_calls_it(self):
        self.assertNotIn("xrpl-dex-testnet", [v.name for v in V.all_venues()])
        import covenant_tetsu_live as L
        import covenant_trader as T
        for m in (V, T, L, G):
            self.assertFalse(hasattr(m, "covenant_xrpl_dex"), m.__name__)
        self.assertEqual(self.venue.DRY_RUN, "local")
        self.assertIn("XRP", G.HOLD_ONLY)

    def test_M10_a_redirect_is_not_followed_and_nothing_is_said_about_us(self):
        self.assertIsNone(X._NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.invalid/"))
        got = []

        class Opener:
            def open(self, req, timeout=None):
                got.append(req)
                raise OSError("shut")
        with mock.patch.object(X.urllib.request, "build_opener", lambda *h: got.append(h) or Opener()):
            self.unsure("no answer from the ledger server", REAL_POST, "https://example.invalid/", b"{}")
        self.assertEqual(got[0], (X._NoRedirect,))
        self.assertEqual(got[1].get_header("User-agent"), "xrpl-client/1.0")


class CCommand(Case):
    def run_it(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = X.main(list(argv))
            except SystemExit as e:
                code = e.code
        return code, out.getvalue()

    def test_C1_reading(self):
        code, text = self.run_it("--quote", "buy", "5")
        self.assertEqual(code, 0)
        self.assertIn("Buying 5 XRP costs 5.05 RLUSD", text)
        self.assertIn("1.000% worse than the middle", text)
        code, text = self.run_it("--quote", "buy", "5.05", "--in", "RLUSD")
        self.assertIn("Buying 5 XRP costs 5.05 RLUSD", text)
        code, text = self.run_it("--round-trip", "10.1")
        self.assertIn("became 9.9, so 1.980% lost, plus 20 drops", text)
        code, text = self.run_it("--plan", "sell", "5")
        self.assertEqual(code, 0)
        self.assertIn("not signed and not sent", text)
        self.assertIn("two servers gave this same price: Ripple and XRPL Labs", text)
        self.assertIn("two servers gave this same price", self.run_it("--quote", "buy", "5", "--both")[1])
        self.assertIn("only one server was asked (run by Ripple)", self.run_it("--quote", "buy", "5")[1])
        self.assertEqual(self.run_it("--round-trip", "5", "--both")[0], 2)
        self.assertEqual(self.run_it("--quote", "buy", "5", "--token", "USD")[0], 2)
        self.assertEqual((self.net.sent, self.rows()), ([], []))

    def test_C2_status_and_look(self):
        self.live()
        self.net.calls.clear()
        code, text = self.run_it("--status")
        self.assertEqual((code, self.net.calls), (0, []))
        self.assertIn("1 orders, 5 XRP", text)
        self.assertIn("sell 5 XRP for RLUSD: FILLED, 5 XRP against 4.92525 RLUSD", text)
        self.assertNotIn(KEY.address, text)
        self.assertIn("Every order has its final answer", self.run_it("--look")[1])
        self.net.twist = {"tx": lambda r: {"status": "error", "error": "tooBusy"}}
        self.unsure("UNKNOWN", self.live)
        self.assertIn("1 without a final answer: run --look", self.run_it("--status")[1])
        self.assertEqual(self.run_it("--look")[0], 3)
        self.net.twist = {}
        code, text = self.run_it("--look")
        self.assertEqual((code, "FILLED" in text), (0, True))

    def test_C3_no_option_sends_or_trades_on_the_main_network(self):
        for argv in (("--plan", "sell", "5", "--network", "mainnet"), ("--look", "--network", "mainnet"), ("--status", "--network", "mainnet"),
                     ("--place", "sell", "5"), ("--quote", "buy", "5", "--in", "USD")):
            self.assertEqual(self.run_it(*argv)[0], 2, argv)
        self.assertEqual(self.net.calls, [])
        self.assertEqual(self.run_it("--init")[0], 2)               # already there

    def test_C4_the_shape_of_a_venue(self):
        self.assertEqual(self.venue.balances(), {"XRP": 100, "RLUSD": 100})
        self.assertEqual(self.venue.open_orders(), [])
        self.assertEqual(self.venue.meta("xrp")["symbol"], "XRP")
        self.net.twist = {"account_offers": lambda r: dict(r, validated=False)}
        self.unsure("could not be read", self.venue.open_orders)


class ZLast(unittest.TestCase):
    def test_Z1_no_connection_was_tried_and_no_key_was_written(self):
        self.assertEqual(TRIED, [])
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", 9))
        self.assertEqual(len(TRIED), 1, "the counter does not count")
        n = 0
        for base, _dirs, names in os.walk(ROOT):
            for name in names:
                with open(os.path.join(base, name), "rb") as fh:
                    body = fh.read()
                n += 1
                self.assertNotIn(KEY.seed.encode(), body, name)
                self.assertNotIn(KEY.private_key.encode(), body, name)
        self.assertGreater(n, 50)


if __name__ == "__main__":
    prog = unittest.main(verbosity=2, exit=False)
    n, bad = prog.result.testsRun, len({t.id().split(" ")[0] for t, _ in prog.result.failures + prog.result.errors})
    print("A605: %d/%d passed" % (n - bad, n))        # the sweep reads this line; without it a run counts as no result
    shutil.rmtree(ROOT, ignore_errors=True)
    sys.exit(1 if bad or not n else 0)

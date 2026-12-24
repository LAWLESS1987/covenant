#!/usr/bin/env python3
r"""
covenant_xrpl_dex.py -- trade on the XRP Ledger's own exchange, on the TEST network only (A605).

WHAT IT IS
  quote()   read-only. What a size would cost now: the order book and the pool priced together, the issuer's
            transfer fee, the network fee. Works on the main network too, because it only reads.
  place()   one immediate order (OfferCreate) on the TEST network. dry_run=True is the default and sends nothing.
            The default, 'ioc', takes what is there at the worst price or better and drops the rest, so it can be filled
            whole, IN PART, or not at all. Only 'fok' is all or nothing. Neither waits on the book.
  look()    settles an order whose answer was lost, by its hash, from the validated ledger.

TWO SERVERS. The ledger keeps an order to its worst price, but that price is worked out from what a server says. So a plan
and an order need a second server, run by somebody else, that gives the same price for the same size from the same ledger;
and an order is only settled when both read the same result. Anything else refuses, or leaves the order open. There is no
falling back to one. What this cannot catch: both being wrong together, and a market that moves after the ledger was read.

WHAT IT IS NOT
  Not a strategy, and nothing here says trading wins: our own tests found no strategy that does, even at zero cost.
  Not in venues.all_venues(), not on a schedule, and no trader calls it.
  Not a way to the main network. There is no switch for that, here or in the config. Three separate things stop it:
    1. the address orders go to is a constant, and the server must say its network id is 1;
    2. nothing is signed unless its LastLedgerSequence is under MAIN_LEDGER_FLOOR. The main network passed that
       ledger long ago and only counts up, so a transaction signed here is expired there, whoever sends it;
    3. only token issuers of the test network are accepted in an order.
  Not a way to the hold-only XRP. It reads one wallet file, FOLDER/wallet_testnet.seed, and no other, and has no
  argument that names another.

FILES, all in %USERPROFILE%\.xrpl_dex_testnet, outside this folder:
  config.json          the caps. Written once by --init. A key left out gets the default; an unknown key refuses.
  orders.jsonl         every order, written before it is sent. Append only. Never repaired by this program.
  wallet_testnet.seed  a TEST network seed. This program never makes one.
A file that is missing or damaged refuses, and is left as it is.

PROTOCOL FACTS were read from these pages on 2026-12-24:
  https://xrpl.org/docs/tutorials/public-servers                                    the servers, and who runs each
  https://xrpl.org/docs/references/protocol/transactions/types/offercreate          the fields, flags and tecKILLED
  https://xrpl.org/docs/concepts/tokens/decentralized-exchange/offers               buy and sell, funding, expiry
  https://xrpl.org/docs/concepts/tokens/decentralized-exchange/automated-market-makers   the pool and its fee
  https://xrpl.org/docs/references/http-websocket-apis/public-api-methods/path-and-order-book-methods/book_offers
  https://xrpl.org/docs/references/http-websocket-apis/public-api-methods/path-and-order-book-methods/amm_info
  https://xrpl.org/docs/concepts/tokens/fungible-tokens/transfer-fees               the sender pays, on top
  https://xrpl.org/docs/concepts/tokens/fungible-tokens/trust-line-tokens           a trade makes the trust line
  https://xrpl.org/docs/concepts/accounts/reserves                                  base plus one part per object
  https://xrpl.org/docs/concepts/transactions/reliable-transaction-submission       write first, look up later
  https://xrpl.org/docs/concepts/transactions/finality-of-results                   only a validated result is final
  https://xrpl.org/docs/references/http-websocket-apis/public-api-methods/transaction-methods/tx    searched_all
  https://xrpl.org/docs/references/protocol/transactions/metadata                   what a transaction changed
  https://xrpl.org/docs/references/protocol/transactions/common-fields              network ids, LastLedgerSequence
  https://xrpl.org/docs/references/protocol/data-types/currency-formats             drops, and 15 digits for tokens

USE
  python covenant_xrpl_dex.py --quote buy 25 --in RLUSD --network mainnet     what $25 of XRP costs now
  python covenant_xrpl_dex.py --round-trip 25 --network mainnet               buy and sell back, both ways
  python covenant_xrpl_dex.py --init | --plan sell 5 | --status | --look
LICENCE: public domain.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from decimal import ROUND_CEILING, ROUND_FLOOR, Context, Decimal, InvalidOperation, localcontext

import covenant_oslock
import guards
from venues import VenueError, VenueRefused

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(os.path.expanduser("~"), ".xrpl_dex_testnet")
CONFIG_NAME, ORDERS_NAME, WALLET_NAME, LOCK_NAME = "config.json", "orders.jsonl", "wallet_testnet.seed", "one_at_a_time.lock"

RLUSD = "524C555344000000000000000000000000000000"
USDC = "5553444300000000000000000000000000000000"

# Anybody can issue a token called USD, so a token is a currency AND an issuer, and only these are known.
# RLUSD, both networks: docs.ripple.com/products/stablecoin/developer-resources/rlusd-on-the-xrpl
# USDC, both networks: developers.circle.com/stablecoins/usdc-contract-addresses
# Bitstamp's USD: the example issuer on xrpl.org's book_offers page; the account names bitstamp.net as its domain.
# The servers and who runs each: xrpl.org/docs/tutorials/public-servers. Two names of one operator are not two servers.
NETWORKS = {
    "testnet": {"url": "https://s.altnet.rippletest.net:51234/", "run_by": "Ripple", "id": 1,
                "second_url": "https://testnet.xrpl-labs.com/", "second_run_by": "XRPL Labs", "tokens": {
        "RLUSD": (RLUSD, "rpcFL7MzZvGYFCihoUx9nrhhgAp4nSDdvG"),
        "USDC": (USDC, "rHuGNhqTG32mfmAvWA8hUyWRLV3tCSwKQt")}},
    "mainnet": {"url": "https://xrplcluster.com/", "run_by": "InFTF", "id": 0,     # read-only quotes, nothing else
                "second_url": "https://s1.ripple.com:51234/", "second_run_by": "Ripple", "tokens": {
        "RLUSD": (RLUSD, "rMxCKbEDwqr76QuheSUMdEGf4B9xJ8m5De"),
        "USDC": (USDC, "rGm7WCVp9gb4jZHWTEtGUr4dd74z2XuWhE"),
        "USD.BITSTAMP": ("USD", "rvYAfWj5gh67oV6fW32ZzP3Aw4Eubs59B")}},
}
READS = frozenset(("server_info", "ledger", "fee", "account_info", "account_lines", "account_offers", "amm_info",
                   "book_offers", "tx"))

MAIN_LEDGER_FLOOR = 100_000_000   # the main network was at 109,214,958 on 2026-12-24; the test network at 765,553
LEDGERS_TO_LIVE = 4               # what the reliable-submission page advises: last validated ledger + 4
MAX_QUOTE_LEDGERS = 3             # a price older than this many ledgers is not signed for
MAX_AGE_S, MAX_AHEAD_S = 60, 30   # the ledger's close time against this machine's clock
BOOK_LIMIT, BOOK_FULL = 100, 60   # asked for, and from how many offers on the list may have been cut short
THIN_PCT = Decimal(5)             # a size that pushes the price further than this from the middle is refused
MAX_FEE_DROPS = 1000
WAIT_S, WAIT_STEP_S = 40, 4
RIPPLE_EPOCH = 946_684_800
DROPS = Decimal(1_000_000)
TF_IOC, TF_FOK, TF_SELL = 0x00020000, 0x00040000, 0x00080000

#: name -> (default, lowest, highest). The config can move a cap inside these, never past them.
CAPS = {
    "max_order_xrp": (Decimal(10), Decimal("0.000001"), Decimal(100)),
    "max_day_xrp": (Decimal(50), Decimal("0.000001"), Decimal(500)),
    "max_orders_per_day": (Decimal(10), Decimal(1), Decimal(50)),
    "max_slippage_pct": (Decimal("0.5"), Decimal(0), Decimal(5)),
    "max_cost_pct": (Decimal(1), Decimal(0), Decimal(5)),
}
HEADER = {"kind": "xrpl-dex-orders", "version": 1, "network": "testnet"}
FINAL = ("FILLED", "PARTIAL", "NOT_FILLED", "EXPIRED")

_MATH = Context(prec=50)
_DOWN15, _UP15 = Context(prec=15, rounding=ROUND_FLOOR), Context(prec=15, rounding=ROUND_CEILING)


# --------------------------------------------------------------------------------------------------- numbers
def _dec(x, name, low=None):
    """An exact number from text, a whole number or a Decimal. Never a float: 0.1 is not 0.1 there."""
    if isinstance(x, (bool, float)) or not isinstance(x, (str, int, Decimal)):
        raise VenueRefused("%s must be text, a whole number or a Decimal, not %s" % (name, type(x).__name__))
    try:
        d = Decimal(x.strip() if isinstance(x, str) else x)
    except InvalidOperation:
        raise VenueRefused("%s is not a number: %r" % (name, x)) from None
    if not d.is_finite():
        raise VenueRefused("%s is not a finite number: %r" % (name, x))
    if low is not None and d <= low:
        raise VenueRefused("%s must be above %s, got %s" % (name, low, x))
    return d


def _whole(x, name):
    """A whole number at or above zero, as the servers write it (a JSON number, or digits in quotes)."""
    if isinstance(x, str) and x.isascii() and x.isdigit():
        return int(x)
    if isinstance(x, int) and not isinstance(x, bool) and x >= 0:
        return x
    raise VenueError("%s is missing or not a whole number (%r)" % (name, x))


def _drops(xrp, name="the amount"):
    d = _dec(xrp, name, low=0)
    scaled = _MATH.multiply(d, DROPS)
    if scaled != scaled.to_integral_value():
        raise VenueRefused("%s XRP is finer than one drop (0.000001 XRP)" % d)
    return int(scaled)


def _plain(d):
    s = format(Decimal(d), "f")
    return (s.rstrip("0").rstrip(".") or "0") if "." in s else s


# --------------------------------------------------------------------------------------------------- network
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None               # an answer from another address is not an answer


def _post(url, body):
    """The one way out of this file. No key, no name of ours, no retry."""
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json",
                                                          "User-Agent": "xrpl-client/1.0"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=20) as r:
            return r.read(8_000_000)
    except urllib.error.HTTPError as e:
        raise VenueError("HTTP %d from the ledger server" % e.code) from None
    except (OSError, ValueError) as e:
        raise VenueError("no answer from the ledger server (%s)" % type(e).__name__) from None


def _call(url, method, params):
    raw = _post(url, json.dumps({"method": method, "params": [params]}).encode())

    def no_constant(_s):
        raise ValueError("not a number")
    try:
        result = json.loads(raw, parse_float=Decimal, parse_constant=no_constant)["result"]
    except (ValueError, KeyError, TypeError, RecursionError):
        raise VenueError("%s: the answer could not be read" % method) from None
    if not isinstance(result, dict):
        raise VenueError("%s: the answer could not be read" % method)
    return result


def ask(network, method, params, may_say=(), second=False):
    """One read-only question. `may_say` names the error answers the caller can use; any other error raises."""
    if network not in NETWORKS:
        raise VenueRefused("unknown network %r" % (network,))
    if method not in READS:
        raise VenueRefused("%r is not a read-only question; this function only reads" % (method,))
    result = _call(NETWORKS[network]["second_url" if second else "url"], method, params)
    if result.get("status") == "success" and "error" not in result:
        return result
    if result.get("error") in may_say:
        return result
    raise VenueError("%s: the server said %s" % (method, str(result.get("error") or "nothing usable")[:80]))


def server(network, second=False):
    """Who is answering, by its own word: the network id, its newest validated ledger and the reserves."""
    info = ask(network, "server_info", {}, second=second).get("info")
    info = info if isinstance(info, dict) else {}
    want, got = NETWORKS[network]["id"], info.get("network_id")
    if isinstance(got, bool) or not isinstance(got, int) or got != want:
        raise VenueRefused("wrong network: the server says its network id is %r, and %s is %d" % (got, network, want))
    if info.get("amendment_blocked"):
        raise VenueError("the server is out of date and cannot follow the network (amendment_blocked)")
    led = info.get("validated_ledger")
    if not isinstance(led, dict):
        raise VenueError("the server has no validated ledger")
    return {"seq": _whole(led.get("seq"), "the validated ledger number"),
            "base": _drops(led.get("reserve_base_xrp"), "the base reserve"),
            "inc": _drops(led.get("reserve_inc_xrp"), "the owner reserve")}


# ------------------------------------------------------------------------------------- one ledger, read once
def _token(network, name):
    toks = NETWORKS[network]["tokens"]
    if not isinstance(name, str) or name.upper() not in toks:
        raise VenueRefused("%r is not a known token on %s (known: %s). A name alone is not enough: anybody can issue "
                           "a token with any name" % (name, network, ", ".join(sorted(toks))))
    return toks[name.upper()]


def _amount(x, asset):
    """A ledger amount as a Decimal (XRP, not drops), and only of `asset`: None for XRP, else (currency, issuer)."""
    if asset is None:
        return _MATH.divide(Decimal(_whole(x if isinstance(x, str) else None, "an XRP amount")), DROPS)
    if not isinstance(x, dict) or (x.get("currency"), x.get("issuer")) != asset:
        raise VenueError("an amount is not in the token that was asked for")
    return _value(x.get("value"))


def _value(x):
    try:
        d = Decimal(x) if isinstance(x, str) else None
    except InvalidOperation:
        d = None
    if d is None or not d.is_finite() or d < 0:
        raise VenueError("a token amount could not be read (%r)" % (x,))
    return d


def _offers(rows, out, into, closed, pool_account, out_rate):
    """The offers a taker could really use, best first, as [(price, amount out)], price = in per out.

    Left out: expired ones, which stay in the list until somebody trips over them; and any owned by the pool, which is
    priced from its balances. What an owner can pay is counted down over all of that owner's offers."""
    if not isinstance(rows, list):
        raise VenueError("the order book could not be read")
    have, levels = {}, []
    for o in rows:
        if not isinstance(o, dict) or not isinstance(o.get("Account"), str):
            raise VenueError("an offer could not be read")
        owner, gets, pays = o["Account"], _amount(o.get("TakerGets"), out), _amount(o.get("TakerPays"), into)
        if owner not in have:
            if "owner_funds" not in o:
                raise VenueError("an offer does not say what its owner can pay")
            have[owner] = (_amount(o["owner_funds"], None) if out is None else _value(o["owner_funds"]))
        if gets <= 0 or pays <= 0:
            continue
        end = o.get("Expiration")
        if owner == pool_account or (end is not None and _whole(end, "an offer's expiry") <= closed):
            continue
        rate = Decimal(1) if out is not None and owner == out[1] else out_rate      # the owner pays the issuer's fee
        room = min(gets, _MATH.divide(have[owner], rate))
        if "taker_gets_funded" in o:
            room = min(room, _amount(o["taker_gets_funded"], out))
        if room <= 0:
            continue
        have[owner] = max(Decimal(0), have[owner] - _MATH.multiply(room, rate))
        levels.append((_MATH.divide(pays, gets), room))
    return sorted(levels, key=lambda lv: lv[0])


def snapshot(network, token, second_for=None):
    """Everything a price needs, all of it from ONE validated ledger. Anything missing, old or odd raises.

    `second_for` is a snapshot of the first server; the second server is then asked about that same ledger."""
    asset, second = _token(network, token), second_for is not None
    who = server(network, second)
    led = ask(network, "ledger", {"ledger_index": second_for["ledger"] if second else "validated"}, second=second)
    index, closed = _whole(led.get("ledger_index"), "the ledger number"), led.get("ledger")
    closed = _whole(closed.get("close_time") if isinstance(closed, dict) else None, "the ledger's close time")
    age = time.time() - (closed + RIPPLE_EPOCH)
    if not -MAX_AHEAD_S <= age <= MAX_AGE_S:
        raise VenueError("the newest ledger closed %d seconds ago by this machine's clock; the answer is old, or the "
                         "clock is wrong" % age)

    def at(method, params, may_say=()):
        r = ask(network, method, dict(params, ledger_index=index), may_say, second)
        # Ripple's main network server leaves the mark out of this one answer (seen 2026-12-24); the hash still ties it down.
        if second and network == "mainnet" and method == "book_offers":
            r.setdefault("validated", True)
        if r.get("validated") is not True or r.get("ledger_index") != index or r.get("ledger_hash") != led.get("ledger_hash"):
            raise VenueError("%s: the answer is not from validated ledger %d" % (method, index))
        return r
    if led.get("validated") is not True or not led.get("ledger_hash"):
        raise VenueError("the newest ledger is not validated")
    if second and (index, led["ledger_hash"]) != (second_for["ledger"], second_for["hash"]):
        raise VenueError("it has another ledger %d" % second_for["ledger"])

    issuer = at("account_info", {"account": asset[1]})
    root, flags = issuer.get("account_data"), issuer.get("account_flags")
    if not isinstance(root, dict) or root.get("Account") != asset[1] or not isinstance(flags, dict):
        raise VenueError("the issuer's account could not be read")
    if flags.get("globalFreeze") is not False or flags.get("requireAuthorization") is not False:
        raise VenueRefused("the issuer has frozen this token, or must approve each holder")
    tr = _whole(root.get("TransferRate", 0), "the issuer's transfer fee") or 10 ** 9
    if not 10 ** 9 <= tr <= 2 * 10 ** 9:
        raise VenueError("the issuer's transfer fee is out of range (%d)" % tr)

    xrp, tok = {"currency": "XRP"}, {"currency": asset[0], "issuer": asset[1]}
    amm = at("amm_info", {"asset": xrp, "asset2": tok}, may_say=("actNotFound",))
    pool, pool_account = None, None
    if "error" not in amm:
        a = amm.get("amm")
        if not isinstance(a, dict) or not isinstance(a.get("account"), str):
            raise VenueError("the pool could not be read")
        if a.get("asset_frozen") or a.get("asset2_frozen"):
            raise VenueRefused("the token is frozen in the pool")
        one, two = a.get("amount"), a.get("amount2")
        if isinstance(two, str):
            one, two = two, one
        fee = _whole(a.get("trading_fee"), "the pool's fee")
        if fee > 1000:
            raise VenueError("the pool's fee is out of range (%d)" % fee)
        pool = {"xrp": _amount(one, None), "token": _amount(two, asset), "fee": Decimal(fee) / 100_000}
        pool_account = a["account"]
        if pool["xrp"] <= 0 or pool["token"] <= 0:
            pool = None
    rate, book = Decimal(tr) / 10 ** 9, {}
    for side, out, into, g, p in (("buy", None, asset, xrp, tok), ("sell", asset, None, tok, xrp)):
        r = at("book_offers", {"taker_gets": g, "taker_pays": p, "limit": BOOK_LIMIT})
        rows = r.get("offers")
        book[side] = _offers(rows, out, into, closed, pool_account, rate if out else Decimal(1))
        book[side + "_cut"] = len(rows) >= BOOK_FULL or "marker" in r
    drops = ask(network, "fee", {}, second=second).get("drops")
    drops = drops if isinstance(drops, dict) else {}
    net_fee = max(_whole(drops.get(k), "the network fee") for k in ("base_fee", "open_ledger_fee"))
    if not 0 < net_fee <= MAX_FEE_DROPS:
        raise VenueRefused("the network fee is %d drops now, and the most this pays is %d" % (net_fee, MAX_FEE_DROPS))
    return {"network": network, "token": token.upper(), "asset": asset, "ledger": index, "hash": led["ledger_hash"],
            "server": who, "asked": [NETWORKS[network]["second_run_by" if second else "run_by"]], "book": book, "pool": pool, "issuer_rate": rate, "fee_drops": net_fee}


# --------------------------------------------------------------------------------------------------- pricing
def _pool_for(snap, side):
    """(in, out, share kept after the fee) for this direction, or None."""
    p = snap["pool"]
    if p is None:
        return None
    return (p["token"], p["xrp"], 1 - p["fee"]) if side == "buy" else (p["xrp"], p["token"], 1 - p["fee"])


def _best(snap, side):
    """The price of the very first bit, in per out, from the book or the pool, whichever is better."""
    pool, levels = _pool_for(snap, side), snap["book"][side]
    got = [levels[0][0]] if levels else []
    if pool:
        got.append(_MATH.divide(pool[0], pool[1] * pool[2]))
    return min(got) if got else None


def _walk(levels, pool, cut, out=None, into=None):
    """Take `out`, or spend `into`, from the book and the pool together: always the cheaper of the two next.

    The pool holds in*out constant, so its price climbs as it is used. Between two offers it is used until its price
    reaches the next offer's; then that offer is used. One bit of liquidity is counted once: the pool is one curve
    with a running total, and no offer is visited twice. -> (in, out, price of the last bit, out taken from the pool)"""
    with localcontext(_MATH):
        zero = Decimal(0)
        eff, b_in, b_out, last = zero, zero, zero, zero
        pin, pout, keep = pool or (None, None, None)

        def p_out(e):
            return pout * e / (pin + e) if pool else zero

        def done():
            spent = b_in + (eff / keep if pool else zero)
            edge = (pin + eff) ** 2 / (pin * pout * keep) if pool and eff > 0 else zero
            return spent, b_out + p_out(eff), max(edge, last), p_out(eff)
        for price, room in list(levels) + [(None, None)]:
            if pool:
                upto = None if price is None else max(eff, (price * pin * pout * keep).sqrt() - pin)
                if out is not None:
                    q = out - b_out
                    need = pin * q / (pout - q) if q < pout else None
                else:
                    need = (into - b_in) * keep
                if need is not None and (upto is None or need <= upto):
                    eff = need
                    return done()
                if upto is None:
                    break
                eff = upto
            if price is None:
                break
            left = (out - b_out - p_out(eff)) if out is not None else (into - b_in - (eff / keep if pool else zero)) / price
            take = min(room, left)
            b_out, b_in, last = b_out + take, b_in + take * price, price
            if take == left:
                return done()
    raise VenueRefused("too thin: there is not that much for sale" +
                       (" in the part of the order book that was read" if cut else ""))


def _price(snap, side, amount, unit):
    """The quote for one side of one snapshot. Amounts are rounded against the taker, never for."""
    if side not in ("buy", "sell"):
        raise VenueRefused("the side is 'buy' or 'sell' (of XRP), not %r" % (side,))
    if unit not in ("xrp", "token"):
        raise VenueRefused("the amount is in 'xrp' or in 'token', not %r" % (unit,))
    want = Decimal(_drops(amount)) / DROPS if unit == "xrp" else _dec(amount, "the amount", low=0)
    ask_px, bid_px = _best(snap, "buy"), _best(snap, "sell")
    if ask_px is None or bid_px is None:
        raise VenueRefused("too thin: nobody is on one side of the market, so there is no middle price")
    buying, rate, cut = side == "buy", snap["issuer_rate"], snap["book"][side + "_cut"]
    levels = snap["book"][side]
    with localcontext(_MATH):
        bid_px = 1 / bid_px
        if bid_px > ask_px * Decimal("1.01"):
            raise VenueError("the two sides of the market cross by more than 1%; something in the answers is wrong")
        mid = (ask_px + bid_px) / 2
        pool = _pool_for(snap, side)
        if buying:
            spent, got, edge, from_pool = _walk(levels, pool, cut, **({"out": want} if unit == "xrp" else {"into": want / rate}))
            edge_px = edge
        else:
            spent, got, edge, from_pool = _walk(levels, pool, cut, **({"into": want} if unit == "xrp" else {"out": want}))
            edge_px = 1 / edge
        if (edge_px / mid - 1 if buying else 1 - edge_px / mid) * 100 > THIN_PCT:
            raise VenueRefused("too thin: this size pushes the price more than %s%% from the middle" % THIN_PCT)
        if buying:
            xrp, tokens = got, _UP15.plus(spent * rate)
            xrp = want if unit == "xrp" else xrp.quantize(Decimal("0.000001"), ROUND_FLOOR)
        else:
            xrp, tokens = spent, _DOWN15.plus(got)
            xrp = want if unit == "xrp" else xrp.quantize(Decimal("0.000001"), ROUND_CEILING)
        if xrp <= 0 or tokens <= 0:
            raise VenueRefused("the amount is too small to trade")
        avg = tokens / xrp
        cost = (avg / mid - 1 if buying else 1 - avg / mid) * 100
        return {"network": snap["network"], "ledger": snap["ledger"], "side": side, "token": snap["token"],
                "xrp": xrp, "tokens": tokens, "average_price": avg, "middle_price": mid, "cost_pct": cost,
                "book_price": spent / got if buying else got / spent, "edge_price": edge_px,
                "pool_share_pct": from_pool / got * 100, "pool_fee_pct": snap["pool"]["fee"] * 100 if snap["pool"] else None,
                "issuer_fee_pct": (rate - 1) * 100, "issuer_fee_paid_by_you": buying and rate > 1,
                "network_fee_drops": snap["fee_drops"], "servers_asked": list(snap["asked"])}


def _second_opinion(snap, side, amount, unit="xrp"):
    """The second server must give the same price for this size from the same ledger, or this refuses.

    No difference is allowed for. One ledger has one content, and the sums here are exact, so an honest answer gives the same
    figures to the last digit (24 of 24 did on 2026-12-24, on both networks). The network fee alone is left out: it is each
    server's own reading of how busy it is, and is not in the ledger."""
    mine, who = _price(snap, side, amount, unit), NETWORKS[snap["network"]]["second_run_by"]
    try:
        other = snapshot(snap["network"], snap["token"], second_for=snap)
        theirs = _price(other, side, amount, unit)
    except VenueError as e:
        raise VenueRefused("the second server (%s) does not confirm the price: %s" % (who, e)) from None
    if other["server"]["seq"] - snap["ledger"] > MAX_QUOTE_LEDGERS:
        raise VenueRefused("the second server (%s) is %d ledgers further; the first one may be stuck"
                           % (who, other["server"]["seq"] - snap["ledger"]))
    odd = [k for k in mine if k not in ("network_fee_drops", "servers_asked") and mine[k] != theirs[k]]
    if odd:
        raise VenueRefused("the second server (%s) does not agree about ledger %d: %s" % (who, snap["ledger"], ", ".join(odd)))
    snap["asked"] = snap["asked"][:1] + other["asked"]


def quote(side, amount, token="RLUSD", network="testnet", unit="xrp", both=False):
    """What `amount` costs now. Reads, and does nothing else. side 'buy' or 'sell' is of XRP.

    One server is asked, and `servers_asked` in the answer says whose; both=True needs the second one to agree."""
    if network not in NETWORKS:
        raise VenueRefused("unknown network %r" % (network,))
    snap = snapshot(network, token)
    if both:
        _second_opinion(snap, side, amount, unit)
    return _price(snap, side, amount, unit)


def round_trip(tokens, token="RLUSD", network="testnet"):
    """Buy XRP with `tokens` and sell it straight back, both priced on one ledger as if the first had not moved it.
    One server is asked."""
    snap = snapshot(network, token)
    there = _price(snap, "buy", tokens, "token")
    back = _price(snap, "sell", there["xrp"], "xrp")
    with localcontext(_MATH):
        return {"there": there, "back": back, "spent": there["tokens"], "returned": back["tokens"],
                "cost_pct": (1 - back["tokens"] / there["tokens"]) * 100, "network_fee_drops": 2 * snap["fee_drops"]}


# ------------------------------------------------------------------------------------------- its own files
def _path(name):
    folder = os.path.realpath(FOLDER)
    if (os.path.normcase(folder) + os.sep).startswith(os.path.normcase(os.path.realpath(HERE)) + os.sep):
        raise VenueRefused("the trading folder is inside the code folder -- refusing")
    p = os.path.join(folder, name)
    if os.path.normcase(os.path.realpath(p)) != os.path.normcase(p):
        raise VenueRefused("%s points somewhere else -- refusing" % name)
    return p


def _read(name, what):
    try:
        with open(_path(name), "rb") as fh:
            return fh.read().decode("utf-8")
    except FileNotFoundError:
        raise VenueRefused("there is no %s (%s). Nothing is traded without it" % (what, name)) from None
    except (OSError, UnicodeDecodeError) as e:
        raise VenueRefused("the %s cannot be read (%s); it was left as it is" % (what, type(e).__name__)) from None


def load_config():
    text = _read(CONFIG_NAME, "config file")

    def once(pairs):
        if len({k for k, _ in pairs}) != len(pairs):
            raise ValueError("a key is there twice")
        return dict(pairs)
    try:
        raw = json.loads(text, parse_float=Decimal, object_pairs_hook=once)
        if not isinstance(raw, dict):
            raise ValueError("not a set of names and values")
        odd = sorted(set(raw) - set(CAPS) - {"network"})
        if odd:
            raise ValueError("unknown name %s" % odd[0])
        if raw.get("network", "testnet") != "testnet":
            raise ValueError("network is %r, and this program trades on the test network only" % (raw["network"],))
        cfg = {}
        for k, (default, low, high) in CAPS.items():
            v = _dec(raw.get(k, default), k)
            if not low <= v <= high or (k == "max_orders_per_day" and v != v.to_integral_value()):
                raise ValueError("%s is %s; it must be from %s to %s" % (k, v, low, high))
            cfg[k] = v
        return cfg
    except (ValueError, RecursionError, VenueRefused) as e:
        raise VenueRefused("the config file is damaged or not allowed (%s); it was left as it is" % str(e)[:120]) from None


def _fold(text):
    """orders.jsonl as {id: order}. One bad line refuses the whole file: a cap over half a record is not a cap."""
    lines = text.split("\n")
    if lines[-1] != "":
        raise ValueError("the last line was cut off")
    rows = [json.loads(ln) for ln in lines[:-1]]
    if not rows or rows[0] != HEADER:
        raise ValueError("the first line is not this program's")
    orders = {}
    for r in rows[1:]:
        if not isinstance(r, dict) or not isinstance(r.get("id"), str):
            raise ValueError("a line is not an order")
        o = orders.get(r["id"])
        if r.get("state") == "PENDING":
            if o is not None or any(x["hash"] == r.get("hash") for x in orders.values()):
                raise ValueError("an order is there twice")
            for k in ("at", "xrp_drops", "sequence", "first_ledger", "last_ledger", "fee_drops"):
                if isinstance(r.get(k), bool) or not isinstance(r.get(k), int) or r[k] < 0:
                    raise ValueError("%s is missing" % k)
            for k in ("hash", "side", "token", "issuer", "currency", "limit", "issuer_rate", "account"):
                if not isinstance(r.get(k), str) or not r[k]:
                    raise ValueError("%s is missing" % k)
            _value(r["limit"]), _value(r["issuer_rate"])
            orders[r["id"]] = dict(r)
        elif r.get("state") in FINAL + ("UNKNOWN",) and o is not None and o["state"] not in FINAL:
            if r["state"] in FINAL:
                _whole(r.get("moved_drops") if isinstance(r.get("moved_drops"), int) else None, "moved_drops")
            o.update({k: v for k, v in r.items() if k in ("state", "why", "result", "moved_drops", "moved_tokens",
                                                          "in_ledger", "note", "settled_at")})
        else:
            raise ValueError("a line does not follow from the ones before it")
    return orders


def load_orders():
    text = _read(ORDERS_NAME, "order record")
    try:
        return _fold(text)
    except (ValueError, KeyError, RecursionError, VenueError) as e:
        raise VenueRefused("the order record is damaged (%s); it was left as it is, and nothing is traded until "
                           "somebody has looked" % str(e)[:80]) from None


def _append(row):
    """One line, on the disk before this returns, or VenueError."""
    data = (json.dumps(row, sort_keys=True) + "\n").encode()
    try:
        fd = os.open(_path(ORDERS_NAME), os.O_WRONLY | os.O_APPEND | getattr(os, "O_BINARY", 0))   # never creates it
        try:
            if os.write(fd, data) != len(data):
                raise OSError("short write")
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError as e:
        raise VenueError("the order record could not be written (%s)" % type(e).__name__) from None


def init():
    """Write the default config and an empty order record, once. Never over anything, and never half of the pair again."""
    os.makedirs(os.path.realpath(FOLDER), mode=0o700, exist_ok=True)
    there = [n for n in (ORDERS_NAME, CONFIG_NAME) if os.path.lexists(_path(n))]
    if there:
        raise VenueRefused("already there: %s. Nothing was written; the day's count is in the order record" % ", ".join(there))
    body = {"network": "testnet", **{k: str(v[0]) for k, v in CAPS.items()}}
    for name, text in ((ORDERS_NAME, json.dumps(HEADER) + "\n"), (CONFIG_NAME, json.dumps(body, indent=1) + "\n")):
        with os.fdopen(os.open(_path(name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", newline="\n") as fh:
            fh.write(text)
    return os.path.realpath(FOLDER)


class _OneAtATime:
    def __enter__(self):
        if not os.path.isdir(FOLDER):
            raise VenueRefused("there is no config file: run --init first")
        try:
            self.fh = covenant_oslock.acquire(_path(LOCK_NAME))
        except OSError as e:
            raise VenueRefused("the lock file cannot be opened (%s)" % type(e).__name__) from None
        if self.fh is None:
            raise VenueRefused("another run is in progress; one at a time")

    def __exit__(self, *_exc):
        covenant_oslock.release(self.fh)


def _halted():
    halt = guards.halt_file()
    if halt:
        raise VenueRefused("ordering is halted (%s)" % halt)


def _open_ones(orders):
    return [o for o in orders.values() if o["state"] not in FINAL]


def _used(orders, now):
    """(XRP in drops, orders) of the last 24 hours. An order without a final answer counts whole; a settled one counts what
    really moved. Each order is one entry, however many lines it has, so nothing is counted twice."""
    day = [o for o in orders.values() if o["at"] > now - 86400]
    return sum(o["moved_drops"] if o["state"] in FINAL else o["xrp_drops"] for o in day), len(day)


def _check_caps(cfg, orders, drops, now):
    used, n = _used(orders, now)
    if drops > cfg["max_order_xrp"] * DROPS:
        raise VenueRefused("%s XRP is over the cap of %s XRP for one order" % (_plain(drops / DROPS), cfg["max_order_xrp"]))
    if n >= cfg["max_orders_per_day"]:
        raise VenueRefused("%d orders in the last 24 hours, and the cap is %s" % (n, cfg["max_orders_per_day"]))
    if used + drops > cfg["max_day_xrp"] * DROPS:
        raise VenueRefused("%s XRP in the last 24 hours; %s more would pass the cap of %s XRP"
                           % (_plain(used / DROPS), _plain(drops / DROPS), cfg["max_day_xrp"]))


# --------------------------------------------------------------------------------------------- building it
def _build(snap, side, xrp, cfg, slippage_pct, fill):
    """The OfferCreate for this order, without account, sequence or signature, and the numbers behind it."""
    if snap["network"] != "testnet":
        raise VenueRefused("orders are for the test network only")
    drops = _drops(xrp)
    slip = cfg["max_slippage_pct"] if slippage_pct is None else _dec(slippage_pct, "the slippage")
    if not 0 <= slip <= cfg["max_slippage_pct"]:
        raise VenueRefused("a slippage of %s%% is not between 0 and the cap of %s%%" % (slip, cfg["max_slippage_pct"]))
    if fill not in ("ioc", "fok"):
        raise VenueRefused("an order is 'ioc' (take what is there now) or 'fok' (all or nothing); none waits on the book")
    q = _price(snap, side, xrp, "xrp")
    if q["cost_pct"] > cfg["max_cost_pct"]:
        raise VenueRefused("this would cost %.3f%% over the middle price, and the cap is %s%%" % (q["cost_pct"], cfg["max_cost_pct"]))
    buying = side == "buy"
    with localcontext(_MATH):
        limit = q["book_price"] * (1 + slip / 100 if buying else 1 - slip / 100)
        # The last bit is dearer than the average. Past the limit the order would come back part filled by design.
        if q["edge_price"] > limit if buying else q["edge_price"] < limit:
            raise VenueRefused("too thin for a slippage of %s%%: the last part of this size is outside it" % slip)
        # Down for what is paid, up for what is asked: rounding never makes the worst price worse.
        tokens = (_DOWN15 if buying else _UP15).multiply(Decimal(drops) / DROPS, limit)
        if tokens <= 0:
            raise VenueRefused("the amount is too small to trade")
        most = _UP15.multiply(tokens, snap["issuer_rate"]) if buying else None
    amount = {"currency": snap["asset"][0], "issuer": snap["asset"][1], "value": _plain(tokens)}
    tx = {"TransactionType": "OfferCreate", "Fee": str(snap["fee_drops"]),
          "Flags": (TF_IOC if fill == "ioc" else TF_FOK) | (0 if buying else TF_SELL),
          "TakerPays": str(drops) if buying else amount, "TakerGets": amount if buying else str(drops)}
    return {"tx": tx, "quote": q, "drops": drops, "limit": limit, "most_tokens": most, "side": side, "slippage_pct": slip}


def _account(address, snap):
    """The wallet's own state on the same ledger as the price."""
    def at(method, params, may_say=()):
        r = ask("testnet", method, dict(params, account=address, ledger_index=snap["ledger"]), may_say)
        if "error" not in r and (r.get("validated") is not True or r.get("ledger_index") != snap["ledger"]):
            raise VenueError("%s: the answer is not from validated ledger %d" % (method, snap["ledger"]))
        return r
    info = at("account_info", {}, may_say=("actNotFound",))
    if "error" in info:
        raise VenueRefused("the test wallet is not on the test network yet: it has never received test XRP")
    root = info.get("account_data")
    if not isinstance(root, dict) or root.get("Account") != address:
        raise VenueError("the wallet's account could not be read")
    out = {"address": address, "drops": _whole(root.get("Balance"), "the balance"), "tokens": Decimal(0), "line": False,
           "sequence": _whole(root.get("Sequence"), "the sequence number"),
           "owned": _whole(root.get("OwnerCount"), "the owner count")}
    lines = at("account_lines", {"peer": snap["asset"][1]})
    if not isinstance(lines.get("lines"), list) or "marker" in lines:
        raise VenueError("the wallet's trust lines could not be read")
    for ln in lines["lines"]:
        if not isinstance(ln, dict):
            raise VenueError("the wallet's trust lines could not be read")
        if (ln.get("currency"), ln.get("account")) == snap["asset"]:
            if ln.get("freeze") or ln.get("freeze_peer"):
                raise VenueRefused("the wallet's %s is frozen" % snap["token"])
            out.update(line=True, tokens=_value(ln.get("balance")))
    return out


def _check_funds(plan, acct, snap):
    """The network fee and the whole reserve stay aside, with one more part when the trade makes a new trust line."""
    owned = acct["owned"] + (0 if acct["line"] else 1)
    aside = snap["server"]["base"] + snap["server"]["inc"] * owned + snap["fee_drops"]
    need = aside + (plan["drops"] if plan["side"] == "sell" else 0)
    if acct["drops"] < need:
        raise VenueRefused("not enough test XRP: this needs %s with the reserve and the fee kept aside, and there is %s"
                           % (_plain(need / DROPS), _plain(acct["drops"] / DROPS)))
    if plan["side"] == "buy" and acct["tokens"] < plan["most_tokens"]:
        raise VenueRefused("not enough %s: this can take up to %s, and there is %s"
                           % (snap["token"], _plain(plan["most_tokens"]), _plain(acct["tokens"])))


def plan_order(side, xrp, token="RLUSD", slippage_pct=None, fill="ioc"):
    """The order that would be sent, checked against the caps and two servers. Needs no wallet, and sends nothing."""
    cfg, orders = load_config(), load_orders()
    snap = snapshot("testnet", token)
    _second_opinion(snap, side, xrp)
    plan = _build(snap, side, xrp, cfg, slippage_pct, fill)
    _check_caps(cfg, orders, plan["drops"], int(time.time()))
    return plan


# ----------------------------------------------------------------------------------------- signing, sending
def _wallet():
    """The key in this program's own file. The text of the file never reaches a message."""
    path = _path(WALLET_NAME)
    if not os.path.isfile(path):
        raise VenueRefused("there is no test wallet (%s). This program does not make one" % WALLET_NAME)
    sys.path.insert(0, os.path.join(HERE, "ops"))
    try:
        from owner_only import OwnerOnlyError, require_owner_only
        from xrpl.wallet import Wallet
    except ImportError as e:
        raise VenueRefused("cannot sign here: %s is not installed" % (e.name or "a needed part")) from None
    finally:
        sys.path.pop(0)
    try:
        require_owner_only(path)
    except OwnerOnlyError:
        raise VenueRefused("others can read the wallet file; only its owner should") from None
    try:
        return Wallet.from_seed(_read(WALLET_NAME, "test wallet").strip())
    except VenueRefused:
        raise
    except Exception:                                                                       # noqa: BLE001
        raise VenueRefused("the wallet file does not hold a seed") from None


def _hash(blob):
    return hashlib.sha512(b"TXN\0" + bytes.fromhex(blob)).digest()[:32].hex().upper()


def _sign(tx, wallet):
    """Sign one test-network OfferCreate, and nothing else. -> (blob, hash)"""
    last, pays, gets = tx.get("LastLedgerSequence"), tx.get("TakerPays"), tx.get("TakerGets")
    if tx.get("Account") != wallet.address or tx.get("TransactionType") != "OfferCreate" or not tx.get("Flags", 0) & (TF_IOC | TF_FOK):
        raise VenueRefused("only this wallet's own immediate OfferCreate is signed here")
    if isinstance(last, bool) or not isinstance(last, int) or not 0 < last < MAIN_LEDGER_FLOOR:
        raise VenueRefused("not signed: without a LastLedgerSequence under %d this could be used on the main network"
                           % MAIN_LEDGER_FLOOR)
    known = set(NETWORKS["testnet"]["tokens"].values())
    if [(a["currency"], a["issuer"]) in known for a in (pays, gets) if isinstance(a, dict)] != [True]:
        raise VenueRefused("not signed: the token's issuer is not a known one of the test network")
    from xrpl.core.binarycodec import decode, encode
    from xrpl.models.transactions.transaction import Transaction
    from xrpl.transaction import sign
    try:
        blob = encode(sign(Transaction.from_xrpl(dict(tx)), wallet).to_xrpl())
        said = decode(blob)
    except Exception as e:                                                                  # noqa: BLE001
        raise VenueRefused("the order could not be signed (%s)" % type(e).__name__) from None
    said = {k: v for k, v in said.items() if k not in ("SigningPubKey", "TxnSignature")}
    if json.dumps(said, sort_keys=True) != json.dumps(_as_decoded(tx), sort_keys=True):
        raise VenueRefused("not sent: what was signed is not what was planned")
    return blob, _hash(blob)


def _as_decoded(tx):
    from xrpl.core.binarycodec import decode, encode
    return decode(encode(tx))


_TICKET = {}      # the one signed order that may be sent, put there by place() after it is on the disk


def _submit(blob):
    """Hand one written-down order to the test network, once. -> what the server said first, which settles nothing.

    There is no second try anywhere in this file. Any failure in here may mean the order went out."""
    ticket = _TICKET.pop("hash", None)
    if ticket is None or ticket != _hash(blob):
        raise VenueRefused("only an order that was just written down can be sent, and only once")
    try:
        r = _call(NETWORKS["testnet"]["url"], "submit", {"tx_blob": blob, "fail_hard": True})
        return "first answer: %s" % str(r.get("engine_result") or r.get("error") or "none")[:40]
    except VenueError as e:
        return "no answer: %s" % str(e)[:80]


# --------------------------------------------------------------------------------- what really happened
def _moved(meta, account, asset, fee_drops):
    """What this account gained (+) or gave (-), from the transaction's own metadata. -> (drops, tokens)"""
    nodes = meta.get("AffectedNodes")
    if not isinstance(nodes, list):
        raise VenueError("the result does not list what changed")
    drops, tokens = None, Decimal(0)
    for n in nodes:
        kind, body = next(iter(n.items())) if isinstance(n, dict) and len(n) == 1 else (None, None)
        if kind not in ("CreatedNode", "ModifiedNode", "DeletedNode") or not isinstance(body, dict):
            raise VenueError("a change in the result could not be read")
        now = body.get("NewFields" if kind == "CreatedNode" else "FinalFields") or {}
        was = body.get("PreviousFields") or {}
        if body.get("LedgerEntryType") == "AccountRoot" and now.get("Account") == account:
            after = _whole(now.get("Balance"), "a balance")
            drops = after - _whole(was.get("Balance", now.get("Balance")), "a balance") + fee_drops
        elif body.get("LedgerEntryType") == "RippleState":
            low, high = now.get("LowLimit") or {}, now.get("HighLimit") or {}
            if low.get("currency") != asset[0] or {low.get("issuer"), high.get("issuer")} != {account, asset[1]}:
                continue
            after = _signed(now.get("Balance"))
            before = _signed(was["Balance"]) if "Balance" in was else (Decimal(0) if kind == "CreatedNode" else after)
            change = _MATH.subtract(after, before)
            tokens += change if low["issuer"] == account else -change       # the balance is told from the low side
    if drops is None:
        raise VenueError("the result does not name the wallet's account")
    return drops, tokens


def _signed(x):
    try:
        d = Decimal(x["value"])
    except (KeyError, TypeError, InvalidOperation):
        raise VenueError("a token balance could not be read") from None
    if not d.is_finite():
        raise VenueError("a token balance could not be read")
    return d


def _outcome(o, second=False):
    """One server's word about one order. -> the row that settles it, or None while it cannot be told. Raises when the answer
    cannot be used. Nothing is sent."""
    newest = server("testnet", second)["seq"]                      # asked first, so "not found" is read after "expired"
    r = ask("testnet", "tx", {"transaction": o["hash"], "min_ledger": o["first_ledger"], "max_ledger": o["last_ledger"]},
            may_say=("txnNotFound",), second=second)
    if r.get("error") == "txnNotFound":
        if newest <= o["last_ledger"] or r.get("searched_all") is not True:
            return None
        a = ask("testnet", "account_info", {"account": o["account"], "ledger_index": "validated"}, second=second)
        seq = _whole((a.get("account_data") or {}).get("Sequence"), "the sequence number")
        if a.get("validated") is not True or _whole(a.get("ledger_index"), "the ledger number") <= o["last_ledger"]:
            return None
        if seq != o["sequence"]:
            raise VenueError("the order is not in the ledger, but the wallet's sequence number has moved, so something "
                             "else was sent; somebody must look")
        return {"state": "EXPIRED", "why": "it was never in a ledger, and can no longer be", "moved_drops": 0,
                "moved_tokens": "0"}
    if r.get("validated") is not True:
        return None
    body = r.get("tx_json") if isinstance(r.get("tx_json"), dict) else r
    meta, index = r.get("meta"), _whole(r.get("ledger_index", body.get("ledger_index")), "the ledger number")
    if (r.get("hash", body.get("hash")) != o["hash"] or body.get("Account") != o["account"] or index > o["last_ledger"]
            or body.get("Sequence") != o["sequence"] or body.get("Fee") != str(o["fee_drops"]) or not isinstance(meta, dict)):
        raise VenueError("the answer is about another transaction, or has no result")
    code = str(meta.get("TransactionResult") or "")
    drops, tokens = _moved(meta, o["account"], (o["currency"], o["issuer"]), o["fee_drops"])
    row = {"result": code, "in_ledger": index}
    if drops == 0 and tokens == 0 and (code == "tesSUCCESS" or code.startswith("tec")):
        return dict(row, state="NOT_FILLED", moved_drops=0, moved_tokens="0", why="nothing was exchanged; the network fee was paid")
    xrp, toks = (drops, -tokens) if o["side"] == "buy" else (-drops, tokens)
    if code != "tesSUCCESS" or xrp <= 0 or toks <= 0:
        raise VenueError("the result (%s) does not add up; somebody must look" % (code[:20] or "none"))
    row.update(state="FILLED" if xrp >= o["xrp_drops"] else "PARTIAL", moved_drops=xrp, moved_tokens=_plain(toks))
    with localcontext(_MATH):
        # One drop of give, for the ledger's own rounding.
        worst = Decimal(o["limit"]) * (Decimal(o["issuer_rate"]) if o["side"] == "buy" else 1)
        bad = toks > worst * (xrp + 1) / DROPS if o["side"] == "buy" else toks < worst * (xrp - 1) / DROPS
    if bad or xrp > o["xrp_drops"]:
        row["note"] = "WORSE THAN THE ORDER ALLOWED: somebody must look"
    return row


def _settle(o):
    """Write the final answer for one order when two servers give the same one. A final answer ends the order and frees the
    day's cap, so one server's word is not enough. -> (the order as it is now, why it is still open or '')"""
    who = NETWORKS["testnet"]["second_run_by"]
    try:
        row = _outcome(o)
        if row is None:
            return o, "not in a validated ledger yet"
        try:
            other = _outcome(o, second=True)
        except VenueError as e:
            raise VenueError("the second server (%s) does not confirm it: %s" % (who, e)) from None
        if other != row:
            return o, "the second server (%s) %s" % (who, "cannot tell yet" if other is None else "gives another result; somebody must look")
        _append(dict(row, id=o["id"], settled_at=int(time.time())))
    except VenueError as e:
        return o, str(e)
    return dict(o, **row), ""


def look():
    """Settle every order without a final answer. Reads the ledger, sends nothing. -> [(order, why still open)]"""
    with _OneAtATime():
        return [_settle(o) for o in _open_ones(load_orders())]


# ------------------------------------------------------------------------------------------------ the venue
class XrplDexTestnet:
    """The shape of a venue in venues.py, for the test network. It is NOT in venues.all_venues()."""
    name = "xrpl-dex-testnet"
    DRY_RUN = "local"             # the ledger has no preview that this uses; a dry run is this file's own checks

    def has_credentials(self):
        return os.path.exists(_path(WALLET_NAME))

    def meta(self, symbol):
        if str(symbol).upper() != "XRP":
            raise VenueRefused("only XRP is traded here, not %r" % (symbol,))
        return {"pair": "XRP/RLUSD", "symbol": "XRP", "ordermin": "0.000001", "lot_decimals": 6}

    def balances(self, token="RLUSD"):
        snap = snapshot("testnet", token)
        a = _account(_wallet().address, snap)
        return {"XRP": Decimal(a["drops"]) / DROPS, snap["token"]: a["tokens"]}

    def open_orders(self):
        """Offers waiting on the book. This program leaves none, so anything here was put there by something else."""
        server("testnet")
        r = ask("testnet", "account_offers", {"account": _wallet().address, "ledger_index": "validated"})
        if r.get("validated") is not True or not isinstance(r.get("offers"), list):
            raise VenueError("the open offers could not be read")
        return r["offers"]

    def place(self, symbol, side, qty, dry_run=True, token="RLUSD", slippage_pct=None, fill="ioc"):
        """One immediate order for `qty` XRP on the TEST network. Only dry_run=False sends.

        VenueRefused: definitely not booked. VenueError once it was sent: UNKNOWN, written down, never sent again; look()
        settles it. Otherwise a dict with what the validated ledger says was exchanged. With the default, 'ioc', that may be
        part of the order, or nothing; with 'fok' it is all or nothing."""
        self.meta(symbol)
        with _OneAtATime():
            _halted()
            cfg, orders = load_config(), load_orders()
            if _open_ones(orders):
                raise VenueRefused("an earlier order has no final answer yet; run --look first")
            wallet = _wallet()
            snap = snapshot("testnet", token)
            _second_opinion(snap, side, qty)
            plan = _build(snap, side, qty, cfg, slippage_pct, fill)
            _check_caps(cfg, orders, plan["drops"], int(time.time()))
            acct = _account(wallet.address, snap)
            _check_funds(plan, acct, snap)
            out = {"venue": self.name, "live": False, "venue_validated": False, "symbol": "XRP", "side": side,
                   "qty": Decimal(plan["drops"]) / DROPS, "resting": False, "plan": plan, "txid": None,
                   "descr": "DRY RUN: built and checked here, not signed, not sent"}
            if dry_run is not False:
                return out
            newest = server("testnet")["seq"]                       # the network is asked again, right before signing
            if not snap["ledger"] <= newest + 1 or newest - snap["ledger"] > MAX_QUOTE_LEDGERS:
                raise VenueRefused("the price is %d ledgers old; not sent" % (newest - snap["ledger"]))
            newest = max(newest, snap["ledger"])
            tx = dict(plan["tx"], Account=acct["address"], Sequence=acct["sequence"], LastLedgerSequence=newest + LEDGERS_TO_LIVE)
            blob, txid = _sign(tx, wallet)
            _halted()
            order = {"id": uuid.uuid4().hex, "state": "PENDING", "at": int(time.time()), "side": side, "hash": txid,
                     "xrp_drops": plan["drops"], "token": snap["token"], "currency": snap["asset"][0],
                     "issuer": snap["asset"][1], "limit": _plain(plan["limit"]), "issuer_rate": _plain(snap["issuer_rate"]),
                     "fee_drops": snap["fee_drops"], "account": acct["address"], "sequence": acct["sequence"],
                     "first_ledger": snap["ledger"], "last_ledger": newest + LEDGERS_TO_LIVE}
            try:
                _append(order)                                      # on the disk first, then out
            except VenueError as e:
                raise VenueRefused("not sent: %s" % e) from None
            _TICKET["hash"] = txid
            note, why = _submit(blob), ""
            for wait in range(0, WAIT_S, WAIT_STEP_S):
                time.sleep(WAIT_STEP_S)
                order, why = _settle(order)
                if order["state"] in FINAL:
                    break
            else:
                try:
                    _append({"id": order["id"], "state": "UNKNOWN", "why": why[:160], "note": note})
                except VenueError:
                    pass                                            # its PENDING line stands, and is as open as this
                raise VenueError("UNKNOWN: order %s has no final answer (%s; %s). It is not sent again; run --look"
                                 % (txid[:12], note, why))
            if order["state"] == "EXPIRED":
                raise VenueRefused("definitely not booked: %s (%s)" % (order["why"], note))
            return dict(out, live=True, venue_validated=True, txid=txid, status=order["state"], result=order["result"],
                        qty=Decimal(order["moved_drops"]) / DROPS, tokens=Decimal(order["moved_tokens"]),
                        descr=_say(order))


# --------------------------------------------------------------------------------------------- command line
def _say(o):
    xrp, tok = _plain(Decimal(o["xrp_drops"]) / DROPS), o["token"]
    head = "%s %s XRP for %s: %s" % (o["side"], xrp, tok, o["state"])
    if o["state"] in ("FILLED", "PARTIAL"):
        head += ", %s XRP against %s %s" % (_plain(Decimal(o["moved_drops"]) / DROPS), o["moved_tokens"], tok)
    return head + "".join("; " + o[k] for k in ("why", "note") if o.get(k))


def _say_quote(q):
    print("%s, ledger %d. %s %s XRP %s %s %s." % (
        q["network"], q["ledger"], "Buying" if q["side"] == "buy" else "Selling", _plain(q["xrp"]),
        "costs" if q["side"] == "buy" else "brings", _plain(q["tokens"]), q["token"]))
    print("  average price %.6f, middle price %.6f, so %.3f%% worse than the middle, all fees but the network's included"
          % (q["average_price"], q["middle_price"], q["cost_pct"]))
    print("  %.1f%% from the pool (its fee is %s), the rest from the order book; issuer's transfer fee %.3f%%%s; network fee %d drops"
          % (q["pool_share_pct"], "none, there is no pool" if q["pool_fee_pct"] is None else "%.3f%%" % q["pool_fee_pct"],
             q["issuer_fee_pct"], ", paid by you" if q["issuer_fee_paid_by_you"] else "", q["network_fee_drops"]))
    print("  two servers gave this same price: %s" % " and ".join(q["servers_asked"]) if len(q["servers_asked"]) > 1 else
          "  only one server was asked (run by %s), so this rests on its word alone" % q["servers_asked"][0])


def _status():
    print("Test network only. Nothing here can trade on the main network. Nothing here shows a profit.")
    print("  halted: %s" % (guards.halt_file() or "no"))
    print("  test wallet: %s" % ("there" if os.path.exists(_path(WALLET_NAME)) else "none, so nothing can be sent"))
    cfg, orders = load_config(), load_orders()
    used, n = _used(orders, int(time.time()))
    print("  caps: %s" % ", ".join("%s %s" % (k, _plain(v)) for k, v in cfg.items()))
    print("  last 24 hours: %d orders, %s XRP" % (n, _plain(Decimal(used) / DROPS)))
    for o in orders.values():
        print("  - " + _say(o))
    if _open_ones(orders):
        print("  %d without a final answer: run --look" % len(_open_ones(orders)))


def main(argv=None):
    p = argparse.ArgumentParser(description="The XRP Ledger's own exchange, on the TEST network. No option here sends an order.")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--quote", nargs=2, metavar=("buy|sell", "AMOUNT"), help="what an amount of XRP costs now (read-only)")
    g.add_argument("--round-trip", metavar="TOKENS", help="buy XRP for this many tokens and sell it back (read-only)")
    g.add_argument("--plan", nargs=2, metavar=("buy|sell", "XRP"), help="build and check a test order; sends nothing")
    g.add_argument("--status", action="store_true", help="caps, today's use and every order; asks no server")
    g.add_argument("--look", action="store_true", help="settle orders whose answer was lost; sends nothing")
    g.add_argument("--init", action="store_true", help="write the default config and an empty order record, once")
    p.add_argument("--token", default="RLUSD")
    p.add_argument("--in", dest="unit", default="XRP", help="what a --quote amount counts: XRP, or the token's name")
    p.add_argument("--both", action="store_true", help="with --quote: a second server must agree (--plan always asks it)")
    p.add_argument("--network", default="testnet", choices=sorted(NETWORKS), help="mainnet is for --quote and --round-trip")
    a = p.parse_args(argv)
    if a.network != "testnet" and not (a.quote or a.round_trip):
        p.error("the main network is for reading prices only")
    if a.both and not a.quote:
        p.error("--both goes with --quote")
    try:
        if a.quote:
            if a.unit.upper() not in ("XRP", a.token.upper()):
                p.error("--in is XRP or %s" % a.token)
            _say_quote(quote(a.quote[0], a.quote[1], a.token, a.network, "xrp" if a.unit.upper() == "XRP" else "token", a.both))
        elif a.round_trip:
            r = round_trip(a.round_trip, a.token, a.network)
            _say_quote(r["there"])
            _say_quote(r["back"])
            print("There and back: %s %s became %s, so %.3f%% lost, plus %d drops." % (
                _plain(r["spent"]), a.token.upper(), _plain(r["returned"]), r["cost_pct"], r["network_fee_drops"]))
        elif a.plan:
            plan = plan_order(a.plan[0], a.plan[1], a.token)
            _say_quote(plan["quote"])
            print("  worst price allowed %.6f (slippage %s%%). The order, not signed and not sent:" % (plan["limit"], plan["slippage_pct"]))
            print("  " + json.dumps(plan["tx"], sort_keys=True))
            print("  The wallet's balance, reserve and trust line are not checked here; place() checks them.")
        elif a.init:
            print("Written: %s and %s in %s" % (CONFIG_NAME, ORDERS_NAME, init()))
        elif a.look:
            done = look()
            for o, why in done:
                print("- " + _say(o) + ("; still open: " + why if why else ""))
            if not done:
                print("Every order has its final answer.")
            return 3 if any(why for _o, why in done) else 0
        else:
            _status()
    except VenueRefused as e:
        print("REFUSED: %s" % e)
        return 2
    except VenueError as e:
        print("NO ANSWER: %s" % e)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())

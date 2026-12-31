#!/usr/bin/env python3
"""covenant_exchange.py -- did both sides gain, or did the one who does not accept it? (A636, 2026-12-27)

LAWRENCE'S WORDS. "Yes, design it", then the rule: "Well, both benefit or one accepts", then "Yes, build it" -- to
step one, which only watches. This file answers a question about one transaction. It holds nothing, admits nothing,
and no node imports it. covenant_exchange_watch.py writes its answers down.

THE RULE. A deal goes when each side says it gains, or when a side that does not gain accepts it anyway. A signature
is a yes, so a signed line with no gain on it counts as "I gain nothing and accept". A missing yes: nothing moves.

NO MODEL GUESSES WHO GAINS. Each side says it, over its own ordinary key. The key says who speaks. It is no
permission, and there is no list of approved keys.

THE RECORD. One transaction, like a contract with every signature on one page. data["both_sides"] is exactly:
    {"terms": {...}, "signatures": {key id: {"pem": ..., "sig": base64}}}
and terms is exactly:
    v                  1
    network            the hash of the ledger's first block
    kind               "deal" or "gift"
    giver              key id of the sender
    to                 sha256 of the exact receiver string (the ledger keeps balances by that string, so the same
                       key written another way is another account)
    amount_micro       the amount in millionths, an integer
    what               what is given
    asks               what the giver gets for it; empty for a gift
    gains              {key id: "what I gain", or "" = "I gain nothing and accept"} for the giver, the receiver (in a
                       deal) and every third person the deal affects
    expires_at_height  the last block it may stand in
    salt               32 hex digits, so two equal deals are two deals
Everyone in gains signs the same bytes. The giver signs by signing the transaction.

A YES IS TAKEN BACK by a record of the signer's own, {"kind": "both_sides_withdrawal", "v": 1, "terms": <fingerprint>,
"salt": ...}, addressed to itself with amount 0. It counts when it stands before the deal; the ledger's order decides.
Only that exact form counts, so a screen has to build it.

VALUE MOVES IN TWO WAYS HERE: by a transaction's amount, and by a "ledger_event" in its data, which can move any balance.
The terms cover the amount alone, so a transaction with a ledger event is HOLD, whatever else it says.

WHAT IT CANNOT SEE.
  - Whether anybody truly gains; pressure, lies or a stolen key behind a yes.
  - One person with two keys. So "mutual" must never earn anything: no score, no reward.
  - A third person nobody names in gains. No text is searched for one.
  - A "gift" whose free text asks for something back. Only the field `asks` is read.
  - Whether the receiver wants the gift: nobody is asked.
Stdlib and cryptography. Pure: no file, no network, no clock.
"""
import base64
import binascii
import hashlib
import json
import re
import unicodedata
from decimal import Decimal, InvalidOperation

import covenant_consent_release as _CR

FIELD = "both_sides"
WITHDRAWAL = "both_sides_withdrawal"
MAX_TEXT = 500                  # characters of one text field
MAX_THIRD = 8                   # third persons in one deal
_DOMAIN = b"COVENANT_EXCHANGE_V1"
_SALT = re.compile(r"[0-9a-f]{32}\Z")
_TERMS_KEYS = frozenset({"v", "network", "kind", "giver", "to", "amount_micro", "what", "asks", "gains",
                         "expires_at_height", "salt"})
_WITHDRAWAL_KEYS = frozenset({"kind", "v", "terms", "salt"})

# the answers. The first five move (or would); HOLD does not.
NOTHING_MOVES, YOURSELF, GIFT, MUTUAL, ACCEPTED, HOLD = (
    "nothing moves", "yourself", "gift", "mutual", "accepted", "hold")


def _text_ok(v) -> bool:
    if not isinstance(v, str) or len(v) > MAX_TEXT:
        return False
    try:
        v.encode("utf-8")                       # a lone surrogate has no bytes to sign
    except UnicodeEncodeError:
        return False
    return True


# letters to Unicode, nothing to a reader
_BLANK_LETTERS = frozenset("\u115f\u1160\u3164\uffa0")


def says_a_gain(v) -> bool:
    """A line with at least one letter or digit a reader can see. Anything less is "I gain nothing and accept"."""
    return any(unicodedata.category(c)[0] in "LN" and c not in _BLANK_LETTERS for c in v)


def terms_problem(t):
    """"" when t is exactly a set of terms, else what is wrong with it."""
    if not isinstance(t, dict) or set(t) != _TERMS_KEYS:
        return "the terms do not have exactly the agreed fields"
    if type(t["v"]) is not int or t["v"] != 1:
        return "unknown version of the terms"
    if t["kind"] not in ("deal", "gift"):
        return "the kind is neither deal nor gift"
    if not all(_CR._is_hex64(t[k]) for k in ("network", "giver", "to")):
        return "network, giver or receiver is not a fingerprint"
    if not all(_CR._is_int(t[k]) for k in ("amount_micro", "expires_at_height")):
        return "the amount or the last block is not a whole number"
    if not (_text_ok(t["what"]) and _text_ok(t["asks"])):
        return "a text is missing or too long"
    if not (isinstance(t["salt"], str) and _SALT.match(t["salt"])):
        return "the salt is not 32 hex digits"
    g = t["gains"]
    if not isinstance(g, dict) or not all(_CR._is_hex64(k) and _text_ok(v) for k, v in g.items()):
        return "the gains are not one line per key"
    if t["giver"] not in g:
        return "the giver has no line of its own"
    if len(g) > MAX_THIRD + 2:
        return "more people than one deal may name"
    if t["kind"] == "gift" and t["asks"].strip():
        return "a gift that asks for something back is a deal"
    return ""


def signing_bytes(terms) -> bytes:
    """The bytes every side signs: a label of their own, so a signature given here fits nothing else, the length,
    and the terms in one fixed spelling."""
    body = json.dumps(terms, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")
    return _DOMAIN + b"\n" + str(len(body)).encode("ascii") + b"\n" + body


def fingerprint(terms) -> str:
    return hashlib.sha256(signing_bytes(terms)).hexdigest()


def _pss():
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    return padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH), hashes.SHA256()


def sign_terms(terms, private_key) -> str:
    """A side's yes. For whoever builds the screen, and for the tests."""
    pad, h = _pss()
    return base64.b64encode(private_key.sign(signing_bytes(terms), pad, h)).decode("ascii")


def _signed(terms, who, entry) -> bool:
    if not isinstance(entry, dict) or set(entry) != {"pem", "sig"}:
        return False
    if _CR.key_id(entry["pem"]) != who or not isinstance(entry["sig"], str) or len(entry["sig"]) > 4096:
        return False
    try:
        from cryptography.hazmat.primitives import serialization
        key = serialization.load_pem_public_key(entry["pem"].encode())
        pad, h = _pss()
        key.verify(base64.b64decode(entry["sig"], validate=True), signing_bytes(terms), pad, h)
        return True
    except (ValueError, TypeError, binascii.Error):
        return False
    except Exception:                           # noqa: BLE001 -- InvalidSignature, or a key that cannot verify
        return False


def _micro(amount):
    """The amount in millionths, or None when it is no amount or has a finer part than that."""
    if not _CR._amount_ok(amount):
        return None
    try:
        m = Decimal(str(amount)) * 1000000
        return int(m) if m == m.to_integral_value() else None
    except (InvalidOperation, ValueError, OverflowError):
        return None


def _exchange_of(tx):
    data = getattr(tx, "data", None)
    return data.get(FIELD) if isinstance(data, dict) else None


def withdrawal_of(tx, terms=None, people=None):
    """(fingerprint, key id) when tx is a taken-back yes: the exact record, to itself, amount 0, signed. Else None.
    With `terms` and `people`: only for that fingerprint and one of them, looked at before the costly signature."""
    d = getattr(tx, "data", None)
    if not isinstance(d, dict) or set(d) != _WITHDRAWAL_KEYS or d["kind"] != WITHDRAWAL:
        return None
    if type(d["v"]) is not int or d["v"] != 1 or not _CR._is_hex64(d["terms"]):
        return None
    if not (isinstance(d["salt"], str) and _SALT.match(d["salt"])):
        return None
    if terms is not None and d["terms"] != terms:
        return None
    who = _CR.key_id(getattr(tx, "sender_pubkey", None))
    if people is not None and who not in people:
        return None
    amount = getattr(tx, "amount", None)
    if who is None or getattr(tx, "receiver", None) != tx.sender_pubkey or not _CR._amount_ok(amount) or amount != 0:
        return None
    return (d["terms"], who) if _CR._verified(tx) else None


def judge(tx, network, height, before=()):
    """(answer, reason). `network` is the hash of the ledger's first block, `height` the block tx stands in, `before`
    every transaction that stands before it, in order. Anything it cannot establish is HOLD. Never raises."""
    try:
        return _judge(tx, network, height, before)
    except Exception as e:                      # noqa: BLE001 -- a check that breaks has established nothing
        return HOLD, "the check itself failed (%s)" % type(e).__name__


def _judge(tx, network, height, before):
    sender, receiver, amount = (getattr(tx, k, None) for k in ("sender_pubkey", "receiver", "amount"))
    if not _CR._amount_ok(amount) or not isinstance(receiver, str):
        return HOLD, "no readable amount or receiver"
    giver = _CR.key_id(sender)
    data = getattr(tx, "data", None)
    if isinstance(data, dict) and data.get("ledger_event") is not None:
        return HOLD, "it moves balances by a ledger event, which no terms cover"
    ex = _exchange_of(tx)
    if ex is None:
        if amount == 0:
            return NOTHING_MOVES, "no value and no deal"
        if giver is not None and receiver == sender and _CR._verified(tx):
            return YOURSELF, "to the sender's own account: there is no other side"
        return HOLD, "value for someone else, and no terms"
    bad = _deal_problem(tx, ex, giver, receiver, amount, network)
    if bad:
        return HOLD, bad
    t = ex["terms"]
    if not _CR._is_int(height) or height > t["expires_at_height"]:
        return HOLD, "too late: the terms ended at block %d" % t["expires_at_height"]
    fp = fingerprint(t)
    for p in before:
        if withdrawal_of(p, fp, t["gains"]):
            return HOLD, "a side took its yes back"
        # An earlier use is the same whole deal, complete and signed. A first try with a signature missing is held, so it
        # uses nothing up, and nobody else can use up a deal: the giver's own signature is part of it.
        pe = _exchange_of(p)
        if isinstance(pe, dict) and pe.get("terms") == t and not _deal_problem(
                p, pe, _CR.key_id(getattr(p, "sender_pubkey", None)), getattr(p, "receiver", None),
                getattr(p, "amount", None), network):
            return HOLD, "these terms were used before"
    others = len(t["gains"]) - 1
    if t["kind"] == "gift":
        return GIFT, "a gift, on the giver's signature" + (" and %d other(s)" % others if others else "")
    without = sum(1 for v in t["gains"].values() if not says_a_gain(v))
    if without:
        return ACCEPTED, "%d of %d gain nothing and accept" % (without, len(t["gains"]))
    return MUTUAL, "all %d say they gain" % len(t["gains"])


def _deal_problem(tx, ex, giver, receiver, amount, network):
    """"" when tx carries one whole deal: well-formed terms that name exactly this transfer, signed by everyone they
    name. Else what is wrong. Says nothing about time, a yes taken back or an earlier use."""
    if not isinstance(ex, dict) or set(ex) != {"terms", "signatures"}:
        return "the deal is not exactly terms and signatures"
    t, sigs = ex["terms"], ex["signatures"]
    bad = terms_problem(t)
    if bad:
        return bad
    if not isinstance(sigs, dict):
        return "the signatures are not one per key"
    if giver is None or not _CR._verified(tx):
        return "the sender's own signature does not verify"
    if t["network"] != network:
        return "the terms belong to another network"
    if t["giver"] != giver:
        return "the terms name another giver"
    if t["to"] != _CR.key_hash(receiver):
        return "the terms name another receiver"
    if t["amount_micro"] != _micro(amount):
        return "the terms name another amount"
    other = _CR.key_id(receiver)
    if other == giver:
        return "the giver and the receiver are one key: there is no other side to agree"
    if t["kind"] == "deal":
        if other is None:
            return "the receiver has no key, so nobody can say yes for it"
        if other not in t["gains"]:
            return "the receiver has no line of its own"
    needed = set(t["gains"]) - {giver}
    if set(sigs) != needed:
        return "a signature is missing" if needed - set(sigs) else "a signature of someone the terms do not name"
    for who in sorted(needed):
        if not _signed(t, who, sigs[who]):
            return "a signature does not fit these terms"
    return ""

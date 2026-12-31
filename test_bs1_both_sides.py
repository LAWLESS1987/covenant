#!/usr/bin/env python3
"""
test_bs1_both_sides.py -- BS1. "Both benefit or one accepts" (Lawrence, 2026-12-27; A636), step one: it only watches.

  BS1a  what must go: a gift, a deal where both gain, a deal where one gains nothing and accepts, a deal with a third
        person who signed, a note to oneself, a record without value.
  BS1b  what must not: each condition of covenant_exchange.judge broken alone. The list was fixed before the code was
        written: changed terms, terms used twice, too late, taken back, the wrong key, a missing signature, a named
        third person who did not sign, another network, a gift that asks for something back.
  BS1c  what nobody else can do: burn or take back a deal that is not theirs.
  BS1d  the known limit, recorded: one person with two keys goes through.
  BS1e  hostile shapes answer HOLD and never raise.
  BS1f  the watcher: reads a ledger read-only, writes each transaction once, keeps no text, survives a torn line, a
        missing or broken ledger; and no file a node loads imports either module.
Offline; real keys and signatures; a temp ledger.
"""
import copy
import json
import os
import re
import sqlite3
import sys
import tempfile
from dataclasses import asdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_consent_release as R         # noqa: E402
import covenant_exchange as X                # noqa: E402
import covenant_exchange_watch as W          # noqa: E402
import covenant_unified_v8 as cov            # noqa: E402
from cryptography.hazmat.primitives import serialization          # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa         # noqa: E402

_results = []


def check(label, cond, detail=""):
    _results.append(bool(cond))
    print(f"{'ok   ' if cond else 'FAIL '} {label}{('  -- ' + str(detail)[:300]) if detail and not cond else ''}")


class Person:
    def __init__(self):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.pem = self.key.public_key().public_bytes(serialization.Encoding.PEM,
                                                      serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        self.id = R.key_id(self.pem)


ANN, BEN, CAT, EVE = (Person() for _ in range(4))
NET = "a" * 64
_n = [0]


def salt():
    _n[0] += 1
    return "%032x" % _n[0]


def terms(giver=ANN, to=None, gains=None, amount=5, kind="deal", asks="two hours of garden work", **over):
    to = BEN.pem if to is None else to
    t = {"v": 1, "network": NET, "kind": kind, "giver": giver.id, "to": R.key_hash(to), "amount_micro": amount * 10 ** 6,
         "what": "five units", "asks": "" if kind == "gift" else asks,
         "gains": gains if gains is not None else {ANN.id: "a tidy garden", BEN.id: "five units"},
         "expires_at_height": 100, "salt": salt()}
    t.update(over)
    return t


def signed(t, *people):
    return {"terms": t, "signatures": {p.id: {"pem": p.pem, "sig": X.sign_terms(t, p.key)} for p in people}}


def tx(ex=None, sender=ANN, to=None, amount=5.0, data=None):
    d = dict(data or {"message": "for the garden"})
    if ex is not None:
        d[X.FIELD] = ex
    out = cov.Transaction(sender_pubkey=sender.pem, receiver=BEN.pem if to is None else to, data=d, amount=amount)
    out.sign(sender.key)
    return out


def back(t, who, amount=0.0, signer=None):
    out = cov.Transaction(sender_pubkey=who.pem, receiver=who.pem, amount=amount,
                          data={"kind": X.WITHDRAWAL, "v": 1, "terms": X.fingerprint(t), "salt": salt()})
    out.sign((signer or who).key)
    return out


def ask(x, height=10, before=(), network=NET):
    return X.judge(x, network, height, before)


def goes(label, x, answer, **kw):
    a = ask(x, **kw)
    check(label, a[0] == answer, a)


def holds(label, x, word, **kw):
    """HOLD, and for the reason meant: a hold for another reason would hide a dead check."""
    a = ask(x, **kw)
    check(label, a[0] == X.HOLD and word in a[1], a)


print("BS1a -- what must go")
T = terms()
DEAL = tx(signed(T, BEN))
goes("BS1a.1 both say they gain", DEAL, X.MUTUAL)
goes("BS1a.2 the receiver gains nothing and accepts", tx(signed(terms(gains={ANN.id: "a tidy garden", BEN.id: ""}), BEN)), X.ACCEPTED)
goes("BS1a.3 the giver gains nothing and accepts", tx(signed(terms(gains={ANN.id: " ", BEN.id: "five units"}), BEN)), X.ACCEPTED)
goes("BS1a.4 a gift goes on the giver's signature alone", tx(signed(terms(kind="gift", gains={ANN.id: ""}))), X.GIFT)
goes("BS1a.5 a gift to a name without a key", tx(signed(terms(to="HUMANITY", kind="gift", gains={ANN.id: ""})), to="HUMANITY"), X.GIFT)
goes("BS1a.6 a third person who signed", tx(signed(terms(gains={ANN.id: "a", BEN.id: "b", CAT.id: "less noise"}), BEN, CAT)), X.MUTUAL)
goes("BS1a.7 a third person who gains nothing and accepts", tx(signed(terms(gains={ANN.id: "a", BEN.id: "b", CAT.id: ""}), BEN, CAT)), X.ACCEPTED)
goes("BS1a.8 value to one's own account", tx(to=ANN.pem), X.YOURSELF)
goes("BS1a.9 a note without value", tx(to=ANN.pem, amount=0.0), X.NOTHING_MOVES)
goes("BS1a.10 the last block it may stand in", DEAL, X.MUTUAL, height=100)
goes("BS1a.11 a part of a unit", tx(signed(terms(amount_micro=1500000), BEN), amount=1.5), X.MUTUAL)
for i, (name, mark) in enumerate((("zero width", "\u200b"), ("word joiner", "\u2060"), ("Hangul filler", "\u3164"),
                                  ("soft hyphen", "\u00ad"), ("NUL", "\0"), ("a dash", "-"))):
    goes("BS1a.13%s a gain nobody can read is no gain: %s" % ("abcdef"[i], name),
         tx(signed(terms(gains={ANN.id: "a tidy garden", BEN.id: mark}), BEN)), X.ACCEPTED)
goes("BS1a.14 a gain in another script", tx(signed(terms(gains={ANN.id: "\u5ead", BEN.id: "\u0441\u0430\u0434"}), BEN)), X.MUTUAL)
goes("BS1a.15 another record's field called exchange is not ours", tx(to=ANN.pem, amount=0.0, data={"exchange": "kraken"}), X.NOTHING_MOVES)
goes("BS1a.12 the same people, a second deal of equal terms", tx(signed(terms(), BEN)), X.MUTUAL, before=[DEAL])

print("BS1b -- what must not, each broken alone")
holds("BS1b.1 value for someone else and no terms", tx(), "no terms")
for i, (field, value) in enumerate((("what", "four units"), ("asks", "ten hours"), ("expires_at_height", 99),
                                    ("salt", "f" * 32), ("gains", {ANN.id: "a tidy garden", BEN.id: "nothing much"}))):
    t2 = dict(copy.deepcopy(T), **{field: value})
    holds("BS1b.2%s changed after the yes: %s" % ("abcde"[i], field),
          tx({"terms": t2, "signatures": signed(T, BEN)["signatures"]}), "does not fit these terms")
holds("BS1b.3 used twice", tx(signed(T, BEN)), "used before", before=[DEAL])
holds("BS1b.4 too late", DEAL, "too late", height=101)
holds("BS1b.5 the receiver took the yes back", DEAL, "took its yes back", before=[back(T, BEN)])
holds("BS1b.6 the giver took the yes back", DEAL, "took its yes back", before=[back(T, ANN)])
wrong = signed(T, BEN)
wrong["signatures"][BEN.id]["sig"] = X.sign_terms(T, EVE.key)
holds("BS1b.7 signed by the wrong key", tx(wrong), "does not fit these terms")
wrong = signed(T, BEN)
wrong["signatures"][BEN.id] = {"pem": EVE.pem, "sig": X.sign_terms(T, EVE.key)}
holds("BS1b.8 another person's key under the receiver's name", tx(wrong), "does not fit these terms")
holds("BS1b.9 the receiver's signature is missing", tx(signed(T)), "a signature is missing")
holds("BS1b.10 a named third person did not sign", tx(signed(terms(gains={ANN.id: "a", BEN.id: "b", CAT.id: "c"}), BEN)), "a signature is missing")
holds("BS1b.11 a gift names a third person who did not sign", tx(signed(terms(kind="gift", gains={ANN.id: "", CAT.id: ""}))), "a signature is missing")
holds("BS1b.12 terms of another network", DEAL, "another network", network="b" * 64)
holds("BS1b.13 a gift that asks for something back", tx(signed(terms(kind="gift", gains={ANN.id: ""}, asks="a favour") | {"asks": "a favour"})), "is a deal")
holds("BS1b.14 another amount", tx(signed(T, BEN), amount=6.0), "another amount")
holds("BS1b.15 another receiver", tx(signed(T, BEN), to=CAT.pem), "another receiver")
holds("BS1b.16 the receiver's key written another way is another account", tx(signed(T, BEN), to=BEN.pem.strip()), "another receiver")
holds("BS1b.17 another giver", tx(signed(T, BEN), sender=EVE), "another giver")
holds("BS1b.18 a deal with a name that has no key", tx(signed(terms(to="HUMANITY", gains={ANN.id: "a"})), to="HUMANITY"), "has no key")
holds("BS1b.19 the receiver has no line", tx(signed(terms(gains={ANN.id: "a"}))), "no line of its own")
holds("BS1b.20 the giver has no line", tx(signed(terms(gains={BEN.id: "b"}), BEN)), "giver has no line")
holds("BS1b.21 a signature of someone the terms do not name", tx(signed(T, BEN, EVE)), "do not name")
holds("BS1b.22 giver and receiver are one key", tx(signed(terms(to=ANN.pem, gains={ANN.id: "a"})), to=ANN.pem), "one key")
tampered = tx(signed(T, BEN))
tampered.data = dict(tampered.data, message="something else")
holds("BS1b.23 the giver's own signature does not verify", tampered, "own signature")
holds("BS1b.24 finer than a millionth", tx(signed(T, BEN), amount=5.0000001), "another amount")
sig_as_tx = signed(T, BEN)
sig_as_tx["signatures"][BEN.id]["sig"] = tx(sender=BEN, to=ANN.pem).signature
holds("BS1b.25 a signature the receiver gave to something else", tx(sig_as_tx), "does not fit these terms")

EVENT = {"kind": "transfer", "entries": [{"pubkey": ANN.pem, "delta": -1000, "reason": "r", "ref_id": "1"},
                                         {"pubkey": BEN.pem, "delta": 1000, "reason": "r", "ref_id": "2"}]}
holds("BS1b.26 a ledger event moves balances behind an amount of 0", tx(amount=0.0, data={"ledger_event": EVENT}), "ledger event")
holds("BS1b.27 a ledger event in a note to oneself", tx(to=ANN.pem, data={"ledger_event": EVENT}), "ledger event")
holds("BS1b.28 a ledger event beside a signed deal", tx(signed(T, BEN), data={"ledger_event": EVENT}), "ledger event")
unsigned = tx(to=ANN.pem)
unsigned.signature = ""
holds("BS1b.29 value to oneself that nobody signed", unsigned, "no terms")

print("BS1c -- what nobody else can do")
goes("BS1c.6 the giver's first try without the receiver's signature uses nothing up", DEAL, X.MUTUAL, before=[tx(signed(T))])
goes("BS1c.7 the giver's first try with amount 0 uses nothing up", DEAL, X.MUTUAL, before=[tx(signed(T, BEN), amount=0.0)])
forged = tx(signed(T, BEN))
forged.timestamp -= 1
goes("BS1c.8 an earlier use under the giver's key that the giver did not sign uses nothing up", DEAL, X.MUTUAL, before=[forged])
verified = [0]
real_verify = cov.Transaction.verify
cov.Transaction.verify = lambda self: verified.__setitem__(0, verified[0] + 1) or real_verify(self)
try:
    many = ask(DEAL, before=[back(terms(), BEN) for _ in range(20)] + [tx(signed(terms(), BEN)) for _ in range(20)])
finally:
    cov.Transaction.verify = real_verify
check("BS1c.9 forty records about other deals cost no signature check", many[0] == X.MUTUAL and verified[0] == 1, (many, verified))
goes("BS1c.1 a stranger who took nothing back took nothing back", DEAL, X.MUTUAL, before=[back(T, EVE)])
goes("BS1c.2 a taking-back signed by another key does not count", DEAL, X.MUTUAL, before=[back(T, BEN, signer=EVE)])
goes("BS1c.3 a taking-back that carries value is not one", DEAL, X.MUTUAL, before=[back(T, BEN, amount=1.0)])
goes("BS1c.4 a stranger who copies the terms does not burn them", DEAL, X.MUTUAL, before=[tx(signed(T, BEN), sender=EVE)])
goes("BS1c.5 taking back one deal leaves another standing", DEAL, X.MUTUAL, before=[back(terms(), BEN)])

print("BS1d -- the known limit")
SECOND = Person()
goes("BS1d.1 one person with two keys goes through (recorded, not prevented)",
     tx(signed(terms(to=SECOND.pem, gains={ANN.id: "a", SECOND.id: "b"}), SECOND), to=SECOND.pem), X.MUTUAL)

print("BS1e -- hostile shapes")
base = signed(T, BEN)
bads = [None, 0, "", [], {}, {"terms": T}, dict(base, more=1), {"terms": None, "signatures": {}}, {"terms": T, "signatures": []},
        {"terms": T, "signatures": {BEN.id: None}}, {"terms": T, "signatures": {BEN.id: {"pem": 5, "sig": "x"}}},
        {"terms": T, "signatures": {BEN.id: {"pem": BEN.pem, "sig": "\u00e9"}}}]
for key, values in (("v", (True, 1.0, 2)), ("network", (None, "A" * 64)), ("kind", ("loan", None, [])), ("giver", ([], "x")),
                    ("to", ({}, 5)), ("amount_micro", (True, -1, 5e6, 2 ** 60)), ("what", (None, "x" * 501, "\ud800")),
                    ("asks", (7,)), ("gains", ([], {"x": "y"}, {ANN.id: None}, {"%064x" % i: "" for i in range(11)} | {ANN.id: ""})),
                    ("expires_at_height", (None, "100", True)), ("salt", ("", "G" * 32, 5))):
    bads += [{"terms": dict(T, **{key: v}), "signatures": base["signatures"]} for v in values]
bads += [{"terms": {k: v for k, v in T.items() if k != "salt"}, "signatures": base["signatures"]},
         {"terms": dict(T, extra=1), "signatures": base["signatures"]}]
# each malformed set of terms must be refused for its OWN shape: a signature that no longer fits would hide a dead check
shaped = [b["terms"] for b in bads if isinstance(b, dict) and b.get("signatures") is base["signatures"] and b["terms"] != T
          or isinstance(b, dict) and b.get("signatures") is base["signatures"] and type(b["terms"].get("v")) is not int]
check("BS1e.0 %d malformed sets of terms, each refused by its shape" % len(shaped),
      len(shaped) >= 25 and all(X.terms_problem(t) for t in shaped) and X.terms_problem(T) == "",
      [str(t)[:90] for t in shaped if not X.terms_problem(t)])
bare = json.dumps(T, sort_keys=True, separators=(",", ":")).encode()
check("BS1e.5 the signed bytes carry their own label and length",
      X.signing_bytes(T) == b"COVENANT_EXCHANGE_V1\n%d\n" % len(bare) + bare, X.signing_bytes(T)[:60])
went = []
for b in bads:
    x = cov.Transaction(sender_pubkey=ANN.pem, receiver=BEN.pem, data={X.FIELD: b}, amount=5.0)
    try:
        x.sign(ANN.key)
    except Exception:                                            # noqa: BLE001 -- unsignable is fine, judge it anyway
        pass
    a = ask(x)
    if a[0] != X.HOLD or "check itself failed" in a[1]:
        went.append((str(b)[:80], a))
check("BS1e.1 %d broken shapes: every one HOLD, none by a crash" % len(bads), not went, went)
odd = [type("T", (), {})(), type("T", (), {"sender_pubkey": None, "receiver": None, "amount": None, "data": None})()]
odd += [cov.Transaction(sender_pubkey=ANN.pem, receiver=BEN.pem, data=d, amount=a) for d, a in
        (([], 5.0), ({}, float("nan")), ({}, float("inf")), ({}, True), ({}, -1.0), ({}, 10 ** 400))]
check("BS1e.2 odd transactions: HOLD, no crash", all(ask(o)[0] == X.HOLD and "itself failed" not in ask(o)[1] for o in odd), [ask(o) for o in odd])
check("BS1e.3 odd things before it do not stop an honest deal", ask(DEAL, before=odd)[0] == X.MUTUAL, ask(DEAL, before=odd))
check("BS1e.4 a check that breaks holds", X.judge(DEAL, NET, 10, 5)[0] == X.HOLD)

print("BS1f -- the watcher")


def ledger(path, blocks):
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS blocks (block_index INTEGER, hash TEXT, data TEXT)")
    con.execute("DELETE FROM blocks")
    con.executemany("INSERT INTO blocks VALUES (?,?,?)", [(i, h, json.dumps([asdict(x) for x in txs])) for i, h, txs in blocks])
    con.commit()
    con.close()


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    db, log = os.path.join(tmp, "n#1 a.db"), os.path.join(tmp, "ops", "w.jsonl")
    check("BS1f.1 no ledger: says so, writes nothing", "no ledger" in W.watch(db, log) and not os.path.exists(log))
    start = cov.Transaction(sender_pubkey=ANN.pem, receiver="HUMANITY", data={"message": "begin"}, amount=1000.0)
    chain = [(0, NET, [start]), (1, "1" * 64, [tx(), tx(to=ANN.pem, amount=0.0)])]
    ledger(db, chain)
    size = open(db, "rb").read()
    asked, real = [], sqlite3.connect
    W.sqlite3.connect = lambda *a, **k: asked.append((a[0], k.get("uri"))) or real(*a, **k)
    try:
        line = W.watch(db, log, now=1000000000)
    finally:
        W.sqlite3.connect = real
    rows = [json.loads(s) for s in open(log, encoding="utf-8")]
    check("BS1f.2 the first run starts the 30 days and keeps the past apart",
          [r["answer"] for r in rows] == ["first block", X.HOLD, X.NOTHING_MOVES]
          and all(r["began_at"] == 1 for r in rows) and "nothing new" in line and "30 day(s) left" in line, (line, rows))
    check("BS1f.3 the ledger is opened read-only and its file is untouched",
          open(db, "rb").read() == size and len(asked) == 1 and asked[0][0].endswith("?mode=ro") and asked[0][1] is True, asked)
    W.watch(db, log, now=1000000100)
    check("BS1f.4 a second run writes nothing twice", len(open(log, encoding="utf-8").readlines()) == 3)
    chain.append((2, "2" * 64, [DEAL, back(T, BEN), tx(signed(T, BEN))]))
    ledger(db, chain)
    line = W.watch(db, log, now=1000086400)
    rows = [json.loads(s) for s in open(log, encoding="utf-8")][3:]
    check("BS1f.5 a new block is judged in order: the deal goes, the taking-back comes too late for it, the second use holds",
          [r["answer"] for r in rows] == [X.MUTUAL, X.NOTHING_MOVES, X.HOLD] and all(r["began_at"] == 1 for r in rows)
          and "mutual 1" in line and "hold 1" in line and "29 day(s) left" in line, (line, rows))
    text = open(log, encoding="utf-8").read()
    check("BS1f.6 no text and no key of the people in its file", "garden" not in text and "BEGIN PUBLIC" not in text)
    with open(log, "a", encoding="utf-8") as fh:
        fh.write('{"tx": "torn')
    chain.append((3, "3" * 64, [tx(to=ANN.pem, amount=0.0)]))
    ledger(db, chain)
    line = W.watch(db, log, now=1000086500)
    good, bad = W._rows(log)
    check("BS1f.7 a torn line costs that line only", bad == 1 and good[-1].get("block") == 3 and "unreadable" in line, (line, bad, good[-1]))
    check("BS1f.8 after 30 days it says whose word is next", "Lawrence's word" in W.summary(good, 1000000000 + 31 * 86400))
    rep = W.report(log)
    check("BS1f.9 the report counts both parts", "Since the start: 4" in rep and "Before the start: 3" in rep, rep)
    lines = open(log, encoding="utf-8").read().splitlines(True)
    cut = os.path.join(tmp, "cut.jsonl")
    open(cut, "w", encoding="utf-8").write(lines[1])
    line = W.watch(db, cut, now=1000086400)
    check("BS1f.12 a first write cut short: the past stays the past", "hold 1," in line and "mutual 1" in line, line)
    with open(cut, "wb") as fh:
        fh.write(b"\xff\xfe not text\n" + b'{"tx": "x"}\n[1]\n' + b"[" * 200000 + b"\n" + "".join(lines).encode())
    line, rep2 = W.watch(db, cut, now=1000086400), W.report(cut)
    check("BS1f.13 damaged lines: counted, the watch and the report go on", "mutual 1" in line and "NOT READ" not in line
          and "29 day(s) left" in line and "Since the start: 4" in rep2 and "line(s) of the file could not be read" in rep2, (line, rep2[-200:]))
    hurt = [lines[0].replace('"began": "2001', '"began": "1991'), lines[1].replace('"began_at": 1,', '"began_at": 9,')] + lines[2:]
    open(cut, "w", encoding="utf-8").write("".join(hurt))
    line = W.watch(db, cut, now=1000086400)
    check("BS1f.16 one wrong digit in the start moves neither the 30 days nor the past", hurt[0] != lines[0] and hurt[1] != lines[1]
          and "29 day(s) left" in line and "Since the start: 4" in W.report(cut), (line, W.report(cut)))
    row = json.loads(lines[1])
    odd_rows = [dict(row, **c) for c in ({"tx": "x" * 64}, {"tx": row["tx"][:-1]}, {"hash": 5}, {"answer": "h\ufffdld"}, {"answer": []},
                                         {"began_at": -2}, {"block": True}, {"block": -1}, {"began": "2001-99-09T00:00:00Z"}, {"why": None})]
    check("BS1f.17 a row with a damaged field is unreadable, not counted", W._row_ok(row) and not any(W._row_ok(r) for r in odd_rows),
          [r for r in odd_rows if W._row_ok(r)])
    check("BS1f.18 the watcher knows every answer the checker gives",
          W._ANSWERS == {X.NOTHING_MOVES, X.YOURSELF, X.GIFT, X.MUTUAL, X.ACCEPTED, X.HOLD, "first block"})
    open(cut, "w", encoding="utf-8").write("".join(lines + lines))
    check("BS1f.14 rows written twice count once", W.report(cut).splitlines()[:-1] == rep.splitlines()[:-1]
          and "Since the start: 4" in W.report(cut), W.report(cut))
    open(cut, "w", encoding="utf-8").write("".join(lines))
    ledger(db, [(i, h if i != 2 else "4" * 64, x) for i, h, x in chain])
    W.watch(db, cut, now=1000086400)
    check("BS1f.15 a replaced block's transactions count once", "Since the start: 4" in W.report(cut), W.report(cut))
    broken = os.path.join(tmp, "b.db")
    open(broken, "wb").write(b"not a ledger" * 100)
    check("BS1f.10 a broken ledger: NOT READ, no crash", W.watch(broken, log).startswith("NOT READ"))
loaded = [f for f in os.listdir(HERE) if f.endswith(".py") and not f.startswith(("test_", "covenant_exchange"))
          and re.search(r"covenant_exchange", open(os.path.join(HERE, f), encoding="utf-8", errors="replace").read())]
check("BS1f.11 only the daily cycle and the suite list name it: no node applies it", set(loaded) <= {"covenant_daily.py", "covenant_one.py"}, loaded)

print("\nBS1: %d/%d passed" % (sum(_results), len(_results)))
sys.exit(0 if all(_results) else 1)

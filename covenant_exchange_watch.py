#!/usr/bin/env python3
"""covenant_exchange_watch.py -- step one of the both-sides check: it watches and stops nothing (A636, 2026-12-27).

Once a day covenant_daily.py asks it to read node A's ledger, read-only, and to write down what covenant_exchange.judge
would have said about each transaction it has not judged yet. No node imports it, no node is asked anything, nothing on
the ledger changes. Lawrence's yes covers this step. Step two (our own nodes apply it) waits for Lawrence's yes and for
Tetsu's answer; step three (a rule for blocks) for every node.

    python covenant_exchange_watch.py            read what is new and print the line
    python covenant_exchange_watch.py --report   what the watch has seen so far

WHAT IT CANNOT SEE. Only what reached the ledger: a transfer the gate refused never gets there. The rows hold the block,
the transaction's id and the answer, never its text. The file is this machine's own (ops/exchange_watch.jsonl, not in git).
Every row also carries when and at which height the watch began, so a damaged line cannot restart the 30 days, and what is
counted is transactions, not rows: two runs at once write a row twice and count it once. A transaction whose block was
replaced is judged again; its newest answer counts, and one that vanished with its block stays counted. Reading a ledger no node has open leaves SQLite's empty -wal and -shm
files beside it; the ledger itself is not written.
"""
import json
import os
import re
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.path.join(HERE, "nodeA_prod.db")
LOG = os.path.join(HERE, "ops", "exchange_watch.jsonl")
DAYS = 30
_TEXT = ("t", "why", "began")
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_ANSWERS = frozenset({"first block", "nothing moves", "yourself", "gift", "mutual", "accepted", "hold"})


def _iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def _epoch(s):
    import calendar
    return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))


def _row_ok(r) -> bool:
    if not isinstance(r, dict) or not all(isinstance(r.get(k), str) for k in _TEXT):
        return False
    if not all(isinstance(r.get(k), str) and _HEX64.match(r[k]) for k in ("hash", "tx")):
        return False
    if not isinstance(r.get("answer"), str) or r["answer"] not in _ANSWERS:
        return False
    if not all(type(r.get(k)) is int and r[k] >= 0 for k in ("block", "began_at")):
        return False
    try:
        _epoch(r["began"])
        return True
    except (ValueError, OverflowError):
        return False


def _start(rows):
    """(when, at which height) the watch began: what most rows say, so one damaged digit does not move it."""
    seen = {}
    for r in rows:
        k = (r["began"], r["began_at"])
        seen[k] = seen.get(k, 0) + 1
    return max(seen, key=lambda k: (seen[k], k)) if seen else None


def _rows(path):
    """(readable rows, how many lines are not). A line cut short or damaged costs that line only."""
    rows, bad = [], 0
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except (ValueError, RecursionError):
                    row = None
                if _row_ok(row):
                    rows.append(row)
                else:
                    bad += 1
    except FileNotFoundError:
        pass
    return rows, bad


def blocks(path):
    """[(index, hash, [transaction dict, ...])] from a node's ledger, opened read-only."""
    con = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/").replace("?", "%3f").replace("#", "%23"),
                          uri=True, timeout=10)
    try:
        return [(i, h, json.loads(d)) for i, h, d in
                con.execute("SELECT block_index, hash, data FROM blocks ORDER BY block_index")]
    finally:
        con.close()


def _tx(d):
    import dataclasses
    import covenant_unified_v8 as cov
    names = {f.name for f in dataclasses.fields(cov.Transaction)}
    return cov.Transaction(**{k: v for k, v in d.items() if k in names})


def watch(ledger=None, log=None, now=None):
    """Judge what is new and append it. Returns the line for the day's record. Raises nothing."""
    ledger, log = ledger or LEDGER, log or LOG
    now = time.time() if now is None else now
    if not os.path.exists(ledger):
        return "no ledger here, nothing read"
    try:
        import covenant_exchange as X
        chain = blocks(ledger)
        if not chain:
            return "the ledger is empty, nothing read"
        old, bad = _rows(log)
        seen = {(r["hash"], r["tx"]) for r in old}
        began, began_at = _start(old) or (_iso(now), chain[-1][0])
        new, before = [], []
        for index, block_hash, txs in chain:
            for d in txs:
                tx = _tx(d)
                tid = tx.get_id()
                if (block_hash, tid) not in seen:
                    # the first block was made with the ledger, by nobody, for everybody
                    answer, why = (("first block", "the ledger's beginning, not judged") if index == 0
                                   else X.judge(tx, chain[0][1], index, before))
                    new.append({"t": _iso(now), "block": index, "hash": block_hash, "tx": tid, "answer": answer,
                                "why": why, "began": began, "began_at": began_at})
                before.append(tx)
        if new:
            os.makedirs(os.path.dirname(log), exist_ok=True)
            torn = False
            if os.path.exists(log) and os.path.getsize(log):
                with open(log, "rb") as fh:
                    fh.seek(-1, os.SEEK_END)
                    torn = fh.read(1) != b"\n"
            with open(log, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(("\n" if torn else "") + "".join(json.dumps(r, sort_keys=True) + "\n" for r in new))
        return summary(old + new, now) + (" (%d unreadable line(s) in its file)" % bad if bad else "")
    except Exception as e:                                       # noqa: BLE001 -- the day's cycle goes on without it
        # the reason in words only from the database and the disk: any other error could quote a transaction
        return "NOT READ (%s%s)" % (type(e).__name__, ": " + str(e)[:120] if isinstance(e, (sqlite3.Error, OSError)) else "")


def _counted(rows, history):
    """{(answer, reason): transactions}, each transaction once by its newest answer, before or since the start."""
    last = {r["tx"]: r for r in rows}
    counts, start = {}, _start(rows)
    for r in last.values():
        if (r["block"] <= start[1]) is history:
            k = (r["answer"], r["why"])
            counts[k] = counts.get(k, 0) + 1
    return counts


def summary(rows, now=None):
    now = time.time() if now is None else now
    if not rows:
        return "not started"
    began = _start(rows)[0]
    answers = {}
    for (answer, _), n in _counted(rows, False).items():
        answers[answer] = answers.get(answer, 0) + n
    said = ", ".join("%s %d" % kv for kv in sorted(answers.items())) or "nothing new"
    left = max(0, -int(-(_epoch(began) + DAYS * 86400 - now) // 86400))
    return "watching only, stops nothing; since %s: %s; %s" % (
        began[:10], said, "%d day(s) left" % left if left else "the 30 days are over, the next step is Lawrence's word")


def report(log=None):
    rows, bad = _rows(log or LOG)
    out = [summary(rows)]
    for part, history in (("Since the start", False), ("Before the start", True)):
        counts = _counted(rows, history)
        out.append("%s: %d transaction(s)" % (part, sum(counts.values())))
        out += ["  %4d  %s -- %s" % (n, a, w) for (a, w), n in sorted(counts.items(), key=lambda kv: -kv[1])]
    if bad:
        out.append("%d line(s) of the file could not be read" % bad)
    return "\n".join(out)


if __name__ == "__main__":
    print(report() if "--report" in sys.argv[1:] else watch())

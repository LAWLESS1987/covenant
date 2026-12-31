#!/usr/bin/env python3
"""SA1 (A648, A649): two alarms that rang all the time look again, and still ring for everything else.

Made-up ledgers and made-up model answers; no network, no model. It cannot see whether the fork named in the source is
the real one: that was compared by hand with the public ledger on 2026-12-31."""
import copy
import json
import os
import random
import sys
import tempfile
from unittest.mock import patch

with patch.dict(os.environ, COVENANT_LEG_FILE=os.devnull):
    import covenant_gateway_attest as G
import covenant_highway as H

R = []


def check(name, ok, detail=""):
    R.append(bool(ok))
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "   -> %r" % (detail,)))


def sha(s):
    import hashlib
    return hashlib.sha256(s.encode()).hexdigest()


def ledger(n, fork=None, edit=None, genesis="GENESIS"):
    """n linked lines; at line `fork` the entry links to the one before its predecessor, as two writers at once do."""
    out = []
    for i in range(1, n + 1):
        prev = (sha(out[-1]) if out else genesis) if i != fork else sha(out[-2])
        out.append(json.dumps({"name": "e%d" % i, "prev": prev}))
        if edit == i:
            out[-1] = out[-1].replace("e%d" % i, "x%d" % i)
    return out


def witness():
    print("SA1a -- a ledger with one known fork")
    sys.path.insert(0, os.path.join(H.HERE, "ai_memory_system"))
    import memory_store
    g = memory_store.GENESIS
    L = ledger(12, fork=6, genesis=g)
    forks = ({"line": 6, "parent": sha(L[3]), "skipped": sha(L[4]), "child": sha(L[5])},)
    txt = lambda lines: "\n".join(lines) + "\n"                    # noqa: E731
    names = ["task-a.md", "lspace-a.md"]
    with tempfile.TemporaryDirectory() as td, patch.object(H, "THREEFOLD_FORKS", forks):
        cache, clock = os.path.join(td, "w.json"), [1000.0]

        def read(lines, cache=cache):
            clock[0] += 5000
            return H.detect_threefold_witness(read=lambda repo: (txt(lines), names), now=clock[0], cache=cache)
        r = read(L)
        m = r["measured"]
        check("SA1a the known fork is named and does not ring; all 12 lines are read",
              r["state"] == H.ABSENT and m["known_forks"] == [6] and m["entries"] == 12, r)
        head = json.load(open(cache, encoding="utf-8"))["head_witness"]
        check("SA1a the mark against rewriting stands at the end of the ledger", head == {"entries": 12, "head": sha(L[-1])}, head)
        more = L + [json.dumps({"name": "e13", "prev": sha(L[-1])})]
        check("SA1a it goes on being quiet as the ledger grows", read(more)["state"] == H.ABSENT)
        r = read(L[:9] + ledger(3, genesis=sha(L[8])))
        check("SA1a a history rewritten after the fork, every link recomputed, rings", r["state"] == H.PRESENT and "history_rewritten" in r["measured"], r)
        fresh = lambda k: os.path.join(td, "f%s.json" % k)       # noqa: E731
        bad = L[:9] + [L[9].replace("e10", "x10")] + L[10:]
        r = read(bad, fresh(1))
        check("SA1a a second break after the fork rings, with its line", r["state"] == H.PRESENT and r["measured"]["broken_at"] == 11, r)
        for i, what in ((4, "the line both link to"), (5, "the line left aside"), (6, "the line that goes on")):
            r = read(ledger(12, fork=6, edit=i, genesis=g), fresh("e%d" % i))
            check("SA1a changed by one letter, %s makes it ring" % what, r["state"] == H.PRESENT, r)
        r = read(ledger(6, fork=6, edit=6, genesis=g), fresh("last"))
        check("SA1a so does another entry in its place, with nothing after it yet", r["state"] == H.PRESENT, r)
        r = read(ledger(12, fork=8, genesis=g), fresh(2))
        check("SA1a a fork at another line rings", r["state"] == H.PRESENT and r["measured"]["broken_at"] == 8, r)
        r = read(ledger(12, genesis=g), fresh(3))
        check("SA1a the fork has gone: somebody rewrote the ledger, and it rings", r["state"] == H.PRESENT and r["measured"].get("fork_gone") == [6], r)
        r = read(ledger(5, genesis=g), fresh(4))
        check("SA1a a ledger too short to hold the fork is judged as before", r["state"] == H.ABSENT and "fork_gone" not in r["measured"], r)


PIN = "9b" * 32
POOL = ["made-up question %d" % i for i in range(8)]


def answer(i, last="that", lp=-2.01):
    return [["w%d" % i, -0.4, ["w%d" % i, "a", "b"]], ["mid", -0.2, ["mid", "c", "d"]], [last, lp, ["that", "this", "it"]]]


def gateway():
    print("SA1b -- what counts as a near tie")
    w = answer(0)
    check("SA1b two words nearly as likely, the same before them", G.near_tie(w, answer(0, "this", -2.06), 0.3))
    far = answer(0, "this", -3.0)
    check("SA1b not when the probabilities are further apart than the tolerance", not G.near_tie(w, far, 0.3))
    odd = answer(0, "other", -2.06)
    check("SA1b not when the new word was no alternative in the recording", not G.near_tie(w, odd, 0.3))
    drift = answer(0, "this", -2.06)
    drift[1][1] = -0.9
    check("SA1b not when the words before it moved too", not G.near_tie(w, drift, 0.3))
    first = [["a", -0.45, ["w0", "a", "b"]]] + answer(0)[1:]
    check("SA1b not at the very first word", not G.near_tie(w, first, 0.3))
    check("SA1b not for the same reply, nor for none", not G.near_tie(w, copy.deepcopy(w), 0.3) and not G.near_tie(w, [], 0.3))

    print("SA1c -- what the check does with it")
    with tempfile.TemporaryDirectory() as td:
        fps, policy = os.path.join(td, "f.json"), os.path.join(td, "p.json")
        json.dump({"pins": {PIN: {"target": "LEG", "tol": 0.3, "canaries": {sha(p): answer(i) for i, p in enumerate(POOL)}}}}, open(fps, "w"))
        json.dump({"leg": {"remote_allowed": True, "approved_manifests": [PIN]}, "limbs": {}}, open(policy, "w"))
        asked, now = [], [1.8e9]

        def run(state, plan, seed=1):
            def probe(url, pin, model, prompt, opener=None, timeout=0):
                i = POOL.index(prompt)
                asked.append(i)
                return copy.deepcopy(plan(i))
            asked.clear()
            now[0] += 3600
            with patch.object(G, "targets", lambda: [("LEG", "u", PIN, "m")]), patch.object(G, "probe", probe), \
                    patch.object(G.LEG, "POLICY_PATH", policy), patch.object(G.LEG, "ATTEST_STATE", state):
                st = G.check(rng=random.Random(seed), now=now[0], force=True, pool=POOL, fp_path=fps, state_path=state)
                return st, G.LEG.approved("leg", PIN, "LEG")
        tie = lambda i: answer(i, "this", -2.06)                  # noqa: E731
        s = os.path.join(td, "s1.json")
        # The first question drawn with this seed is the one that ties; every other answers as recorded.
        run(os.path.join(td, "s0.json"), answer)
        k = asked[0]
        st, may = run(s, lambda i: tie(i) if i == k else answer(i))
        res = st["results"]["LEG"]
        check("SA1c one near tie, the others in full: not held, two more questions asked, counted",
              may and res["status"] == "ok" and not st["holds"] and len(set(asked)) == G.PER_PASS + G.TIE_ASKS and st["near_ties"] == {PIN: 1}, (res, asked))
        st, may = run(s, lambda i: tie(i) if i == k else answer(i))
        check("SA1c the count goes on", st["near_ties"] == {PIN: 2}, st["near_ties"])
        st, may = run(os.path.join(td, "s2.json"), tie)
        check("SA1c a second near tie holds the model", not may and st["results"]["LEG"]["status"] == "mismatch" and PIN in st["holds"], st["results"])
        st, may = run(os.path.join(td, "s3.json"), lambda i: tie(i) if i == k else answer(i, "wrong", -0.1))
        check("SA1c one near tie and a real difference holds the model", not may and PIN in st["holds"], st["results"])
        st, may = run(os.path.join(td, "s4.json"), lambda i: answer(i, "wrong", -0.1))
        check("SA1c a different model is held, as before", not may and PIN in st["holds"], st["results"])
        # PHI's case: held over that one question before this repair, which the tie would otherwise keep held for good.
        s5 = os.path.join(td, "s5.json")
        st, may = run(s5, lambda i: answer(i, "wrong", -0.1) if i == k else answer(i))
        check("SA1c held over one question", not may and PIN in st["holds"])
        st, may = run(s5, lambda i: tie(i) if i == k else answer(i, "wrong", -0.1) if i == (k + 3) % 8 else answer(i))
        check("SA1c a held model owes EVERY other question: one difference anywhere keeps it held", not may and PIN in st["holds"], (asked, st["results"]))
        st, may = run(s5, lambda i: tie(i) if i in (k, (k + 3) % 8) else answer(i))
        check("SA1c so does a second near tie", not may and PIN in st["holds"], (asked, st["results"]))
        plain = lambda i: tie(i) if i == k else answer(i)         # noqa: E731
        for n in range(4):
            st, may = run(s5, plain, seed=n)
            if may:
                break
        check("SA1c with all others in full it is let go, after all 8 were asked", may and not st["holds"] and set(asked) == set(range(8)), (n, asked, st["results"]))


def main():
    witness()
    gateway()
    print("\nSA1: %d/%d passed" % (sum(R), len(R)))
    return 0 if all(R) else 1


if __name__ == "__main__":
    sys.exit(main())

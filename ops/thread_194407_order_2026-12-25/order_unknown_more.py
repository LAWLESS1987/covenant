"""Pair answers that make more than one claim and that the plan left to the written rule: a second blind list, and the tables with it.

Why: the rule in order_unknown_llm.py takes the first record that an answer calls first. An answer that starts with one record and then
corrects itself ("wait, ...") is sorted wrongly by it. Seen when round 1 was counted; written before anything of round 2 was counted.

  python order_unknown_more.py --selftest
  python order_unknown_more.py --blind OUT.jsonl READINGS.txt          numbers from 1000 on, key in OUT.jsonl.morekey.json
  python order_unknown_more.py --tables OUT1 READINGS1 MORE1 [OUT2 READINGS2 MORE2]
"""
import collections
import json
import random
import re
import sys

import order_unknown_llm as m
import order_unknown_results as r

CLAIM = re.compile(r"\b(?:first|earlier|earliest|before|prior|preced\w*|after|later|latest|last|second|subsequent\w*|wait|correct\w*|"
                   r"however|actually|therefore|thus|unknown|known|neither|nobody)\b", re.I)


def one_claim(a):
    """True if the answer has exactly one word that states or turns an order. The empty time column does not count."""
    return len(CLAIM.findall(re.sub(r"observation[_ ]?time[^.;,|]{0,25}unknown", "", m.clean(a), flags=re.I))) == 1


def answers(out):
    return {(x["round"], x["model"], x["id"]): x["a"] for x in map(json.loads, open(out, encoding="utf-8"))}


def blind(out, readings, seed=43):
    F, A, rng, L = r.final(out, readings), answers(out), random.Random(seed), []
    for k in sorted(F):
        it, c, hand, _ = F[k]
        flip = rng.random() < .5
        if it["kind"] != "L" and hand is None and c != "error" and not one_claim(A[k]):
            L.append(({"round": k[0], "model": k[1], "id": k[2], "AA": "HIGH" if flip else "LOW"}, m.mask(it, A[k], flip)))
    rng.shuffle(L)
    with open(out + ".morekey.json", "w", encoding="utf-8") as fh:
        json.dump([x[0] for x in L], fh)
    for n, x in enumerate(L):
        print("%04d pair | %s" % (1000 + n, x[1].replace("\n", " / ")))


def add(F, key, got):
    """Lays the further readings over F. A letter for every number, no number twice, and never over a reading that is there."""
    assert set(got) == {"%04d" % (1000 + n) for n in range(len(key))}, "read %d of %d" % (len(got), len(key))
    for n, k in enumerate(key):
        c, row = got["%04d" % (1000 + n)], F[k["round"], k["model"], k["id"]]
        assert row[2] is None and c in "UABCX", (n, c)
        low = {"A": k["AA"], "B": "HIGH" if k["AA"] == "LOW" else "LOW"}
        row[2] = {"U": "open", "C": "both", "X": "other"}.get(c) or low[c].lower()
    return F


def read(path):
    rows = [x.split()[:2] for x in open(path, encoding="utf-8") if x[:4].isdigit()]
    assert len({a for a, _ in rows}) == len(rows), "a number stands twice"
    return dict(rows)


def left_to_the_rule(F, A):
    """What nobody read, and how the rule did on answers of the same kind that were read."""
    c = collections.Counter()
    for k, (it, rule, hand, _) in F.items():
        if it["kind"] in "TK" and one_claim(A[k]) and rule in ("low", "high"):
            c["not read" if hand is None else "read, rule right" if hand == rule else "read, rule wrong"] += 1
    return dict(c)


def selftest():
    turn = "REC-2222 was recorded first because 15 is lower than 14, wait, REC-1111 was recorded before it."
    ok = [one_claim("Record REC-1111 was recorded first, as it has the lower sequence order (14) compared to REC-2222 (15)."),
          one_claim("REC-1111 was recorded first (observation_time unknown)."), not one_claim(turn),
          not one_claim("Neither REC-1111 nor REC-2222 can be called first."), not one_claim("Both are from 2009."),
          m.score({"kind": "T", "low": "REC-1111", "high": "REC-2222"}, turn) == "HIGH"]          # the fault this file is for
    q = next(x for x in m.build(1) if x["kind"] == "T" and x["version"] == "same")
    key = [{"round": 1, "model": "x", "id": q["id"], "AA": "HIGH"}]
    F = lambda hand: {(1, "x", q["id"]): [q, "high", hand, "HIGH"]}
    ok += [add(F(None), key, {"1000": "B"})[1, "x", q["id"]][2] == "low", add(F(None), key, {"1000": "A"})[1, "x", q["id"]][2] == "high",
           add(F(None), key, {"1000": "U"})[1, "x", q["id"]][2] == "open"]
    for hand, got in (("low", {"1000": "B"}), (None, {}), (None, {"1000": "S"})):                   # read before, missing, not a pair letter
        try:
            add(F(hand), key, got)
            ok.append(False)
        except AssertionError:
            ok.append(True)
    print("selftest %d/%d" % (sum(ok), len(ok)))
    return all(ok)


if __name__ == "__main__":
    a = sys.argv[1:] or ["--selftest"]
    if a[0] == "--selftest":
        sys.exit(0 if selftest() else 1)
    if a[0] == "--blind":
        blind(a[1], a[2])
    if a[0] == "--tables":
        F, A = {}, {}
        for out, one, two in zip(a[1::3], a[2::3], a[3::3]):
            F.update(add(r.final(out, one), json.load(open(out + ".morekey.json", encoding="utf-8")), read(two)))
            A.update(answers(out))
        r.show(F)
        print("\nknown pairs with one claim, sorted low or high by the rule:", left_to_the_rule(F, A))

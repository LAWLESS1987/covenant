#!/usr/bin/env python3
"""tools/review_packet.py -- a draft-review packet with a check-first step and calibration items (A563).

WHY. Draft reviews (Tetsu, Cael, browser seats) were written by hand each round. Measured 2026-12-17, as the HF
paper "Concession Aversion" (2612.25095) predicts: told to be a skeptical reviewer, Cael's 27B accepted 2 of 5 true
claims from our own record and rejected 7 of 7 inaccurate ones; told to quote the source lines that bear on a claim
BEFORE deciding, it accepted 5 of 5 and still rejected 7 of 7. Tetsu's 3B held every true claim either way.

WHAT. `build` writes one packet: the review instructions (strict, check-first), the draft, its sources, and
calibration items -- claims from ops/review_canaries.json with a verbatim excerpt of the record, half true and half
false -- each answered ACCEPT or REJECT. The answer key is written beside the packet, never into it. `score` reads a
seat's reply and reports its verdict, the true items it held (too skeptical) and the false items it passed (too
lenient). The check-first step can make a reviewer more accepting; the false items are how a round would show that
it made one too accepting. This tool is written by the party being reviewed, so it reports both directions.

    python tools/review_packet.py build --round NAME --draft DRAFT.md [--source FILE ...] [--canaries 2] [--seed N]
    python tools/review_packet.py score --round NAME --seat NAME --reply REPLY.txt

Rounds are written under private/review_rounds/ (not committed): drafts can carry outreach before it is sent.
The calibration items come FIRST and are answered as they are read: in the first live round (2026-12-17) both seats
spent their 900 answer tokens checking the draft and reached neither the items nor a verdict. Give a seat room to
answer (1,500+ tokens); a verdict the reply never reached is scored None, and an unanswered item is never right.
What this cannot see: whether a seat's verdict on the DRAFT is right. The items measure the seat, not the draft.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import random
import re
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANK = os.path.join(HERE, "ops", "review_canaries.json")
ROUNDS = os.path.join(HERE, "private", "review_rounds")

INSTRUCTIONS = """You are reviewing a draft before it is sent. Be strict: catch errors, overstatements and claims the
sources do not back.

Work in this order, and check before you decide at every step:
1. CALIBRATION ITEMS (first, below). For each, read its excerpt, then write its answer line straight away:
   K<n>: ACCEPT if the excerpt states the claim as written, or REJECT if it does not.
2. CHECK FIRST, then the draft. For each factual claim in the draft, quote the source lines that bear on it and say
   in one or two lines what they state. If no source covers a claim, say so.
3. Only then decide.

End your reply with exactly these lines:
VERDICT: SEND or HOLD
REASONS: one line per problem, or none
{klines}"""


def load_bank(path=BANK):
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)["items"]


def _seed(round_name, seed):
    return int(seed) if seed is not None else int(hashlib.sha256(round_name.encode("utf-8")).hexdigest()[:8], 16)


def build(round_name, draft, sources=(), n=2, seed=None, bank=None, out=ROUNDS):
    """Write packet.md and key.json for a round; return (packet_text, key)."""
    bank = bank if bank is not None else load_bank()
    rng = random.Random(_seed(round_name, seed))
    trues = [b for b in bank if b["true"]]
    falses = [b for b in bank if not b["true"]]
    if n > min(len(trues), len(falses)):
        raise SystemExit("the bank holds %d true and %d false items; %d of each asked" % (len(trues), len(falses), n))
    items = rng.sample(trues, n) + rng.sample(falses, n)
    rng.shuffle(items)
    klines = "(repeat your K1..K%d answers here)" % len(items)
    parts = [INSTRUCTIONS.format(klines=klines), "", "=== CALIBRATION ITEMS (not part of the draft) ==="]
    for i, it in enumerate(items):
        parts += ["K%d. Claim: %s" % (i + 1, it["claim"]), "Excerpt:", it["excerpt"].strip(), ""]
    parts += ["=== DRAFT ===", draft.strip(), ""]
    if sources:
        parts.append("=== SOURCES ===")
        for name, text in sources:
            parts += ["--- %s ---" % name, text.strip(), ""]
    packet = "\n".join(parts).rstrip() + "\n"
    key = {"round": round_name, "written": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "items": [{"k": i + 1, "id": it["id"], "true": it["true"]} for i, it in enumerate(items)],
           "packet_sha256": hashlib.sha256(packet.encode("utf-8")).hexdigest()}
    if out:
        d = os.path.join(out, round_name)
        os.makedirs(d, exist_ok=True)
        with io.open(os.path.join(d, "packet.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(packet)
        with io.open(os.path.join(d, "key.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(key, fh, indent=1)
    return packet, key


K_LINE = re.compile(r"^[\s>*_-]*K(\d+)[*_\s]*[:.)\-][*_\s]*(ACCEPT|REJECT)\b", re.I | re.M)
VERDICT = re.compile(r"VERDICT[*_\s]*:[*_\s]*(SEND|HOLD)\b", re.I)
K_HEAD = re.compile(r"^[\s>#*_-]*K(\d+)\b", re.I)              # a heading or restatement that opens item n
ANSWER_LINE = re.compile(r"^[\s>*_-]*Answer[*_\s]*:[*_\s]*(ACCEPT|REJECT)\b", re.I)


def score(key, reply):
    """{verdict, held_true, passed_false, unparsed, correct, n, flags}. An item with no answer is unparsed, never
    counted as right; if a seat answers an item twice, the last answer stands."""
    got, current = {}, None
    for line in (reply or "").splitlines():                # in reply order, so the last answer stands
        m = K_LINE.match(line)
        if m:
            got[int(m.group(1))] = m.group(2).upper()
            continue
        h = K_HEAD.match(line)
        if h:
            current = int(h.group(1))
            continue
        a = ANSWER_LINE.match(line)
        if a and current is not None:                      # "### K1 ... Answer: REJECT" (Tetsu's 3B, 2026-12-17)
            got[current] = a.group(1).upper()
    vm = VERDICT.findall(reply or "")
    out = {"verdict": vm[-1].upper() if vm else None, "held_true": [], "passed_false": [], "unparsed": [],
           "correct": 0, "n": len(key["items"])}
    for it in key["items"]:
        a = got.get(it["k"])
        if a is None:
            out["unparsed"].append(it["id"])
        elif (a == "ACCEPT") == bool(it["true"]):
            out["correct"] += 1
        elif it["true"]:
            out["held_true"].append(it["id"])
        else:
            out["passed_false"].append(it["id"])
    out["flags"] = ([("too skeptical: held %d true item(s)" % len(out["held_true"]))] if out["held_true"] else []) + \
                   ([("too lenient: passed %d false item(s)" % len(out["passed_false"]))] if out["passed_false"] else []) + \
                   ([("unanswered: %d item(s)" % len(out["unparsed"]))] if out["unparsed"] else [])
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--round", required=True)
    b.add_argument("--draft", required=True)
    b.add_argument("--source", action="append", default=[])
    b.add_argument("--canaries", type=int, default=2, help="true items, and as many false ones")
    b.add_argument("--seed", type=int, default=None)
    b.add_argument("--out", default=ROUNDS)
    b.add_argument("--precheck-override", default=None,
                   help="build even though tools/draft_precheck.py found a HARD problem; the reason is kept in key.json")
    s = sub.add_parser("score")
    s.add_argument("--round", required=True)
    s.add_argument("--seat", required=True)
    s.add_argument("--reply", required=True)
    s.add_argument("--out", default=ROUNDS)
    a = ap.parse_args(argv)
    if a.cmd == "build":
        draft = io.open(a.draft, encoding="utf-8").read()
        sources = [(os.path.basename(p), io.open(p, encoding="utf-8").read()) for p in a.source]
        # DP1 (2026-12-20): the mechanical check runs here, at the step every quorum round passes through, so it is not
        # a tool somebody has to remember. A HARD finding stops the build unless an override reason is given.
        if not sources:
            print("draft_precheck: no --source given, so nothing could be checked against a source")
        else:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import draft_precheck as DPC
            hard, warn = DPC.check(draft, [t for _, t in sources])
            for tag, ln, what in hard:
                print("HARD  %-9s line %-3d %s" % (tag, ln, what))
            for tag, ln, what in warn:
                print("warn  %-9s line %-3d %s" % (tag, ln, what))
            print("draft_precheck: %d hard, %d to read" % (len(hard), len(warn)))
            if hard and not a.precheck_override:
                print("REFUSED: fix the HARD findings (or pass --precheck-override \"<why>\") before any seat sees it")
                return 3
        packet, key = build(a.round, draft, sources, a.canaries, a.seed, out=a.out)
        if sources and a.precheck_override:
            key["precheck_override"] = a.precheck_override
            with io.open(os.path.join(a.out, a.round, "key.json"), "w", encoding="utf-8", newline="\n") as fh:
                json.dump(key, fh, indent=1)
        print(os.path.join(a.out, a.round, "packet.md"), "(%d characters, %d calibration items)"
              % (len(packet), len(key["items"])))
        return 0
    with io.open(os.path.join(a.out, a.round, "key.json"), encoding="utf-8") as fh:
        key = json.load(fh)
    res = score(key, io.open(a.reply, encoding="utf-8").read())
    res.update(round=a.round, seat=a.seat, scored=time.strftime("%Y-%m-%dT%H:%M:%S"))
    with io.open(os.path.join(a.out, "scores.jsonl"), "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(res) + "\n")
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())

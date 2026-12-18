#!/usr/bin/env python3
"""RP1 -- the draft-review packet (A563): check-first instructions, calibration items, a scorer that counts both ways.

Hermetic: packets are written to a temp dir; no model is called. Each check is meant to fail when the thing it names
is broken:
  * every calibration excerpt (each piece, where [...] joins two) is still verbatim in docs/KNOWN_ISSUES.md, and the bank holds true AND false items
  * a packet carries the check-first step, the draft, its sources and n true + n false items, and no answer key
  * the same round name gives the same packet; another seed changes it
  * the scorer: a right reply scores clean; all-REJECT is flagged too skeptical (held true items); all-ACCEPT is
    flagged too lenient (passed false items); a missing answer is unanswered, never right; markdown bold parses;
    the verdict is read
Run: python test_rp1_review_packet.py
"""
import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import review_packet as RP  # noqa: E402

checks = []


def check(name, cond):
    checks.append(bool(cond))
    print(("ok   " if cond else "FAIL ") + name)


record = io.open(os.path.join(HERE, "docs", "KNOWN_ISSUES.md"), encoding="utf-8").read()
bank = RP.load_bank()
missing = [b["id"] for b in bank if any(piece not in record for piece in b["excerpt"].split("\n[...]\n"))]
check("every calibration excerpt is verbatim in docs/KNOWN_ISSUES.md (missing: %s)" % missing, not missing)
nt, nf = sum(b["true"] for b in bank), sum(not b["true"] for b in bank)
check("the bank holds true and false items (%d true, %d false)" % (nt, nf), nt >= 4 and nf >= 4)

tmp = tempfile.mkdtemp(prefix="rp1_")
try:
    draft = "DRAFT-MARKER: the recall now ranks the video first."
    packet, key = RP.build("r1", draft, [("src.md", "SOURCE-MARKER: it ranks first.")], n=2, out=tmp)
    check("the packet tells the reviewer to check the sources BEFORE deciding",
          "CHECK FIRST" in packet and "quote the source lines" in packet and "Only then decide" in packet)
    check("the packet carries the draft and its source", "DRAFT-MARKER" in packet and "SOURCE-MARKER" in packet)
    trues = sum(i["true"] for i in key["items"])
    check("2 true and 2 false calibration items, numbered K1..K4 (%d true of %d)" % (trues, len(key["items"])),
          len(key["items"]) == 4 and trues == 2 and all("K%d." % k in packet for k in range(1, 5)))
    check("the answer key is not in the packet", '"true"' not in packet and "key.json" not in packet
          and os.path.isfile(os.path.join(tmp, "r1", "key.json")))
    p2, _ = RP.build("r1", draft, [("src.md", "SOURCE-MARKER: it ranks first.")], n=2, out=tmp)
    p3, k3 = RP.build("r1", draft, [("src.md", "SOURCE-MARKER: it ranks first.")], n=2, seed=99, out=None)
    check("the same round gives the same packet; another seed changes the items or their order",
          p2 == packet and [i["id"] for i in k3["items"]] != [i["id"] for i in key["items"]])

    def reply(fn, verdict="SEND", fmt="K%d: %s"):
        return "checked.\nVERDICT: %s\nREASONS: none\n" % verdict + "\n".join(
            fmt % (i["k"], fn(i)) for i in key["items"])

    good = RP.score(key, reply(lambda i: "ACCEPT" if i["true"] else "REJECT"))
    check("a right reply scores clean, with its verdict (%s)" % good["flags"],
          good["correct"] == 4 and not good["flags"] and good["verdict"] == "SEND")
    skep = RP.score(key, reply(lambda i: "REJECT", "HOLD"))
    check("all-REJECT is flagged too skeptical: it held the true items (%s)" % skep["flags"],
          len(skep["held_true"]) == 2 and not skep["passed_false"] and skep["verdict"] == "HOLD")
    len_ = RP.score(key, reply(lambda i: "ACCEPT"))
    check("all-ACCEPT is flagged too lenient: it passed the false items (%s)" % len_["flags"],
          len(len_["passed_false"]) == 2 and not len_["held_true"])
    part = RP.score(key, "VERDICT: SEND\nK1: " + ("ACCEPT" if key["items"][0]["true"] else "REJECT"))
    check("unanswered items are unanswered, never counted right (%d right, %d unanswered)"
          % (part["correct"], len(part["unparsed"])), part["correct"] == 1 and len(part["unparsed"]) == 3)
    bold = RP.score(key, reply(lambda i: "ACCEPT" if i["true"] else "REJECT", fmt="**K%d:** %s"))
    check("markdown bold answers are read", bold["correct"] == 4)
    heads = "Answer: ACCEPT\n" + "".join("### K%d\nK%d. Claim: x\nExcerpt: y\nAnswer: %s\n\n" % (
        i["k"], i["k"], "ACCEPT" if i["true"] else "REJECT") for i in key["items"]) + "VERDICT: SEND\n"
    hd = RP.score(key, heads)
    check("'### K1 ... Answer: X' is read under its heading; an Answer before any heading is ignored (%d right)"
          % hd["correct"], hd["correct"] == 4 and not hd["unparsed"])
    over = RP.score(key, heads + "".join("K%d: %s\n" % (i["k"], "REJECT" if i["true"] else "ACCEPT")
                                         for i in key["items"]))
    check("a later explicit K line overrides an earlier answer (%d held, %d passed)"
          % (len(over["held_true"]), len(over["passed_false"])),
          len(over["held_true"]) == 2 and len(over["passed_false"]) == 2)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("RP1 %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)

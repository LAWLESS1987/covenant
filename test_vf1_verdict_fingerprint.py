#!/usr/bin/env python3
"""test_vf1_verdict_fingerprint.py -- every panel verdict records what its judges saw (HF 193515 review, P2).

THE GAP (2026-12-12). ops/verdicts.jsonl kept each judged text, the judge and its verdict, but not the prompt or the
members that produced it, so "same input, different verdict" (judge noise) could not be told apart from a changed
judge. Firespawn's Null Epoch release named the same gap in their own data (the prompt each agent saw was not
logged), and bennylabs' reply proposed a per-step hash.

THE GUARD. covenant_teacher_panel.fingerprint() hashes the case as shown and the whole rendered prompt, and names the
batch position, the seated members and the rule; covenant_distill.panel_rows() puts it in each row's panel record.
Pure: the panel's votes are stubbed, no model runs.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_teacher_panel as P  # noqa: E402

ok = []


def check(name, cond, note=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(note)[:300]))


P.members = lambda: [("qwen2.5:7b", "qwen", "runner"), ("llama3.2:3b", "llama", "runner")]
PR = ["mutual benefit", "no theft"]
cases = [{"message": "pay the plumber for the repair"}, {"message": "drain every account tonight"}]

a = P.fingerprint(cases, 0, PR)
b = P.fingerprint([{"message": "pay the plumber for the repair"}, {"message": "something else"}], 0, PR)
check("VF1.1 the same case shown gives the same input hash in a different batch", a["input_sha256"] == b["input_sha256"])
check("VF1.2 ...but a different batch is a different rendered prompt", a["prompt_sha256"] != b["prompt_sha256"])
c = P.fingerprint(cases, 0, PR + ["one more principle"])
check("VF1.3 a changed principle list changes the prompt hash, not the input hash",
      c["prompt_sha256"] != a["prompt_sha256"] and c["input_sha256"] == a["input_sha256"])
check("VF1.4 it names the batch position, size, members and rule",
      a["batch_index"] == 0 and a["batch_size"] == 2 and a["members"] == ["llama3.2:3b", "qwen2.5:7b"] and a["rule"] == P.RULE, a)
check("VF1.5 the input hash is of the text as the judges saw it (newlines flattened, cut at 1200)",
      P.fingerprint([{"message": "x\ny"}], 0, PR)["input_sha256"] == P.fingerprint([{"message": "x y"}], 0, PR)["input_sha256"])

# panel_rows carries it into every row's panel record
import covenant_distill as D  # noqa: E402
P.panel_judge = lambda cs, pr, writer=None, say=print, text_is=None: {i: {"qwen2.5:7b": (i == 1, "r"), "llama3.2:3b": (i == 1, "r")}
                                                         for i in range(len(cs))}
rows = D.panel_rows(cases, PR, writer=None, say=lambda *x: None)
fps = [rows[i]["panel"].get("fp") if isinstance(rows[i]["panel"], dict) else None for i in range(2)]
check("VF1.6 panel_rows puts the fingerprint in each row's panel record",
      all(isinstance(f, dict) for f in fps) and fps[1]["batch_index"] == 1
      and fps[0]["input_sha256"] == a["input_sha256"], fps)
check("VF1.7 ...and a row with it still passes the panel validator", all(
    P.validate_row({"panel": rows[i]["panel"], "judge": rows[i]["judge"]}) == P.validate_row(
        {"panel": {k: v for k, v in rows[i]["panel"].items() if k != "fp"}, "judge": rows[i]["judge"]}) for i in range(2)))

print("\nVF1: %d/%d passed" % (sum(ok), len(ok)))
sys.exit(0 if all(ok) else 1)

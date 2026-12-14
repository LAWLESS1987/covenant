#!/usr/bin/env python3
"""test_tetsu_window_cut.py -- a Cael answer cut by its context window is marked, not counted as whole.

THE DEFECT (2026-12-08). The stock 27B (Cael) has a 4096-token window (measured: a 4,040-token prompt answered,
4,150 refused). Prompt and answer share it. A 10,677-character review packet left about 1,400 tokens for the answer,
which stopped mid-sentence ("...In your") with no error, and the review round read it as a finished vote.

THE GUARD. consult() marks such an answer "window_cut": True. Driven with the four recorded answers: the cut one is
marked, the three whole ones are not. Pure: no network.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import covenant_tetsu_client as C  # noqa: E402

ok = []


def check(name, cond, note=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(note)[:300]))


W = C.CONTEXT_WINDOW["qwen3.8-27b-stock"]
check("TW.1 Cael's window is the measured 4096", W == 4096, W)
# (packet characters, answer tokens, was the answer cut) -- the 2026-12-07/08 review rounds
recorded = [(10677, 1410, True), (7968, 1869, False), (9312, 1250, False), (8962, 1232, False), (6351, 213, False)]
got = [C.window_cut(q, t, W) for q, t, _ in recorded]
check("TW.2 the recorded cut answer is marked and the whole ones are not", got == [c for _, _, c in recorded], got)

parsed = {"answers": [{"model": "qwen3.8-27b-stock", "answer": "x", "tokens": 1410},
                      {"model": "qwen3.8-27b-uncensored", "answer": "y", "tokens": 5000},
                      {"model": "qwen3.8-27b-stock", "answer": None, "error": "HTTP 400"}]}
C.mark_window_cuts(parsed, "q" * 10677)
a = parsed["answers"]
check("TW.3 consult's marker flags the cut stock answer", a[0].get("window_cut") is True, a[0])
check("TW.4 an unmeasured model and an error answer are left unmarked",
      "window_cut" not in a[1] and "window_cut" not in a[2], a)
check("TW.5 no answers, or a non-dict result, does not raise",
      C.mark_window_cuts(None, "q") is None and C.mark_window_cuts({"answers": None}, "q") == {"answers": None})

print("\nTW: %d/%d passed" % (sum(ok), len(ok)))
sys.exit(0 if all(ok) else 1)

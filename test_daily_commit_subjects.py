#!/usr/bin/env python3
"""test_daily_commit_subjects.py -- the daily record keeps commit subjects whole.

THE DEFECT (2026-12-08). covenant_daily cut each `git log --oneline` line at 120 characters before writing
ops/tetsu_daily_latest.json. A subject that quoted retracted wording and cited its retraction id at the end lost the
id in the cut, so the record restated the claim with no citation and R1 (test_r1_retracted.py) went red.

THE GUARD. commit_subjects keeps every line whole, and the daily run uses it (checked in the source, not by grep of
a string: the call is found in the parsed function).
"""
from __future__ import annotations

import ast
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import covenant_daily as D  # noqa: E402

ok = []


def check(name, cond, note=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(note)[:300]))


rid = "HF192924-P42-SIX-OF-TWELVE-2026-12-08"
subj = "abc1234 HF 192924: our #45 posted (reply to Rowan #43) after the quorum; retract the student2 figure in #42 (%s)" % rid
got = D.commit_subjects(subj + "\n\ndef5678 short one\n")
check("DS.1 a subject longer than 120 characters keeps its retraction id", len(subj) > 120 and got[0] == subj and rid in got[0], got)
check("DS.2 every non-empty line is kept, in order", got == [subj, "def5678 short one"], got)
check("DS.3 empty or missing log gives no commits", D.commit_subjects("") == [] and D.commit_subjects(None) == [])

src = ast.unparse(ast.parse(open(D.__file__, encoding="utf-8").read()))
check("DS.4 the daily run builds its commit list with commit_subjects, not a cut", "commits = commit_subjects(log)" in src
      and "l[:120] for l in" not in src)

print("\nDS: %d/%d passed" % (sum(ok), len(ok)))
sys.exit(0 if all(ok) else 1)

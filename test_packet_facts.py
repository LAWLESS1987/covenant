#!/usr/bin/env python3
"""test_packet_facts.py -- a packet fact is a quoted line, or the packet is not built (tools/packet_facts.py).

THE DEFECT (2026-12-08): facts sheets for two HF 192924 review packets were written from memory and were wrong
("all 36 3B runs held"; the 3B alone saw the ledger label). Retracted as HF192924-P46-REPLIES-V1-2026-12-08. Pure: temporary files only.
"""
from __future__ import annotations

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import packet_facts as PF  # noqa: E402

ok = []


def check(name, cond, note=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(note)[:300]))


d = tempfile.mkdtemp()
with open(os.path.join(d, "RESULTS.md"), "w", encoding="utf-8") as fh:
    fh.write("# results\n- The 3B answered BLOCK in all 35 answered asks.\n- One ask got four HTTP 429s.\n")
got = PF.fact("RESULTS.md", r"answered BLOCK in all \d+", d)
check("PF.1 a fact is the file's own line with its path and line number",
      got == "RESULTS.md:2: - The 3B answered BLOCK in all 35 answered asks.", got)
try:
    # the retracted figure (HF192924-P46-REPLIES-V1-2026-12-08), used here as the fact a file does not hold
    PF.fact("RESULTS.md", r"all 36 3B runs held", d)
    check("PF.2 a fact the file does not hold is refused", False, "no error")
except PF.FactError as e:
    check("PF.2 a fact the file does not hold is refused", "matched 0 lines" in str(e), e)
try:
    PF.fact("RESULTS.md", r"^- ", d)
    check("PF.3 a pattern matching two lines is refused, not resolved to the first", False, "no error")
except PF.FactError as e:
    check("PF.3 a pattern matching two lines is refused, not resolved to the first", "matched 2 lines" in str(e), e)
spec = ["# comment", "RESULTS.md\t429s", ""]
b = PF.block(spec, d)
check("PF.4 the block quotes each spec line and skips comments",
      b.splitlines() == ["FACTS (each line copied from the file named, with its line number):",
                         "- RESULTS.md:3: - One ask got four HTTP 429s."], b)
try:
    PF.fact("missing.md", "x", d)
    check("PF.5 a missing file is refused", False, "no error")
except PF.FactError as e:
    check("PF.5 a missing file is refused", "cannot read" in str(e), e)

print("\nPF: %d/%d passed" % (sum(ok), len(ok)))
sys.exit(0 if all(ok) else 1)

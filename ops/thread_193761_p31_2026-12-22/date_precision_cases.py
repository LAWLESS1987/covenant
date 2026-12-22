"""What does tools/draft_precheck.py do when a draft states a date more exactly than its source?

Asked by changhunshin, Hugging Face 193761 #31 (2026-12-22). Calls the real check(), changes nothing.
Run from the repo root: python ops/thread_193761_p31_2026-12-22/date_precision_cases.py
Reads five hand-written pairs, one sentence each. It cannot say how often this happens in real drafts.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import draft_precheck as dp

CASES = [
    # name, source, draft, what a precision rule should do
    ("exact date from a year", "The bridge opened in 1998.", "The bridge opened on March 14, 1998.", "refuse"),
    ("month from a year", "The bridge opened in 1998.", "The bridge opened in March 1998.", "refuse"),
    ("same date, other word order", "The bridge opened on 14 March 1998.", "The bridge opened on March 14, 1998.", "pass"),
    ("year from a year", "The bridge opened in 1998.", "The bridge opened in 1998.", "pass"),
    ("wrong year", "The bridge opened in 1998.", "The bridge opened in 1999.", "refuse"),
]

agree = 0
for name, src, draft, want in CASES:
    hard, warn = dp.check(draft + "\n\n" + dp.SIGNATURE, [src])
    got = "refuse" if hard else ("warn" if warn else "pass")
    agree += got == want
    print(f"{name:30} want {want:7} got {got:7} hard={[h[0] for h in hard]} warn={[w[0] for w in warn]}")
print(f"{agree} of {len(CASES)} as a precision rule would have it")

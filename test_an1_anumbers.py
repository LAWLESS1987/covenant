#!/usr/bin/env python3
"""AN1 -- the A-number guard (2026-10-22). The record gives each work item an A-number; a session must claim the
NEXT FREE one, not guess. On 2026-10-22 this session first committed new work as "A376", colliding with the 10-19
highway fixes (A376/A377) -- a claim in flight. This guard reads docs/KNOWN_ISSUES.md and fails on any NEW duplicate
primary A-number; a few pre-existing duplicates are grandfathered, a new collision is not. Driven both ways.

Run: python test_an1_anumbers.py   (public domain)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from tools import next_anumber as AN  # noqa: E402

n_fail = 0
n_total = 0


def check(name, ok, detail=""):
    global n_fail, n_total
    n_total += 1
    print(("ok   " if ok else "FAIL ") + name + (("  -- %s" % (detail,)) if detail else ""))
    if not ok:
        n_fail += 1


real = AN._read()

# AN1.1: the real record has NO duplicate primary A-number beyond the grandfathered set.
bad = AN.ungrandfathered_dups(real)
check("AN1.1 the record has no un-grandfathered duplicate primary A-number", bad == set(),
      {"A%d" % n: AN.heads(real, n) for n in sorted(bad)})

# AN1.2: the grandfathered set is honest -- every number in it is actually a duplicate on the record right now
# (so the allowlist cannot silently grandfather a number that is unique or absent; trim it when one is resolved).
real_dups = AN.duplicates(AN.primaries(real))
check("AN1.2 every grandfathered number is still a real duplicate (allowlist not stale)",
      AN.GRANDFATHERED <= real_dups, sorted(AN.GRANDFATHERED - real_dups))

# AN1.3 both ways: a NEW duplicate primary is caught.
planted = real + "\n### A99901.\n- body\n\n### A99901.\n- body again (a collision)\n"
check("AN1.3 a planted duplicate primary is flagged", 99901 in AN.ungrandfathered_dups(planted), "planted A99901 twice")
clash = "### A99901. [one] first title\n- body\n\n### A99901. second title\n- body\n\n### A99901b. a sub-entry\n"
check("AN1.3d a clash is told by both titles (a sub-entry is not one of them)",
      AN.heads(clash, 99901) == ["[one] first title", "second title"], AN.heads(clash, 99901))

# AN1.3c (A528, Codex 2026-12-05): a THIRD entry under a grandfathered number is new, and is caught. The allowance
# is for the pair on the record, not for the number.
third = real + "\n### A222. a new and unrelated entry under an old doubled number\n"
check("AN1.3c a third entry under a grandfathered number is flagged (it passed: the number itself was exempt)",
      222 in AN.ungrandfathered_dups(third), sorted(AN.ungrandfathered_dups(third)))

# AN1.3b the other way: one of that pair alone is clean.
one = real + "\n### A99901.\n- body\n"
check("AN1.3b a single new primary is NOT flagged", 99901 not in AN.ungrandfathered_dups(one))

# AN1.4: next_free is highest + 1, and strictly above every primary on the record (so a session claims unused ground).
nums = AN.primaries(real)
nf = AN.next_free(real)
check("AN1.4 next_free == highest + 1 and exceeds every primary", nf == AN.highest(real) + 1 and all(nf > n for n in nums),
      "next=A%d highest=A%d" % (nf, AN.highest(real)))

# AN1.5: a sub-entry (A<n><letter>.) does NOT count as a primary, so it never reads as a duplicate of its parent.
sub = "### A500.\n- parent\n\n### A500b.\n- a sub-entry, not a duplicate\n"
check("AN1.5 a lettered sub-entry is not a duplicate of its parent", AN.duplicates(AN.primaries(sub)) == set(),
      AN.primaries(sub))

# AN1.6 (A477, 2026-11-23): the record's gaps up to the registry's line, and its duplicate copies, are exactly the ones
# docs/ANUMBER_GAPS.json lists. A NEW gap below the line is an entry lost or a number skipped; a listed gap now filled is
# a stale registry; a duplicate copy gone is an entry lost. Numbers above checked_through are in flight and not checked.
reg = AN.load_registry()
probs = AN.registry_problems(real, reg)
check("AN1.6 the gaps and duplicate copies are exactly the registered ones", probs == [], probs[:4])

if isinstance(reg, dict) and reg.get("gaps"):
    import re as _re
    # AN1.6b both ways: delete one real entry's header below the line -> a new gap is caught.
    victim = next(m for m in _re.finditer(r"^### A(\d+)\.", real, _re.M)
                  if int(m.group(1)) <= reg["checked_through"] and int(m.group(1)) not in AN.GRANDFATHERED)
    cut = real[:victim.start()] + "### Z" + real[victim.start() + 5:]
    check("AN1.6b an entry's header removed below the line is caught as a new gap",
          any("not a listed gap" in p for p in AN.registry_problems(cut, reg)), victim.group(0))
    # AN1.6c the other way: a listed gap that gets an entry is caught as stale.
    g = sorted(int(k[1:]) for k in reg["gaps"])[0]
    filled = real + "\n### A%d.\n- planted\n" % g
    check("AN1.6c a listed gap that now has an entry is caught as stale",
          any("now has an entry" in p for p in AN.registry_problems(filled, reg)), "A%d" % g)
    # AN1.6d one copy of a duplicate removed is caught (the duplicate check alone would only see a unique number).
    c0 = reg["duplicates"]["A222"][0]["header_starts"]
    i = real.index(c0)
    gone = real[:i] + "### Z" + real[i + 5:]
    check("AN1.6d one copy of a duplicate pair removed is caught",
          any("is gone" in p for p in AN.registry_problems(gone, reg)), c0[:40])

print("\nAN1: %d/%d passed" % (n_total - n_fail, n_total))
sys.exit(1 if n_fail else 0)

#!/usr/bin/env python3
"""test_im5_dedup_precision.py -- the improve-miner dedup matches CODE, not prose, both ways.

    python test_im5_dedup_precision.py   -> "IM5: n/n passed"

A 'have' once false-killed a real candidate because the keyword 'joins' matched an English verb in a code
COMMENT via a case-insensitive SUBSTRING on the first keyword only (ops/consult_dedup_precision_external_
2026-10-28.md). The dedup now matches candidate keywords against a file's IDENTIFIER tokens at word level
(snake/camel), excluding comments, docstrings and string literals, and collects ALL matches. Driven both
ways over a temp source tree; offline, no git, no network.
"""
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_improve as CI   # noqa: E402

R = []


def check(name, ok, detail=""):
    R.append(bool(ok))
    print("  %-4s %s%s" % ("ok" if ok else "FAIL", name, "" if ok else "  -- %s" % (str(detail)[:300],)))


def with_src(files, fn):
    d = tempfile.mkdtemp()
    try:
        for name, body in files.items():
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(body)
        return fn(d)
    finally:
        import shutil
        shutil.rmtree(d, ignore_errors=True)


def main():
    print("IM5 -- dedup matches code identifiers, not prose or substrings, both ways\n")

    # A: a keyword ONLY in a comment is NOT matched (the 'joins' false-kill)
    check("IM5.1 a keyword that appears only in a COMMENT is not matched",
          with_src({"a.py": "x = 1  # this joins things together\n"},
                   lambda d: CI._grep_repo(["joins"], root=d)) == "")
    # ...nor in a docstring / string literal
    check("IM5.2 a keyword only in a DOCSTRING/string is not matched",
          with_src({"a.py": "'''this module joins stuff'''\nmsg = 'we promote unresolved joins'\n"},
                   lambda d: CI._grep_repo(["joins", "promote"], root=d)) == "")

    # B: matched only as a word-level identifier component, never as a raw substring
    check("IM5.3 a keyword matching an identifier COMPONENT is matched (snake_case)",
          "joins" in with_src({"a.py": "def resolve_joins():\n    return 1\n"},
                              lambda d: CI._grep_repo(["joins"], root=d)))
    check("IM5.4 a keyword matching a camelCase component is matched",
          "joins" in with_src({"a.py": "def resolveJoins():\n    return 1\n"},
                              lambda d: CI._grep_repo(["joins"], root=d)))
    check("IM5.5 a keyword is NOT matched as a substring of a larger identifier",
          with_src({"a.py": "rejoinstuff = 1\nenjoinment = 2\n"},
                   lambda d: CI._grep_repo(["joins"], root=d)) == "")

    # C: ALL matched concepts are collected, not just the first keyword
    out = with_src({"a.py": "def promote_node():\n    unresolved = []\n    return unresolved\n"},
                   lambda d: CI._grep_repo(["promote", "unresolved", "joins"], root=d))
    check("IM5.6 all matched concepts are collected (promote AND unresolved), not just the first",
          "promote" in out and "unresolved" in out and "joins" not in out, out)

    # a file that will not tokenize contributes nothing (conservative: no false 'have')
    check("IM5.7 an unparseable source contributes no match (fail toward fewer 'have's)",
          with_src({"bad.py": "def (:\n  this is not python\n"},
                   lambda d: CI._grep_repo(["joins"], root=d)) == "")

    # A real identifier can coexist with the original comment-only false positive.
    g = with_src({"a.py": "# joins unrelated fragments\n",
                  "b.py": "def count_joins():\n    return 0\n"},
                 lambda d: CI._grep_repo(["joins"], root=d))
    check("IM5.8 evidence identifies the code file and identifier when another file mentions the word",
          "b.py" in g and "count_joins" in g and "a.py" not in g, g)

    # IM5.8a -- the ORIGINAL false-kill, on the live tree (2026-12-04, tombstone IM5-8-LIVE-WHOLE-TREE-2026-12-04).
    # Until #157, IM5.8 asserted that 'joins' matched NOTHING in the whole live tree. That was a statement about
    # what the repo happened to contain, not about the matcher: #157 added a real identifier with 'joins' as a
    # snake component (test_incomplete_and_invalid_joins), which the matcher is specified to match, and the check
    # went red. IM5.8 was then replaced by the synthetic check above. This keeps the live regression, pinned to
    # the site of the original false-kill instead of the whole tree: the prose word in build_semantic_model.py
    # (ops/consult_dedup_precision_external_2026-10-28.md). The first half guards against a vacuous green: if
    # the prose moves or the file goes, this goes red and asks for a new site, instead of passing on nothing.
    site = "build_semantic_model.py"
    with open(os.path.join(HERE, site), encoding="utf-8") as fh:
        prose = [ln for ln in fh if re.search(r"\bjoins\b", ln)]
    live = CI._grep_repo(["joins"])
    check("IM5.8a live: the original false-kill site still holds 'joins' in prose, and the matcher does not cite it",
          bool(prose) and ("@ %s " % site) not in live, "prose lines %d; matches: %s" % (len(prose), live))

    # ---- concept-COVERAGE downgrade (ChatGPT, 2026-10-28): a single lone match on a multi-concept candidate
    # is too weak to be a 'have' -> backlog (needs a human), evidence attached. Both ways, with injected grep. ----
    one = lambda terms: "unresolved @ covenant_daily.py (code `unresolved`)"   # noqa: E731
    two = lambda terms: "alpha @ a.py (code `alpha`); beta @ b.py (code `beta`)"  # noqa: E731
    c_multi = {"kind": "gap", "maps": "", "idea": "promote unresolved joins inheritance", "test": "t"}
    c_one = {"kind": "gap", "maps": "", "idea": "unresolved", "test": "t"}
    check("IM5.9 a single lexical match on a multi-concept candidate is DOWNGRADED to backlog (not have)",
          CI.vet(c_multi, grep=one)["status"] == "backlog", CI.vet(c_multi, grep=one))
    # SUPERSEDED 2026-11-04 (A409 follow-up): IM5.10/11 pinned "two matched concepts -> have" and "full coverage
    # stays have" -- a word match KILLING a candidate. A match is now a dup_hint (signal) and the candidate reaches
    # the backlog; the old checks are kept as written in .trash/echo_v2_build_2026-11-04/. The same coverage logic
    # now decides whether the HINT is carried, and two terms count only when they sit in ONE file:
    same = lambda terms: "alpha @ a.py (code `alpha`); beta @ a.py (code `beta`)"  # noqa: E731
    check("IM5.10 two specific terms in ONE file carry a dup_hint -- and never kill (status backlog)",
          CI.vet(c_multi, grep=same).get("dup_hint") and CI.vet(c_multi, grep=same)["status"] == "backlog",
          CI.vet(c_multi, grep=same))
    check("IM5.11 a single match that is FULL coverage (one content term) carries a dup_hint, status backlog",
          CI.vet(c_one, grep=one).get("dup_hint") and CI.vet(c_one, grep=one)["status"] == "backlog",
          CI.vet(c_one, grep=one))
    check("IM5.13 the same two terms in DIFFERENT files carry NO hint (scattered words are not a mechanism)",
          not CI.vet(c_multi, grep=two).get("dup_hint"), CI.vet(c_multi, grep=two))
    check("IM5.12 the live 'promote unresolved joins' candidate is now backlog, not a false have",
          CI.vet({"kind": "gap", "maps": "", "idea": "Promote unresolved joins to first-class objects for "
                  "inheritance", "test": "present=green / removed=red"})["status"] == "backlog", None)

    ok = sum(R)
    print("\nIM5: %d/%d passed" % (ok, len(R)))
    print("LIMIT: this tests the matcher's precision, not whether any match is a real capability -- a lexical "
          "match is evidence to INVESTIGATE (carried as a dup_hint to rank and show, since 2026-11-04 -- it no longer kills), never proof.")
    return 0 if ok == len(R) else 1


if __name__ == "__main__":
    raise SystemExit(main())

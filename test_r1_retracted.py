#!/usr/bin/env python3
"""test_r1_retracted.py -- R1: a retracted claim must not come back.

WHY THIS EXISTS. On 2026-09-15 the conformance claim was refuted (A121) and
corrected in eleven files. It survived in five more -- including the README
FRONT PAGE, which went on telling every visitor that the root was "a claim that
an independent build, in any language, sharing none of this code, produces the
same number" while docs/KNOWN_ISSUES.md said the opposite. The sweep that missed
it was a hand-written grep over the phrasings its author happened to think of,
which is the same defect as A74's fake guards and as A121 itself:

    A CHECK THAT CONFIRMS A CLAIM IS STATED CONSISTENTLY IS NOT A CHECK THAT
    THE CLAIM IS TRUE -- AND A GREP THAT FINDS THE PHRASINGS YOU THOUGHT OF
    IS NOT A SWEEP.

WHAT IT PINS.

  L*  LIVENESS. Every pattern must still match inside the RECORD (the allowed
      files that keep retracted wording verbatim). A pattern matching nothing
      anywhere is a dead pattern, and a dead pattern is a silent green -- the
      exact false comfort this file exists to prevent. This also means deleting
      the record breaks the build, which is the intent: the record is load
      bearing, not decorative.
      [Retracted 2026-11-07, A415 / R1-LEDGER-SELF-RECORD-2026-11-07; the two
      sentences above are kept as written.] Measured on a fresh clone: with
      docs/CORRECTIONS.md and docs/KNOWN_ISSUES.md deleted, 87 of 99 retractions
      stayed green, because every entry allows docs/RETRACTED.json, which holds
      its own wording; the 12 that went red did so only because JSON escaping
      kept their patterns from matching the ledger's raw text. Now: L1, every
      pattern fits its verbatim or a record file other than the ledger; L2, an
      entry that names `records` fails when any of them stops holding a pattern.
  C*  CONTAINMENT. A retracted phrasing may appear anywhere, in any framing, on
      one condition -- the retraction's id (e.g. "A121") must appear within
      `window` lines of it. A regex cannot separate an assertion from a
      description of an assertion; this project's own judge cannot either
      (roundtable, 2026-09-09). So this does not try. It demands the citation,
      which IS checkable, and which a reintroduced claim will not carry.
  V*  COVERAGE, MEASURED AND ASSERTED. The scan reports how many files it read
      and fails below a floor. A guard that silently reads nothing passes
      forever: `conformance_indep/` is NOT in covenant_one.py's staging list,
      so a check written against the working tree can scan less where the
      runner runs it and never say so. Absent directories are named, not
      assumed clean.

WHAT IT DOES NOT CATCH, found by mutating it rather than by reasoning about it.
Text inserted WITHIN `window` lines of an existing citation is exempt, because
the rule is proximity. Mutation M1 on 2026-09-15 added the full retracted claim
immediately above a paragraph that already cited A121 and this suite stayed
green; moved 380 lines away (M1b) it failed with both patterns naming it. So
this guards ACCIDENTAL REINTRODUCTION -- a new section, a rewritten front page,
a fresh letter that restates the old claim with no correction in sight, which is
exactly what happened to the README -- and it does not guard a claim planted
beside its own retraction, where a reader sees the retraction anyway.

MUTATIONS RUN, serially on one tree, 2026-09-15:
  M1   claim reintroduced next to an existing A121 citation ....... PASSED (limit above)
  M1b  same claim 380 lines from any citation .................... FAILED as designed
  M2   one pattern typo'd so it matches nothing .................. FAILED as designed (L)
  M3   scan extension list emptied so it reads 0 files ........... FAILED as designed (V1, V2)

Pure: no network, no node, no database.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.path.join(HERE, "docs", "RETRACTED.json")
LEDGER_REL = "docs/RETRACTED.json"
SCAN_EXT = {".md", ".py", ".sh", ".ps1", ".json", ".txt", ".bat", ".html",
            # A255 (2026-10-04): the tracked git hooks (ops/pre-commit.synchold,
            # ops/post-commit.autosync, ops/pre-push.opsec) carry claims too, and
            # the first claim retracted FROM a hook was invisible to this scan.
            ".synchold", ".autosync", ".opsec"}
SKIP_DIR = {".git", "__pycache__", "node_modules", "logs", ".pytest_cache",
            "venv", ".venv", "realdata"}

results = []


def check(label, ok, detail=""):
    results.append(bool(ok))
    print("%s  %s%s" % ("ok  " if ok else "FAIL", label,
                        "" if ok else "  -- " + str(detail)[:300]), flush=True)


def rel(path):
    return os.path.relpath(path, HERE).replace(os.sep, "/")


def allowed(relpath, allow):
    return any(relpath == a or relpath.startswith(a) for a in allow)


def retired_copy_allowed(relpath, allow):
    """A460 (2026-11-19): a RETIRED COPY of a file the allow-list permits, kept at its original path under one
    folder of .trash/ (`.trash/<folder>/<original path>`), is that allowed file, not a restatement.

    R1 walks .trash/ on purpose -- the ledger allow-lists five .trash paths, and a retired probe takes a suffix
    outside SCAN_EXT because R1 reads it -- so .trash/ is NOT skipped. But the tombstone rule keeps whole copies
    there: on the laptop's running tree a retired docs/KNOWN_ISSUES.md under .trash/2026-11-18-a450-adopt/ and a
    kept worktree's .trash/ under .trash/kept-worktree-.../ held 48 lines that are allowed at their real paths,
    and R1 read 463/492 for the record itself -- the A236 shape, a copy whose path no longer matches its allow.

    Narrow on purpose, each limit a check below: only the TOP-LEVEL .trash/; exactly one folder is stripped, so a
    copy retired without its own folder, or one whose original path is NOT allowed, still counts. A copy of an
    allowed .trash path kept inside another retired folder (.trash/kept-worktree-x/.trash/<allowed>/...) resolves
    because the stripped remainder is itself the allowed path. Used at the violation step only, never for L1/L2 --
    a retired copy must not keep a dead pattern looking alive, nor stand in for a record that was emptied."""
    segs = relpath.split("/")
    if len(segs) < 3 or segs[0] != ".trash":
        return False
    return allowed("/".join(segs[2:]), allow)


# The core's own old versions, put aside in the root of the folder that ran them (August 2026). In no clone
# (.gitignore: *.PRE-*), so only the machine that has them reads them here. By name AND content: the sha256 of the text
# as this scan reads it, whatever its line ends.
CORE = "covenant_unified_v8.py"
OLD_CORES = {
    "covenant_unified_v8.PRE-v8.29.py": "54955648db600666cd47788cd34f391a2bc59a8b1aef283043ff22375821b7e7",
    "covenant_unified_v8.PRE-v8.30.py": "d7cadb3d981b064e29def994b6b2011a175c75b0d932a358e6aa58cea58f680f",
    "covenant_unified_v8.PRE-v8.31.py": "0b04473b7cbd840ab6b0abeffbbdfce0ecd27c981e07f13f0684f17e378b1002",
    "covenant_unified_v8.PRE-v8.32.py": "4b7e0a0f6b748b0ddd35e75f9fb8c86d328abcfb748cb33157f8bef0d1355d2a",
    "covenant_unified_v8.PRE-v8.33.py": "731041558ca08f4bd97aa180f16fa3c9539b09e1a9c9686d942f40eb4e34cdf1",
    "covenant_unified_v8.PRE-v8.34.py": "fd13e4c45e6e3c3046fff848d6f1a335b732cb7665c2e4a5efd5b6cf3705f8e1",
    "covenant_unified_v8.PRE-v8.35.py": "773cb7d7adef680f942997bfc032429db06b47e5832e47c44675a4cb4e8e7132",
    "covenant_unified_v8.PRE-v8.37.py": "1207bd2e7dc5b36aff09fc793c175e80b972d8f5f4c7307d378f4363d0a696f1",
    "covenant_unified_v8.PRE-v8.40.py": "89ef8efe914e8bddd3b73819e81fc025ff8841a37b7f979028aee7bab1bac780",
}


def old_core_allowed(relpath, text, allow, known=None):
    """2026-12-25: an OLD VERSION OF THE CORE, at its place and with every character it was put aside with, is the core
    as it was, not a restatement, where the retraction allows the core itself.

    GOLDEN-ORDER-COVERAGE-2026-12-23 allows covenant_unified_v8.py, which still carries the two sentences. The nine old
    cores carry them too, 18 lines, and R1 has been red on the laptop alone since 12-24 05:07 for text nobody wrote. An
    allow-list line for the name would also have allowed whatever is written into such a file later. This does not: one
    changed character, another name, another folder, or a retraction that does not allow the core, and it counts as
    before (T8 to T12). Like the A460 rule it is used at the violation step only, never for L1/L2."""
    want = (OLD_CORES if known is None else known).get(relpath)
    return bool(want) and allowed(CORE, allow) and hashlib.sha256(text.encode("utf-8")).hexdigest() == want


def file_violations(rp, text, rx, rid, window, allow, src, known=None):
    """The .C guard for one file: each match of `rx` in `text` not citing `rid` within `window` lines, unless the
    file is allowed at its own path, is a retired copy of an allowed one (A460) or an unchanged old core. Lifted out of
    main() so the checks below drive the same code the guard runs, not a copy of it."""
    if allowed(rp, allow) or retired_copy_allowed(rp, allow) or old_core_allowed(rp, text, allow, known):
        return []
    out = []
    lines = text.splitlines()
    for m in rx.finditer(text):
        ln = text[:m.start()].count("\n")
        lo, hi = max(0, ln - window), min(len(lines), ln + window + 1)
        if rid in "\n".join(lines[lo:hi]):
            continue
        out.append((rp, ln + 1, lines[ln].strip()[:110], src))
    return out


_SPECIAL = set(".^$*+?{}[]\\|()")


def required_literal(pattern):
    """The substrings every match of `pattern` must contain, casefolded, or None when none can be proven.

    WHY (2026-10-31). R1 searched every pattern (about 250) across every scanned file (about 5,200), and on
    this PC took 386 s standalone -- three times its 120 s sweep budget, so the sweep read it TIMEOUT (red)
    before and after A393. Most of those searches cannot match. A plain substring test is far cheaper than
    the regex, so a file that lacks the literal is skipped WITHOUT the regex -- it could not have matched.
    The result is identical by construction: only the literal runs at the top level of the pattern, outside
    every group and class, not made optional by a quantifier, are used, and a pattern with any top-level
    alternation or a non-ASCII literal gets no shortcut at all (always searched in full)."""
    runs, cur, depth_paren, depth_class, i = [], [], 0, 0, 0
    while i < len(pattern):
        c = pattern[i]
        nxt = pattern[i + 1] if i + 1 < len(pattern) else ""
        if depth_class:
            if c == "\\":
                i += 2
                continue
            if c == "]":
                depth_class -= 1
            i += 1
            continue
        if c == "[":
            depth_class += 1
            runs.append(cur); cur = []
            i += 1
            continue
        if c == "(":
            depth_paren += 1
            runs.append(cur); cur = []
            i += 1
            continue
        if c == ")":
            depth_paren -= 1
            runs.append(cur); cur = []
            i += 1
            continue
        if depth_paren:
            if c == "\\":
                i += 2
                continue
            i += 1
            continue
        if c == "|":
            return None                                          # top-level alternation: no shortcut
        if c == "{":
            # a repetition count ("{0,30}") is not text: skip it whole. (Measured 2026-10-31: read as the literal
            # "0,30", it made the shortcut demand those digits; the ledger self-check below turned R1 red on it.)
            close = pattern.find("}", i)
            runs.append(cur); cur = []
            i = (close + 1) if close >= 0 else len(pattern)
            continue
        if c == "\\":
            esc = nxt
            if esc and not esc.isalnum():                        # an escaped punctuation mark is a literal
                lit, step = esc, 2
            else:                                                # \s \b \d ...: not a literal, ends the run
                runs.append(cur); cur = []
                i += 2
                continue
        elif c in _SPECIAL:
            runs.append(cur); cur = []
            i += 1
            continue
        else:
            lit, step = c, 1
        after = pattern[i + step] if i + step < len(pattern) else ""
        if after in ("?", "*", "{"):                             # this character may be absent
            runs.append(cur); cur = []
        elif after == "+":                                       # present at least once, then the run ends
            cur.append(lit)
            runs.append(cur); cur = []
        else:
            cur.append(lit)
        i += step
    runs.append(cur)
    # EVERY top-level run is required (each sits outside every group and is not optional), so all of them must
    # be present, not only the longest: "still\s+PRESENT\s+is\s+`did\s+not\s+fix`" needs "still", "present",
    # "`did" and "fix`" together (2026-10-31: the longest-run version still read 2,626 files for one pattern).
    # A non-ASCII LETTER has case forms re.I may match that casefold() does not, so a run holding one is not
    # used; a symbol such as an arrow has no case and is safe.
    import unicodedata
    out = []
    for r in runs:
        s = "".join(r)
        if len(s) < 3:
            continue
        if any(ord(ch) > 127 and unicodedata.category(ch).startswith("L") for ch in s):
            continue
        out.append(s.casefold())
    return tuple(out) if out and max(len(s) for s in out) >= 4 else None


def walk_files():
    for dp, dn, fn in os.walk(HERE):
        dn[:] = [d for d in dn if d not in SKIP_DIR]
        # A236 (2026-09-27): a git worktree the assistant's app keeps under
        # .claude/worktrees/ is a whole second copy of the tree at an OLDER
        # commit, git-excluded (.git/info/exclude). Walking it read 2438 files
        # instead of the tree, and every one of its hits was an allowed record
        # (docs/KNOWN_ISSUES.md, the sweep transcripts) whose relative path no
        # longer matched the allow-list -- 33 "violations" that were the record
        # itself, read through a copy. Pruned by PATH, not by name: the rest of
        # .claude/ (the hooks) is tree and stays scanned.
        if os.path.relpath(dp, HERE).replace(os.sep, "/") == ".claude":
            dn[:] = [d for d in dn if d != "worktrees"]
        for f in fn:
            if os.path.splitext(f)[1].lower() in SCAN_EXT:
                yield os.path.join(dp, f)


def main():
    print("R1 -- a retracted claim must not come back\n")

    if not os.path.isfile(LEDGER):
        check("R1.0 docs/RETRACTED.json exists", False, LEDGER)
        return 1
    ledger_text = open(LEDGER, encoding="utf-8").read()
    led = json.loads(ledger_text)
    window = int(led.get("window", 10))
    floor = int(led.get("coverage_floor", 1))
    retractions = led.get("retractions", [])
    check("R1.0 ledger loads and names at least one retraction",
          bool(retractions), len(retractions))

    # ---- read the tree once -------------------------------------------------
    files = {}
    for p in walk_files():
        try:
            files[p] = open(p, encoding="utf-8", errors="ignore").read()
        except OSError:
            pass

    # V* -- coverage, asserted rather than assumed.
    check("R1.V1 the scan actually read the tree (floor %d files)" % floor,
          len(files) >= floor, "%d files read" % len(files))
    present = {rel(p).split("/")[0] for p in files}
    rels = {p: rel(p) for p in files}
    # casefold, not lower: re.I treats the long s and the Kelvin sign as s and k, and so does casefold().
    lowered = {p: t.casefold() for p, t in files.items()}    # for the literal shortcut only (see required_literal)
    missing = [d for d in led.get("expect_dirs", []) if d not in present]
    check("R1.V2 every directory the ledger expects was present to scan -- an "
          "absent one is reported, never counted clean",
          not missing, "missing: %s" % missing)
    absent_opt = [d for d in led.get("optional_dirs", []) if d not in present]
    print("      scanned %d files across %d top-level entries%s"
          % (len(files), len(present),
             ("; optional not staged here: " + ", ".join(absent_opt))
             if absent_opt else ""))

    # ---- per retraction -----------------------------------------------------
    # A526 (2026-12-05): a merge can leave one id in the ledger twice with two contents (git sees two insertions,
    # no conflict). Every check below then ran once per copy and all passed. One id, one tombstone.
    _ids = [r.get("id") for r in retractions]
    _twice = sorted({i for i in _ids if _ids.count(i) > 1})
    check("R1.V3 every tombstone id is listed once", not _twice, "listed more than once: %s" % _twice)
    for r in retractions:
        rid = r["id"]
        allow = r.get("allow", [])
        pats = [(p, re.compile(p, re.I)) for p in r.get("patterns", [])]
        check("R1.%s.0 declares patterns, allow-list and the true statement"
              % rid,
              bool(pats) and bool(allow) and bool(r.get("truth")))

        # The ledger always "contains" its own wording, so a match there proves nothing about the record
        # (A415, R1-LEDGER-SELF-RECORD-2026-11-07). L1 and L2 count only files OTHER than the ledger.
        records = r.get("records", [])
        verbatim = r.get("verbatim", [])
        dead, violations, bad_lit, unrecorded = [], [], [], []
        for src, rx in pats:
            in_record = 0
            held = {a: False for a in records}
            lit = required_literal(src)
            if lit is not None:
                # The shortcut's own guard: in the ledger itself, which holds every claim's verbatim wording, every
                # match is searched in full (no shortcut) and must contain the literal. A literal some match lacks
                # would hide files that DO match. (The ledger alone: the allow-lists also name whole transcripts and
                # private/, and searching those in full undid the speed-up -- 376 s, measured.)
                if any(any(piece not in m.group(0).casefold() for piece in lit) for m in rx.finditer(ledger_text)):
                    bad_lit.append(src)
            for p, text in files.items():
                if lit is not None and any(piece not in lowered[p] for piece in lit):
                    continue                                     # it cannot match here: the regex is not needed
                rp = rels[p]
                hit = rx.search(text)
                if hit and allowed(rp, allow) and rp != LEDGER_REL:
                    in_record += 1
                if hit:
                    for a in records:
                        if rp == a or rp.startswith(a):
                            held[a] = True
                if not hit:
                    continue
                violations += file_violations(rp, text, rx, rid, window, allow, src)
            if in_record == 0 and not any(rx.search(v) for v in verbatim):
                dead.append(src)
            unrecorded += ["%s (not in %s)" % (src, a) for a, ok in held.items() if not ok]

        # L1 -- a pattern that fits neither its own verbatim wording nor any record file other than the ledger
        # is a dead regex, a silent green. (Plus the literal shortcut's own guard, as before.)
        check("R1.%s.L1 every pattern fits its verbatim wording or a record file other than the ledger, so none "
              "is a dead regex quietly passing" % rid,
              not dead and not bad_lit,
              "dead patterns: %s; shortcut literal absent from a match: %s" % (dead, bad_lit))
        # L2 -- each record file the entry names still holds every pattern, so deleting or emptying a record breaks
        # the build. Entries naming no record keep their wording in the ledger and an as-written branch only.
        if records:
            check("R1.%s.L2 each named record (%s) still holds every pattern" % (rid, ", ".join(records)),
                  not unrecorded, "missing: %s" % unrecorded)

        # C* -- the actual guard.
        if violations:
            for rp, ln, line, src in violations[:12]:
                # backslashreplace: a violation line with a non-cp1252 character
                # (an arrow, 2026-10-30) crashed this print on a Windows console,
                # which lost the finding and skipped every later retraction.
                print(("        %s:%d  [%s]  %s" % (rp, ln, src, line))
                      .encode("ascii", "backslashreplace").decode("ascii"))
        check("R1.%s.C no live file restates this retracted claim without "
              "citing %s within %d lines" % (rid, rid, window),
              not violations, "%d violation(s)" % len(violations))

    # T* -- A460, driven both ways through file_violations(), the function the .C guard above calls.
    t_rx, t_id, t_allow = re.compile(r"the moon is cheese", re.I), "T-PROBE", ["docs/KNOWN_ISSUES.md", ".trash/kept_x/"]
    t_text = "intro\nthe moon is cheese\nend\n"

    def t_hits(path, text=t_text):
        return len(file_violations(path, text, t_rx, t_id, 2, t_allow, "t"))
    check("R1.T1 a claim restated in a live file not on the allow-list is a violation (the guard can fail)",
          t_hits("README.md") == 1, t_hits("README.md"))
    check("R1.T2 a retired copy of an allowed record at its original path (.trash/<folder>/docs/KNOWN_ISSUES.md) "
          "is not a violation", t_hits(".trash/2026-11-18-x/docs/KNOWN_ISSUES.md") == 0,
          t_hits(".trash/2026-11-18-x/docs/KNOWN_ISSUES.md"))
    check("R1.T3 ...a retired copy of an allowed .trash path, kept inside another retired folder, resolves too",
          t_hits(".trash/kept-worktree-y/.trash/kept_x/bench.py") == 0,
          t_hits(".trash/kept-worktree-y/.trash/kept_x/bench.py"))
    check("R1.T4 a retired file whose original path is NOT allowed still counts -- .trash is read, not skipped",
          t_hits(".trash/2026-11-18-x/README.md") == 1, t_hits(".trash/2026-11-18-x/README.md"))
    check("R1.T5 exactly one folder is stripped: a copy retired without its own folder (.trash/docs/KNOWN_ISSUES.md) "
          "still counts", t_hits(".trash/docs/KNOWN_ISSUES.md") == 1, t_hits(".trash/docs/KNOWN_ISSUES.md"))
    check("R1.T6 a citation of the id within the window still clears a live file, as before",
          t_hits("README.md", "intro\nthe moon is cheese\nsee T-PROBE\n") == 0)
    check("R1.T7 only the top-level .trash/ is read this way: tools/.trash/x/docs/KNOWN_ISSUES.md still counts",
          t_hits("tools/.trash/x/docs/KNOWN_ISSUES.md") == 1, t_hits("tools/.trash/x/docs/KNOWN_ISSUES.md"))

    # T8 to T12 -- the old cores, driven both ways with a small stand-in: this runs in every clone, the nine are in none.
    c_name = "covenant_unified_v8.PRE-v8.29.py"
    c_known = {c_name: hashlib.sha256(t_text.encode("utf-8")).hexdigest()}

    def c_hits(path, text=t_text, allow=(CORE,)):
        return len(file_violations(path, text, t_rx, t_id, 2, list(allow), "t", c_known))
    check("R1.T8 an old core at its place, unchanged, is not a violation where the retraction allows the core",
          c_hits(c_name) == 0, c_hits(c_name))
    check("R1.T9 ...one more word in it and it counts", c_hits(c_name, t_text + "and more\n") == 1,
          c_hits(c_name, t_text + "and more\n"))
    check("R1.T10 ...the same text under another name or in another folder counts",
          c_hits("covenant_unified_v8.PRE-v9.0.py") == 1 and c_hits("docs/" + c_name) == 1 and c_hits("README.md") == 1)
    check("R1.T11 ...and so does the old core itself, for a retraction that does not allow the core",
          c_hits(c_name, allow=("docs/KNOWN_ISSUES.md",)) == 1, c_hits(c_name, allow=("docs/KNOWN_ISSUES.md",)))
    check("R1.T12 the table names old versions of the core and nothing else",
          all(re.fullmatch(r"covenant_unified_v8\.PRE-v8\.\d+\.py", n) and re.fullmatch(r"[0-9a-f]{64}", h)
              for n, h in OLD_CORES.items()), sorted(OLD_CORES))

    no_record = [r["id"] for r in retractions if not r.get("records")]
    print("\n      %d of %d retractions name a record file other than the ledger (L2); %d keep their wording in the"
          " ledger and an as-written branch only" % (len(retractions) - len(no_record), len(retractions), len(no_record)))
    ok = sum(1 for r in results if r)
    print("\nR1: %d/%d passed" % (ok, len(results)))
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())

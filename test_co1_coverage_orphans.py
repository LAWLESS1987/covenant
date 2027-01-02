#!/usr/bin/env python3
"""CO1 -- a suite nobody runs is called an orphan wherever the sweep carries it, except in the top-level .trash/
(A425, A577).

covenant_one.phase_coverage asks whether the runner's list matches the disk. Until 2026-11-14 it asked the
root only, and it skipped any name holding ".PRE-" without saying so. So a suite in a folder the sweep stages
could be in no list and never be named: ai_memory_system/test_intent_provenance.py (32 checks) was run by
nobody, a second instance of A419, which had listed the two suites it found and left the search as it was.

This drives the REAL phase_coverage against a scratch tree, with the runner's lists swapped for small ones, and
reads what it returns and what it prints. Nothing is written outside the scratch tree, which is removed.

  O1  the control: at the root an unlisted suite is an orphan and a listed one is not (true before and after)
  O2  a root file with ".PRE-" in its name is an orphan                              (hidden before A425)
  O3  an unlisted suite in a staged folder is an orphan, named by its path           (unseen before A425)
  O4  ...at any depth, and with ".PRE-" in its name
  O5  listed by path, or on the off-record by path, it is not an orphan; a file that matches no suite pattern
      is not one either
  O6  what the copy leaves out of a staged folder is not searched (tools/llama, __pycache__, eval/outside/raw)
  O7  the orphans are exactly the planted ones, and the transcript names each on its own ORPHAN line
  O8  the other way: put each on a list or the off-record and the phase reports none
  O9  THIS tree: none of the six paths A425 wrote down is an orphan, and each is named when taken off its list

  O10 a retired copy under the top-level .trash/ is not an orphan; it is counted on a RETIRED line    (A577)
  O13 an archived copy (ARCHIVED_COPIES) is off the record only as the bytes that were pinned: as pinned it is no
      orphan; changed it is one, though its reason still stands; missing while another is here, it is ABSENT; one
      more ".PRE-" file is an orphan; none of them here is said and decides nothing             (2027-01-01)
  O14 THIS runner's own four: exact names, each with a sha256 and a reason; those on this disk are as pinned
  O15 the same for a private study program (PRIVATE_STUDIES), named by its path in a staged folder; the two tables are
      judged apart                                                                                    (2027-01-01)
  O16 THIS runner's own two: exact paths, a sha256, a reason that says no sweep runs them, in no list that runs
  O11 the other way: the same file outside .trash/, or in a .trash/ inside another folder, is an orphan, and a
      listed suite moved to .trash/ is ABSENT, printed and returned, so retiring a suite cannot hide it
  O12 with retired copies and nothing else unlisted, no orphan is returned          (A577, second half)

NOT MEASURED, and pinned so it is not read as covered (O6b): a folder the sweep does not stage (NOT_STAGED:
mobile, .claude, ...) is not searched, so an unrun suite there is still not named. Nor does this read what a
suite checks: a listed suite that measures nothing is still listed. Nor is the final verdict driven: what is read
here is what phase_coverage returns to it.
"""
import hashlib
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_one as C  # noqa: E402

ok = []


def check(name, cond, note=""):
    ok.append(bool(cond))
    print("  %-4s %s%s" % ("ok" if cond else "FAIL", name, "" if cond else "  -- %s" % (str(note)[:300],)))


def coverage(tree, suites, in_place, off, archived=None, studies=None):
    """The real phase_coverage, pointed at `tree` with these lists. Returns (absent, orphans, transcript). The
    runner's own folder and lists are put back whatever happens."""
    saved = (C.HERE, C.SUITES, C.IN_PLACE, C.DELIBERATELY_OFF, C.ARCHIVED_COPIES, C.PRIVATE_STUDIES)
    said = []
    try:
        C.HERE, C.SUITES, C.IN_PLACE, C.DELIBERATELY_OFF = tree, suites, in_place, off
        C.ARCHIVED_COPIES = C.ARCHIVED_COPIES if archived is None else archived
        C.PRIVATE_STUDIES = C.PRIVATE_STUDIES if studies is None else studies
        absent, orphans, _deps, _ignored = C.phase_coverage(lambda line="": said.append(str(line)))
    finally:
        C.HERE, C.SUITES, C.IN_PLACE, C.DELIBERATELY_OFF, C.ARCHIVED_COPIES, C.PRIVATE_STUDIES = saved
    return list(absent), list(orphans), "\n".join(said)


def plant(tree, rel):
    p = os.path.join(tree, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("print('planted by CO1: %s')\n" % rel)


print("CO1 -- an unrun suite is an orphan wherever the sweep carries it, except in the top-level .trash/")
check("O0 the folders this test plants in are folders the runner stages",
      all(d in C.STAGE_DIRS for d in ("ai_memory_system", "tools", "pending-v8.38", "eval"))
      and "mobile" not in C.STAGE_DIRS, C.STAGE_DIRS)

tree = tempfile.mkdtemp(prefix="co1_tree_")
try:
    LISTED = ["test_listed_root.py", "ai_memory_system/test_listed_sub.py"]
    IN_PLACE = ["test_in_place.py"]
    OFF = {"probe_off_root.py": "planted: off the record at the root",
           "tools/test_off_sub.py": "planted: off the record by path"}
    WANT = ["ai_memory_system/deep/er/verify_deep.py",      # O4: any depth
            "ai_memory_system/test_unlisted_sub.py",        # O3: the A425 shape
            "pending-v8.38/test_snap.PRE-HELD.py",          # O4: ".PRE-" inside a staged folder
            "test_snapshot.PRE-FIX.py",                     # O2: ".PRE-" at the root
            "test_unlisted_root.py",                        # O1: the control
            "tools/sim_unlisted.py"]                        # O3: another staged folder, another pattern
    QUIET = ["helper.py", "ai_memory_system/notes.py",                  # match no suite pattern
             "ai_memory_system/__pycache__/test_cached.py",             # the copy leaves these three out
             "tools/llama/test_runtime.py", "eval/outside/raw/test_bulk.py",
             "mobile/test_not_staged.py"]                               # a folder the sweep does not stage
    for rel in LISTED + IN_PLACE + list(OFF) + WANT + QUIET:
        plant(tree, rel)

    suites = [(s, 60, "PLANTED") for s in LISTED]
    in_place = [(s, 60, "planted") for s in IN_PLACE]
    absent, orphans, said = coverage(tree, suites, in_place, OFF)

    check("O1 control: an unlisted suite at the root is an orphan, a listed one and an in-place one are not",
          "test_unlisted_root.py" in orphans and "test_listed_root.py" not in orphans
          and "test_in_place.py" not in orphans, orphans)
    check("O1 every listed suite is on disk, and none is returned as absent", absent == [], absent)
    check("O2 a root file with '.PRE-' in its name is an orphan, not skipped by its name",
          "test_snapshot.PRE-FIX.py" in orphans, orphans)
    check("O3 an unlisted suite in a staged folder is an orphan, named by its path",
          "ai_memory_system/test_unlisted_sub.py" in orphans and "tools/sim_unlisted.py" in orphans, orphans)
    check("O4 ...at any depth, and with '.PRE-' in its name",
          "ai_memory_system/deep/er/verify_deep.py" in orphans
          and "pending-v8.38/test_snap.PRE-HELD.py" in orphans, orphans)
    check("O5 listed by path or off the record by path is not an orphan; a file matching no pattern is not one",
          not [o for o in orphans if o in LISTED or o in OFF or o in ("helper.py", "ai_memory_system/notes.py")],
          orphans)
    check("O6 what the copy leaves out of a staged folder is not searched",
          not [o for o in orphans if "__pycache__" in o or "llama" in o or "/raw/" in o], orphans)
    check("O6b NOT MEASURED, pinned: a folder the sweep does not stage is not searched",
          "mobile/test_not_staged.py" not in orphans, orphans)
    check("O7 the orphans are exactly the %d planted ones" % len(WANT), orphans == sorted(WANT), orphans)
    named = [w for w in WANT if ("ORPHAN   %s" % w) in said]
    check("O7 the transcript names each orphan on its own ORPHAN line, and does not say 'none'",
          named == WANT and "ORPHAN   none" not in said, [w for w in WANT if w not in named])

    # ---- the other way: every planted orphan goes on a list or the off-record, and the phase reports none
    suites2 = suites + [(w, 60, "PLANTED") for w in WANT[:3]]
    off2 = dict(OFF, **{w: "planted: now on the record" for w in WANT[3:]})
    _absent2, orphans2, said2 = coverage(tree, suites2, in_place, off2)
    check("O8 listed or put on the off-record, none is an orphan and the transcript says so",
          orphans2 == [] and "ORPHAN   none" in said2, orphans2)
    check("O8 the runner's own folder and lists were put back after each call",
          C.HERE == HERE and len(C.SUITES) > 100 and "test_e3_witness_loop.py" in C.DELIBERATELY_OFF)
    check("O8 with nothing retired there is no RETIRED line", "RETIRED" not in said2, said2[-300:])

    # ---- A577: retired evidence. One file name, three places.
    GONE = [".trash/kept_2026/deep/verify_old.py", ".trash/test_retired.py"]
    LIVE = ["ops/.trash/test_retired.py", "ops/test_retired.py"]
    for rel in GONE + LIVE:
        plant(tree, rel)
    _absent3, orphans3, said3 = coverage(tree, suites2, in_place, off2)
    check("O10 a retired copy under the top-level .trash/ is not an orphan, at any depth",
          ".trash" in C.STAGE_DIRS and not [g for g in GONE if g in orphans3], orphans3)
    check("O10 the retired copies are counted out loud", "  RETIRED  2 under .trash/" in said3, said3[-300:])
    check("O11 outside it, or in a .trash/ inside another folder, a file of the same name is an orphan",
          orphans3 == sorted(LIVE), orphans3)
    # From here nothing is unlisted but the retired copies, so no other finding can stand in for the one asked about.
    for rel in LIVE:
        os.remove(os.path.join(tree, rel.replace("/", os.sep)))
    absent4, orphans4, said4 = coverage(tree, suites2, in_place, off2)
    check("O12 retired copies alone are no orphan and leave nothing absent",
          orphans4 == [] and absent4 == [] and "ORPHAN   none" in said4 and "  RETIRED  2 under .trash/" in said4,
          (orphans4, absent4))
    os.remove(os.path.join(tree, "test_listed_root.py"))
    plant(tree, ".trash/test_listed_root.py")
    absent5, orphans5, said5 = coverage(tree, suites2, in_place, off2)
    check("O11 a listed suite moved to .trash/ is ABSENT, not quietly retired",
          "ABSENT   test_listed_root.py" in said5, said5[:300])
    check("O11 ...and it is returned as absent, not only printed, with no orphan beside it",
          absent5 == ["test_listed_root.py"] and orphans5 == [], (absent5, orphans5))
finally:
    shutil.rmtree(tree, ignore_errors=True)

# ---- archived copies, in a tree that holds nothing else, so no other finding can stand in for the one asked about
tree = tempfile.mkdtemp(prefix="co1_archive_")
try:
    KEPT = ["test_old_a.PRE-X1.py", "test_old_b.PRE-X2.py"]
    for rel in KEPT:
        plant(tree, rel)

    def at(rel):
        return os.path.join(tree, rel)

    def bytes_of(rel):
        with open(at(rel), "rb") as fh:
            return fh.read()

    first = {rel: bytes_of(rel) for rel in KEPT}
    pins = {rel: hashlib.sha256(first[rel]).hexdigest() for rel in KEPT}
    off6 = {rel: "planted: an archived copy" for rel in KEPT}

    def archive(off=off6, archived=pins):
        return coverage(tree, [], [], off, archived)

    a, o, t = archive()
    check("O13 as pinned, an archived copy is neither an orphan nor absent, and the count is said",
          (a, o) == ([], []) and "ARCHIVE  2 of 2 archived copies" in t and "ORPHAN   none" in t, (a, o))
    check("O13 ...and each is still named with its reason on the off-record",
          all(re.search(r"OFF +%s +planted: an archived copy" % re.escape(k), t) for k in KEPT), t[-900:])
    check("O13 phase_coverage left the archived bytes as they were", {k: bytes_of(k) for k in KEPT} == first)

    with open(at(KEPT[0]), "ab") as fh:
        fh.write(b"#")                                                   # one byte more
    a, o, t = archive()
    check("O13 one byte changed: that copy is an orphan again, and only that one",
          (a, o) == ([], KEPT[:1]) and "ORPHAN   " + KEPT[0] in t, (a, o))
    check("O13 ...and the transcript gives both hashes and counts 1 of 2", "ARCHIVE  1 of 2" in t
          and "CHANGED  %s -- sha256 %s, pinned %s" % (KEPT[0], hashlib.sha256(bytes_of(KEPT[0])).hexdigest(),
                                                       pins[KEPT[0]]) in t, t[-900:])
    with open(at(KEPT[0]), "wb") as fh:
        fh.write(first[KEPT[0]])
    check("O13 the first bytes put back, it is quiet again", archive()[:2] == ([], []), archive()[:2])

    plant(tree, "test_old_c.PRE-X3.py")
    a, o, t = archive()
    check("O13 a third copy nobody pinned is an orphan: the entries are names, not a pattern",
          (a, o) == ([], ["test_old_c.PRE-X3.py"]), (a, o))
    os.remove(at("test_old_c.PRE-X3.py"))

    _a, o, _t = archive(off={KEPT[1]: off6[KEPT[1]]})
    check("O13 a pin with no reason on the off-record excuses nothing", o == KEPT[:1], o)

    os.remove(at(KEPT[1]))
    a, o, t = archive()
    check("O13 one missing while another is here is ABSENT, returned and named",
          (a, o) == (KEPT[1:], []) and "ABSENT   " + KEPT[1] in t and "MISSING  " + KEPT[1] in t, (a, o))
    os.remove(at(KEPT[0]))
    a, o, t = archive()
    check("O13 none here (a clone): no finding, and the transcript says none is here and that it cannot tell why",
          (a, o) == ([], []) and "ARCHIVE  none of the 2 archived copies is on this disk" in t
          and "cannot tell" not in t and "nothing here can tell the two apart" in t, (a, o))
finally:
    shutil.rmtree(tree, ignore_errors=True)

FOUR = ["test_a12_dead_peers.PRE-A12FIX.py", "test_a1_kill_matrix.PRE-P7.py", "test_b5_mine_latency.PRE-P8.py",
        "test_security_audit.PRE-P10.py"]
check("O14 the runner pins exactly the four copies read on 2027-01-01, each by a full sha256",
      sorted(C.ARCHIVED_COPIES) == sorted(FOUR)
      and all(re.fullmatch(r"[0-9a-f]{64}", v) for v in C.ARCHIVED_COPIES.values()), C.ARCHIVED_COPIES)
check("O14 each has its reason on the off-record, and none of them is also listed to run",
      all(C.DELIBERATELY_OFF.get(n, "").startswith("ARCHIVED COPY") for n in FOUR)
      and not {s for s, _, _ in C.SUITES + C.IN_PLACE} & set(FOUR))
here = [n for n in FOUR if os.path.isfile(os.path.join(HERE, n))]
check("O14 of the four, %d on this disk (0 in a clone: they are gitignored); each of those is as pinned" % len(here),
      all(C.sha256_file(os.path.join(HERE, n)) == C.ARCHIVED_COPIES.get(n) for n in here), here)

# ---- private study programs, beside one archived copy, so that neither table can answer for the other
tree = tempfile.mkdtemp(prefix="co1_study_")
try:
    STUDY = ["ops/study_a/test_a.py", "ops/study_b/test_b.py"]
    OLD = "test_old.PRE-X1.py"
    for rel in STUDY + [OLD]:
        plant(tree, rel)
    pins = {rel: C.sha256_file(at(rel)) for rel in STUDY}
    off7 = {rel: "planted: a private study" for rel in STUDY}
    off7[OLD] = "planted: an archived copy"

    def study(off=off7):
        return coverage(tree, [], [], off, {OLD: C.sha256_file(at(OLD)) or "gone"}, pins)

    a, o, t = study()
    check("O15 as pinned, a study is neither an orphan nor absent; it is counted on its own line as not run",
          (a, o) == ([], []) and "STUDY    2 of 2 private study programs" in t and "ARCHIVE  1 of 1" in t
          and "Not run, and not counted as coverage" in t.split("STUDY ")[1].split("\n")[0], (a, o))
    _a, o, _t = study(off={OLD: off7[OLD], STUDY[0]: off7[STUDY[0]]})
    check("O15 a pin with no reason on the off-record excuses nothing", o == STUDY[1:], o)
    plant(tree, "ops/study_a/test_more.py")
    _a, o, _t = study()
    check("O15 another program in the same study folder is an orphan: paths, not folders",
          o == ["ops/study_a/test_more.py"], o)
    os.remove(at("ops/study_a/test_more.py"))
    with open(at(STUDY[0]), "ab") as fh:
        fh.write(b"#")
    a, o, t = study()
    check("O15 one byte changed: that study is an orphan again, and only that one, with both hashes",
          (a, o) == ([], STUDY[:1]) and "STUDY    1 of 2" in t
          and "CHANGED  %s -- sha256 %s, pinned %s" % (STUDY[0], C.sha256_file(at(STUDY[0])), pins[STUDY[0]]) in t,
          (a, o))
    os.remove(at(STUDY[0]))
    a, o, t = study()
    check("O15 one missing while the other is here is ABSENT, returned and named",
          (a, o) == (STUDY[:1], []) and "ABSENT   " + STUDY[0] in t and "MISSING  " + STUDY[0] in t, (a, o))
    os.remove(at(STUDY[1]))
    a, o, t = study()
    check("O15 neither here (a clone): said, and no finding, though an archived copy is here",
          (a, o) == ([], []) and "STUDY    none of the 2 private study programs is on this disk" in t
          and "ARCHIVE  1 of 1" in t, (a, o))
finally:
    shutil.rmtree(tree, ignore_errors=True)

TWO = ["ops/caseset_2026-12-17/test_caseset_guards.py", "ops/recognition_test/test_score_both_ways.py"]
check("O16 the runner pins exactly the two study programs, each by a full sha256, and none as an archived copy",
      sorted(C.PRIVATE_STUDIES) == TWO and all(re.fullmatch(r"[0-9a-f]{64}", v) for v in C.PRIVATE_STUDIES.values())
      and not set(TWO) & set(C.ARCHIVED_COPIES), C.PRIVATE_STUDIES)
check("O16 each reason says it is private and that no full sweep runs it, and no list runs it",
      all("A PRIVATE STUDY, not in the repository. NOT run by a full sweep" in C.DELIBERATELY_OFF.get(n, "") for n in TWO)
      and not {s for s, _, _ in C.SUITES + C.IN_PLACE} & set(TWO))
check("O16 each can be read when it is run by hand", set(TWO) == set(C.NATIVE_SUMMARIES), sorted(C.NATIVE_SUMMARIES))
here = [n for n in TWO if os.path.isfile(os.path.join(HERE, n))]
check("O16 of the two, %d on this disk (0 in a clone); each of those is as pinned" % len(here),
      all(C.sha256_file(os.path.join(HERE, n)) == C.PRIVATE_STUDIES.get(n) for n in here), here)

# ---- THIS tree, with the runner's real lists. Whether the whole tree has no orphan is the runner's own phase 1,
# asked in the folder on every run; here it is the six paths A425 wrote down, both ways. (This suite runs in the
# scratch copy, where an earlier suite may have left a file behind, so it does not assert on the rest.)
A425_PATHS = ["ai_memory_system/test_intent_provenance.py", "pending-v8.38/test_competence.py",
              "pending-v8.38/test_sem5_register_coverage.py", "pending-v8.38/test_semantic_judge.py",
              "quant/test_backtest_guardrails.py", "sentinel_witness/verify_record.py"]
present = [p for p in A425_PATHS if os.path.isfile(os.path.join(HERE, p.replace("/", os.sep)))]
check("O9 the six paths A425 wrote down are on this disk (a population, not nothing)", present == A425_PATHS,
      [p for p in A425_PATHS if p not in present])
_absent, real, _said = coverage(HERE, C.SUITES, C.IN_PLACE, C.DELIBERATELY_OFF)
check("O9 with the runner's real lists none of the six is an orphan on this tree",
      not [p for p in A425_PATHS if p in real], real)
missed = []
for p in present:
    _, got, _ = coverage(HERE, [s for s in C.SUITES if s[0] != p], C.IN_PLACE,
                         {k: v for k, v in C.DELIBERATELY_OFF.items() if k != p})
    if p not in got:
        missed.append((p, got))
check("O9 taken off its list, each of the six is named an orphan on this tree", not missed, missed)
check("O9 each reason on the off-record is written out, not blank",
      all(str(C.DELIBERATELY_OFF.get(p) or "").strip() for p in A425_PATHS[1:]),
      [p for p in A425_PATHS[1:] if not str(C.DELIBERATELY_OFF.get(p) or "").strip()])

print("\nCO1: %d/%d passed" % (sum(ok), len(ok)))
sys.exit(0 if all(ok) else 1)

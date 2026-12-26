#!/usr/bin/env python3
"""test_lm1_ledger_merge.py -- tools/ledger_merge.py finishes the merges two record-adding lines make, and nothing more.

    python test_lm1_ledger_merge.py   -> "LM1: n/n passed"

Real git repositories in a temp folder: a base, a side that adds records ("ours", like the laptop's live line) and a
side that adds others ("theirs", like main). Each case merges for real and runs `resolve`. Driven both ways: the
cases a person must see stay conflicted. Offline; nothing outside the temp folder is touched.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import ledger_merge as LM  # noqa: E402

R = []
IDENT = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false", "-c", "init.defaultBranch=main"]


def check(name, ok, detail=""):
    R.append(bool(ok))
    print("  %s  %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "  -- %r" % (detail,)))


def git(repo, *args):
    r = subprocess.run(["git"] + IDENT + list(args), cwd=repo, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def write(repo, files):
    for name, text in files.items():
        p = os.path.join(repo, name)
        os.makedirs(os.path.dirname(p) or repo, exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)


def ledger(*entries, what="w"):
    return json.dumps({"what": what, "retractions": [{"id": i, "claim": c} for i, c in entries]},
                      indent=1, ensure_ascii=False) + "\n"


KI_BASE = "# Known issues\n\n### A1. first\n\nbody one\n"


def scenario(base, ours, theirs):
    """A repo whose main holds `base`; branch live adds `ours`; main then adds `theirs`; live merges main."""
    d = tempfile.mkdtemp(prefix="lm1_")
    git(d, "init", "-q")
    write(d, base); git(d, "add", "-A"); git(d, "commit", "-q", "-m", "base")
    git(d, "checkout", "-q", "-b", "live")
    write(d, ours); git(d, "add", "-A"); git(d, "commit", "-q", "-m", "ours")
    git(d, "checkout", "-q", "main")
    write(d, theirs); git(d, "add", "-A"); git(d, "commit", "-q", "-m", "theirs")
    git(d, "checkout", "-q", "live")
    git(d, "merge", "--no-ff", "--no-edit", "main")
    return d


def main():
    print("LM1 -- ledger_merge resolves record-adding merges, and leaves real disagreements for a person\n")
    # 2026-12-05: every case builds real git merges. Towers F and G have no git binary; there this suite measured
    # nothing and crashed, and each tower's updater had to add its own "skipped" rule. Say it here instead, in the
    # runner's nothing-measured form (as A129 does), so it is never read as a pass or as a failure of the code.
    if shutil.which("git") is None:
        print("  git is not installed here, and every LM1 case is a real git merge: UNDETERMINED")
        print("\nLM1: 0/0 passed -- nothing measured, nothing claimed")
        return 0
    base = {"docs/RETRACTED.json": ledger(("T0", "zero")), "docs/KNOWN_ISSUES.md": KI_BASE,
            "MANIFEST.sha256": "m0\n", "code.py": "x = 1\n"}

    # 1. both sides add tombstones and entries, and both touch a generated file: everything resolves
    d = scenario(base,
                 {"docs/RETRACTED.json": ledger(("T0", "zero"), ("OURS", "a")),
                  "docs/KNOWN_ISSUES.md": KI_BASE + "\n### A2. ours\n\nbody two\n", "MANIFEST.sha256": "m-ours\n"},
                 {"docs/RETRACTED.json": ledger(("T0", "zero"), ("THEIRS", "b")),
                  "docs/KNOWN_ISSUES.md": KI_BASE + "\n### A3. theirs\n\nbody three\n", "MANIFEST.sha256": "m-theirs\n"})
    check("LM1.1 the merge really conflicts on all three", len(LM.unmerged(d)) == 3, LM.unmerged(d))
    done, left = LM.resolve(d)
    check("LM1.2 resolve finishes all three and leaves nothing", not left and not LM.unmerged(d), (done, left))
    m = json.load(open(os.path.join(d, "docs/RETRACTED.json"), encoding="utf-8"))
    check("LM1.3 the tombstones are the union, ours first, each once",
          [e["id"] for e in m["retractions"]] == ["T0", "OURS", "THEIRS"], m)
    ki = open(os.path.join(d, "docs/KNOWN_ISSUES.md"), encoding="utf-8").read()
    check("LM1.4 both appended entries are kept, the base once",
          ki.count("### A1.") == 1 and "### A2. ours" in ki and "### A3. theirs" in ki and "<<<<<<<" not in ki, ki)
    check("LM1.5 a generated file takes the incoming side (rebuilt afterwards by regenerate)",
          open(os.path.join(d, "MANIFEST.sha256")).read() == "m-theirs\n")
    rc, out = git(d, "commit", "-q", "--no-edit")
    check("LM1.6 the merge then commits", rc == 0, out)
    shutil.rmtree(d, ignore_errors=True)

    # 2. a real code conflict is left for a person, and the ledgers beside it still resolve
    d = scenario(base, {"code.py": "x = 2\n", "docs/RETRACTED.json": ledger(("T0", "zero"), ("OURS", "a"))},
                 {"code.py": "x = 3\n", "docs/RETRACTED.json": ledger(("T0", "zero"), ("THEIRS", "b"))})
    done, left = LM.resolve(d)
    check("LM1.7 a code conflict is LEFT FOR A PERSON", any(p.startswith("code.py") for p in left), (done, left))
    check("LM1.8 ...and resolve does not call the merge finished", "code.py" in LM.unmerged(d))
    shutil.rmtree(d, ignore_errors=True)

    # 3. the same tombstone id with different content on the two sides is a disagreement
    d = scenario(base, {"docs/RETRACTED.json": ledger(("T0", "zero"), ("SAME", "ours says"))},
                 {"docs/RETRACTED.json": ledger(("T0", "zero"), ("SAME", "theirs says"))})
    done, left = LM.resolve(d)
    check("LM1.9 one tombstone id, two contents: left for a person", any("SAME" in p for p in left), left)
    shutil.rmtree(d, ignore_errors=True)

    # 4. both sides EDIT the same existing paragraph of KNOWN_ISSUES: never joined
    d = scenario(base, {"docs/KNOWN_ISSUES.md": KI_BASE.replace("body one", "body one, as ours corrected it")},
                 {"docs/KNOWN_ISSUES.md": KI_BASE.replace("body one", "body one, as theirs corrected it")})
    done, left = LM.resolve(d)
    check("LM1.10 an edited line in KNOWN_ISSUES is left for a person, not doubled",
          any(p.startswith("docs/KNOWN_ISSUES.md") for p in left), (done, left))
    shutil.rmtree(d, ignore_errors=True)

    # 5. only one side changed a tombstone (e.g. a note added on main): theirs is taken
    d = scenario(base, {"docs/RETRACTED.json": ledger(("T0", "zero"), ("OURS", "a"))},
                 {"docs/RETRACTED.json": ledger(("T0", "zero, with a note"), ("THEIRS", "b"))})
    done, left = LM.resolve(d)
    m = json.load(open(os.path.join(d, "docs/RETRACTED.json"), encoding="utf-8"))
    check("LM1.11 a tombstone only one side changed takes that change",
          not left and m["retractions"][0]["claim"] == "zero, with a note", (left, m))
    shutil.rmtree(d, ignore_errors=True)

    # 6. the insertion test itself, on a diff3 text
    ins = b"a\n<<<<<<< o\nx\n||||||| b\n=======\ny\n>>>>>>> t\n"
    edit = b"a\n<<<<<<< o\nx\n||||||| b\nw\n=======\ny\n>>>>>>> t\n"
    check("LM1.12 only_insertions: an empty base section is an insertion, a filled one is an edit",
          LM.only_insertions(ins) and not LM.only_insertions(edit))

    # ---- A526 (2026-12-05): the same id added on both sides in DIFFERENT places is no git conflict ----
    problems = getattr(LM, "ledger_problems", lambda _d: [])      # absent before A526: then nothing is noticed
    d = tempfile.mkdtemp(prefix="lm1_twice_")
    git(d, "init", "-q")
    filler = [("K%02d" % n, "kept %d" % n) for n in range(12)]
    write(d, {"docs/RETRACTED.json": ledger(*filler)})
    git(d, "add", "-A"); git(d, "commit", "-q", "-m", "base")
    git(d, "checkout", "-q", "-b", "theirs")
    write(d, {"docs/RETRACTED.json": ledger(*(filler + [("SAME", "what main says")]))})
    git(d, "commit", "-q", "-am", "theirs appends SAME at the end")
    git(d, "checkout", "-q", "main")
    write(d, {"docs/RETRACTED.json": ledger(*([("SAME", "what the live line says")] + filler))})
    git(d, "commit", "-q", "-am", "ours adds SAME at the top")
    rc, out = git(d, "merge", "--no-ff", "--no-edit", "theirs")
    check("LM1.15 git merges the two additions with NO conflict (so resolve never sees the file)",
          rc == 0 and not LM.unmerged(d), (rc, out[-200:]))
    bad = problems(d)
    check("LM1.16 the merged ledger is read anyway: SAME is listed twice and the copies differ",
          len(bad) == 1 and "SAME" in bad[0] and "DIFFER" in bad[0], bad)
    failed = LM.regenerate(d)
    check("LM1.17 regenerate refuses to build on it and says why", bool(failed) and "SAME" in str(failed[0]), failed)
    write(d, {"docs/RETRACTED.json": ledger(*(filler + [("SAME", "what main says")]))})
    check("LM1.18 with one copy the ledger has no problem (no false refusal)", problems(d) == [], problems(d))
    write(d, {"docs/RETRACTED.json": "{ not json"})
    check("LM1.19 a ledger that does not load is a problem too, not a crash",
          len(problems(d)) == 1 and "does not load" in problems(d)[0], problems(d))
    shutil.rmtree(d, ignore_errors=True)

    # ---- A595 (2026-12-24): docs/CORRECTIONS.md is hand-written outside its generated list ----
    COR = "docs/CORRECTIONS.md"
    para = "- **The count.** It was 70 cases, enumerated.\n  Seen by one person.\n"
    mended = "- **The count.** It was 63 cases, enumerated.\n  *Restated: seven were built by hand.*\n  Seen by one person.\n"
    # Two added entries that share five lines: git's own union takes the shared lines out once and splices the rest.
    shared = "\nThe original stays.\n\nRead by one person.\nNothing was sent.\nNo reader wrote.\n\n"
    note_o = "\n## What ours got wrong\n\nours first line\n" + shared + "ours last line\n"
    note_t = "\n## What theirs got wrong\n\ntheirs first line\n" + shared + "theirs last line\n"

    def corrections(rows, body=para, tail=""):
        return ("# Corrections\n\n" + body + "\n<!-- RETRACTIONS-INDEX:BEGIN -- generated -->\n\n"
                "## Every retraction in the ledger (%d)\n\n" % len(rows) + "".join("| `%s` |\n" % r for r in rows)
                + "\n<!-- RETRACTIONS-INDEX:END -->\n\n## How it is stopped\n\nA guard reads it.\n" + tail)

    def merged(ours, theirs, base=corrections(["T0"])):
        d = scenario({COR: base}, {COR: ours}, {COR: theirs})
        opened = COR in LM.unmerged(d)
        done, left = LM.resolve(d)
        text = open(os.path.join(d, COR), encoding="utf-8").read()
        still = LM.unmerged(d)
        shutil.rmtree(d, ignore_errors=True)
        return opened, left, still, text

    o, left, still, text = merged(corrections(["T0", "OURS"], mended), corrections(["T0", "THEIRS"]))
    check("LM1.30 the lists conflict and only OURS changed a hand-written line: that change is kept (PR 224's merge "
          "dropped it)", o and not left and not still and mended in text and "It was 70" not in text, (o, left, text))
    o, left, still, text = merged(corrections(["T0", "OURS"]), corrections(["T0", "THEIRS"], mended))
    check("LM1.31 ...and the same when only THEIRS changed one", o and not left and mended in text
          and "It was 70" not in text, (o, left, text))
    o, left, still, text = merged(corrections(["T0", "OURS"], tail=note_o), corrections(["T0", "THEIRS"], tail=note_t))
    check("LM1.32 both sides added an entry: both are kept, each whole, and the list appears once",
          o and not left and note_o in text and note_t in text and text.count("RETRACTIONS-INDEX:BEGIN") == 1
          and text.count("RETRACTIONS-INDEX:END") == 1 and "<<<<<<<" not in text, (o, left, text))
    o, left, still, text = merged(corrections(["T0", "OURS"], mended),
                                  corrections(["T0", "THEIRS"], para.replace("70 cases", "71 cases")))
    check("LM1.33 both sides changed the SAME entry: left for a person, named, and still conflicted in git",
          o and any(p.startswith(COR) for p in left) and still == [COR], (o, left, still))
    o, left, still, text = merged(corrections(["T0", "OURS"], mended), corrections(["T0", "THEIRS"], ""))
    check("LM1.34 one side changed an entry and the other deleted it: left for a person",
          o and still == [COR] and any(p.startswith(COR) for p in left), (o, left, still))
    o, left, still, text = merged(corrections(["T0", "OURS"]).replace("<!-- RETRACTIONS-INDEX:END -->\n", ""),
                                  corrections(["T0", "THEIRS"]))
    check("LM1.35 a side whose list has lost a marker: left for a person, no guess at where the list ends",
          o and still == [COR] and "one pair" in str(left), (o, left, still))

    d = scenario(base, {"docs/KNOWN_ISSUES.md": KI_BASE + note_o}, {"docs/KNOWN_ISSUES.md": KI_BASE + note_t})
    done, left = LM.resolve(d)
    ki = open(os.path.join(d, "docs/KNOWN_ISSUES.md"), encoding="utf-8").read()
    check("LM1.36 two KNOWN_ISSUES entries that share lines are each kept whole, never spliced",
          not left and ki == KI_BASE + note_o + note_t, (left, ki))
    shutil.rmtree(d, ignore_errors=True)

    d = scenario({COR: corrections(["T0"])}, {COR: corrections(["T0", "OURS"], mended)},
                 {COR: corrections(["T0", "THEIRS"], para.replace("70 cases", "71 cases"))})
    LM.resolve(d)
    failed = LM.regenerate(d)
    check("LM1.37 regenerate does not settle an open conflict by staging it: it refuses and names the file",
          COR in str(failed) and LM.unmerged(d) == [COR], (failed, LM.unmerged(d)))
    shutil.rmtree(d, ignore_errors=True)

    # ---- A626 (2026-12-26): JSON of another shape shows no tombstone twice, and that was "no problem" ----
    d = tempfile.mkdtemp(prefix="lm1_shape_")
    said = {}
    for text in ('[]', '{}', '{"retractions": {}}', '{"retractions": ["A"]}', '{"retractions": [{"claim": "no id"}]}', '{"retractions": []}', ledger(("A", "a"))):
        write(d, {"docs/RETRACTED.json": text})
        said[text] = any("no list of tombstones" in x for x in problems(d))
    check("LM1.43 a merged ledger that is no list of tombstones with ids is a problem, an empty one and a whole one are not",
          list(said.values()) == [True] * 5 + [False] * 2, said)
    shutil.rmtree(d, ignore_errors=True)

    # ---- A528 (2026-12-05): the same class in the second record type. One A-number heading two different entries,
    #      added in different places of docs/KNOWN_ISSUES.md, is no git conflict either. ----
    def record(*entries):
        return "# record\n\n" + "".join("### A%d. %s\n\nbody of %s\n\n---\n\n" % (n, t, t) for n, t in entries)
    kept = [(n, "kept %d" % n) for n in range(1, 13)]
    d = tempfile.mkdtemp(prefix="lm1_anum_")
    git(d, "init", "-q")
    write(d, {"docs/KNOWN_ISSUES.md": record(*kept)})
    git(d, "add", "-A"); git(d, "commit", "-q", "-m", "base")
    git(d, "checkout", "-q", "-b", "theirs")
    write(d, {"docs/KNOWN_ISSUES.md": record(*(kept + [(900, "what main did under this number")]))})
    git(d, "commit", "-q", "-am", "theirs appends A900 at the end")
    git(d, "checkout", "-q", "main")
    write(d, {"docs/KNOWN_ISSUES.md": record(*([(900, "what the live line did under this number")] + kept))})
    git(d, "commit", "-q", "-am", "ours adds A900 at the top")
    rc, out = git(d, "merge", "--no-ff", "--no-edit", "theirs")
    merged = open(os.path.join(d, "docs/KNOWN_ISSUES.md"), encoding="utf-8").read()
    check("LM1.21 git merges two different entries under one A-number with NO conflict",
          rc == 0 and not LM.unmerged(d) and merged.count("### A900.") == 2, (rc, out[-200:]))
    bad = problems(d)
    check("LM1.22 the merged record is read anyway: A900 heads more than one entry",
          len(bad) == 1 and "A900" in bad[0] and "KNOWN_ISSUES" in bad[0], bad)
    failed = LM.regenerate(d)
    check("LM1.23 regenerate refuses to build on it and names the number", bool(failed) and "A900" in str(failed[0]),
          failed)
    check("LM1.38 ...and it names BOTH entries, so a person can see which one to renumber",
          len(bad) == 1 and "what main did" in bad[0] and "what the live line did" in bad[0], bad)
    write(d, {"docs/KNOWN_ISSUES.md": record(*(kept + [(900, "one entry")]))})
    check("LM1.24 with one entry under the number there is no problem (no false refusal)", problems(d) == [],
          problems(d))
    write(d, {"docs/KNOWN_ISSUES.md": record(*(kept + [(222, "the earn program"), (222, "his cloud storage")]))})
    check("LM1.25 the three numbers doubled since 2026-09 are not refused: the same allowance AN1 makes",
          problems(d) == [], problems(d))
    shutil.rmtree(d, ignore_errors=True)

    # ---- A595 (2026-12-24): the shape of that night. Two worktrees each reached for A594 and appended it at the END.
    #      Git conflicts; resolve keeps both entries, as it should; the number is still one number for two things. ----
    two = {"docs/KNOWN_ISSUES.md": record(*kept)}
    d = scenario(two, {"docs/KNOWN_ISSUES.md": record(*(kept + [(594, "four suites wrote into the real store")]))},
                 {"docs/KNOWN_ISSUES.md": record(*(kept + [(594, "the phone line repeats itself")]))})
    opened = LM.unmerged(d)
    done, left = LM.resolve(d)
    bad = problems(d)
    check("LM1.39 two branches append the same new number: the merge brings both in and the check names both entries",
          opened == ["docs/KNOWN_ISSUES.md"] and not left and len(bad) == 1 and "A594" in bad[0]
          and "four suites wrote" in bad[0] and "the phone line repeats" in bad[0], (opened, left, bad))
    failed = LM.regenerate(d)
    check("LM1.40 ...and regenerate refuses, so no updater goes on", "A594" in str(failed), failed)
    shutil.rmtree(d, ignore_errors=True)
    d = scenario(two, {"docs/KNOWN_ISSUES.md": record(*(kept + [(594, "one entry, on both branches")]))},
                 {"docs/KNOWN_ISSUES.md": record(*(kept + [(594, "one entry, on both branches"), (595, "and another")]))})
    done, left = LM.resolve(d)
    text = open(os.path.join(d, "docs/KNOWN_ISSUES.md"), encoding="utf-8").read()
    check("LM1.41 the SAME entry carried on both branches is written once, and the other side's next entry is kept",
          not left and problems(d) == [] and text.count("body of one entry, on both branches") == 1
          and text.count("body of and another") == 1, (left, problems(d)))
    shutil.rmtree(d, ignore_errors=True)
    d = scenario(two, {"docs/KNOWN_ISSUES.md": record(*(kept + [(594, "one entry")]))},
                 {"docs/KNOWN_ISSUES.md": record(*(kept + [(594, "one entry")])).replace(
                     "body of one entry\n", "body of one entry\n\n*Dated note.* More was found.\n")})
    done, left = LM.resolve(d)
    text = open(os.path.join(d, "docs/KNOWN_ISSUES.md"), encoding="utf-8").read()
    check("LM1.42 the same entry with a note added on one side: both are kept and the check refuses, for a person",
          not left and "*Dated note.*" in text and text.count("### A594.") == 2 and "A594" in str(problems(d)),
          (left, problems(d)))
    shutil.rmtree(d, ignore_errors=True)

    # ---- 2026-12-05 (Codex): `resolve` where git cannot answer must not read as "nothing to resolve" ----
    d = tempfile.mkdtemp(prefix="lm1_norepo_")
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=os.path.dirname(d))      # never find a repository above it
    for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        env.pop(k, None)
    r = subprocess.run([sys.executable, os.path.join(HERE, "tools", "ledger_merge.py"), "resolve"], cwd=d, env=env,
                       capture_output=True, text=True)
    check("LM1.20 resolve outside any repository exits non-zero, says why, and does not crash (it exited 0)",
          r.returncode == 1 and "LEFT FOR A PERSON" in r.stdout and "Traceback" not in r.stderr,
          (r.returncode, r.stdout[-200:], r.stderr[-200:]))
    shutil.rmtree(d, ignore_errors=True)

    # 7. regenerate really rebuilds the manifest (2026-12-04, LM-REGEN-EXIT3-2026-12-04). A small real repo built from
    #    copies of the repo's own tools, so it runs where the runner runs (no .git of this checkout needed).
    d = tempfile.mkdtemp(prefix="lm1_regen_")
    try:
        for rel in ("verify_bundle.py", "tools/lookback_index.py", "tools/corrections_index.py",
                    "docs/RETRACTED.json", "docs/KNOWN_ISSUES.md", "docs/CORRECTIONS.md", "docs/LOOKBACK_INDEX.md"):
            os.makedirs(os.path.join(d, os.path.dirname(rel)), exist_ok=True)
            shutil.copyfile(os.path.join(HERE, rel), os.path.join(d, rel))
        git(d, "init", "-q")
        run = lambda *a: subprocess.run([sys.executable] + list(a), cwd=d, capture_output=True, text=True)  # noqa: E731
        run("tools/lookback_index.py", "--write"); run("tools/corrections_index.py", "--write")
        run("verify_bundle.py", "--write")
        git(d, "add", "-A"); git(d, "commit", "-q", "-m", "base")
        p = os.path.join(d, "docs", "RETRACTED.json")
        led = json.load(open(p, encoding="utf-8"))
        led["retractions"].append({"id": "LM1-PROBE-TOMBSTONE", "date": "2026-12-04", "by": "LM1", "claim": "c",
                                   "verbatim": ["lm1 probe wording"], "patterns": ["lm1 probe wording"],
                                   "refuted_by": "r", "truth": "t",
                                   "allow": ["docs/RETRACTED.json", "docs/CORRECTIONS.md", "docs/LOOKBACK_INDEX.md"]})
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(led, indent=1, ensure_ascii=False) + "\n")
        git(d, "commit", "-q", "-am", "a tombstone arrives")
        failed = LM.regenerate(d)
        v = run("verify_bundle.py")
        check("LM1.13 after a tombstone arrives, regenerate rebuilds the indexes AND the manifest (verify_bundle clean)",
              not failed and v.returncode == 0, (failed, v.stdout.strip().splitlines()[-1:]))
        git(d, "add", "-A"); git(d, "commit", "-q", "-m", "regenerated")
        # A528, the third record type: manifest pins. The manifest is REBUILT after a merge, never unioned, so two
        # pins for one file (a wrong one added beside the right one) cannot outlive regenerate.
        man = os.path.join(d, "MANIFEST.sha256")
        with open(man, "a", encoding="utf-8", newline="\n") as fh:
            fh.write("0" * 64 + "  verify_bundle.py\n")
        git(d, "commit", "-q", "-am", "a merge leaves a second, different pin for one file")
        failed = LM.regenerate(d)
        pins = [ln.split("  ", 1)[1].strip() for ln in open(man, encoding="utf-8") if "  " in ln and not ln.startswith("#")]
        v = run("verify_bundle.py")
        check("LM1.26 same file pinned twice with different hashes: regenerate rebuilds one pin per file",
              not failed and len(pins) == len(set(pins)) and pins.count("verify_bundle.py") == 1 and v.returncode == 0,
              (failed, pins.count("verify_bundle.py"), v.stdout.strip().splitlines()[-1:]))
        git(d, "add", "-A"); git(d, "commit", "-q", "-m", "regenerated again")
        with open(os.path.join(d, "verify_bundle.py"), "a", encoding="utf-8") as fh:
            fh.write("\n# an uncommitted edit to a hashed file\n")
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(dict(led, what=led.get("what", "") + " (changed)"), indent=1, ensure_ascii=False) + "\n")
        failed = LM.regenerate(d)
        check("LM1.14 ...and with another hashed file uncommitted, verify_bundle's exit 3 ('left alone') is reported as a "
              "FAILURE, never as success", any("exit 3" in f for f in failed), failed)
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print("\nLM1: %d/%d passed" % (sum(R), len(R)))
    return 0 if all(R) else 1


if __name__ == "__main__":
    sys.exit(main())

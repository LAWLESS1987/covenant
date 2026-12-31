#!/usr/bin/env python3
"""tools/stage_check.py -- every test file being committed is run where the runner runs it, at commit time.

WHY. "Run it in the staged copy" has been step 4 of adding a test since 2026-09-10 (the staged copy has
no .git, no databases, no keys). It was a note, and notes are forgotten: on 2026-10-03 E12r was checked
only in the working tree, with .git present, and CI went red on the next two pushes (9a1ff52, bb227ca).
Rule 10: a forgotten step gets a guard where it is forgotten. The pre-commit hook calls this.

WHAT IT DOES. For each test_*.py added or changed in the commit: stage the tree exactly as
covenant_one does (covenant_one.stage, then clean_dbs), run the suite there, and print one line per
suite. A failure is said loudly. It NEVER blocks the commit -- the hook's first rule.

WHAT IT DOES NOT SEE, said plainly: the runner's ENVIRONMENT (CI exports variables the working
machine does not), and a fresh clone's lack of hooks and local config. Those are still the full
`python covenant_one.py --ci` on a fresh clone; this catches the .git-less directory, which is the
case that recurred.
[Superseded in part by A338, 2026-10-12: the wiring covenant_one itself gives a suite is now seen --
see THE RUNNER'S WIRING below. CI's own exports and a fresh clone are still not.]

THE RUNNER'S WIRING (A338, 2026-10-12). A suite ran here under the hook's environment, while
covenant_one runs a staged suite under its mock judge (COVENANT_JUDGE_PROVIDERS=mock,
COVENANT_INSECURE_MOCK_JUDGE=1). So A327's OE1 passed at commit and failed OE1.11 in the 2026-10-12
sweep (A335), as RG1 had in A223. Now each suite runs under covenant_one's own definition, imported
and never copied: a staged suite under staged_env, an IN_PLACE one under in_place_env (A268), each
without GIT_* (suite_env, A255). Output is read as UTF-8, because staged_env sets PYTHONIOENCODING. What
is still different from the sweep, said plainly: a variable the sweep's caller carries and the hook's
caller does not (staged_env passes the rest of the caller's environment through, as the sweep does);
the timeout (300 s here, each suite's registered one in the sweep); and clean_dbs, once per commit
here, before every suite in the sweep.

PUBLISHED MARKDOWN (A266, 2026-10-06). A commit can turn CI red without carrying a test file:
2f6b184 changed only docs/SENTINEL_WITNESS.md (and a tool), no suite ran at commit time, and both
CI runners failed C4.2 -- the document named a private file and stated account facts without
saying a reader cannot check them. Fixed in b502ba5, after the push. So when a published .md is
staged (any .md not under ops/, private/ or .claude/, deleted and renamed ones included), the
suites that READ published Markdown run too, in the same staged copy. They are found by what
their code does, never by a list (CLAUDE.md rule 2), among the suites the runner registers:
  A. the suite walks the tree (os.walk, os.listdir, rglob, a ** glob, git ls-files) AND filters
     on .md (endswith(".md"), an extension set holding ".md", a "*.md" glob) -- it reads every
     published document;
  B. a string in the suite's code (docstrings excluded) is the staged document's path or file
     name -- it reads that document by name (G1 and G2 read README.md and docs/CONSTITUTION.md
     this way, and walk nothing).
Parsed with ast, not grepped: ".md" in a docstring, or in a fixture name built with +, is not a
filter. What the rule CANNOT see, said plainly: a suite that hands the reading to a module (OS1
reads through tools/opsec_scan.py; the rule reads the suite's own code only); a path built at run
time or read from data; Markdown under ops/, which R1 and A92 do read, so a retracted wording that
comes back through ops/*.md is still caught only by CI; and a .md outside the directories
covenant_one stages (mobile/, phone/ ...), which no staged suite sees here or in CI. Rule B
over-selects -- a fixture named README.md selects its suite -- which costs seconds, never a miss.

TREE WALKERS, ANY EXTENSION (A323, 2026-10-10). A266's shape again, through code and ledgers rather than
Markdown: 63c6747 (A322) added tools/discourse_seat_eval.py and two tracked .jsonl files, carried no
suite that reads them, and both CI runners failed -- A284 FC10 (a tetsu_work.ask caller nobody declared)
and A255 C1 (a tracked .jsonl in neither OUTPUTS nor INPUT_LEDGERS). A266 had fixed its instance's
class for one extension. So rule A is now asked for the extension of EVERY path the commit touches
(added, changed, deleted or renamed -- a deleted file leaves a registry's declaration stale): the
registered suites that walk the tree AND filter on that extension run too. Measured that day over the
runner's 200 suites: 9 walk for .py (about 70 s with A255, R1 alone 42 s, and R1 already runs for most
commits through docs/KNOWN_ISSUES.md), 2 walk for .jsonl. The same blind spots as rule A, said plainly:
a suite that hands its walk or its filter to a module, and a filter built at run time.

HANDED ON, AND NOT COUNTED (A622, 2026-12-25). A save passed here and the push was refused an hour later, for two
reasons that this never looked at. test_subprocess_encoding_ratchet.py reads every tracked .py, but the list is made in
tools/subprocess_encoding_audit.py (`git ls-files -- *.py`): a suite that imports a module of tools/ which asks git for
all files of one kind now runs for that kind. Following every walk through a module would add seven suites to each save
that touches .py, one of them minutes long; this adds one, of seconds. And a new suite ended well with a last line that
covenant_one's TALLY does not know, which the sweep calls NO RESULT and CI red: that is said here now, by the same TALLY.

    python tools/stage_check.py                 # the staged (index) test files and documents
    python tools/stage_check.py test_x.py       # named files; one that is no suite only chooses which readers run (A629)
    python tools/stage_check.py docs/X.md       # the suites that read a named document
"""
import ast
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

#: Markdown under these directories (at any depth) does not trigger the document suites: ops/
#: holds the running system's records (C4 skips it too), private/ is never published, and .claude/
#: is the assistant's. The scope is his call (rule 5), named in the A266 request.
DOC_SKIP = {"ops", "private", ".claude"}

#: A suite that cannot run on this machine says so and exits 2 (test_c2_watchdog_live.py while the nodes hold its
#: ports, test_a592_sealed_judge.py on a Python without HPKE). This printed that as "FAIL ... CI will be red". Of 57 kept
#: commit outputs of 2026-12-23 and 12-24, 36 carried the warning; in 30 of them those two were the only suites named,
#: and in 6 another suite stood beside them, in the same words. Not run is not a pass, so it is said, in its own words, and
#: the warning is kept for a suite that ran and failed, and for one that says that the code it tests did not import or did
#: not start (test_cx1_app_csrf.py, in the same words and with the same exit code): that is no fault of this machine.
COULD_NOT_RUN = re.compile(r"\b(NOT RUN|NO RESULT)\b(?!.*\b(did not import|could not start)\b)")


def staged_tests(run=None):
    run = run or (lambda: subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=AM"],
                                         cwd=HERE, capture_output=True, text=True).stdout)
    return [p for p in run().split() if os.path.basename(p).startswith("test_") and p.endswith(".py") and "/" not in p]


def staged_docs(run=None):
    """Published .md paths in the commit, whatever their status: a deleted or renamed document breaks
    a suite that reads it by name as surely as an edited one (--no-renames lists both sides)."""
    run = run or (lambda: subprocess.run(["git", "diff", "--cached", "--name-only", "--no-renames", "-z"],
                                         cwd=HERE, capture_output=True, text=True).stdout)
    return [p for p in run().split("\0") if p.endswith(".md") and not set(p.split("/")[:-1]) & DOC_SKIP]


def runner_suites():
    """The test suites covenant_one runs (SUITES and IN_PLACE) that are on disk here -- CI's population,
    which needs no .git. Tracked suites the runner does not register are never run by CI."""
    try:
        import covenant_one as C1
        names = [n for n, _, _ in C1.SUITES] + [n for n, _, _ in C1.IN_PLACE]
    except Exception:                                            # noqa: BLE001
        return []
    return [n for n in dict.fromkeys(names) if n.startswith("test_") and os.path.isfile(os.path.join(HERE, n))]


def off_names():
    """Suites covenant_one names as switched off (DELIBERATELY_OFF): no sweep runs them, here or in CI."""
    try:
        import covenant_one as C1
        return set(C1.DELIBERATELY_OFF)
    except Exception:                                            # noqa: BLE001
        return set()


def _prose(tree):
    """ids of string constants that are statements -- docstrings -- which describe, never read."""
    return {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)}


def _const(n, prose=()):
    return n.value if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in prose else None


def _walks_tree(tree):
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            f = n.func
            name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
            owner = f.value.id if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else ""
            if name in ("walk", "listdir", "scandir") and owner in ("os", ""):      # not ast.walk
                return True
            if name == "rglob":
                return True
            if name in ("glob", "iglob") and any("**" in (_const(a) or "") for a in n.args):
                return True
        if isinstance(n, (ast.List, ast.Tuple)) and any(_const(e) == "ls-files" for e in n.elts):
            return True
    return False


def _filters_ext(tree, prose, ext):
    for n in ast.walk(tree):
        if isinstance(n, (ast.Set, ast.Tuple, ast.List)) and any(_const(e) == ext for e in n.elts):
            return True
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "endswith"
                and any(_const(a) == ext for a in n.args)):
            return True
        if isinstance(n, ast.Compare) and any(_const(c) == ext for c in [n.left] + n.comparators):
            return True
        if (_const(n, prose) or "").endswith("*" + ext):
            return True
    return False


def _asks_git_for(tree):
    """The kinds of file a module lists with git: {".py"} for ["git", "ls-files", "-z", "--", "*.py"]."""
    said = [[_const(e) or "" for e in n.elts] for n in ast.walk(tree) if isinstance(n, (ast.List, ast.Tuple))]
    return {s[1:].lower() for row in said if "ls-files" in row for s in row if s.startswith("*.")}


def _imports(tree):
    """The last name of everything imported: x for `import x`, `import tools.x`, `from tools import x`, `from tools.x import f`."""
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out |= {a.name.rsplit(".", 1)[-1] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            out |= {a.name for a in n.names} if n.module == "tools" else {(n.module or "").rsplit(".", 1)[-1]}
    return out


def _filters_md(tree, prose):
    return _filters_ext(tree, prose, ".md")


def staged_paths(run=None):
    """Every path in the commit, whatever its status (A323): added, changed, deleted, and both sides of a
    rename (--no-renames)."""
    run = run or (lambda: subprocess.run(["git", "diff", "--cached", "--name-only", "--no-renames", "-z"],
                                         cwd=HERE, capture_output=True, text=True).stdout)
    return [p for p in run().split("\0") if p]


def walker_readers(exts, population=None, read=None):
    """{suite: why} -- the registered suites whose CODE walks the tree and filters on one of these extensions
    (A323: rule A for any extension), or that import a module of tools/ which lists all tracked files of one (A622).
    Unreadable or unparseable suites are skipped: they fail their own run."""
    read = read or (lambda t: open(os.path.join(HERE, t), encoding="utf-8").read())
    out, listed = {}, {}

    def lists(module):
        if module not in listed:
            try:
                listed[module] = _asks_git_for(ast.parse(read("tools/%s.py" % module)))
            except (OSError, SyntaxError, ValueError, KeyError):      # not a module of tools/
                listed[module] = set()
        return listed[module]

    for t in (runner_suites() if population is None else population):
        try:
            tree = ast.parse(read(t))
        except (OSError, SyntaxError, ValueError, UnicodeDecodeError):
            continue
        prose = _prose(tree)
        hit = [e for e in exts if _filters_ext(tree, prose, e)] if _walks_tree(tree) else []
        hit = hit or [e for e in exts if any(e in lists(m) for m in sorted(_imports(tree)))]
        if hit:
            out[t] = "walks the tree for " + ", ".join(hit)
    return out


def doc_readers(docs, population=None, read=None):
    """{suite: why} -- the registered suites whose CODE reads the given published Markdown (rules A and
    B in the module docstring). An unreadable or unparseable suite is skipped: it fails its own run."""
    read = read or (lambda t: open(os.path.join(HERE, t), encoding="utf-8").read())
    out = {}
    for t in (runner_suites() if population is None else population):
        try:
            tree = ast.parse(read(t))
        except (OSError, SyntaxError, ValueError, UnicodeDecodeError):
            continue
        prose = _prose(tree)
        if _walks_tree(tree) and _filters_md(tree, prose):
            out[t] = "reads every published .md"
            continue
        strs = {s for s in (_const(n, prose) for n in ast.walk(tree)) if s}
        named = [d for d in docs if any(s == d or s == d.rsplit("/", 1)[-1] or s.endswith("/" + d.rsplit("/", 1)[-1])
                                        for s in strs)]
        if named:
            out[t] = "names " + ", ".join(named)
    return out


def selection(tests, docs, readers=None, say=print, paths=(), walkers=None):
    """The suites this commit runs: its own test files, then (A266) the suites that read its published
    Markdown, then (A323) the suites that walk the tree for the extension of any path it touches, each once."""
    names = list(tests)
    if docs:
        found = (readers or doc_readers)(docs)
        shown = ", ".join(docs[:4]) + (" and %d more" % (len(docs) - 4) if len(docs) > 4 else "")
        if found:
            say("stage-check: published markdown in this commit (%s) -- also running the %d suite(s) that read it: %s"
                % (shown, len(found), "; ".join("%s (%s)" % (t, why) for t, why in sorted(found.items()))))
        else:
            say("stage-check: published markdown in this commit (%s), and NO registered suite was found that "
                "reads it -- nothing checked it here" % shown)
        names += [t for t in sorted(found) if t not in names]
    exts = sorted({os.path.splitext(p)[1].lower() for p in paths} - {"", ".md"})    # .md: rule A above
    if exts:
        found = {t: why for t, why in (walkers or walker_readers)(exts).items() if t not in names}
        if found:
            say("stage-check: this commit touches %s files -- also running the %d suite(s) that walk the tree "
                "for them: %s" % (", ".join(exts), len(found), "; ".join(sorted(found))))
        names += sorted(found)
    return names


def suite_env(base=None):
    """The environment a suite runs under: the hook's, WITHOUT git's repository-pinning variables.

    A255, 2026-10-04. Git exports GIT_DIR, GIT_INDEX_FILE ... to the hook, and this passed them to
    every suite. "Where the runner runs it" was then false for any suite that calls git: in the
    .git-less staged copy, `git ls-files` answered about the repository being committed, and a
    suite's scratch `git init` re-initialized that repository's linked-worktree gitdir -- the
    shared config read core.bare = true and the main working tree stopped working. The runner
    (covenant_one) never has those variables; now neither does a suite run from here.

    2026-12-25: `git commit` also hands the hook the author of the commit being made. That name beats the one a suite
    gives its own scratch commits, so RC1 was red at every commit that ran it and green everywhere else."""
    try:
        import verify_bundle as VB
        return {k: v for k, v in VB.repo_env(base).items() if not k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
    except Exception:                                            # noqa: BLE001 -- stricter fallback
        return {k: v for k, v in (os.environ if base is None else base).items() if not k.startswith("GIT_")}


def why_red(p, last, most=3):
    """What a red suite says about it, for the hook's report: its first lines with FAIL, or the last line of a crash.
    "FO1: 55/56 passed" alone sent a reader looking for hours (2026-12-25)."""
    hits = [" ".join(x.split())[:300] for x in (p.stdout or "").splitlines() if "FAIL" in x and x.strip() != last.strip()]
    if not hits:
        return [" ".join(x.split())[:300] for x in (getattr(p, "stderr", "") or "").strip().splitlines()[-1:]]
    return hits[:most] + (["and %d more" % (len(hits) - most)] if len(hits) > most else [])


def run_env(in_place, base=None):
    """The environment a suite runs with here (A338): covenant_one's own definition, imported, never
    copied -- in_place_env for an IN_PLACE suite (the deployed gate's wiring removed, A268), staged_env
    for a staged one (the sweep's mock judge, and from A350 a notify config that does not exist, so no
    staged suite here reaches his inbox; SC6) -- on top of suite_env (no GIT_*, A255)."""
    import covenant_one as C1
    return (C1.in_place_env if in_place else C1.staged_env)(suite_env(base))


def in_place_names():
    """Suites covenant_one runs IN THE FOLDER (IN_PLACE), never in the staged copy."""
    try:
        import covenant_one as C1
        return {n for n, _, _ in C1.IN_PLACE}
    except Exception:                                            # noqa: BLE001
        return set()


def _run_suite(t, where, timeout):
    from covenant_scratch import suite_scratch
    with suite_scratch(run_env(where == HERE)) as env:           # A610: its temp folders go with it
        return subprocess.run([sys.executable, t], cwd=where, capture_output=True, encoding="utf-8",
                              errors="replace", timeout=timeout, env=env)


def check(tests, stage=None, clean=None, run=None, say=print, timeout=300):
    """{test: (ok, last_line)}. Never raises."""
    out, idle = {}, []
    if not tests:
        return out
    work = None
    try:
        import covenant_one as C1
        work = (stage or C1.stage)(lambda m: None)
        (clean or C1.clean_dbs)(work)
        in_place = in_place_names()
        for t in tests:
            # A255: an IN_PLACE suite measures THE FOLDER (git, the manifest, the hook), so the
            # runner runs it there; staging it produced a false "CI will be red".
            where, why = HERE if t in in_place else work, []
            try:
                # A338: the runner's own wiring for where the suite runs, and its output read as UTF-8.
                p = (run or (lambda t, w: _run_suite(t, w, timeout)))(t, where)
                last = ((p.stdout or "").strip().splitlines() or [""])[-1][:160]
                out[t] = (p.returncode == 0, last)
                if p.returncode == 2 and COULD_NOT_RUN.search(last):
                    idle.append(t)
                elif p.returncode:
                    why = why_red(p, last)
                elif where != HERE and t not in C1.INFORMATIONAL and not C1.TALLY.search(p.stdout or ""):
                    out[t] = (False, last)
                    why = ["it ended well, but the runner finds no line it can count (like \"5/5 passed\"): NO RESULT there, "
                           "and that is red"]
            except Exception as e:                               # noqa: BLE001
                out[t] = (False, "did not run: %s" % type(e).__name__)
            ok, last = out[t]
            say("stage-check: %s %s%s -- %s" % ("ok  " if ok else "not run" if t in idle else "FAIL", t,
                                               " (in place, as the runner runs it)" if where == HERE else "",
                                               last))
            for line in why:
                say("stage-check:      " + line)
        if idle:
            say("stage-check: %d suite(s) could not run on this machine: %s. Nothing was measured for them here, which is "
                "not a pass." % (len(idle), ", ".join(idle)))
            off = [t for t in idle if t in off_names()]
            if off:
                say("stage-check: and no runner runs %s, CI included: run it by hand, the way covenant_one.py "
                    "DELIBERATELY_OFF says." % ", ".join(off))
        if any(not ok for t, (ok, _) in out.items() if t not in idle):
            say("stage-check: a suite FAILS where the runner runs it (no .git, no databases). CI will be red "
                "on this push unless it is fixed. The commit is NOT blocked.")
    except Exception as e:                                       # noqa: BLE001
        say("stage-check: could not stage (%s: %s) -- nothing was checked" % (type(e).__name__, str(e)[:120]))
    finally:
        if work and os.path.isdir(work) and stage is None:
            shutil.rmtree(work, ignore_errors=True)
    return out


def for_commit(tests_run=None, docs_run=None, readers=None, say=print, paths_run=None, walkers=None, **kw):
    """The hook's whole path: what the commit stages, selected, then run where the runner runs it."""
    return check(selection(staged_tests(tests_run), staged_docs(docs_run), readers, say,
                           staged_paths(paths_run), walkers), say=say, **kw)


def by_hand(args, say=print, registered=None, readers=None, walkers=None, **kw):
    """The path for files that are named by hand. Only suites are run: what a commit would run, and what the runner has a row
    for. The other names choose which readers run, as they do in a commit. Until A629 every name was run as a suite, so
    naming the changed files of a commit started covenant_one.py itself, the whole sweep, beside the live nodes."""
    if registered is None:
        try:
            import covenant_one as C1
            registered = {n for n, _, _ in list(C1.SUITES) + list(C1.IN_PLACE)}
        except Exception:                                        # noqa: BLE001
            registered = set()
    tests = set(staged_tests(lambda: "\n".join(args))) | set(registered)
    docs = [a for a in args if a.endswith(".md")]
    rest = [a for a in args if a not in tests and a not in docs]
    if rest:
        say("stage-check: no suite, so not run; only what reads files of this kind is: %s" % ", ".join(rest))
    return check(selection([a for a in args if a in tests], docs, readers, say, args, walkers), say=say, **kw)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args:
        by_hand(args)
    else:
        for_commit()
    sys.exit(0)

#!/usr/bin/env python3
"""
test_aw2_autonomy_week.py -- AW2. tools/autonomy_week.py counts what it says it counts, driven both ways on ledgers
made in a temp folder: a repair that held against one that did not, an update kept out against one that had nothing to
bring, a hand that was needed against one that was only quicker, and a ledger that cannot be read against a zero.
Never touches the real ledgers.
"""
import json
import os
import subprocess
import sys
import tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import autonomy_week as W      # noqa: E402

_results = []
MON = 1797829200.0             # 2026-12-21 00:00 -0500, a Monday


def check(label, cond, detail=""):
    _results.append(bool(cond))
    print(f"{'ok   ' if cond else 'FAIL '} {label}{('  -- ' + detail) if detail and not cond else ''}")


def row(detector, hours, outcome):
    return {"t": "2026-12-%02dT%02d:00:00-0500" % (21 + hours // 24, hours % 24), "at": MON + hours * 3600,
            "detector": detector, "outcome": outcome}


def run(t, decision, applied=None):
    return dict({"t": t, "decision": decision}, **({} if applied is None else {"applied": applied}))


def git(repo, *a, when=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}     # a hook's GIT_DIR outranks -C (A255)
    env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    env.update({"GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when} if when else {})
    p = subprocess.run(["git", "-C", repo] + list(a), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=env, timeout=60)
    if p.returncode:
        raise RuntimeError("git %s: %s" % (a[0], p.stderr))
    return p.stdout.strip()


def main():
    wk = "2026-12-21"
    # ---- tries: graded repairs only, and not the pair our own drill takes down ----
    f = W.tries([row("a", 1, "held"), row("a", 2, "fixed"), row("a", 3, "did not fix"), row("b", 4, "fixed"),
                 row("b", 5, "started"), row("redundancy_degraded", 6, "fixed")])
    check("AW2 a repair counts when it was graded; waiting, starting and the spare pair do not",
          (f[wk, "tried"], f[wk, "worked"]) == (3, 2), str(dict(f)))

    # ---- mornings: only a scheduled run that had something and did not bring it ----
    runs = [run("2026-12-21T05:00:03-0500", "NONE"), run("2026-12-22T05:07:35-0500", "GO", True),
            run("2026-12-23T05:00:03-0500", "NO-GO"), run("2026-12-23T13:00:00-0500", "NO-GO"),
            run("2026-12-24T05:08:45-0500", "GO", False), run("2026-12-25T05:01:00-0500", "GO", False)]
    check("AW2 a morning with nothing to bring, or that brought it, is not kept out; a stop and two failures are",
          W.mornings(runs)[wk, "kept"] == 3, str(W.mornings(runs)))

    # ---- joins: needed is the first hand after a stop, once ----
    sha = "0123456789" * 4
    j = W.joins([("2026-12-24T05:09:00-0500", "Merge commit '%s' into live" % sha),
                 ("2026-12-21T12:00:00-0500", "Live: main into the live line"),
                 ("2026-12-23T14:00:00-0500", "Live: main into the live line"),
                 ("2026-12-23T18:00:00-0500", "Live: main into the live line")], runs)
    check("AW2 the updater's own merge is told from a hand's", (j[wk, "self"], j[wk, "hand"]) == (1, 3), str(dict(j)))
    check("AW2 of three by hand, only the first after a stop was needed", j[wk, "needed"] == 1, str(dict(j)))

    a = W.alone({"2026-12-21", "2026-12-23"}, ["2026-12-14", wk], "2026-12-24")
    check("AW2 a day nobody touched is a day alone; days to come are not",
          (a["2026-12-14", "alone"], a[wk, "alone"]) == (7, 2), str(dict(a)))

    # ---- rounds and node readings ----
    check("AW2 a finished round counts, a paused one does not", W.rounds(
        ["2026-12-21T05:00:00-0500 free: round done -- learned 1", "2026-12-21T08:00:00-0500 free: paused by x",
         "isolated 2026-12-21: x"])[wk, "rounds"] == 1)
    a = ["## 2026-12-21T06:00:00Z  overall PASS", "nodes     PASS  3/3 up, height 1", "",
         "## 2026-12-21T07:00:00Z  overall FAIL", "nodes     FAIL  ['B'] unreachable; 2/3 up, height 1"]
    n = W.nodes([a, a[:2]])
    check("AW2 a reading kept in two copies is one reading; two of three nodes is not up",
          (n[wk, "read"], n[wk, "up"]) == (2, 1), str(dict(n)))

    # ---- the guard's log: a node that does not answer, a machine that sleeps, a watchdog that is late ----
    ok = "2026-12-22T0%sZ ok: last line %ds old, under the 180s death threshold | nodes up [%s]"
    late = "2026-12-22T0%sZ REPORT-ONLY: gap %ds but the recorded watchdog PID is alive -- a wedged process"
    every = "5000, 5020, 5060"
    g = W.guard([ok % ("1:00:00", 30, every), "2026-12-22T01:02:00Z NODES DOWN [5000] (up [5020, 5060]) -- x",
                 ok % ("1:02:00", 30, "5020, 5060"), ok % ("1:06:00", 30, every), ok % ("1:08:00", 30, "5020, 5060"),
                 ok % ("3:00:00", 30, every), "2026-12-22T03:02:00Z NODES DOWN [5000, 5020, 5060] (up none) -- x",
                 ok % ("3:04:00", 30, every)])
    check("AW2 a node that does not answer, or none, counts until the next pass; hours without a pass do not",
          (g[wk, "down"], g[wk, "silent"]) == (6, 0), str(dict(g)))
    g = W.guard([ok % ("1:00:00", 30, every), late % ("1:09:30", 600), late % ("1:12:00", 750), late % ("1:14:00", 870),
                 ok % ("1:16:00", 20, every), late % ("2:00:00", 601), late % ("2:30:00", 600),
                 "2026-12-22T03:00:00Z REVIVED the watchdog (pid 1): gap 900s, no live watchdog PID"])
    check("AW2 one silence is one, however often it is seen; ten minutes are not over ten; a dead one is not silent",
          g[wk, "silent"] == 2, str(dict(g)))

    # ---- the table, on a repository of its own ----
    with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, GIT_DIR=os.path.join(tmp, "a hook's own")):
        repo = os.path.join(tmp, "r")
        os.makedirs(os.path.join(repo, "ops"))
        git(repo, "init", "-q", "-b", "live")
        git(repo, "commit", "-q", "--allow-empty", "-m", "start", when="2026-12-14T00:01:00")
        base = git(repo, "rev-parse", "HEAD")

        def side(name, start, msg):
            git(repo, "checkout", "-q", "-b", name, start)
            git(repo, "commit", "-q", "--allow-empty", "-m", msg)
            git(repo, "checkout", "-q", "live")
            return git(repo, "rev-parse", name)

        one = side("m1", base, "main moved")
        git(repo, "update-ref", "refs/remotes/origin/main", one)
        git(repo, "merge", "-q", "--no-ff", "-m", "Live: main into the live line", one)
        side("private", base, "nothing of main")
        git(repo, "merge", "-q", "--no-ff", "-m", "a branch of our own", "private")
        two = side("m2", one, "main moved again")
        git(repo, "update-ref", "refs/remotes/origin/main", two)
        git(repo, "checkout", "-q", "-b", "line")                       # the updater's merge, joined later by a hand
        git(repo, "merge", "-q", "--no-ff", "-m", "Merge commit '%s' into live" % two, two)
        git(repo, "checkout", "-q", "live")
        git(repo, "commit", "-q", "--allow-empty", "-m", "a hand's own work")
        git(repo, "merge", "-q", "--no-ff", "-m", "a branch of ours that holds the updater's merge", "line")
        got = sorted(s for _, s in W.history(repo, "2000-01-01")[0])
        check("AW2 merges that bring main in, the updater's too when a hand joined it later; not a branch of our own",
              len(got) == 3 and got[0].startswith("Live: main") and got[1].startswith("Merge commit '")
              and got[2].startswith("a branch of ours that holds"), str(got))
        git(repo, "commit", "-q", "--allow-empty", "-m", "covenant-adopt: generated files rebuilt",
            when="2050-01-03T05:05:00")
        days = W.history(repo, "2026-12-14")[1]
        check("AW2 the first day counts from midnight, not from the present hour", "2026-12-14" in days, str(days))
        check("AW2 the updater's own commit is no hand", days and "2050-01-03" not in days, str(days))

        os.makedirs(os.path.join(repo, "logs"))
        for name, t in (("guard.log.1", "1:00:00"), ("guard.log", "1:03:00")):
            with open(os.path.join(repo, "logs", name), "w", encoding="utf-8") as fh:
                fh.write(ok % (t, 30, every if name == "guard.log" else "5020, 5060") + "\n")
        check("AW2 the guard's log is read across its older part", W.table(repo, 1, today="2026-12-25")[0]["down"] == 3)
        for name in ("guard.log.1", "guard.log"):
            os.remove(os.path.join(repo, "logs", name))
        with open(os.path.join(repo, "ops", "highway.jsonl"), "w", encoding="utf-8") as fh:
            fh.write(json.dumps(row("a", 1, "did not fix")) + "\nnot json\n")
        before = sorted(os.listdir(os.path.join(repo, "ops")))
        r = W.table(repo, 1, today="2026-12-25")[0]
        check("AW2 a ledger that is not there reads as unknown, never as zero",
              (r["kept"], r["rounds"], r["up"], r["down"], r["tried"], r["worked"]) == (None,) * 4 + (1, 0), str(r))
        check("AW2 it writes nothing", sorted(os.listdir(os.path.join(repo, "ops"))) == before)
        r = W.table(os.path.join(tmp, "none"), 2, today="2026-12-25")
        check("AW2 no repository at all: unknown everywhere, one line a week",
              [x["week"] for x in r] == ["2026-12-14", wk] and all(r[1][c] is None for c in W.COLS), str(r))
        check("AW2 the GIT_DIR a hook leaves behind leads neither the tool nor this suite to its repository",
              os.listdir(tmp) == ["r"], str(os.listdir(tmp)))

    passed, total = sum(_results), len(_results)
    print(f"\nAW2: {passed}/{total} checks passed")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())

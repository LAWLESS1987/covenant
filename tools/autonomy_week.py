#!/usr/bin/env python3
"""tools/autonomy_week.py -- does the running system need a hand less often? One line a week, from its own ledgers.

WHY. Counted once, on 2026-12-24, it took five ledgers and throw-away scripts. Two answers compare only if both were
counted the same way.

WHAT IT COUNTS, by week from Monday; the last line is the week still running. "?": the source could not be read.
  tried        ops/highway.jsonl. Repairs it tried by itself and graded, and those that held. The spare pair is left
  worked       out (redundancy_degraded): until A609 our own drill took it down in every sweep, the repair put it back.
  kept         ops/covenant_adopt.jsonl. Scheduled 5 AM runs that had something to bring and did not (stopped by a
               check, switched off, or failed). Its own "applied" is not counted as a success: on 2026-12-13 it said so
               when a hand had brought everything in eight minutes before.
  self, hand   git. Merges that brought commits of main into this branch: made by the updater (git's own message with
  needed       a full commit id), or by hand. needed: the first by hand after an updater run that kept something out.
  alone        git. Days of the week on which nobody but the updater changed this branch.
  rounds       logs/ambassador.log. Forum rounds that ended (8 a day are planned).
  up, read     ops/SELF_EVAL.md and its older copies. Hourly readings with every node up, and all that name the nodes.
  down         logs/guard.log and its numbered older parts. Minutes in which a node did not answer the guard, which asks
  silent       every other minute (busy counts as down). silent: how often the watchdog, alive, wrote nothing for over
               ten minutes.

WHAT IT CANNOT SEE. A hand that leaves no commit: a service started, a disk cleared, a file put back. The conditions
that have no repair at all: highway.jsonl holds no row about them. What a repair was worth: most conditions come back
within a day. A quiet week in which nobody worked looks like a good one.
WHAT WAS TRIED AND LEFT OUT. The share of faults that ended by its own repair. It rises from 69 to 83 percent between
September and December 2026 when rows less than 6 hours apart are one fault, and stands still at 91 and 90 when it is 24
hours. A number that turns on the choice of a pause is not told as a trend.

    python tools/autonomy_week.py            # the table, 16 weeks
    python tools/autonomy_week.py --weeks 4 --json
Reads only; it writes nothing. LICENCE: public domain.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import glob
import json
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLS = ("tried", "worked", "kept", "self", "hand", "needed", "alone", "rounds", "up", "read", "down", "silent")
SOURCE = {"tried": "tries", "worked": "tries", "kept": "mornings", "self": "joins", "hand": "joins", "needed": "joins",
          "alone": "alone", "rounds": "rounds", "up": "nodes", "read": "nodes", "down": "guard", "silent": "guard"}
HOLE_S = 1200                  # no pass for longer than this: the machine was off or asleep, and nothing is counted
SILENT_S = 600
BY_UPDATER = re.compile(r"Merge commit '[0-9a-f]{40}' into |covenant-adopt: ")


def week(day):
    d = datetime.date.fromisoformat(str(day)[:10])
    return (d - datetime.timedelta(days=d.weekday())).isoformat()


def lines_of(path):
    """The lines of a file, or None when it cannot be read: a missing ledger is never a zero."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read().splitlines()
    except OSError:
        return None


def rows_of(path):
    lines, out = lines_of(path), []
    for line in lines or ():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return None if lines is None else out


def tries(rows):
    out = collections.Counter()
    for r in rows:
        if r.get("t") and r.get("outcome") in ("fixed", "did not fix") and r.get("detector") != "redundancy_degraded":
            out[week(r["t"]), "tried"] += 1
            out[week(r["t"]), "worked"] += r["outcome"] == "fixed"
    return out


def kept_out(row):
    """This updater run had something to bring and did not bring it."""
    return row.get("decision") != "NONE" and row.get("applied") is not True


def mornings(rows):
    return collections.Counter((week(r["t"]), "kept") for r in rows
                               if str(r.get("t") or "")[11:13] == "05" and kept_out(r))


def joins(merges, runs):
    """merges: [(ISO time, subject)] of the merges that brought main in; runs: the updater's ledger or None."""
    out, runs, answered = collections.Counter(), sorted(runs or (), key=lambda r: when(r.get("t"))), None
    for t, subject in sorted(merges, key=lambda m: when(m[0])):
        if BY_UPDATER.match(subject):
            out[week(t), "self"] += 1
            continue
        out[week(t), "hand"] += 1
        before = [r for r in runs if when(r.get("t")) < when(t)]
        if before and kept_out(before[-1]) and before[-1] is not answered:
            out[week(t), "needed"] += 1
            answered = before[-1]
    return out


def when(t):
    try:
        return datetime.datetime.strptime(str(t), "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except ValueError:
        return 0.0


def history(repo, since):
    """(the merges that brought main in, the days on which a hand changed this branch), or None when git cannot say.
    The hour is written out: git reads a bare date as that day at the present time of day."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}     # a hook's GIT_DIR outranks -C (A255)

    def git(*a):
        p = subprocess.run(["git", "--no-optional-locks", "-C", repo] + list(a), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env, timeout=120)
        if p.returncode:
            raise OSError(p.stderr.strip()[:200])
        return p.stdout.splitlines()
    since += "T00:00:00"
    try:
        main, merges, form = set(git("rev-list", "origin/main")), [], "--format=%H%x09%P%x09%cI%x09%s"
        trunk = git("log", "--first-parent", "--since=" + since, form)
        for line in git("log", "--merges", "--since=" + since, form):
            sha, parents, t, subject = line.split("\t", 3)
            first, *others = parents.split()
            if sha in main or not (line in trunk or BY_UPDATER.match(subject)):
                continue
            if any(c in main for c in git("rev-list", *others, "^" + first)):
                merges.append((re.sub(r":(\d\d)$", r"\1", t), subject))
        return merges, {f[2][:10] for f in (line.split("\t", 3) for line in trunk) if not BY_UPDATER.match(f[3])}
    except (OSError, subprocess.SubprocessError):
        return None


def alone(hand_days, names, today):
    out = collections.Counter()
    for w in names:
        for i in range(7):
            day = (datetime.date.fromisoformat(w) + datetime.timedelta(days=i)).isoformat()
            out[w, "alone"] += day <= today and day not in hand_days
    return out


def rounds(lines):
    return collections.Counter((week(line), "rounds") for line in lines
                               if re.match(r"\d{4}-\d\d-\d\dT\S+ free: round done", line))


def nodes(files):
    """Each hourly reading once, however many copies hold it."""
    seen = {}
    for lines in files:
        t = None
        for line in lines:
            head = re.match(r"## (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)\s", line)
            t = head.group(1) if head else t
            m = re.match(r"nodes\s+[A-Z]+\s.*?(\d+)/(\d+) up", line)
            if t and m:
                seen[t] = m.group(1) == m.group(2)
    out = collections.Counter()
    for t, up in seen.items():
        out[week(t), "read"] += 1
        out[week(t), "up"] += up
    return out


def guard(lines):
    """Two readings of the same passes: how many nodes answered, and how old the watchdog's last line was."""
    out, up, silences = collections.Counter(), [], []
    for line in sorted(lines):
        m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)Z (.*)", line)
        if not m:
            continue
        t, said = when(m.group(1) + "+0000"), m.group(2)
        n = re.search(r"nodes up \[([\d, ]*)\]|\(up \[([\d, ]*)\]\)|(NO node up|\(up none\))", said)
        if n:
            up.append((t, m.group(1), 0 if n.group(3) else len((n.group(1) or n.group(2) or "").split(","))))
        age = re.match(r"(?:ok: last line|REPORT-ONLY: gap) (\d+)s", said)
        if age and int(age.group(1)) > SILENT_S:
            began = t - int(age.group(1))
            if not silences or abs(began - silences[-1]) > 120:
                silences.append(began)
                out[week(m.group(1)), "silent"] += 1
    full = max([n for _, _, n in up], default=0)
    for (t, day, n), (later, _, _) in zip(up, up[1:]):
        if n < full and later - t <= HOLE_S:
            out[week(day), "down"] += (later - t) / 60.0
    return collections.Counter({k: int(round(v)) for k, v in out.items()})


def table(repo, weeks, today=None):
    today = today or datetime.date.today().isoformat()
    names = [(datetime.date.fromisoformat(week(today)) - datetime.timedelta(weeks=i)).isoformat()
             for i in range(weeks - 1, -1, -1)]
    ops = os.path.join(repo, "ops")
    ledger, runs = rows_of(os.path.join(ops, "highway.jsonl")), rows_of(os.path.join(ops, "covenant_adopt.jsonl"))
    logs = os.path.join(repo, "logs")
    log, hist = lines_of(os.path.join(logs, "ambassador.log")), history(repo, names[0])
    passes = [lines_of(p) or [] for p in glob.glob(os.path.join(logs, "guard.log*"))]
    evals = [lines_of(p) for p in [os.path.join(ops, "SELF_EVAL.md"), os.path.join(ops, "SELF_EVAL.md.prev")]
             + sorted(glob.glob(os.path.join(ops, "self_eval_archive", "SELF_EVAL.md*")))]
    evals = [x for x in evals if x is not None]
    found = {"tries": None if ledger is None else tries(ledger), "mornings": None if runs is None else mornings(runs),
             "joins": None if hist is None else joins(hist[0], runs), "rounds": None if log is None else rounds(log),
             "alone": None if hist is None else alone(hist[1], names, today), "nodes": nodes(evals) if evals else None,
             "guard": guard(sum(passes, [])) if any(passes) else None}
    return [dict([("week", w)] + [(c, None if found[SOURCE[c]] is None else found[SOURCE[c]][w, c]) for c in COLS])
            for w in names]


def main(argv=None):
    ap = argparse.ArgumentParser(description="One line a week: does the system need a hand less often?")
    ap.add_argument("--weeks", type=int, default=16)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--repo", default=REPO)
    args = ap.parse_args(argv)
    rows = table(args.repo, max(1, args.weeks))
    if args.json:
        print(json.dumps(rows, indent=1))
        return 0
    print("week       " + "".join("%7s" % c for c in COLS))
    for r in rows:
        print("%s " % r["week"] + "".join("%7s" % ("?" if r[c] is None else r[c]) for c in COLS))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""tools/disk_guard.py -- keep the disk from filling, on every node, with nothing lost (A565).

WHY. 2026-12-18 the laptop's C: reached 0 bytes free. The watchdog's disk row had been saying WARN under 20 GB and
FAIL under 5 GB; it said so and nothing acted. What filled it, measured that day: 224 worktrees of this repository,
9,143 temp items older than a week, covenant_one's staged copies (2.6 GB each, before A565 stopped staging ops/app
and ops/logs), a duplicate model and downloaded model stores. His rule that day: remove doubles only after checking
a newer accurate copy exists; keep work that is not saved elsewhere.

WHAT IT CLEARS -- only where nothing can be lost, and only when free space is short (under PRESSURE_GB, the
watchdog's own WARN line), unless --force:
  temp       items in the temp folder untouched for TEMP_AGE_DAYS: never one holding a git repository or worktree,
             never Claude Code's own temp folder ("claude"), never covenant_one's live staging (it prunes its own).
  prune      `git worktree prune`: the bookkeeping of worktrees whose folder is already gone. Branches stay.
  worktrees  a worktree of this repository that is clean (git status empty), whose HEAD is on origin/main or on a
             remote branch, untouched for WORKTREE_AGE_DAYS, not locked, not the main checkout, not under .codex
             (another agent's workspace: reported, never removed). Removed with `git worktree remove` (no --force),
             so git itself refuses one that changed. The branch and its commits stay.
Everything removed is written to logs/disk_guard.jsonl (path, size or branch and HEAD, why) before the next.

WHAT IT NEVER DOES: delete a repository, a branch, a commit, a model, a download, media, or anything outside the
temp folder and this repository's worktrees. Those are decisions (2026-12-18: the 57 GB of OCR frames stayed).

    python tools/disk_guard.py              # one line: free space, and what --clean would clear
    python tools/disk_guard.py --clean      # clear, if free space is short
    python tools/disk_guard.py --clean --force    # clear even with room (a node's first run)

What this cannot see: other repositories' worktrees, other drives, and space held by running programs.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRESSURE_GB = 20.0             # the watchdog's WARN line (covenant_watchdog._disk_reading)
TEMP_AGE_DAYS = 7              # Windows' own Disk Cleanup default for temporary files
WORKTREE_AGE_DAYS = 7
LEDGER = os.path.join(HERE, "logs", "disk_guard.jsonl")
STATE = os.path.join(HERE, "logs", "disk_guard_state.json")
RELAUNCH_S = 6 * 3600
TEMP_KEEP = {"claude"}


def free_gb(path, usage=shutil.disk_usage):
    try:
        return usage(path).free / 2 ** 30
    except OSError:
        return None


def _size(path):
    if os.path.isfile(path):
        try:
            return os.path.getsize(path)
        except OSError:
            return 0
    tot = 0
    for dp, _dn, fn in os.walk(path):
        for f in fn:
            try:
                tot += os.path.getsize(os.path.join(dp, f))
            except OSError:
                pass
    return tot


def _holds_git(path):
    if not os.path.isdir(path):
        return False
    if os.path.exists(os.path.join(path, ".git")):
        return True
    try:
        with os.scandir(path) as it:
            return any(e.name == ".git" or (e.is_dir(follow_symlinks=False) and
                                            os.path.exists(os.path.join(e.path, ".git"))) for e in it)
    except OSError:
        return True                                     # cannot tell: keep it


def temp_candidates(tmp, now=None, age_days=TEMP_AGE_DAYS):
    """Temp items old enough to clear: [(path, mtime)]."""
    now = time.time() if now is None else now
    out = []
    try:
        entries = list(os.scandir(tmp))
    except OSError:
        return out
    for e in entries:
        if e.name in TEMP_KEEP or e.name.startswith("covenant_one_"):
            continue
        try:
            mt = e.stat(follow_symlinks=False).st_mtime
        except OSError:
            continue
        if now - mt < age_days * 86400:
            continue
        if e.is_symlink():
            continue
        if e.is_dir(follow_symlinks=False) and _holds_git(e.path):
            continue
        out.append((e.path, mt))
    return out


def _git(args, cwd, timeout=120):
    try:
        r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return r.returncode, r.stdout
    except Exception as e:                              # noqa: BLE001
        return 99, str(e)


def worktrees(repo):
    rc, out = _git(["worktree", "list", "--porcelain"], repo)
    if rc:
        return []
    rows, cur = [], {}
    for line in out.splitlines() + [""]:
        if not line:
            if cur:
                rows.append(cur)
            cur = {}
            continue
        k, _, v = line.partition(" ")
        cur[k] = v or True
    return rows


def worktree_candidates(repo, now=None, age_days=WORKTREE_AGE_DAYS):
    """([(path, branch, head)] removable, {reason: count} kept)."""
    now = time.time() if now is None else now
    main = os.path.normcase(os.path.abspath(repo))
    out, kept = [], {}

    def keep(why):
        kept[why] = kept.get(why, 0) + 1

    for i, w in enumerate(worktrees(repo)):
        p = w.get("worktree") or ""
        if i == 0 or os.path.normcase(os.path.abspath(p)) == main:
            continue                                    # the main checkout
        if "/.codex/" in p.replace("\\", "/"):
            keep("codex"); continue
        if "locked" in w:
            keep("locked"); continue
        if not os.path.isdir(p):
            keep("missing (prune handles it)"); continue
        try:
            mt = max(os.path.getmtime(p), os.path.getmtime(os.path.join(p, ".git")))
        except OSError:
            keep("unreadable"); continue
        if now - mt < age_days * 86400:
            keep("recent"); continue
        rc, st = _git(["status", "--porcelain"], p)
        if rc or st.strip():
            keep("dirty or unreadable"); continue
        head = w.get("HEAD") or ""
        on_main = _git(["merge-base", "--is-ancestor", head, "origin/main"], repo)[0] == 0
        rc2, contains = _git(["branch", "-r", "--contains", head], repo)
        if not (on_main or (rc2 == 0 and contains.strip())):
            keep("not on the remote"); continue
        out.append((p, (w.get("branch") or "").replace("refs/heads/", "") or None, head))
    return out, kept


def _ledger(rec, path=LEDGER):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rec = dict(rec, t=time.strftime("%Y-%m-%dT%H:%M:%S"))
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def clean(repo=HERE, tmp=None, now=None, force=False, usage=shutil.disk_usage, ledger=LEDGER):
    """Clear the safe categories when space is short (or force). Returns a summary dict."""
    tmp = tmp or tempfile.gettempdir()
    before = free_gb(repo, usage)
    res = {"free_gb_before": before, "acted": False, "temp_items": 0, "temp_bytes": 0, "worktrees": 0,
           "refused": 0, "kept": {}}
    if not force and (before is None or before >= PRESSURE_GB):
        return res
    res["acted"] = True
    for p, _mt in temp_candidates(tmp, now):
        s = _size(p)
        try:
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        except OSError:
            continue
        res["temp_items"] += 1
        res["temp_bytes"] += s
        _ledger({"kind": "temp", "path": p, "bytes": s, "why": "temp item untouched %d+ days" % TEMP_AGE_DAYS}, ledger)
    _git(["worktree", "prune"], repo)
    cands, res["kept"] = worktree_candidates(repo, now)
    for p, br, head in cands:
        rc, out = _git(["worktree", "remove", p], repo)
        if rc == 0:
            res["worktrees"] += 1
            _ledger({"kind": "worktree", "path": p, "branch": br, "head": head,
                     "why": "clean, HEAD on the remote, unused %d+ days" % WORKTREE_AGE_DAYS}, ledger)
        else:
            res["refused"] += 1
    res["free_gb_after"] = free_gb(repo, usage)
    return res


def maybe_launch(now=None, usage=shutil.disk_usage, launch=None, state=STATE):
    """For the watchdog's hourly pass: start a --clean run as its own process when space is short, at most once
    every RELAUNCH_S. Never raises, never waits."""
    try:
        now = time.time() if now is None else now
        g = free_gb(HERE, usage)
        if g is None or g >= PRESSURE_GB:
            return None
        try:
            with open(state, encoding="utf-8") as fh:
                last = float(json.load(fh).get("at", 0))
        except (OSError, ValueError):
            last = 0.0
        if now - last < RELAUNCH_S:
            return None
        cmd = [sys.executable, os.path.join(HERE, "tools", "disk_guard.py"), "--clean"]
        if launch is None:
            import covenant_quiet
            p = covenant_quiet.popen_survivor(cmd, cwd=HERE)
        else:
            p = launch(cmd)
        os.makedirs(os.path.dirname(state), exist_ok=True)
        with open(state, "w", encoding="utf-8") as fh:
            json.dump({"at": now, "free_gb": round(g, 1), "pid": getattr(p, "pid", None)}, fh)
        return "disk short (%.1f GB free): started tools/disk_guard.py --clean" % g
    except Exception as e:                              # noqa: BLE001
        return "disk guard could not start: %s: %s" % (type(e).__name__, e)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", action="store_true")
    ap.add_argument("--force", action="store_true", help="clear even when there is room")
    a = ap.parse_args(argv)
    if a.clean:
        r = clean(force=a.force)
        print(json.dumps(r))
        return 0
    g = free_gb(HERE)
    t = temp_candidates(tempfile.gettempdir())
    w, kept = worktree_candidates(HERE)
    print("disk_guard: %s GB free (acts under %.0f); --clean would clear %d temp items and %d worktrees; kept %s"
          % ("?" if g is None else "%.1f" % g, PRESSURE_GB, len(t), len(w), kept))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    sys.exit(main())

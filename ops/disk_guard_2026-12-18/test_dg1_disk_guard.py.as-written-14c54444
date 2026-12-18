#!/usr/bin/env python3
"""DG1 -- the disk guard (A565) clears only what cannot be lost, only when space is short.

Hermetic: a temp folder and a throwaway git repository with a bare origin, built here; disk usage is a stub. Each
check is meant to fail when the thing it names is broken:
  * temp: an item untouched 7+ days goes; a new one, one holding a git repo (top level or one level down), Claude's
    own "claude" folder and covenant_one's staging stay
  * nothing is cleared while free space is above the line, unless forced; every removal is in the ledger
  * worktrees: clean + pushed + old goes (git worktree remove, the branch stays); dirty, unpushed, recent, locked
    and .codex worktrees stay, each counted under its reason
  * the watchdog-side launcher starts one --clean run when space is short, not again within 6 hours, not with room
Run: python test_dg1_disk_guard.py
"""
import collections
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import disk_guard as DG  # noqa: E402

checks = []


def check(name, cond):
    checks.append(bool(cond))
    print(("ok   " if cond else "FAIL ") + name)


Usage = collections.namedtuple("Usage", "total used free")
SHORT = lambda p: Usage(100 * 2 ** 30, 95 * 2 ** 30, 5 * 2 ** 30)       # noqa: E731
ROOMY = lambda p: Usage(100 * 2 ** 30, 50 * 2 ** 30, 50 * 2 ** 30)      # noqa: E731
OLD = time.time() - 10 * 86400


def old(path):
    os.utime(path, (OLD, OLD))


def git(args, cwd):
    return subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True)


root = tempfile.mkdtemp(prefix="dg1_")
try:
    # ---------------------------------------------------------------- temp
    t = os.path.join(root, "tmp")
    os.makedirs(t)
    for name in ("old.txt", "new.txt"):
        open(os.path.join(t, name), "w").write("x" * 100)
    for d in ("olddir", "oldrepo", "nested", "claude", "covenant_one_123"):
        os.makedirs(os.path.join(t, d))
        open(os.path.join(t, d, "f"), "w").write("y")
    os.makedirs(os.path.join(t, "oldrepo", ".git"))
    os.makedirs(os.path.join(t, "nested", "sub", ".git"))
    for n in ("old.txt", "olddir", "oldrepo", "nested", "claude", "covenant_one_123"):
        old(os.path.join(t, n))
    cand = sorted(os.path.basename(p) for p, _ in DG.temp_candidates(t))
    check("temp: only old plain items are candidates (%s)" % cand, cand == ["old.txt", "olddir"])

    # ---------------------------------------------------------------- a repo with worktrees
    origin = os.path.join(root, "origin.git")
    repo = os.path.join(root, "repo")
    git(["init", "--bare", "-b", "main", origin], root)
    git(["clone", origin, repo], root)
    for k, v in (("user.email", "dg1@example.invalid"), ("user.name", "dg1")):
        git(["config", k, v], repo)
    open(os.path.join(repo, "a.txt"), "w").write("a\n")
    git(["add", "a.txt"], repo)
    git(["commit", "-m", "a"], repo)
    git(["push", "origin", "main"], repo)

    def wt(name, branch, base="main"):
        p = os.path.join(root, name)
        git(["worktree", "add", "-b", branch, p, base], repo)
        return p

    clean_p = wt("wt_clean", "b-clean")
    git(["push", "origin", "b-clean"], repo)
    dirty_p = wt("wt_dirty", "b-dirty")
    open(os.path.join(dirty_p, "a.txt"), "a").write("changed\n")
    unpushed_p = wt("wt_unpushed", "b-unpushed")
    open(os.path.join(unpushed_p, "u.txt"), "w").write("u\n")
    git(["add", "u.txt"], unpushed_p)
    git(["-c", "user.email=dg1@example.invalid", "-c", "user.name=dg1", "commit", "-m", "u"], unpushed_p)
    recent_p = wt("wt_recent", "b-recent")
    locked_p = wt("wt_locked", "b-locked")
    git(["worktree", "lock", locked_p], repo)
    os.makedirs(os.path.join(root, ".codex"))
    codex_p = wt(os.path.join(".codex", "wt_codex"), "b-codex")
    git(["fetch", "origin"], repo)
    for p in (clean_p, dirty_p, unpushed_p, locked_p, codex_p):
        old(p)
        old(os.path.join(p, ".git"))
    cands, kept = DG.worktree_candidates(repo)
    names = sorted(os.path.basename(p) for p, _, _ in cands)
    check("worktrees: only the clean, pushed, old one is a candidate (%s)" % names, names == ["wt_clean"])
    check("...each kept one is counted under its reason (%s)" % kept,
          kept.get("dirty or unreadable") == 1 and kept.get("not on the remote") == 1 and kept.get("recent") == 1
          and kept.get("locked") == 1 and kept.get("codex") == 1)

    # ---------------------------------------------------------------- clean: the pressure line
    led = os.path.join(root, "ledger.jsonl")
    r0 = DG.clean(repo, t, usage=ROOMY, ledger=led)
    check("with room, nothing is cleared (acted %s)" % r0["acted"],
          r0["acted"] is False and os.path.exists(os.path.join(t, "old.txt")) and os.path.isdir(clean_p))
    r1 = DG.clean(repo, t, usage=SHORT, ledger=led)
    left = sorted(os.listdir(t))
    check("short of room: the old plain temp items go, the rest stay (%s)" % left,
          left == ["claude", "covenant_one_123", "nested", "new.txt", "oldrepo"])
    check("...the clean pushed worktree is removed and its branch stays (%d removed)" % r1["worktrees"],
          r1["worktrees"] == 1 and not os.path.exists(clean_p) and git(["rev-parse", "--verify", "b-clean"], repo).returncode == 0)
    check("...the dirty, unpushed, recent, locked and codex worktrees are all still there",
          all(os.path.isdir(p) for p in (dirty_p, unpushed_p, recent_p, locked_p, codex_p)))
    rows = [json.loads(l) for l in open(led, encoding="utf-8")]
    check("...every removal is in the ledger (%s)" % sorted(r["kind"] for r in rows),
          sorted(r["kind"] for r in rows) == ["temp", "temp", "worktree"])
    rf = DG.clean(repo, t, usage=ROOMY, force=True, ledger=led)
    check("--force acts with room too (acted %s)" % rf["acted"], rf["acted"] is True)

    # ---------------------------------------------------------------- the launcher
    st = os.path.join(root, "state.json")
    launched = []
    a = DG.maybe_launch(usage=SHORT, launch=lambda cmd: launched.append(cmd) or type("P", (), {"pid": 1})(), state=st)
    b = DG.maybe_launch(usage=SHORT, launch=lambda cmd: launched.append(cmd), state=st)
    c = DG.maybe_launch(now=time.time() + 7 * 3600, usage=ROOMY, launch=lambda cmd: launched.append(cmd), state=st)
    check("the launcher starts one --clean when short, not again within 6 h, not with room (%d launched)" % len(launched),
          bool(a) and b is None and c is None and len(launched) == 1 and launched[0][-1] == "--clean")
finally:
    subprocess.run(["git", "worktree", "unlock", os.path.join(root, "wt_locked")], cwd=os.path.join(root, "repo"),
                   capture_output=True)
    shutil.rmtree(root, ignore_errors=True)

print("DG1 %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)

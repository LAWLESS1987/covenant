#!/usr/bin/env python3
"""DG2 -- the repaired disk guard (A565): recoverable, recorded first, isolated and re-checked, fail closed.

Hermetic. Real file operations, but ONLY on disposable fixtures this test makes under a temp folder: a temp tree,
a recovery store, a ledger, a lock, a throwaway repository with a bare origin and worktrees, a junction (Windows)
or symlink. Disk usage is a stub. Each check is meant to fail when the thing it names is broken:
  temp      deep .git (folder or worktree file), a fresh child under an old parent, a reparse point inside or at the
            top: kept, and the reparse target untouched; old plain items retired with an archive whose restore round
            trip matches by sha256; the ledger row is on disk before the removal; no recovery store, an unusable one,
            an unwritable ledger (the run stops, the item is put back), a change after isolation, a corrupted archive:
            nothing removed, the item back where it was
  worktree  exact tree of a commit the remote holds: removed, recorded first, and re-created from the remote byte
            for byte; ignored, untracked, dirty, stale tracking (branch gone from the remote), ".CODEX" in capitals,
            locked, detached, prunable: kept; a change after isolation: moved back
  prune     recorded before it runs; skipped when an entry's parent folder is gone
  run       nothing with room unless forced; force keeps every protection; a held lock stops the run; a crashed
            holder's lock is released by the OS
  launch    the reservation is on disk before the spawn; an unwritable reservation means no spawn; no relaunch in 6 h
Run: python test_dg2_disk_guard.py
"""
import collections
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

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


def write(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)


def age(path):
    """Make a whole tree old, bottom-up, without following links."""
    if os.path.isdir(path) and not DG.is_reparse(path):
        for dp, dn, fn in os.walk(path, topdown=False):
            for n in fn + dn:
                q = os.path.join(dp, n)
                if not DG.is_reparse(q):
                    os.utime(q, (OLD, OLD))
    if not DG.is_reparse(path):
        os.utime(path, (OLD, OLD))


def link(target, at):
    if os.name == "nt":
        return subprocess.run(["cmd", "/c", "mklink", "/J", at, target], capture_output=True).returncode == 0
    os.symlink(target, at)
    return True


def git(args, cwd):
    return subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True)


def h(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


root = tempfile.mkdtemp(prefix="dg2_")
real_remove, real_git = DG._remove, DG._git
try:
    # ======================================================================= temp
    t = os.path.join(root, "tmp")
    rec = os.path.join(root, "recovery")
    led = os.path.join(root, "ledger.jsonl")
    lockp = os.path.join(root, "guard.lock")
    bare_repo = os.path.join(root, "plainrepo")
    os.makedirs(bare_repo)
    git(["init", "-b", "main"], bare_repo)
    target = os.path.join(root, "outside_target")
    write(os.path.join(target, "keep.txt"), "must survive")
    write(os.path.join(t, "plain_old", "a.txt"), "alpha")
    write(os.path.join(t, "plain_old", "sub", "b.bin"), "beta" * 100)
    write(os.path.join(t, "file_old.txt"), "single")
    write(os.path.join(t, "deep_git", "x", "y", ".git", "HEAD"), "ref")
    write(os.path.join(t, "deep_linked", "x", "y", ".git"), "gitdir: elsewhere")
    write(os.path.join(t, "fresh_child", "sub", "old.txt"), "old")
    write(os.path.join(t, "claude", "f"), "claude's")
    os.makedirs(os.path.join(t, "has_link"))
    linked = link(target, os.path.join(t, "has_link", "into_target"))
    top_linked = link(target, os.path.join(t, "top_link"))
    originals = {"plain_old/a.txt": h(os.path.join(t, "plain_old", "a.txt")),
                 "plain_old/sub/b.bin": h(os.path.join(t, "plain_old", "sub", "b.bin")),
                 "file_old.txt": h(os.path.join(t, "file_old.txt"))}
    for n in os.listdir(t):
        age(os.path.join(t, n))
    write(os.path.join(t, "fresh_child", "sub", "new.txt"), "fresh")          # a fresh child...
    os.utime(os.path.join(t, "fresh_child", "sub"), (OLD, OLD))                 # ...under old parents
    os.utime(os.path.join(t, "fresh_child"), (OLD, OLD))
    cands, kept = DG.temp_candidates(t)
    names = sorted(os.path.basename(p) for p, _ in cands)
    kept_why = {os.path.basename(p): w for p, w in kept}
    check("temp: only old plain items are candidates (%s)" % names, names == ["file_old.txt", "plain_old"])
    check("...deep .git folder and worktree file, fresh child, reparse inside and at top are kept (%s)" % kept_why,
          kept_why.get("deep_git") == "holds git" and kept_why.get("deep_linked") == "holds git"
          and kept_why.get("fresh_child") == "fresh" and (not linked or kept_why.get("has_link") == "reparse point")
          and (not top_linked or kept_why.get("top_link") == "reparse point") and "claude" not in kept_why)

    # no recovery store: refused
    os.environ.pop(DG.RECOVERY_ENV, None)
    r = DG.clean(bare_repo, t, recovery=None, force=True, usage=SHORT, ledger=led, lock_path=lockp)
    check("no recovery store: nothing removed (%d)" % r["temp_removed"],
          r["temp_removed"] == 0 and os.path.isdir(os.path.join(t, "plain_old")) and not os.path.exists(led))
    # recovery store unusable (a file where the folder should be)
    write(os.path.join(root, "not_a_dir"), "x")
    r = DG.clean(bare_repo, t, recovery=os.path.join(root, "not_a_dir"), force=True, usage=SHORT, ledger=led,
                 lock_path=lockp)
    check("unusable recovery store: nothing removed (%s)" % sorted({k["why"] for k in r["kept"]} & {"recovery store unavailable"}),
          r["temp_removed"] == 0 and os.path.exists(os.path.join(t, "file_old.txt")))
    # ledger unwritable: the run stops and the item is put back
    os.makedirs(os.path.join(root, "ledger_is_dir"))
    r = DG.clean(bare_repo, t, recovery=rec, force=True, usage=SHORT, ledger=os.path.join(root, "ledger_is_dir"),
                 lock_path=lockp)
    check("unwritable ledger: the run stops, nothing removed, items back in place (%s)" % r["stopped"],
          r["stopped"] and r["temp_removed"] == 0 and os.path.isdir(os.path.join(t, "plain_old"))
          and os.path.exists(os.path.join(t, "file_old.txt")))
    # a change after isolation: put back
    def late_change(iso):
        if os.path.isdir(iso):
            write(os.path.join(iso, "late.txt"), "written after selection")
        else:
            os.utime(iso, None)                                              # a file touched after selection

    r = DG.clean(bare_repo, t, recovery=rec, force=True, usage=SHORT, ledger=led, lock_path=lockp,
                 hooks={"after_isolate": late_change})
    check("a change after isolation: nothing removed, both moved back with the change (%d removed)" % r["temp_removed"],
          r["temp_removed"] == 0 and os.path.exists(os.path.join(t, "plain_old", "late.txt"))
          and os.path.exists(os.path.join(t, "file_old.txt")))
    os.remove(os.path.join(t, "plain_old", "late.txt"))
    age(os.path.join(t, "plain_old"))
    age(os.path.join(t, "file_old.txt"))
    # a corrupted archive: put back
    hooks = {"after_archive": lambda a: open(a, "r+b").truncate(10)}
    r = DG.clean(bare_repo, t, recovery=rec, force=True, usage=SHORT, ledger=led, lock_path=lockp, hooks=hooks)
    check("a corrupted archive: restore round trip fails, nothing removed (%d)" % r["temp_removed"],
          r["temp_removed"] == 0 and os.path.isdir(os.path.join(t, "plain_old")) and os.path.exists(os.path.join(t, "file_old.txt")))
    # with room and no force: nothing
    r = DG.clean(bare_repo, t, recovery=rec, usage=ROOMY, ledger=led, lock_path=lockp)
    check("with room and no force: nothing acted", r["acted"] is False)
    # the lock: another holder stops the run
    other = DG.OSLock(lockp)
    other.acquire()
    r = DG.clean(bare_repo, t, recovery=rec, force=True, usage=SHORT, ledger=led, lock_path=lockp)
    other.release()
    check("a held lock stops the run (%s)" % r["stopped"], r["stopped"] == "another run holds the lock"
          and os.path.isdir(os.path.join(t, "plain_old")))
    # the real run: record first, then remove
    seen = []

    def remove_spy(p):
        rows = [json.loads(l) for l in open(led, encoding="utf-8")] if os.path.exists(led) else []
        seen.append(any(x.get("isolated") == p for x in rows))
        return real_remove(p)

    DG._remove = remove_spy
    r = DG.clean(bare_repo, t, recovery=rec, force=True, usage=SHORT, ledger=led, lock_path=lockp)
    DG._remove = real_remove
    left = sorted(n for n in os.listdir(t) if n != DG.QUARANTINE)
    check("retired: the two old plain items go, every protected item stays (%s)" % left,
          r["temp_removed"] == 2 and "plain_old" not in left and "file_old.txt" not in left
          and {"deep_git", "deep_linked", "fresh_child", "claude"} <= set(left))
    check("...each removal found its ledger row already on disk (%s)" % seen, seen == [True, True])
    check("...the reparse target outside is untouched", open(os.path.join(target, "keep.txt")).read() == "must survive")
    rows = [json.loads(l) for l in open(led, encoding="utf-8") if '"kind": "temp"' in l]
    restored = {}
    for row in rows:
        check("...archive %s exists and matches its recorded sha256" % os.path.basename(row["archive"]),
              os.path.exists(row["archive"]) and h(row["archive"]) == row["archive_sha256"])
        out = os.path.join(root, "restore_" + os.path.basename(row["archive"]))
        with zipfile.ZipFile(row["archive"]) as z:
            z.extractall(out)
        for dp, dn, fn in os.walk(out):
            for f in fn:
                rel = os.path.relpath(os.path.join(dp, f), out).replace(os.sep, "/").split("_", 1)[-1]
                restored[rel] = h(os.path.join(dp, f))
    check("...the restore round trip gives back every original byte (%d files)" % len(restored),
          {k: restored.get(k) for k in originals} == originals)
    # crash-released lock: a child takes the lock and is killed; the OS releases it
    child = subprocess.Popen([sys.executable, "-c",
                              "import sys,time; sys.path.insert(0, r'%s'); import disk_guard as D; "
                              "l=D.OSLock(r'%s'); print(l.acquire(), flush=True); time.sleep(60)"
                              % (os.path.join(HERE, "tools"), lockp)], stdout=subprocess.PIPE, text=True)
    took = child.stdout.readline().strip()
    blocked = not DG.OSLock(lockp).acquire()
    child.kill()
    child.wait()
    time.sleep(0.5)
    after = DG.OSLock(lockp)
    freed = after.acquire()
    after.release()
    check("a crashed holder's lock is released by the OS (held %s, blocked %s, free after kill %s)" % (took, blocked, freed),
          took == "True" and blocked and freed)

    # ======================================================================= worktrees
    origin = os.path.join(root, "origin.git")
    repo = os.path.join(root, "repo")
    git(["init", "--bare", "-b", "main", origin], root)
    git(["clone", origin, repo], root)
    for k, v in (("user.email", "dg2@example.invalid"), ("user.name", "dg2")):
        git(["config", k, v], repo)
    write(os.path.join(repo, ".gitignore"), "data/\n")
    write(os.path.join(repo, "a.txt"), "tracked content\n")
    git(["add", "."], repo)
    git(["commit", "-m", "a"], repo)
    git(["push", "origin", "main"], repo)
    wts = os.path.join(root, "wts")
    os.makedirs(wts)

    def wt(name, branch, push=True, detach=False):
        p = os.path.join(wts, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        git(["worktree", "add"] + (["--detach", p, "main"] if detach else ["-b", branch, p, "main"]), repo)
        if push and not detach:
            git(["push", "origin", branch], repo)
        return p

    w_clean = wt("w_clean", "b-clean")
    w_ign = wt("w_ignored", "b-ign")
    write(os.path.join(w_ign, "data", "real.csv"), "real data")
    w_untr = wt("w_untracked", "b-untr")
    write(os.path.join(w_untr, "u.txt"), "untracked")
    w_dirty = wt("w_dirty", "b-dirty")
    write(os.path.join(w_dirty, "a.txt"), "changed\n")
    w_stale = wt("w_stale", "b-stale", push=False)
    write(os.path.join(w_stale, "s.txt"), "only on the stale branch\n")
    git(["add", "s.txt"], w_stale)
    git(["-c", "user.email=dg2@example.invalid", "-c", "user.name=dg2", "commit", "-m", "s"], w_stale)
    git(["push", "origin", "b-stale"], repo)
    git(["fetch", "origin"], repo)
    git(["--git-dir", origin, "branch", "-D", "b-stale"], root)       # gone on the remote; the tracking ref stays
    w_caps = wt(os.path.join(".CODEX", "w_caps"), "b-caps")
    w_lock = wt("w_locked", "b-lock")
    git(["worktree", "lock", w_lock], repo)
    w_det = wt("w_detached", None, detach=True)
    w_prune = wt("w_prunable", "b-prune")
    w_toc = wt("w_toctou", "b-toc")
    clean_bytes = h(os.path.join(w_clean, "a.txt"))
    for p in (w_clean, w_ign, w_untr, w_dirty, w_stale, w_caps, w_lock, w_det, w_prune, w_toc):
        age(p)
    shutil.rmtree(w_prune)
    cands, kept = DG.worktree_candidates(repo)
    names = sorted(os.path.basename(p) for p, *_ in cands)
    kw = {os.path.basename(p): w for p, w in kept}
    check("worktrees: only exact trees the remote holds are candidates (%s)" % names, names == ["w_clean", "w_toctou"])
    check("...ignored, untracked, dirty are kept (%s, %s, %s)" % (kw.get("w_ignored"), kw.get("w_untracked"), kw.get("w_dirty")),
          all(kw.get(n) == "has changes, untracked or ignored files" for n in ("w_ignored", "w_untracked", "w_dirty")))
    check("...stale tracking, .CODEX, locked, detached, prunable are kept (%s)"
          % [kw.get(n) for n in ("w_stale", "w_caps", "w_locked", "w_detached", "w_prunable")],
          kw.get("w_stale") == "not on the remote" and kw.get("w_caps") == "reserved" and kw.get("w_locked") == "locked"
          and kw.get("w_detached") == "detached or unnamed" and kw.get("w_prunable") == "prunable (metadata only)")
    order = []

    def git_spy(args, cwd, timeout=120):
        if args[:2] == ["worktree", "remove"]:
            rows = [json.loads(l) for l in open(led, encoding="utf-8")]
            order.append(any(x.get("kind") == "worktree" and x.get("isolated") == args[2] for x in rows))
        return real_git(args, cwd, timeout)

    def toctou(iso):
        if os.path.basename(iso).endswith("w_toctou"):
            write(os.path.join(iso, "data", "late.csv"), "written after selection")

    DG._git = git_spy
    r = DG.clean(repo, os.path.join(root, "empty_tmp_does_not_exist"), recovery=rec, force=True, usage=SHORT,
                 ledger=led, lock_path=os.path.join(root, "wt.lock"), hooks={"after_isolate": toctou})
    DG._git = real_git
    check("the clean worktree is removed, its ledger row on disk first (%d removed, order %s)" % (r["worktrees_removed"], order),
          r["worktrees_removed"] == 1 and not os.path.exists(w_clean) and order == [True])
    check("...a change after isolation moves the worktree back, kept (%s)" % os.path.isdir(w_toc),
          os.path.isdir(w_toc) and os.path.exists(os.path.join(w_toc, "data", "late.csv")))
    check("...every kept worktree is still there", all(os.path.isdir(p) for p in (w_ign, w_untr, w_dirty, w_stale, w_caps, w_lock, w_det)))
    restore = os.path.join(root, "restored_clean")
    git(["worktree", "add", "-b", "restored", restore, "origin/b-clean"], repo)
    check("...re-created from the remote, byte for byte", os.path.exists(os.path.join(restore, "a.txt"))
          and h(os.path.join(restore, "a.txt")) == clean_bytes)
    prune_rows = [json.loads(l) for l in open(led, encoding="utf-8") if '"kind": "prune"' in l]
    check("prune: recorded before it ran, and the prunable entry's metadata is gone (%d rows)" % len(prune_rows),
          len(prune_rows) == 1 and "w_prunable" not in git(["worktree", "list"], repo).stdout)
    # prune skipped when a parent folder is gone (an unmounted drive looks the same)
    gone_parent = os.path.join(root, "gone_parent")
    git(["worktree", "add", "-b", "b-gone", os.path.join(gone_parent, "w"), "main"], repo)
    shutil.rmtree(gone_parent)
    n, why = DG.safe_prune(repo, led)
    check("prune is skipped when an entry's parent folder is missing (%s)" % why[:60],
          n == 0 and why.startswith("kept: a pruned entry's parent folder is missing"))

    # ======================================================================= launch
    st = os.path.join(root, "state.json")
    spawned = []

    def launcher(cmd):
        spawned.append(os.path.exists(st) and json.load(open(st)).get("reserved_at") is not None)
        return type("P", (), {"pid": 7})()

    a = DG.maybe_launch(usage=SHORT, launch=launcher, state=st)
    b = DG.maybe_launch(usage=SHORT, launch=launcher, state=st)
    check("launch: the reservation is on disk before the spawn; no second spawn within 6 h (%s)" % spawned,
          bool(a) and b is None and spawned == [True])
    c = DG.maybe_launch(usage=SHORT, launch=launcher, state=os.path.join(root, "ledger_is_dir"))
    check("launch: an unwritable reservation means no spawn (%s)" % c, len(spawned) == 1 and c and "not started" in c)
    d = DG.maybe_launch(now=time.time() + 7 * 3600, usage=ROOMY, launch=launcher, state=st)
    check("launch: nothing with room", d is None and len(spawned) == 1)
finally:
    DG._remove, DG._git = real_remove, real_git
    subprocess.run(["git", "worktree", "unlock", os.path.join(root, "wts", "w_locked")], cwd=os.path.join(root, "repo"),
                   capture_output=True)
    shutil.rmtree(root, ignore_errors=True)

print("DG2 %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)

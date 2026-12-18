#!/usr/bin/env python3
"""DG2 -- the repaired disk guard (A565): recoverable, recorded first, isolated, re-checked to the last moment.

Hermetic. Real file operations, but ONLY on disposable fixtures this test makes under a temp folder: a temp tree,
a recovery store, a ledger, locks, a throwaway repository with a bare fake origin and worktrees, an independent clone
of that origin, junctions (Windows) or symlinks. Disk usage is a stub. Each check is meant to fail when the thing it
names is broken:
  temp      ".GiT" (any case) or a bare-repository layout at any depth, a nested ".CODEX", a fresh child under an old
            parent, a reparse point inside or at the top: kept, the reparse target untouched; old plain items retired
            with an archive whose restore round trip matches every path (empty folders included) and every byte; the
            ledger row on disk before the removal; no store, an unusable store, a store under a reparse point, an
            unwritable ledger (the run stops, items put back), a change after isolation, a corrupted archive: nothing
            removed; a late new child or a same-size edit AFTER the record: not removed, KEPT ISOLATED and recorded
  worktree  exact tree of a commit the remote holds: removed, recorded first, re-created from an INDEPENDENT clone of
            the fake origin byte for byte; ignored, untracked, dirty, assume-unchanged, skip-worktree, stale tracking,
            ".CODEX", locked, detached, prunable: kept; a change after isolation or after the remote call: moved back;
            a change after the record: kept isolated
  prune     recorded before it runs; a failed dry run, an unmatched dry-run line, a failed prune: reported, nothing
            claimed as pruned; skipped when an entry's parent folder is gone
  run       nothing with room unless forced; force keeps every protection; a held lock stops the run; a killed
            holder's lock is released by the OS
  launch    the reservation is on disk before the spawn and is made under a lock: two launches interleaved by
            threads spawn once; a held launch lock, an unreadable or unwritable reservation: no spawn; no relaunch
            within 6 h
  rule 9    an error no step anticipated, raised after isolation (temp and worktree): the run stops, nothing
            removed, the item STAYS ISOLATED with a kept_isolated row naming the error (quorum dg2-nostore-v1)
  history   DG1 exactly as written still runs against the guard exactly as written (10/10)
An exception escaping the suite is itself a named FAIL, and the cleanup in `finally` cannot hide it.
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
import traceback
import threading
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
    return subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def h(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def rows(path, kind=None):
    if not os.path.exists(path):
        return []
    out = [json.loads(l) for l in open(path, encoding="utf-8")]
    return [r for r in out if kind is None or r.get("kind") == kind]


root = tempfile.mkdtemp(prefix="dg2_")
real_remove, real_git = DG._remove, DG._git
try:
    # ======================================================================= temp
    t = os.path.join(root, "tmp")
    rec = os.path.join(root, "recovery")
    led = os.path.join(root, "ledger.jsonl")
    lockp = os.path.join(root, "guard.lock")
    plain_repo = os.path.join(root, "plainrepo")
    os.makedirs(plain_repo)
    git(["init", "-b", "main"], plain_repo)
    target = os.path.join(root, "outside_target")
    write(os.path.join(target, "keep.txt"), "must survive")
    write(os.path.join(t, "plain_old", "a.txt"), "alpha")
    write(os.path.join(t, "plain_old", "sub", "b.bin"), "beta" * 100)
    os.makedirs(os.path.join(t, "plain_old", "empty_dir", "deeper_empty"))
    write(os.path.join(t, "file_old.txt"), "single")
    write(os.path.join(t, "late_child", "x.txt"), "late child item")
    write(os.path.join(t, "late_edit", "y.txt"), "late edit item")
    write(os.path.join(t, "deep_git", "x", "y", ".GiT", "HEAD"), "ref")
    write(os.path.join(t, "deep_linked", "x", "y", ".git"), "gitdir: elsewhere")
    write(os.path.join(t, "deep_bare", "x", "proj.git", "HEAD"), "ref: refs/heads/main")
    os.makedirs(os.path.join(t, "deep_bare", "x", "proj.git", "objects"))
    os.makedirs(os.path.join(t, "deep_bare", "x", "proj.git", "refs"))
    write(os.path.join(t, "nested_codex", "a", ".CODEX", "s.txt"), "another agent's")
    write(os.path.join(t, ".git"), "gitdir: a top-level pointer file")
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
    check("temp: only old plain items are candidates (%s)" % names,
          names == ["file_old.txt", "late_child", "late_edit", "plain_old"])
    check("...'.GiT', a worktree .git file, a top-level .git file, a bare layout, a nested '.CODEX', a fresh child, "
          "reparse inside and at top are kept (%s)" % kept_why,
          kept_why.get("deep_git") == "holds git" and kept_why.get("deep_linked") == "holds git"
          and kept_why.get("deep_bare") == "holds git" and kept_why.get("nested_codex") == "reserved"
          and kept_why.get("fresh_child") == "fresh" and kept_why.get(".git") == "holds git"
          and (not linked or kept_why.get("has_link") == "reparse point")
          and (not top_linked or kept_why.get("top_link") == "reparse point") and "claude" not in kept_why)

    case_ok = True
    for tag, names3 in (("lower", ("claude", "covenant_one_123", ".disk_guard_quarantine", ".git")),
                        ("upper", ("CLAUDE", "COVENANT_ONE_123", ".DISK_GUARD_QUARANTINE", ".GIT")),
                        ("mixed", ("Claude", "Covenant_One_456", ".Disk_Guard_Quarantine", ".GiT"))):
        tc = os.path.join(root, "tmp_case_" + tag)
        for n in names3[:3]:
            write(os.path.join(tc, n, "f.txt"), "never considered")
        write(os.path.join(tc, names3[3]), "a top-level pointer file in %s case" % tag)
        write(os.path.join(tc, "control", "f.txt"), "an ordinary old item")
        for n in os.listdir(tc):
            age(os.path.join(tc, n))
        cc, ck = DG.temp_candidates(tc)
        got = sorted(os.path.basename(p) for p, _ in cc)
        kgit = {os.path.basename(p): w for p, w in ck}
        print("   %s: candidates %s, kept %s" % (tag, got, kgit))
        case_ok = case_ok and got == ["control"] and kgit.get(names3[3]) == "holds git"
    check("temp: 'claude', the covenant_one_ prefix and the quarantine name are never considered, and a top-level "
          ".git file is kept, in lower, UPPER and Mixed case; an ordinary item beside them still is", case_ok)

    def temp_left():
        return set(n for n in os.listdir(t) if n != DG.QUARANTINE)

    every_candidate = {"plain_old", "file_old.txt", "late_child", "late_edit"}
    os.environ.pop(DG.RECOVERY_ENV, None)
    r = DG.clean(plain_repo, t, recovery=None, force=True, usage=SHORT, ledger=led, lock_path=lockp)
    check("no recovery store: nothing removed (%d)" % r["temp_removed"],
          r["temp_removed"] == 0 and every_candidate <= temp_left() and not os.path.exists(led))
    write(os.path.join(root, "not_a_dir"), "x")
    r = DG.clean(plain_repo, t, recovery=os.path.join(root, "not_a_dir"), force=True, usage=SHORT, ledger=led,
                 lock_path=lockp)
    check("an unusable recovery store: nothing removed", r["temp_removed"] == 0 and every_candidate <= temp_left())
    os.makedirs(os.path.join(root, "real_store"))
    store_linked = link(os.path.join(root, "real_store"), os.path.join(root, "store_link"))
    r = DG.clean(plain_repo, t, recovery=os.path.join(root, "store_link", "inner"), force=True, usage=SHORT,
                 ledger=led, lock_path=lockp)
    check("a recovery store under a reparse point: refused (%s)" % sorted({k["why"] for k in r["kept"]
                                                                            if "store" in k["why"]}),
          not store_linked or (r["temp_removed"] == 0 and any(k["why"] == "recovery store under a reparse point"
                                                              for k in r["kept"])))
    os.makedirs(os.path.join(root, "ledger_is_dir"))
    r = DG.clean(plain_repo, t, recovery=rec, force=True, usage=SHORT, ledger=os.path.join(root, "ledger_is_dir"),
                 lock_path=lockp)
    check("an unwritable ledger: the run stops, nothing removed, items back in place (%s)" % bool(r["stopped"]),
          r["stopped"] and r["temp_removed"] == 0 and every_candidate <= temp_left())

    def late_change(iso):
        if os.path.isdir(iso):
            write(os.path.join(iso, "late.txt"), "written after selection")
        else:
            os.utime(iso, None)

    r = DG.clean(plain_repo, t, recovery=rec, force=True, usage=SHORT, ledger=led, lock_path=lockp,
                 hooks={"after_isolate": late_change})
    check("a change after isolation: nothing removed, all moved back with the change (%d removed)" % r["temp_removed"],
          r["temp_removed"] == 0 and every_candidate <= temp_left()
          and os.path.exists(os.path.join(t, "plain_old", "late.txt")))
    for n in ("plain_old", "late_child", "late_edit"):
        try:
            os.remove(os.path.join(t, n, "late.txt"))
        except OSError:
            pass
        age(os.path.join(t, n))
    age(os.path.join(t, "file_old.txt"))
    r = DG.clean(plain_repo, t, recovery=rec, force=True, usage=SHORT, ledger=led, lock_path=lockp,
                 hooks={"after_archive": lambda a: open(a, "r+b").truncate(10)})
    check("a corrupted archive: the restore round trip fails, nothing removed (%d)" % r["temp_removed"],
          r["temp_removed"] == 0 and every_candidate <= temp_left())
    r = DG.clean(plain_repo, t, recovery=rec, usage=ROOMY, ledger=led, lock_path=lockp)
    check("with room and no force: nothing acted", r["acted"] is False)
    other = DG.OSLock(lockp)
    other.acquire()
    r = DG.clean(plain_repo, t, recovery=rec, force=True, usage=SHORT, ledger=led, lock_path=lockp)
    other.release()
    check("a held lock stops the run (%s)" % r["stopped"], r["stopped"] == "another run holds the lock")

    # rule 9 (quorum dg2-nostore-v1): an error no step anticipated, raised after isolation
    t9 = os.path.join(root, "tmp_rule9")
    write(os.path.join(t9, "boom_item", "z.txt"), "isolated when the error comes")
    age(os.path.join(t9, "boom_item"))
    led9 = os.path.join(root, "ledger_rule9.jsonl")

    def boom(iso):
        raise RuntimeError("injected after isolation")

    r = DG.clean(plain_repo, t9, recovery=rec, force=True, usage=SHORT, ledger=led9, lock_path=lockp,
                 hooks={"after_isolate": boom})
    q9 = os.path.join(t9, DG.QUARANTINE)
    in_q9 = [n for n in (os.listdir(q9) if os.path.isdir(q9) else []) if n.endswith("boom_item")]
    lock9 = DG.OSLock(lockp)
    lock_free9 = lock9.acquire()
    lock9.release()
    check("an unexpected error after isolation (temp): the run stops, nothing removed, the item STAYS ISOLATED with a "
          "kept_isolated row naming the error, the lock is free (%s)" % str(r["stopped"])[:70],
          r["temp_removed"] == 0 and bool(r["stopped"]) and "unexpected error: RuntimeError" in r["stopped"]
          and len(in_q9) == 1 and os.path.exists(os.path.join(q9, in_q9[0], "z.txt"))
          and not os.path.exists(os.path.join(t9, "boom_item"))
          and any("unexpected error: RuntimeError" in x["why"] for x in rows(led9, "kept_isolated")) and lock_free9)

    # the real run, with late changes AFTER the record on two items
    seen = []

    def remove_spy(p):
        seen.append(any(x.get("isolated") == p for x in rows(led, "temp")))
        return real_remove(p)

    def after_record(iso):
        if iso.endswith("late_child"):
            write(os.path.join(iso, "new_after_record.txt"), "a new child after the record")
        if iso.endswith("late_edit"):
            write(os.path.join(iso, "y.txt"), "LATE EDIT ITEM")                     # same size, other bytes

    DG._remove = remove_spy
    r = DG.clean(plain_repo, t, recovery=rec, force=True, usage=SHORT, ledger=led, lock_path=lockp,
                 hooks={"before_remove": after_record})
    DG._remove = real_remove
    left = temp_left()
    check("retired: the two unchanged old items go, every protected item stays (%s)" % sorted(left),
          r["temp_removed"] == 2 and not ({"plain_old", "file_old.txt"} & left)
          and {"deep_git", "deep_linked", "deep_bare", "nested_codex", "fresh_child", "claude"} <= left)
    check("...each removal found its ledger row already on disk (%s)" % seen, seen == [True, True])
    iso_rows = rows(led, "kept_isolated")
    qd = os.path.join(t, DG.QUARANTINE)
    still = os.listdir(qd) if os.path.isdir(qd) else []
    check("...a new child and a same-size edit after the record: not removed, KEPT ISOLATED and recorded (%s)"
          % sorted(n.split("_", 1)[1] for n in still),
          sorted(n.split("_", 1)[1] for n in still) == ["late_child", "late_edit"]
          and sum("changed after verification" in x["why"] for x in iso_rows) == 2
          and os.path.exists(os.path.join(qd, [n for n in still if n.endswith("late_child")][0], "new_after_record.txt")))
    check("...the reparse target outside is untouched", open(os.path.join(target, "keep.txt")).read() == "must survive")
    restored, dirs = {}, set()
    for row in rows(led, "temp"):
        check("...archive %s exists and matches its recorded sha256" % os.path.basename(row["archive"]),
              os.path.exists(row["archive"]) and h(row["archive"]) == row["archive_sha256"])
        out = os.path.join(root, "restore_" + os.path.basename(row["archive"]))
        with zipfile.ZipFile(row["archive"]) as z:
            z.extractall(out)
        for dp, dn, fn in os.walk(out):
            for d in dn:
                dirs.add(os.path.relpath(os.path.join(dp, d), out).replace(os.sep, "/").split("_", 1)[-1])
            for f in fn:
                rel = os.path.relpath(os.path.join(dp, f), out).replace(os.sep, "/").split("_", 1)[-1]
                restored[rel] = h(os.path.join(dp, f))
    check("...the restore round trip gives back every byte and every folder, empty ones included (%d files)"
          % len(restored), {k: restored.get(k) for k in originals} == originals
          and {"plain_old/empty_dir", "plain_old/empty_dir/deeper_empty"} <= dirs)
    child = subprocess.Popen([sys.executable, "-c",
                              "import sys,time; sys.path.insert(0, r'%s'); import disk_guard as D; "
                              "l=D.OSLock(r'%s'); print(l.acquire(), flush=True); time.sleep(60)"
                              % (os.path.join(HERE, "tools"), lockp)], stdout=subprocess.PIPE, text=True, encoding="utf-8")
    took = child.stdout.readline().strip()
    blocked = not DG.OSLock(lockp).acquire()
    child.kill()
    child.wait()
    time.sleep(0.5)
    after = DG.OSLock(lockp)
    freed = after.acquire()
    after.release()
    check("a killed holder's lock is released by the OS (held %s, blocked %s, free after kill %s)" % (took, blocked, freed),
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
    write(os.path.join(repo, "sub", "b.txt"), "nested tracked\n")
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
    w_assume = wt("w_assume", "b-assume")
    git(["update-index", "--assume-unchanged", "a.txt"], w_assume)
    w_skip = wt("w_skip", "b-skip")
    git(["update-index", "--skip-worktree", "a.txt"], w_skip)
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
    w_aremote = wt("w_after_remote", "b-aremote")
    w_arecord = wt("w_after_record", "b-arecord")
    clean_bytes = {"a.txt": h(os.path.join(w_clean, "a.txt")), "sub/b.txt": h(os.path.join(w_clean, "sub", "b.txt"))}
    for p in (w_clean, w_ign, w_untr, w_dirty, w_assume, w_skip, w_stale, w_caps, w_lock, w_det, w_prune, w_toc,
              w_aremote, w_arecord):
        age(p)
    shutil.rmtree(w_prune)
    cands, kept = DG.worktree_candidates(repo)
    names = sorted(os.path.basename(p) for p, *_ in cands)
    kw = {os.path.basename(p): w for p, w in kept}
    check("worktrees: only exact trees the remote holds are candidates (%s)" % names,
          names == ["w_after_record", "w_after_remote", "w_clean", "w_toctou"])
    check("...ignored, untracked, dirty are kept (%s)" % [kw.get(n) for n in ("w_ignored", "w_untracked", "w_dirty")],
          all(kw.get(n) == "has changes, untracked or ignored files" for n in ("w_ignored", "w_untracked", "w_dirty")))
    check("...assume-unchanged and skip-worktree files are kept (%s, %s)" % (kw.get("w_assume"), kw.get("w_skip")),
          kw.get("w_assume") == kw.get("w_skip") == "has assume-unchanged or skip-worktree files")
    check("...stale tracking, .CODEX, locked, detached, prunable are kept (%s)"
          % [kw.get(n) for n in ("w_stale", "w_caps", "w_locked", "w_detached", "w_prunable")],
          kw.get("w_stale") == "not on the remote" and kw.get("w_caps") == "reserved" and kw.get("w_locked") == "locked"
          and kw.get("w_detached") == "detached or unnamed" and kw.get("w_prunable") == "prunable (metadata only)")
    order = []

    def git_spy(args, cwd, timeout=120):
        if args[:2] == ["worktree", "remove"]:
            order.append(any(x.get("isolated") == args[2] for x in rows(led, "worktree")))
        return real_git(args, cwd, timeout)

    def isolate_hook(iso):
        if iso.endswith("w_toctou"):
            write(os.path.join(iso, "data", "late.csv"), "written after selection")

    def remote_hook(iso):
        if iso.endswith("w_after_remote"):
            write(os.path.join(iso, "data", "after_remote.csv"), "written after the remote call")

    def record_hook(iso):
        if iso.endswith("w_after_record"):
            write(os.path.join(iso, "data", "after_record.csv"), "written after the record")

    DG._git = git_spy
    wled = os.path.join(root, "wt_ledger.jsonl")
    led_saved, led = led, wled
    r = DG.clean(repo, os.path.join(root, "no_tmp_here"), recovery=rec, force=True, usage=SHORT, ledger=wled,
                 lock_path=os.path.join(root, "wt.lock"),
                 hooks={"after_isolate": isolate_hook, "after_remote": remote_hook, "before_remove": record_hook})
    DG._git = real_git
    check("the clean worktree is removed, its ledger row on disk first (%d removed, order %s)"
          % (r["worktrees_removed"], order), r["worktrees_removed"] == 1 and not os.path.exists(w_clean) and order == [True])
    check("...a change after isolation and one after the remote call: moved back, kept (%s, %s)"
          % (os.path.isdir(w_toc), os.path.isdir(w_aremote)),
          os.path.exists(os.path.join(w_toc, "data", "late.csv"))
          and os.path.exists(os.path.join(w_aremote, "data", "after_remote.csv")))
    wq = os.path.join(wts, DG.QUARANTINE)
    wq_names = os.listdir(wq) if os.path.isdir(wq) else []
    check("...a change after the record: not removed, KEPT ISOLATED and recorded (%s)" % wq_names,
          any(n.endswith("w_after_record") for n in wq_names)
          and any("changed after verification" in x["why"] for x in rows(wled, "kept_isolated")))
    check("...every kept worktree is still there",
          all(os.path.isdir(p) for p in (w_ign, w_untr, w_dirty, w_assume, w_skip, w_stale, w_caps, w_lock, w_det)))
    indep = os.path.join(root, "independent_clone")
    git(["clone", "--branch", "b-clean", origin, indep], root)
    check("...re-created from an independent clone of the origin, byte for byte",
          all(os.path.exists(os.path.join(indep, *k.split("/"))) and h(os.path.join(indep, *k.split("/"))) == v
              for k, v in clean_bytes.items()))
    check("prune: recorded before it ran, and the prunable entry's metadata is gone (%s)" % r["prune"],
          r["prune"] == "pruned" and len(rows(wled, "prune")) == 1
          and "w_prunable" not in git(["worktree", "list"], repo).stdout)
    led = led_saved

    # rule 9 for a worktree: an error raised right after `git worktree move` into the quarantine
    w_boom = wt("w_boom", "b-boom")
    led9w = os.path.join(root, "ledger_rule9_wt.jsonl")
    try:
        DG.retire_worktree(repo, w_boom, {"head": "unused", "branch": "b-boom"}, "unused", led9w, 0,
                           hooks={"after_isolate": boom})
        stop9w = None
    except DG.StopRun as e:
        stop9w = str(e)
    wq9 = [n for n in (os.listdir(wq) if os.path.isdir(wq) else []) if n.endswith("w_boom")]
    check("an unexpected error after isolation (worktree): StopRun, the worktree STAYS ISOLATED with a kept_isolated "
          "row naming the error (%s)" % str(stop9w)[:60],
          bool(stop9w) and "unexpected error: RuntimeError" in stop9w and len(wq9) == 1 and not os.path.exists(w_boom)
          and any("unexpected error: RuntimeError" in x["why"] for x in rows(led9w, "kept_isolated")))

    # prune failure controls, on a fresh prunable entry
    pr = os.path.join(root, "prune_more")
    git(["worktree", "add", "-b", "b-pm", os.path.join(pr, "w"), "main"], repo)
    shutil.rmtree(os.path.join(pr, "w"))

    def fake_git(results):
        def f(args, cwd, timeout=120):
            for key, val in results.items():
                if list(args) == list(key):
                    return val
            return real_git(args, cwd, timeout)
        return f

    pled = os.path.join(root, "prune_ledger.jsonl")
    DG._git = fake_git({("worktree", "prune", "--dry-run", "-v"): (1, "", "boom")})
    n, why = DG.safe_prune(repo, pled)
    DG._git = fake_git({("worktree", "prune", "--dry-run", "-v"): (0, "Removing worktrees/zzz: gitdir file points to nowhere\nnot a removal line\n", "")})
    n2, why2 = DG.safe_prune(repo, pled)
    dry = real_git(["worktree", "prune", "--dry-run", "-v"], repo)
    DG._git = fake_git({("worktree", "prune", "--dry-run", "-v"): dry, ("worktree", "prune"): (1, "", "cannot prune")})
    n3, why3 = DG.safe_prune(repo, pled)
    DG._git = real_git
    check("prune: a failed dry run, an unmatched line, a failed prune are reported, nothing claimed (%s | %s | %s)"
          % (why[:22], why2[:22], why3[:22]),
          n == n2 == n3 == 0 and why.startswith("failed: dry run") and why2.startswith("kept:")
          and why3.startswith("failed: prune") and "prune_more" in git(["worktree", "list"], repo).stdout)
    gone_parent = os.path.join(root, "gone_parent")
    git(["worktree", "prune"], repo)
    git(["worktree", "add", "-b", "b-gone", os.path.join(gone_parent, "w"), "main"], repo)
    shutil.rmtree(gone_parent)
    n4, why4 = DG.safe_prune(repo, pled)
    check("prune is skipped when an entry's parent folder is missing (%s)" % why4[:60],
          n4 == 0 and why4.startswith("kept: a pruned entry's parent folder is missing"))

    DG._git = fake_git({("worktree", "prune", "--dry-run", "-v"): (0, "Removing worktrees/zzz: gitdir file points to non-existent location\n", "")})
    n5, why5 = DG.safe_prune(repo, pled)
    DG._git = real_git
    check("prune: a dry-run entry with no matching record is kept, nothing pruned (%s)" % why5[:50],
          n5 == 0 and why5.startswith("kept: no gitdir record"))
    git(["worktree", "prune"], repo)
    git(["worktree", "add", "-b", "b-res", os.path.join(root, ".Codex", "wp", "w"), "main"], repo)
    shutil.rmtree(os.path.join(root, ".Codex", "wp", "w"))
    n6, why6 = DG.safe_prune(repo, pled)
    check("prune: a reserved path ('.Codex') is checked before any prune, nothing pruned (%s)" % why6[:60],
          n6 == 0 and why6.startswith("kept: a reserved path") and "b-res" in git(["worktree", "list"], repo).stdout)

    # ======================================================================= launch
    st = os.path.join(root, "state.json")
    spawned = []

    def launcher(cmd):
        spawned.append(os.path.exists(st) and json.load(open(st)).get("reserved_at") is not None)
        time.sleep(0.5)                                  # hold the window open for an interleaved second launch
        return type("P", (), {"pid": 7})()

    results = []
    threads = [threading.Thread(target=lambda: results.append(DG.maybe_launch(usage=SHORT, launch=launcher, state=st)))
               for _ in range(2)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    check("launch: two interleaved launches spawn once, the reservation on disk before the spawn (%s, %s)"
          % (spawned, [bool(x) for x in results]), spawned == [True] and sum(bool(x) for x in results) == 1)
    b = DG.maybe_launch(usage=SHORT, launch=launcher, state=st)
    check("launch: no second spawn within 6 h", b is None and len(spawned) == 1)
    st2 = os.path.join(root, "state2.json")
    held = DG.OSLock(st2 + ".lock")
    held.acquire()
    c = DG.maybe_launch(usage=SHORT, launch=launcher, state=st2)
    held.release()
    check("launch: a launch lock held by another writer means no spawn (%s)" % c, c is None and len(spawned) == 1)
    write(os.path.join(root, "state3.json"), "{not json")
    d = DG.maybe_launch(usage=SHORT, launch=launcher, state=os.path.join(root, "state3.json"))
    e = DG.maybe_launch(usage=SHORT, launch=launcher, state=os.path.join(root, "ledger_is_dir"))
    check("launch: an unreadable or unwritable reservation means no spawn (%s | %s)" % (d, e),
          len(spawned) == 1 and d and "could not be read" in d and e and "not started" in e)
    f = DG.maybe_launch(now=time.time() + 7 * 3600, usage=ROOMY, launch=launcher, state=st)
    check("launch: nothing with room", f is None and len(spawned) == 1)

    # ======================================================================= history
    p = subprocess.run([sys.executable, os.path.join(HERE, "ops", "disk_guard_2026-12-18", "run_as_written_dg1.py")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    last = (p.stdout.strip().splitlines() or ["?"])[-1]
    check("history: DG1 exactly as written still runs against the guard exactly as written (%s)" % last,
          last == "DG1 10/10 passed")
except Exception as e:
    # T2 (quorum dg2-nostore-v1): an exception escaping the suite is a named FAIL, and the summary still prints
    traceback.print_exc()
    check("the suite itself raised %s: %s" % (type(e).__name__, str(e)[:120]), False)
finally:
    DG._remove, DG._git = real_remove, real_git
    # T1: cleanup never raises over the result; a failure is reported, not hidden
    if os.path.isdir(os.path.join(root, "repo")):
        try:
            subprocess.run(["git", "worktree", "unlock", os.path.join(root, "wts", "w_locked")],
                           cwd=os.path.join(root, "repo"), capture_output=True)
        except OSError as e:
            print("note: cleanup could not unlock w_locked: %s" % e)
    shutil.rmtree(root, ignore_errors=True)

print("DG2 %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)

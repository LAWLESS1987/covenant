#!/usr/bin/env python3
"""tools/disk_guard.py -- free disk space on a node only where a removal is recoverable and recorded first (A565).

WHY. 2026-12-18 the laptop's C: reached 0 bytes free; the watchdog's disk row warned hourly and nothing acted. The
first version of this guard (kept as written: ops/disk_guard_2026-12-18/disk_guard.py.as-written-14c54444, branch
disk-guard-as-written-2026-12-18) claimed it cleared only what could not be lost. Codex's review the same day, which
Claude reproduced, found that false (tombstone A565-GUARD-NOTHING-LOST-2026-12-18):
  * a repository two folders down, and fresh content under an old folder, were selected for deletion;
  * a worktree under ".CODEX" (capitals), one holding only ignored files, and one whose branch was gone from the
    remote (stale local tracking) were selected -- and `git worktree remove` without --force deletes ignored files;
  * the record was written after the removal.
This version is the repair, designed with Codex (reviewed with Gemini) in the shared exchange.

THE RULES, for every removal, --force included (force lifts only the free-space gate, never a protection):
  1. One run at a time: an exclusive OS lock on logs/disk_guard.lock, released by the OS if the run dies.
  2. A protection that cannot be checked is a keep. Unreadable, a reparse point (junction, symlink, mount point;
     FILE_ATTRIBUTE_REPARSE_POINT on Windows) anywhere inside, a .git directory or file at any depth, any entry newer
     than the age line at any depth: kept, and recorded as kept. Reparse points are never followed.
  3. Isolate, then re-check: the item is moved atomically (same-volume rename; `git worktree move` for a worktree) to
     a quarantine folder beside it, and every check runs again on the isolated item. If anything changed, it is moved
     back. A change between the check and the act cannot reach the delete.
  4. Recovery is verified before removal, by a real round trip:
       temp      the item is archived to the recovery store (--recovery DIR, or COVENANT_DISK_GUARD_RECOVERY), the
                 archive is fsynced, then extracted to a scratch folder and every file compared by sha256 with the
                 original. No recovery store, an unwritable one, or a failed comparison: refused, item restored.
       worktree  its branch must exist on the remote itself at exactly its HEAD (`git ls-remote`, never a local
                 tracking ref), or HEAD must be an ancestor of the remote's main as ls-remote reports it; and
                 `git status --porcelain --ignored --untracked-files=all` must be empty, so the worktree is exactly
                 that commit's tree. A detached HEAD, a reserved folder (".codex" in any case, as any ancestor), a
                 locked or prunable worktree, or the main checkout: kept.
  5. The record comes first: a ledger row (logs/disk_guard.jsonl) is written, flushed and fsynced BEFORE each removal,
     naming the item, the recovery evidence and why. If it cannot be written, nothing is removed and the run stops.
  6. `git worktree prune` only after its dry run is recorded the same way, and never when an entry's parent folder is
     missing (an unmounted drive would look the same).
  7. Rejected items are kept. Nothing outside the temp folder and this repository's worktrees is ever touched:
     repositories, branches, models, downloads and media are decisions, not cleanup.
Recovery archives are never deleted by this tool.

    python tools/disk_guard.py                          # one line: free space and what a run would do
    python tools/disk_guard.py --clean [--recovery DIR] # act, if free space is short (under PRESSURE_GB)
    python tools/disk_guard.py --clean --force ...      # act with room too; protections unchanged

The watchdog starts it (maybe_launch) when free space is under the WARN line, at most once every RELAUNCH_S; the
reservation is written durably before the process is spawned, so a failed state write cannot cause repeated launches.

What this cannot see: other repositories' worktrees, other drives, space held by running programs, and whether an
ignored file in a kept worktree matters (it is kept, so it is not lost).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRESSURE_GB = 20.0                 # the watchdog's WARN line (covenant_watchdog._disk_reading)
TEMP_AGE_DAYS = 7                  # Windows' own Disk Cleanup default for temporary files
WORKTREE_AGE_DAYS = 7
LEDGER = os.path.join(HERE, "logs", "disk_guard.jsonl")
STATE = os.path.join(HERE, "logs", "disk_guard_state.json")
LOCK = os.path.join(HERE, "logs", "disk_guard.lock")
RELAUNCH_S = 6 * 3600
TEMP_KEEP = {"claude"}             # Claude Code's own temp folder
RESERVED = {".codex"}              # another agent's workspace, matched case-insensitively
QUARANTINE = ".disk_guard_quarantine"
RECOVERY_ENV = "COVENANT_DISK_GUARD_RECOVERY"
FILE_ATTRIBUTE_REPARSE_POINT = 0x400


class StopRun(Exception):
    """The durable record or the lock failed: stop before anything else is removed."""


# ---------------------------------------------------------------------------------------------------- primitives
def free_gb(path, usage=shutil.disk_usage):
    try:
        return usage(path).free / 2 ** 30
    except OSError:
        return None


def is_reparse(path):
    """True for a symlink, junction or other reparse point (never followed). Unreadable counts as True."""
    try:
        st = os.lstat(path)
    except OSError:
        return True
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT)


def scan(path, cutoff, allow_top_git=False):
    """(ok, reason, files): walk without following anything. Keep (ok False) on a reparse point, a .git at any depth
    (the top-level .git file of a worktree when allow_top_git), an entry modified at or after cutoff, or an error."""
    files = []
    if is_reparse(path):
        return False, "reparse point", files
    try:
        # A worktree's own folder and its top-level .git file are rewritten by git itself (`git worktree move`
        # rewrites the pointer), so for a worktree (allow_top_git) freshness is read from its contents only.
        if not allow_top_git and os.lstat(path).st_mtime >= cutoff:
            return False, "fresh", files
    except OSError:
        return False, "unreadable", files
    if not os.path.isdir(path):
        return True, "", [path]
    stack = [(path, 0)]
    while stack:
        d, depth = stack.pop()
        try:
            entries = list(os.scandir(d))
        except OSError:
            return False, "unreadable", files
        for e in entries:
            if e.name == ".git":
                if allow_top_git and depth == 0 and not is_reparse(e.path) and os.path.isfile(e.path):
                    continue                            # the worktree's own pointer file
                return False, "holds git", files
            if is_reparse(e.path):
                return False, "reparse point", files
            try:
                st = os.lstat(e.path)
            except OSError:
                return False, "unreadable", files
            if st.st_mtime >= cutoff:
                return False, "fresh", files
            if stat.S_ISDIR(st.st_mode):
                stack.append((e.path, depth + 1))
            else:
                files.append(e.path)
    return True, "", files


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def durable_append(path, rec):
    """Append one JSON row and fsync it. True only when the bytes are on disk."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(rec, t=time.strftime("%Y-%m-%dT%H:%M:%S"))) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return True
    except OSError:
        return False


def durable_write_json(path, obj):
    """Write a JSON file atomically and durably (temp, fsync, replace). True on success."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = "%s.%s.tmp" % (path, uuid.uuid4().hex[:8])
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(obj, fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        return True
    except OSError:
        return False


class OSLock:
    """An exclusive, non-blocking lock held by the OS on an open file: a crashed run releases it."""

    def __init__(self, path=LOCK):
        self.path, self.fh = path, None

    def acquire(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            self.fh = open(self.path, "a+b")
            if os.name == "nt":
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            if self.fh:
                self.fh.close()
                self.fh = None
            return False

    def release(self):
        if not self.fh:
            return
        try:
            if os.name == "nt":
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        self.fh.close()
        self.fh = None


def _git(args, cwd, timeout=120):
    try:
        r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return r.returncode, r.stdout, r.stderr
    except Exception as e:                              # noqa: BLE001
        return 99, "", str(e)


# ---------------------------------------------------------------------------------------------------- temp
def temp_candidates(tmp, now=None, age_days=TEMP_AGE_DAYS):
    """([(path, files)] to retire, [(path, reason)] kept). Top-level names in TEMP_KEEP, covenant_one's staging and the
    quarantine are never considered."""
    now = time.time() if now is None else now
    cutoff = now - age_days * 86400
    out, kept = [], []
    try:
        entries = list(os.scandir(tmp))
    except OSError:
        return out, kept
    for e in entries:
        if e.name in TEMP_KEEP or e.name.startswith("covenant_one_") or e.name == QUARANTINE:
            continue
        ok, why, files = scan(e.path, cutoff)
        (out if ok else kept).append((e.path, files) if ok else (e.path, why))
    return out, kept


def _archive(src, files, recovery):
    """Zip src's files into the recovery store, fsync it, and return (archive_path, manifest)."""
    os.makedirs(recovery, exist_ok=True)
    name = "%s_%s.zip" % (time.strftime("%Y%m%dT%H%M%S"), uuid.uuid4().hex[:8])
    final = os.path.join(recovery, name)
    tmp = final + ".partial"
    base = os.path.dirname(src)
    manifest = []
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as z:
        for f in files:
            rel = os.path.relpath(f, base).replace(os.sep, "/")
            z.write(f, rel)
            manifest.append({"rel": rel, "sha256": sha256(f), "bytes": os.path.getsize(f)})
        if not files and os.path.isdir(src):
            z.writestr(os.path.relpath(src, base).replace(os.sep, "/") + "/", "")
    with open(tmp, "rb+") as fh:
        os.fsync(fh.fileno())
    os.replace(tmp, final)
    return final, manifest


def verify_restore(archive, manifest, scratch_root):
    """Extract the archive to a scratch folder and compare every file's sha256 with the manifest. True or False."""
    scratch = os.path.join(scratch_root, "verify_" + uuid.uuid4().hex[:8])
    try:
        with zipfile.ZipFile(archive) as z:
            z.extractall(scratch)
        for m in manifest:
            p = os.path.join(scratch, *m["rel"].split("/"))
            if not os.path.isfile(p) or sha256(p) != m["sha256"]:
                return False
        return True
    except (OSError, zipfile.BadZipFile):
        return False
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _remove(path):
    if os.path.isdir(path) and not is_reparse(path):
        shutil.rmtree(path)
    else:
        os.remove(path)


def retire_temp(path, recovery, ledger, cutoff, hooks=None):
    """Isolate, re-check, archive, verify the round trip, record durably, then remove. Returns (removed, reason).
    Raises StopRun when the record cannot be written (the item is restored first)."""
    hooks = hooks or {}
    if not recovery:
        return False, "no recovery store"
    try:
        os.makedirs(recovery, exist_ok=True)
        probe = os.path.join(recovery, ".probe_" + uuid.uuid4().hex[:6])
        with open(probe, "wb") as fh:
            fh.write(b"ok")
            fh.flush()
            os.fsync(fh.fileno())
        os.remove(probe)
    except OSError:
        return False, "recovery store unavailable"
    qdir = os.path.join(os.path.dirname(path), QUARANTINE)
    iso = os.path.join(qdir, uuid.uuid4().hex[:12] + "_" + os.path.basename(path))
    try:
        os.makedirs(qdir, exist_ok=True)
        os.rename(path, iso)                            # atomic on the same volume
    except OSError:
        return False, "could not isolate"

    def put_back(reason):
        try:
            os.rename(iso, path)
            return False, reason
        except OSError:
            return False, reason + "; left isolated at " + iso

    if hooks.get("after_isolate"):
        hooks["after_isolate"](iso)
    ok, why, files = scan(iso, cutoff)
    if not ok:
        return put_back("changed after selection: " + why)
    try:
        archive, manifest = _archive(iso, files, recovery)
    except OSError as e:
        return put_back("archive failed: %s" % e)
    if hooks.get("after_archive"):
        hooks["after_archive"](archive)
    if not verify_restore(archive, manifest, recovery):
        return put_back("restore round trip failed")
    rec = {"kind": "temp", "path": path, "isolated": iso, "archive": archive, "archive_sha256": sha256(archive),
           "files": len(manifest), "bytes": sum(m["bytes"] for m in manifest),
           "why": "temp item untouched %d+ days; archive restored and matched by sha256" % TEMP_AGE_DAYS}
    if not durable_append(ledger, rec):
        put_back("ledger unavailable")
        raise StopRun("ledger unavailable before removing " + path)
    try:
        _remove(iso)
    except OSError as e:
        return False, "removal failed after record (archive kept): %s" % e
    return True, archive


# ---------------------------------------------------------------------------------------------------- worktrees
def worktrees(repo):
    rc, out, _ = _git(["worktree", "list", "--porcelain"], repo)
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


def _reserved(path):
    parts = os.path.normcase(os.path.abspath(path)).replace("\\", "/").split("/")
    return any(p.casefold() in RESERVED for p in parts)


def remote_has(repo, head, branch):
    """(True, evidence) only when the remote itself holds HEAD: its branch at exactly HEAD, or HEAD an ancestor of
    the remote's main (as ls-remote reports it, with that commit present here)."""
    if not head or not branch:
        return False, "detached or unnamed"
    rc, out, _ = _git(["ls-remote", "origin", "refs/heads/" + branch, "refs/heads/main"], repo, timeout=60)
    if rc:
        return False, "remote unreachable"
    refs = {}
    for line in out.splitlines():
        sha, _, ref = line.partition("\t")
        refs[ref.strip()] = sha.strip()
    if refs.get("refs/heads/" + branch) == head:
        return True, "remote %s at %s" % (branch, head[:12])
    main = refs.get("refs/heads/main")
    if main and _git(["cat-file", "-e", main + "^{commit}"], repo)[0] == 0 and \
            _git(["merge-base", "--is-ancestor", head, main], repo)[0] == 0:
        return True, "ancestor of remote main %s" % main[:12]
    return False, "not on the remote"


def _exact_tree(path):
    rc, out, _ = _git(["status", "--porcelain", "--ignored", "--untracked-files=all"], path)
    if rc:
        return False, "status failed"
    return (not out.strip()), ("" if not out.strip() else "has changes, untracked or ignored files")


def worktree_candidates(repo, now=None, age_days=WORKTREE_AGE_DAYS):
    """([(path, branch, head, evidence)] removable, [(path, reason)] kept)."""
    now = time.time() if now is None else now
    cutoff = now - age_days * 86400
    main = os.path.normcase(os.path.abspath(repo))
    out, kept = [], []
    for i, w in enumerate(worktrees(repo)):
        p = w.get("worktree") or ""
        if i == 0 or os.path.normcase(os.path.abspath(p)) == main:
            continue
        if _reserved(p):
            kept.append((p, "reserved")); continue
        if "locked" in w:
            kept.append((p, "locked")); continue
        if "prunable" in w or not os.path.isdir(p):
            kept.append((p, "prunable (metadata only)")); continue
        ok, why, _files = scan(p, cutoff, allow_top_git=True)
        if not ok:
            kept.append((p, why)); continue
        ok, why = _exact_tree(p)
        if not ok:
            kept.append((p, why)); continue
        branch = (w.get("branch") or "").replace("refs/heads/", "") or None
        head = w.get("HEAD") if isinstance(w.get("HEAD"), str) else None
        ok, ev = remote_has(repo, head, branch)
        if not ok:
            kept.append((p, ev)); continue
        out.append((p, branch, head, ev))
    return out, kept


def retire_worktree(repo, path, branch, head, evidence, ledger, cutoff, hooks=None):
    """Move the worktree to quarantine (git worktree move), re-check it there, record durably, then remove it."""
    hooks = hooks or {}
    qdir = os.path.join(os.path.dirname(path), QUARANTINE)
    iso = os.path.join(qdir, uuid.uuid4().hex[:12] + "_" + os.path.basename(path))
    try:
        os.makedirs(qdir, exist_ok=True)
    except OSError:
        return False, "could not make quarantine"
    rc, _, err = _git(["worktree", "move", path, iso], repo)
    if rc:
        return False, "could not isolate: " + err.strip()[:120]

    def put_back(reason):
        rc2, _, err2 = _git(["worktree", "move", iso, path], repo)
        return False, reason if rc2 == 0 else reason + "; left isolated at " + iso + " (" + err2.strip()[:80] + ")"

    if hooks.get("after_isolate"):
        hooks["after_isolate"](iso)
    ok, why, _f = scan(iso, cutoff, allow_top_git=True)
    if not ok:
        return put_back("changed after selection: " + why)
    ok, why = _exact_tree(iso)
    if not ok:
        return put_back("changed after selection: " + why)
    ok, ev = remote_has(repo, head, branch)
    if not ok:
        return put_back("recovery no longer verified: " + ev)
    rec = {"kind": "worktree", "path": path, "isolated": iso, "branch": branch, "head": head, "recovery": ev,
           "why": "exact tree of a commit the remote holds; unused %d+ days" % WORKTREE_AGE_DAYS}
    if not durable_append(ledger, rec):
        put_back("ledger unavailable")
        raise StopRun("ledger unavailable before removing " + path)
    rc, _, err = _git(["worktree", "remove", iso], repo)
    if rc:
        return put_back("git refused removal: " + err.strip()[:120])
    return True, ev


def safe_prune(repo, ledger):
    """Record `git worktree prune`'s dry run durably, then prune -- never when an entry's parent folder is gone."""
    rc, out, err = _git(["worktree", "prune", "--dry-run", "-v"], repo)
    lines = [l for l in (out + err).splitlines() if l.strip()]
    if not lines:
        return 0, "nothing to prune"
    for w in worktrees(repo):
        p = w.get("worktree") or ""
        if ("prunable" in w or not os.path.isdir(p)) and not os.path.isdir(os.path.dirname(p) or "."):
            return 0, "kept: a pruned entry's parent folder is missing (unmounted?): " + p
    if not durable_append(ledger, {"kind": "prune", "dry_run": lines, "why": "metadata of worktrees already gone"}):
        raise StopRun("ledger unavailable before prune")
    _git(["worktree", "prune"], repo)
    return len(lines), "pruned"


# ---------------------------------------------------------------------------------------------------- the run
def clean(repo=HERE, tmp=None, recovery=None, now=None, force=False, usage=shutil.disk_usage, ledger=LEDGER,
          lock_path=LOCK, hooks=None):
    tmp = tmp or tempfile.gettempdir()
    recovery = recovery if recovery is not None else os.environ.get(RECOVERY_ENV)
    now = time.time() if now is None else now
    res = {"free_gb_before": free_gb(repo, usage), "acted": False, "temp_removed": 0, "worktrees_removed": 0,
           "pruned": 0, "kept": [], "stopped": None}
    if not force and (res["free_gb_before"] is None or res["free_gb_before"] >= PRESSURE_GB):
        return res
    lock = OSLock(lock_path)
    if not lock.acquire():
        res["stopped"] = "another run holds the lock"
        return res
    res["acted"] = True
    try:
        cands, kept = temp_candidates(tmp, now)
        res["kept"] += [{"path": p, "why": w} for p, w in kept]
        for p, _files in cands:
            done, why = retire_temp(p, recovery, ledger, now - TEMP_AGE_DAYS * 86400, hooks)
            if done:
                res["temp_removed"] += 1
            else:
                res["kept"].append({"path": p, "why": why})
        res["pruned"], _ = safe_prune(repo, ledger)
        wcands, wkept = worktree_candidates(repo, now)
        res["kept"] += [{"path": p, "why": w} for p, w in wkept]
        for p, br, head, ev in wcands:
            done, why = retire_worktree(repo, p, br, head, ev, ledger, now - WORKTREE_AGE_DAYS * 86400, hooks)
            if done:
                res["worktrees_removed"] += 1
            else:
                res["kept"].append({"path": p, "why": why})
    except StopRun as e:
        res["stopped"] = str(e)
    finally:
        lock.release()
    res["free_gb_after"] = free_gb(repo, usage)
    return res


def maybe_launch(now=None, usage=shutil.disk_usage, launch=None, state=STATE):
    """For the watchdog's hourly pass: when space is short and no run was reserved in RELAUNCH_S, reserve DURABLY,
    then spawn one --clean. A reservation that cannot be written means no spawn. Never raises, never waits."""
    try:
        now = time.time() if now is None else now
        g = free_gb(HERE, usage)
        if g is None or g >= PRESSURE_GB:
            return None
        try:
            with open(state, encoding="utf-8") as fh:
                last = float(json.load(fh).get("reserved_at", 0))
        except (OSError, ValueError):
            last = 0.0
        if now - last < RELAUNCH_S:
            return None
        if not durable_write_json(state, {"reserved_at": now, "free_gb": round(g, 1)}):
            return "disk guard not started: its launch reservation could not be written"
        cmd = [sys.executable, os.path.join(HERE, "tools", "disk_guard.py"), "--clean"]
        if launch is None:
            import covenant_quiet
            p = covenant_quiet.popen_survivor(cmd, cwd=HERE)
        else:
            p = launch(cmd)
        durable_write_json(state, {"reserved_at": now, "free_gb": round(g, 1), "pid": getattr(p, "pid", None)})
        return "disk short (%.1f GB free): started tools/disk_guard.py --clean" % g
    except Exception as e:                              # noqa: BLE001
        return "disk guard could not start: %s: %s" % (type(e).__name__, e)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", action="store_true")
    ap.add_argument("--force", action="store_true", help="act with room too; protections are unchanged")
    ap.add_argument("--recovery", default=None, help="recovery store for temp archives (or %s)" % RECOVERY_ENV)
    a = ap.parse_args(argv)
    if a.clean:
        print(json.dumps(clean(recovery=a.recovery, force=a.force)))
        return 0
    g = free_gb(HERE)
    t, tk = temp_candidates(tempfile.gettempdir())
    w, wk = worktree_candidates(HERE)
    print("disk_guard: %s GB free (acts under %.0f); a run would retire %d temp items (%s) and %d worktrees; "
          "keeps %d temp and %d worktrees" % ("?" if g is None else "%.1f" % g, PRESSURE_GB, len(t),
                                            "needs a recovery store" if not os.environ.get(RECOVERY_ENV) else "store set",
                                            len(w), len(tk), len(wk)))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    sys.exit(main())

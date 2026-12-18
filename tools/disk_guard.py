#!/usr/bin/env python3
"""tools/disk_guard.py -- free disk space on a node only where a removal is recoverable and recorded first (A565).

WHY. 2026-12-18 the laptop's C: reached 0 bytes free; the watchdog's disk row warned hourly and nothing acted. The
first version of this guard (kept as written: ops/disk_guard_2026-12-18/disk_guard.py.as-written-14c54444, branch
disk-guard-as-written-2026-12-18) made a claim Codex's review showed false (tombstone
A565-GUARD-NOTHING-LOST-2026-12-18): it selected a repository two folders down, fresh content under an old folder,
".CODEX" worktrees, worktrees holding only ignored files, and stale-tracking worktrees, and it recorded after removing
-- and `git worktree remove` without --force deletes ignored files. This is the repair, designed with Codex (with
Gemini's review) in the shared exchange, over two review rounds.

THE RULES, for every removal, --force included (force lifts only the free-space gate, never a protection):
  1. One run at a time: an exclusive OS lock on logs/disk_guard.lock, released by the OS if the run dies.
  2. Fail closed. Kept, and recorded as kept: anything unreadable; any reparse point (junction, symlink, mount point;
     FILE_ATTRIBUTE_REPARSE_POINT on Windows) inside an item, or as an ancestor of the temp folder, the quarantine or
     the recovery store; ".git" in any case at any depth, or a bare-repository layout (HEAD + objects/ + refs/); a
     reserved name (".codex", any case) at any depth; any entry newer than the age line at any depth.
  3. Isolate, then re-check: the item is moved atomically (same-volume rename; `git worktree move` for a worktree) to
     a quarantine folder beside it, and every check runs again on the isolated item; moved back if anything changed.
  4. Recovery is verified before removal, by a real round trip:
       temp      archived (files AND every folder, empty ones included) to the recovery store (--recovery DIR, or
                 COVENANT_DISK_GUARD_RECOVERY), fsynced, extracted to scratch, and every path and file sha256 compared.
       worktree  the remote itself holds HEAD (`git ls-remote`: its branch at HEAD, or HEAD an ancestor of the remote's
                 main), `status --porcelain --ignored --untracked-files=all` is empty, no file is marked
                 assume-unchanged or skip-worktree (`git ls-files -v`), and after the remote call the worktree's
                 HEAD, branch, lock and path set are read again and must be unchanged.
  5. The record comes first: a ledger row (logs/disk_guard.jsonl), flushed and fsynced, before each removal. If it
     cannot be written, the item is put back and the run stops.
  6. Final identity check, immediately before the removal: the isolated item's complete path set and every file's
     sha256 (a worktree: HEAD, branch, lock, status, flags, path set) must equal what was verified. On any difference,
     or when that cannot be told, nothing is removed and the item STAYS ISOLATED in the quarantine, recorded.
  7. `git worktree prune` only after its dry run succeeded, every line matched a known entry whose folder is gone but
     whose parent exists, and the dry run is recorded; a failed dry run or prune is reported as failed, never as done.
  8. The watchdog's launch: read and reservation happen under an OS lock (two writers cannot both reserve), and the
     reservation is fsynced before the spawn; an unwritable or unreadable reservation means no spawn.
  9. An error the steps above do not anticipate (any Exception; KeyboardInterrupt and SystemExit pass through)
     stops the run, loudly: an item already isolated STAYS in the quarantine with a kept_isolated row naming the
     error and where it was raised; one not yet isolated gets an "error" row. Nothing is moved back blind.
     (Quorum dg2-nostore-v1, 2026-12-18: Cipher, Tetsu's voice and the 7B coder; a mutation had left an item
     isolated with no row.)
Rejected items are kept; recovery archives are never deleted by this tool; nothing outside the temp folder and this
repository's worktrees is touched.

    python tools/disk_guard.py                          # one line: free space and what a run would do
    python tools/disk_guard.py --clean [--recovery DIR] # act, if free space is short (under PRESSURE_GB)
    python tools/disk_guard.py --clean --force ...      # act with room too; protections unchanged

REMAINING LIMITS, stated: between the final identity check and the delete there is no atomic delete-if-unchanged on
these filesystems, so a writer that finds the quarantine folder in that instant is not excluded (the quarantine name
is random and the window is one call); other repositories' worktrees, other drives and space held by running programs
are not seen; an ignored file in a kept worktree is kept, not judged.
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
import traceback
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
RESERVED = {".codex"}              # another agent's workspace, matched case-insensitively, at any depth
QUARANTINE = ".disk_guard_quarantine"
STAGE_PREFIX = "covenant_one_"     # covenant_one's live staging copies prune themselves (A547)
RECOVERY_ENV = "COVENANT_DISK_GUARD_RECOVERY"
FILE_ATTRIBUTE_REPARSE_POINT = 0x400


class StopRun(Exception):
    """The durable record failed: stop before anything else is removed."""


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


def reparse_ancestor(path):
    """True when path or any existing ancestor is a reparse point (or cannot be read)."""
    p = os.path.abspath(path)
    while True:
        if os.path.lexists(p) and is_reparse(p):
            return True
        parent = os.path.dirname(p)
        if parent == p:
            return False
        p = parent


def _is_git_name(name):
    return name.casefold() == ".git"


def _looks_bare(path):
    try:
        names = {n.casefold() for n in os.listdir(path)}
    except OSError:
        return True
    return "head" in names and "objects" in names and "refs" in names


def scan(path, cutoff, allow_top_git=False):
    """(ok, reason, entries): walk without following anything; entries is the complete path set as
    [(path, "dir"|"file")], the item itself included. Keep (ok False) on any protection in the rules above. With
    allow_top_git (a worktree), the worktree's own top-level .git pointer file and its folder's own date are exempt:
    git rewrites both itself."""
    entries = []
    if is_reparse(path):
        return False, "reparse point", entries
    try:
        st = os.lstat(path)
    except OSError:
        return False, "unreadable", entries
    if not allow_top_git and st.st_mtime >= cutoff:
        return False, "fresh", entries
    if os.path.basename(path).casefold() in RESERVED:
        return False, "reserved", entries
    if _is_git_name(os.path.basename(path)):
        return False, "holds git", entries              # a .git folder OR pointer file, before the file return
    if not stat.S_ISDIR(st.st_mode):
        return True, "", [(path, "file")]
    if _looks_bare(path):
        return False, "holds git", entries
    entries.append((path, "dir"))
    stack = [(path, 0)]
    while stack:
        d, depth = stack.pop()
        try:
            children = list(os.scandir(d))
        except OSError:
            return False, "unreadable", entries
        for e in children:
            if _is_git_name(e.name):
                if allow_top_git and depth == 0 and not is_reparse(e.path) and os.path.isfile(e.path):
                    continue                            # the worktree's own pointer file
                return False, "holds git", entries
            if e.name.casefold() in RESERVED:
                return False, "reserved", entries
            if is_reparse(e.path):
                return False, "reparse point", entries
            try:
                est = os.lstat(e.path)
            except OSError:
                return False, "unreadable", entries
            if est.st_mtime >= cutoff:
                return False, "fresh", entries
            if stat.S_ISDIR(est.st_mode):
                if _looks_bare(e.path):
                    return False, "holds git", entries
                entries.append((e.path, "dir"))
                stack.append((e.path, depth + 1))
            else:
                entries.append((e.path, "file"))
    return True, "", entries


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def identity(root, entries):
    """The complete path set and file digests, relative to root's parent: {rel: "dir" | sha256}."""
    base = os.path.dirname(root)
    out = {}
    for p, kind in entries:
        rel = os.path.relpath(p, base).replace(os.sep, "/")
        out[rel] = "dir" if kind == "dir" else sha256(p)
    return out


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
    """An exclusive, non-blocking lock held by the OS on an open file: a crashed holder releases it."""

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


def _keep_isolated(ledger, path, iso, why):
    """When unsure, the item stays in the quarantine: never deleted, never blindly moved back."""
    durable_append(ledger, {"kind": "kept_isolated", "path": path, "isolated": iso, "why": why})
    return False, "kept isolated at %s: %s" % (iso, why)


# ---------------------------------------------------------------------------------------------------- temp
def temp_candidates(tmp, now=None, age_days=TEMP_AGE_DAYS):
    """([(path, entries)] to retire, [(path, reason)] kept)."""
    now = time.time() if now is None else now
    cutoff = now - age_days * 86400
    out, kept = [], []
    try:
        children = list(os.scandir(tmp))
    except OSError:
        return out, kept
    keep = {k.casefold() for k in TEMP_KEEP}
    for e in children:
        n = e.name.casefold()                           # Windows names are case-insensitive (Codex, 18:29Z)
        if n in keep or n.startswith(STAGE_PREFIX.casefold()) or n == QUARANTINE.casefold():
            continue
        ok, why, entries = scan(e.path, cutoff)
        (out if ok else kept).append((e.path, entries) if ok else (e.path, why))
    return out, kept


def _archive(src, entries, recovery):
    """Zip src's complete path set (folders included) into the recovery store, fsync it; (archive, manifest)."""
    os.makedirs(recovery, exist_ok=True)
    final = os.path.join(recovery, "%s_%s.zip" % (time.strftime("%Y%m%dT%H%M%S"), uuid.uuid4().hex[:8]))
    tmp = final + ".partial"
    base = os.path.dirname(src)
    manifest = identity(src, entries)
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as z:
        for p, kind in entries:
            rel = os.path.relpath(p, base).replace(os.sep, "/")
            if kind == "dir":
                z.writestr(rel + "/", "")
            else:
                z.write(p, rel)
    with open(tmp, "rb+") as fh:
        os.fsync(fh.fileno())
    os.replace(tmp, final)
    return final, manifest


def verify_restore(archive, manifest, scratch_root):
    """Extract the archive to scratch; the complete path set and every file sha256 must equal the manifest."""
    scratch = os.path.join(scratch_root, "verify_" + uuid.uuid4().hex[:8])
    try:
        with zipfile.ZipFile(archive) as z:
            z.extractall(scratch)
        got = {}
        for dp, dn, fn in os.walk(scratch):
            for d in dn:
                got[os.path.relpath(os.path.join(dp, d), scratch).replace(os.sep, "/")] = "dir"
            for f in fn:
                p = os.path.join(dp, f)
                got[os.path.relpath(p, scratch).replace(os.sep, "/")] = sha256(p)
        return got == manifest
    except (OSError, zipfile.BadZipFile):
        return False
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _remove(path):
    if os.path.isdir(path) and not is_reparse(path):
        shutil.rmtree(path)
    else:
        os.remove(path)


def _store_ok(recovery):
    if not recovery:
        return False, "no recovery store"
    if reparse_ancestor(recovery):
        return False, "recovery store under a reparse point"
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
    return True, ""


def _unexpected(ledger, path, track, e):
    """Rule 9: an error no step anticipated. Record it (kept_isolated if the item was isolated, else an error row)
    and stop the run; never move an item back blind."""
    tb = [l.strip() for l in traceback.format_exc().strip().splitlines()[-3:]]
    why = "unexpected error: %s: %s | %s" % (type(e).__name__, str(e)[:160], " / ".join(tb))
    if track.get("iso"):
        _keep_isolated(ledger, path, track["iso"], why)
    else:
        durable_append(ledger, {"kind": "error", "path": path, "why": why})
    raise StopRun("%s (at %s)" % (why[:240], path)) from e


def retire_temp(path, recovery, ledger, cutoff, hooks=None):
    """Isolate, re-check, archive, verify the round trip, record durably, check identity again, then remove."""
    track = {}
    try:
        return _retire_temp(path, recovery, ledger, cutoff, hooks, track)
    except StopRun:
        raise
    except Exception as e:                              # rule 9
        _unexpected(ledger, path, track, e)


def _retire_temp(path, recovery, ledger, cutoff, hooks, track):
    hooks = hooks or {}
    ok, why = _store_ok(recovery)
    if not ok:
        return False, why
    qdir = os.path.join(os.path.dirname(path), QUARANTINE)
    if reparse_ancestor(os.path.dirname(path)) or (os.path.lexists(qdir) and is_reparse(qdir)):
        return False, "temp folder or quarantine under a reparse point"
    iso = os.path.join(qdir, uuid.uuid4().hex[:12] + "_" + os.path.basename(path))
    try:
        os.makedirs(qdir, exist_ok=True)
        os.rename(path, iso)                            # atomic on the same volume
    except OSError:
        return False, "could not isolate"
    track["iso"] = iso

    def put_back(reason):
        try:
            os.rename(iso, path)
            return False, reason
        except OSError:
            return _keep_isolated(ledger, path, iso, reason + "; could not move back")

    if hooks.get("after_isolate"):
        hooks["after_isolate"](iso)
    ok, why, entries = scan(iso, cutoff)
    if not ok:
        return put_back("changed after selection: " + why)
    try:
        archive, manifest = _archive(iso, entries, recovery)
    except OSError as e:
        return put_back("archive failed: %s" % e)
    if hooks.get("after_archive"):
        hooks["after_archive"](archive)
    if not verify_restore(archive, manifest, recovery):
        return put_back("restore round trip failed")
    rec = {"kind": "temp", "path": path, "isolated": iso, "archive": archive, "archive_sha256": sha256(archive),
           "paths": len(manifest), "files": sum(1 for v in manifest.values() if v != "dir"),
           "why": "temp item untouched %d+ days; archive restored and matched path by path" % TEMP_AGE_DAYS}
    if not durable_append(ledger, rec):
        put_back("ledger unavailable")
        raise StopRun("ledger unavailable before removing " + path)
    if hooks.get("before_remove"):
        hooks["before_remove"](iso)
    # The final identity check: the complete path set and every digest, now, must be what the archive holds.
    ok, why, entries2 = scan(iso, cutoff)
    try:
        same = ok and identity(iso, entries2) == manifest
    except OSError:
        same = False
    if not same:
        return _keep_isolated(ledger, path, iso, "changed after verification" + (": " + why if why else ""))
    try:
        _remove(iso)
    except OSError as e:
        return _keep_isolated(ledger, path, iso, "removal failed after the record (archive kept): %s" % e)
    return True, archive


# ---------------------------------------------------------------------------------------------------- worktrees
def worktrees(repo):
    rc, out, _ = _git(["worktree", "list", "--porcelain"], repo)
    if rc:
        return None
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


def _entry(repo, path):
    rows = worktrees(repo)
    if rows is None:
        return None
    want = os.path.normcase(os.path.abspath(path))
    for w in rows:
        if os.path.normcase(os.path.abspath(w.get("worktree") or "")) == want:
            return w
    return None


def _state(w):
    return {"head": w.get("HEAD") if isinstance(w.get("HEAD"), str) else None,
            "branch": (w.get("branch") or "").replace("refs/heads/", "") or None,
            "locked": "locked" in w, "prunable": "prunable" in w}


def _reserved(path):
    parts = os.path.abspath(path).replace("\\", "/").split("/")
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
    """The worktree is exactly its commit's tree: no change, no untracked or ignored file, no file git was told to
    stop watching (assume-unchanged, a lower-case tag in `ls-files -v`; skip-worktree, tag S)."""
    rc, out, _ = _git(["status", "--porcelain", "--ignored", "--untracked-files=all"], path)
    if rc:
        return False, "status failed"
    if out.strip():
        return False, "has changes, untracked or ignored files"
    rc, out, _ = _git(["ls-files", "-v"], path)
    if rc:
        return False, "ls-files failed"
    for line in out.splitlines():
        tag = line[:1]
        if tag == "S" or (tag.isalpha() and tag.islower()):
            return False, "has assume-unchanged or skip-worktree files"
    return True, ""


def _worktree_ok(repo, path, cutoff, expect=None):
    """(ok, reason, state, path_set) for a worktree at path; with expect, its state must equal expect."""
    w = _entry(repo, path)
    if w is None:
        return False, "not a known worktree (or list failed)", None, None
    st = _state(w)
    if expect is not None and st != expect:
        return False, "worktree changed: %s -> %s" % (expect, st), st, None
    if st["locked"]:
        return False, "locked", st, None
    if st["prunable"]:
        return False, "prunable (metadata only)", st, None
    ok, why, entries = scan(path, cutoff, allow_top_git=True)
    if not ok:
        return False, why, st, None
    ok, why = _exact_tree(path)
    if not ok:
        return False, why, st, None
    return True, "", st, {os.path.relpath(p, path).replace(os.sep, "/"): k for p, k in entries}


def worktree_candidates(repo, now=None, age_days=WORKTREE_AGE_DAYS):
    """([(path, state, evidence)] removable, [(path, reason)] kept)."""
    now = time.time() if now is None else now
    cutoff = now - age_days * 86400
    main = os.path.normcase(os.path.abspath(repo))
    out, kept = [], []
    rows = worktrees(repo)
    if rows is None:
        return out, [(repo, "worktree list failed")]
    for i, w in enumerate(rows):
        p = w.get("worktree") or ""
        if i == 0 or os.path.normcase(os.path.abspath(p)) == main:
            continue
        if _reserved(p):
            kept.append((p, "reserved")); continue
        if "locked" in w:
            kept.append((p, "locked")); continue
        if "prunable" in w or not os.path.isdir(p):
            kept.append((p, "prunable (metadata only)")); continue
        if reparse_ancestor(p):
            kept.append((p, "reparse point")); continue
        ok, why, st, _ids = _worktree_ok(repo, p, cutoff)
        if not ok:
            kept.append((p, why)); continue
        ok, ev = remote_has(repo, st["head"], st["branch"])
        if not ok:
            kept.append((p, ev)); continue
        ok, why, _st2, _ids = _worktree_ok(repo, p, cutoff, expect=st)     # re-read after the remote call
        if not ok:
            kept.append((p, why)); continue
        out.append((p, st, ev))
    return out, kept


def retire_worktree(repo, path, st, evidence, ledger, cutoff, hooks=None):
    """Move to quarantine (git worktree move), re-check there, verify the remote again, re-read the worktree, record
    durably, check identity once more, then remove. On any doubt after the record, it stays isolated."""
    track = {}
    try:
        return _retire_worktree(repo, path, st, evidence, ledger, cutoff, hooks, track)
    except StopRun:
        raise
    except Exception as e:                              # rule 9
        _unexpected(ledger, path, track, e)


def _retire_worktree(repo, path, st, evidence, ledger, cutoff, hooks, track):
    hooks = hooks or {}
    qdir = os.path.join(os.path.dirname(path), QUARANTINE)
    if reparse_ancestor(os.path.dirname(path)) or (os.path.lexists(qdir) and is_reparse(qdir)):
        return False, "quarantine under a reparse point"
    iso = os.path.join(qdir, uuid.uuid4().hex[:12] + "_" + os.path.basename(path))
    try:
        os.makedirs(qdir, exist_ok=True)
    except OSError:
        return False, "could not make quarantine"
    rc, _, err = _git(["worktree", "move", path, iso], repo)
    if rc:
        return False, "could not isolate: " + err.strip()[:120]
    track["iso"] = iso

    def put_back(reason):
        rc2, _, _err2 = _git(["worktree", "move", iso, path], repo)
        return (False, reason) if rc2 == 0 else _keep_isolated(ledger, path, iso, reason + "; could not move back")

    if hooks.get("after_isolate"):
        hooks["after_isolate"](iso)
    ok, why, _st1, ids = _worktree_ok(repo, iso, cutoff, expect=st)
    if not ok:
        return put_back("changed after selection: " + why)
    ok, ev = remote_has(repo, st["head"], st["branch"])
    if not ok:
        return put_back("recovery no longer verified: " + ev)
    if hooks.get("after_remote"):
        hooks["after_remote"](iso)
    ok, why, _st2, ids2 = _worktree_ok(repo, iso, cutoff, expect=st)
    if not ok or ids2 != ids:
        return put_back("changed after the remote check: " + (why or "path set differs"))
    rec = {"kind": "worktree", "path": path, "isolated": iso, "branch": st["branch"], "head": st["head"],
           "recovery": ev, "paths": len(ids2),
           "why": "exact tree of a commit the remote holds; unused %d+ days" % WORKTREE_AGE_DAYS}
    if not durable_append(ledger, rec):
        put_back("ledger unavailable")
        raise StopRun("ledger unavailable before removing " + path)
    if hooks.get("before_remove"):
        hooks["before_remove"](iso)
    ok, why, _st3, ids3 = _worktree_ok(repo, iso, cutoff, expect=st)         # the final identity check
    if not ok or ids3 != ids:
        return _keep_isolated(ledger, path, iso, "changed after verification: " + (why or "path set differs"))
    rc, _, err = _git(["worktree", "remove", iso], repo)
    if rc:
        return _keep_isolated(ledger, path, iso, "git refused removal: " + err.strip()[:120])
    return True, ev


def safe_prune(repo, ledger):
    """Prune worktree metadata only when the dry run succeeded, every line matches a known entry whose folder is gone
    but whose parent exists, and the dry run is recorded. Returns (count, status); status "failed: ..." or "kept: ..."
    when nothing was pruned for a reason."""
    rc, out, err = _git(["worktree", "prune", "--dry-run", "-v"], repo)
    if rc != 0:
        return 0, "failed: dry run exited %d" % rc
    lines = [l.strip() for l in (out + err).splitlines() if l.strip()]
    if not lines:
        return 0, "nothing to prune"
    rc, common, _ = _git(["rev-parse", "--git-common-dir"], repo)
    if rc:
        return 0, "failed: git-common-dir"
    common = common.strip()
    if not os.path.isabs(common):
        common = os.path.join(repo, common)
    for line in lines:
        if not line.startswith("Removing worktrees/") or ":" not in line:
            return 0, "kept: an unmatched dry-run line: " + line[:120]
        name = line[len("Removing worktrees/"):].split(":", 1)[0]
        try:
            with open(os.path.join(common, "worktrees", name, "gitdir"), encoding="utf-8", errors="replace") as fh:
                target = fh.read().strip()
        except OSError:
            return 0, "kept: no gitdir record for " + name
        wt_path = os.path.dirname(target)
        if _reserved(wt_path):
            return 0, "kept: a reserved path's metadata (another agent's): " + wt_path
        if os.path.exists(wt_path):
            return 0, "kept: %s still exists" % wt_path
        if not os.path.isdir(os.path.dirname(wt_path) or "."):
            return 0, "kept: a pruned entry's parent folder is missing (unmounted?): " + wt_path
    if not durable_append(ledger, {"kind": "prune", "dry_run": lines, "why": "metadata of worktrees already gone"}):
        raise StopRun("ledger unavailable before prune")
    rc, _, err = _git(["worktree", "prune"], repo)
    if rc != 0:
        return 0, "failed: prune exited %d: %s" % (rc, err.strip()[:120])
    return len(lines), "pruned"


# ---------------------------------------------------------------------------------------------------- the run
def clean(repo=HERE, tmp=None, recovery=None, now=None, force=False, usage=shutil.disk_usage, ledger=LEDGER,
          lock_path=LOCK, hooks=None):
    tmp = tmp or tempfile.gettempdir()
    recovery = recovery if recovery is not None else os.environ.get(RECOVERY_ENV)
    now = time.time() if now is None else now
    res = {"free_gb_before": free_gb(repo, usage), "acted": False, "temp_removed": 0, "worktrees_removed": 0,
           "pruned": 0, "prune": None, "kept": [], "stopped": None}
    if not force and (res["free_gb_before"] is None or res["free_gb_before"] >= PRESSURE_GB):
        return res
    lock = OSLock(lock_path)
    if not lock.acquire():
        res["stopped"] = "another run holds the lock"
        return res
    res["acted"] = True
    try:
        if os.path.isdir(tmp) and reparse_ancestor(tmp):
            res["kept"].append({"path": tmp, "why": "temp folder under a reparse point"})
        else:
            cands, kept = temp_candidates(tmp, now)
            res["kept"] += [{"path": p, "why": w} for p, w in kept]
            for p, _entries in cands:
                done, why = retire_temp(p, recovery, ledger, now - TEMP_AGE_DAYS * 86400, hooks)
                if done:
                    res["temp_removed"] += 1
                else:
                    res["kept"].append({"path": p, "why": why})
        res["pruned"], res["prune"] = safe_prune(repo, ledger)
        wcands, wkept = worktree_candidates(repo, now)
        res["kept"] += [{"path": p, "why": w} for p, w in wkept]
        for p, st, ev in wcands:
            done, why = retire_worktree(repo, p, st, ev, ledger, now - WORKTREE_AGE_DAYS * 86400, hooks)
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
    """For the watchdog's hourly pass. Under an OS lock (so two writers cannot both reserve): when space is short and
    no run was reserved in RELAUNCH_S, write the reservation durably, then spawn one --clean. A reservation that cannot
    be read or written, or a lock held by another writer, means no spawn. Never raises, never waits."""
    lock = OSLock(state + ".lock")
    try:
        now = time.time() if now is None else now
        g = free_gb(HERE, usage)
        if g is None or g >= PRESSURE_GB:
            return None
        if not lock.acquire():
            return None                                 # another writer is reserving now
        try:
            with open(state, encoding="utf-8") as fh:
                last = float(json.load(fh).get("reserved_at", 0))
        except FileNotFoundError:
            last = 0.0
        except (OSError, ValueError):
            return "disk guard not started: its launch reservation could not be read"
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
    finally:
        lock.release()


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

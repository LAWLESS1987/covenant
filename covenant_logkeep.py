#!/usr/bin/env python3
"""covenant_logkeep.py -- a log can be moved on when it is full, and no line of it is ever dropped (A594, 2026-12-24).

WHAT IT REPLACES. `covenant_watchdog._rotate` renamed watchdog.log.4 over watchdog.log.5, so every rotation erased
the oldest 5 MB; A366 copied that history aside by hand on 2026-10-17 and called the rotation itself the next repair.
logs/sweep_remedy.log and logs/guard.log never rotated at all.

HOW. log -> log.1 -> ... -> log.KEEP, and what falls off the end is MOVED to archive/<name>.<its last write, UTC>
beside the log. Every step is a rename inside one folder tree. A step whose target already exists is not taken.
Any failure (on Windows a file another process holds open cannot be renamed) stops the rotation where it is: the
log grows until the next try, which is the harmless side. One OS-held lock (covenant_oslock) keeps two processes
from rotating the same folder at once; when it is held, this call does nothing.

WHAT IT DOES NOT GIVE. Two programs appending to one log at the same moment can overwrite each other's lines on
Windows, with or without a rotation (measured 2026-12-24). That is about how the writers write, and is not changed here.

THE COST. Archives are kept, not thinned. Measured on the laptop on 2026-12-24, watchdog.log fills 5 MB in about two
and a half days, so about 0.7 GB a year. When to thin them is a person's decision, never this module's.
LICENCE: public domain.
"""
from __future__ import annotations

import os
import time

KEEP = 5
ARCHIVE = "archive"


def _archive_name(path, archive_dir):
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(os.path.getmtime(path)))
    # watchdog.log.5 is archived as watchdog.log.<date>: the slot number says nothing once it has left the ring
    base = os.path.basename(path)
    head, _, tail = base.rpartition(".")
    if head and tail.isdigit():
        base = head
    dst = os.path.join(archive_dir, "%s.%s" % (base, stamp))
    n = 1
    while os.path.exists(dst):
        n += 1
        dst = os.path.join(archive_dir, "%s.%s-%d" % (base, stamp, n))
    return dst


def _move(src, dst):
    """Rename, never onto something. os.rename refuses an existing target on Windows; elsewhere it would replace
    it, so the target is looked at first (the folder's lock is held, so nothing of ours can appear in between)."""
    if os.path.exists(dst):
        raise FileExistsError(dst)
    os.rename(src, dst)


def archive(path, archive_dir=None):
    """Move one file to the archive under its own date. Returns the new path. Raises OSError when it cannot."""
    archive_dir = archive_dir or os.path.join(os.path.dirname(os.path.abspath(path)), ARCHIVE)
    os.makedirs(archive_dir, exist_ok=True)
    dst = _archive_name(path, archive_dir)
    _move(path, dst)
    return dst


def rotate(path, max_bytes, keep=KEEP, archive_dir=None):
    """True when `path` was over `max_bytes` and has been moved on; False when there was nothing to do or a step
    failed. Never raises for a file problem: a log that cannot be rotated must not stop the program that writes it."""
    try:
        if not os.path.isfile(path) or os.path.getsize(path) <= max_bytes:
            return False
        import covenant_oslock
        fh = covenant_oslock.acquire(os.path.join(os.path.dirname(os.path.abspath(path)), "rotate.lock"))
        if fh is None:
            return False
        try:
            if os.path.getsize(path) <= max_bytes:      # another process rotated it while this one waited to look
                return False
            last = "%s.%d" % (path, keep)
            if os.path.exists(last):
                archive(last, archive_dir)
            for i in range(keep - 1, 0, -1):
                src = "%s.%d" % (path, i)
                if os.path.exists(src):
                    _move(src, "%s.%d" % (path, i + 1))
            _move(path, path + ".1")
            return True
        finally:
            covenant_oslock.release(fh)
    except (OSError, ImportError):
        return False

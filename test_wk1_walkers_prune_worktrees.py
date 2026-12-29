#!/usr/bin/env python3
"""WK1 -- the class guard the record kept asking for: a tree-walker must prune .claude/worktrees.

A267 (memory walkers-prune-worktrees): SIX times a repo walker absorbed the full second checkout under
.claude/worktrees/ and read it as the tree -- covenant_seal's manifest grew 45x (24,638 of 25,859 entries
were worktree copies), R1 read 2,438 files and flagged 33 "violations" that were the record itself, C4 and
others the same shape. Each break was fixed in its own walker; no single guard watched the CLASS. This is it.

Every tree-walker rolls its OWN os.walk with its own skip set -- there is no shared primitive to test once
(confirmed 2026-10-22). So this is a RATCHET over the walkers' real enumerators: it RUNS each one against the
real tree, checks the exclusion even in a clean checkout and compares each path and its multiplicity
against a separate scandir traversal. The independent traversal follows the existing name and ignore
policies. WK1 tests enumeration and the .claude exclusion, not correctness of every other policy.

Covered here: verify_bundle.shipped() and covenant_seal.walk() -- the two that had the catastrophic blowups and
are NOT otherwise self-tested for it (R1 and C4 already self-test their own worktree pruning: r1 A236, c4 C4.5).
Extensible: a284/a289/a92/g7/p18 expose importable enumerators too (f5's A2b walk is inline in main(), worth
refactoring to a scan_arming(root) helper first) -- add them here as they are factored.

    python test_wk1_walkers_prune_worktrees.py
WK1-RAW-LIMIT-2026-12-29. In a checkout the delivery size limit applies to eligible
tracked files. Inspect the entire bundle walk for exclusions, exact membership, the
lower bound and a separate growth warning. Keep the original size interval on the
seal walk and on copies without Git metadata, where delivery membership is unknown.
LICENCE: public domain.
"""
from __future__ import annotations

from collections import Counter
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# WK1-LIVE-BOUND-2026-12-29. Keep size and membership as different checks.
# An excess count alone does not identify what was included. A duplicate can
# replace a missing path without changing the count. Check membership at every size.
MIN_FILES = 100
MAX_FILES = 5000

checks = []


def ok(name, cond, detail=""):
    checks.append((name, bool(cond), detail))


def under_claude(rel):
    return ".claude" in str(rel).replace("\\", "/").casefold().split("/")


def census(root, exclude, include, ignored=()):
    """Independent of os.walk and the returned paths. Never descend into private worktrees."""
    pending = [(root, "")]
    result = Counter()
    while pending:
        folder, prefix = pending.pop()
        with os.scandir(folder) as entries:
            for item in entries:
                name = item.name
                path = prefix + name.replace("\\", "/")
                if under_claude(path):
                    continue
                if item.is_dir():
                    if name not in exclude and path + "/" not in ignored and not item.is_symlink():
                        pending.append((item.path, path + "/"))
                elif path not in ignored and include(name):
                    result[path] += 1
    return result


def size_ok(n):
    return MIN_FILES <= n <= MAX_FILES


def delivery_ok(raw_count, tracked_count):
    if tracked_count is None:  # Transported tree without an index.
        return size_ok(raw_count)
    return raw_count >= MIN_FILES and size_ok(tracked_count)


def agrees(actual, before, after):
    return before == after == actual and all(n == 1 for n in actual.values())


def _run_walker(name, scan, reference, excluded, *, delivery=False):
    """Separate count, exclusion and exact membership results. Never print private paths."""
    ok(name + " explicitly excludes .claude", ".claude" in excluded)
    before = reference()
    actual = Counter(str(p).replace("\\", "/") for p in scan())
    after = reference()
    count = sum(actual.values())
    if count > MAX_FILES:
        print("WK1 WARNING %s yielded %d paths above historical ceiling %d" % (name, count, MAX_FILES))
    leaked = sum(n for p, n in actual.items() if under_claude(p))
    ok(name + " prunes .claude", not leaked, "%d leaked" % leaked)
    if not delivery:
        ok(name + " size", size_ok(count), "enumerated %d files" % count)
    matched = agrees(actual, before, after)
    print("WK1 %s paths %d, excluded hits %d, exact membership %s" %
          (name, count, leaked, "PASS" if matched else "FAIL"))
    ok(name + " exact membership", matched,
       "missing %d, extra %d, repeated %d, tree changed %s" %
       (sum((after - actual).values()), sum((actual - after).values()), count - len(actual), before != after))
    return actual


def tracked_check(bundle, actual):
    """Compare the index projection without hiding anything from the raw audit."""
    count = sum(actual.values())
    if not os.path.lexists(os.path.join(HERE, ".git")):
        print("WK1 tracked projection UNKNOWN (no checkout metadata)")
        ok("bundle size without index", delivery_ok(count, None), "raw %d" % count)
        return
    index = bundle.tracked()
    if not index:
        ok("index available in checkout", False)
        return
    # The manifest reader can return partial stdout even if Git failed. Recheck
    # the exit code, terminator, multiplicity and membership at this boundary.
    listing = subprocess.run(["git", "ls-files", "-z"], cwd=HERE, capture_output=True, timeout=30)
    entries = listing.stdout.decode("utf-8").split("\0")
    if (listing.returncode or entries[-1] or "" in entries[:-1] or
            len(entries) - 1 != len(index) or set(entries[:-1]) != index):
        ok("index complete and stable", False)
        return
    expected = Counter()
    for rel in index:
        *dirs, base = rel.split("/")
        if not under_claude(rel) and bundle.SKIP_DIR.isdisjoint(dirs) and bundle.hashed_name(base):
            expected[rel] += 1
    projected = Counter({p: actual[p] for p in actual if p in index})
    ok("tracked delivery size", delivery_ok(count, len(expected)),
       "eligible tracked %d, raw %d" % (len(expected), count))
    ok("eligible index paths present once", bool(expected) and expected == projected,
       "missing %d, extra %d" % (sum((expected - projected).values()), sum((projected - expected).values())))
    others = actual.keys() - index
    ignored = set()
    if others:
        query = b"".join(p.encode("utf-8") + b"\0" for p in sorted(others))
        result = subprocess.run(["git", "check-ignore", "--stdin", "-z"], input=query,
                                cwd=HERE, capture_output=True, timeout=30)
        if result.returncode not in (0, 1):
            ok("ignored file breakdown available", False)
            return
        ignored = set(result.stdout.decode("utf-8").split("\0")) - {""}
        ok("ignore response within untracked set", ignored <= others and bool(ignored) == (result.returncode == 0))
    history = sum(path.startswith("ops/tetsu_workshop_history/") for path in ignored)
    print("WK1 bundle unique paths: %d tracked, %d ignored (%d workshop history), %d other untracked" %
          (len(projected), len(ignored), history, len(others - ignored)))


def verify():
    try:
        import verify_bundle as bundle
        raw = _run_walker("verify_bundle.shipped", bundle.shipped,
                          lambda: census(HERE, bundle.SKIP_DIR, bundle.hashed_name),
                          bundle.SKIP_DIR, delivery=True)
        tracked_check(bundle, raw)
    except Exception as exc:
        ok("verify_bundle.shipped runs", False, type(exc).__name__)

    try:
        import covenant_seal as seal

        def included(name):
            return (name not in seal.EXCLUDE_NAMES
                    and os.path.splitext(name)[1] not in seal.EXCLUDE_EXT
                    and not name.startswith(seal.EXCLUDE_PREFIX)
                    and not name.endswith(seal.EXCLUDE_SUFFIX))

        ignored = seal.git_ignored_set()
        if ignored is None:
            print("WK1 WARNING Git ignore list unavailable. Checking seal's static policy only.")
        _run_walker("covenant_seal.walk", lambda: (rel for rel, _ in seal.walk()),
                    lambda: census(HERE, seal.EXCLUDE_DIRS, included, ignored or ()),
                    seal.EXCLUDE_DIRS)
    except Exception as exc:
        ok("covenant_seal.walk runs", False, type(exc).__name__)

    sample = Counter(("first", "second"))
    ok("ceiling", size_ok(MAX_FILES) and not size_ok(MAX_FILES + 1))
    ok("floor", not size_ok(MIN_FILES - 1) and size_ok(MIN_FILES))
    ok("extra local history", delivery_ok(MAX_FILES + 1, MAX_FILES))
    ok("tracked overflow", not delivery_ok(MAX_FILES + 1, MAX_FILES + 1))
    ok("local extras cannot mask low tracked coverage", not delivery_ok(MAX_FILES + 1, MIN_FILES - 1))
    ok("raw floor", not delivery_ok(MIN_FILES - 1, MIN_FILES))
    ok("transported bounds", delivery_ok(MAX_FILES, None) and not delivery_ok(MAX_FILES + 1, None))
    ok("nested paths", under_claude(r"outer\.claude\copy.py") and not under_claude("outer/.claude-help"))
    ok("equal size substitution", not agrees(Counter(("first", "other")), sample, sample))
    ok("offsetting duplicate", not agrees(Counter(("first", "first")), sample, sample))
    ok("changing tree", not agrees(sample, sample, Counter(("first",))))


if __name__ == "__main__":
    verify()
    passed = sum(1 for _n, c, _d in checks if c)
    total = len(checks)
    for name, c, detail in checks:
        if not c:
            print("  FAIL %s -- %s" % (name, detail))
    print("WK1 %d/%d passed" % (passed, total))
    sys.exit(0 if passed == total else 1)

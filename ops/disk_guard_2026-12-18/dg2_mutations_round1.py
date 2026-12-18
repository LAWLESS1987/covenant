# Kept 2026-12-18 by Claude as evidence for A565 (run from the worktree root; mutates tools/disk_guard.py and
# restores it in `finally`). Only change from the copy as run: encoding="utf-8" added to its 2 subprocess
# call(s), for the encoding ratchet; DG2's output is ASCII, so the result is the same.
# (True for this file. For round two it was not: A565-KEPT-SCRIPT-COPY-2026-12-18.)
import io, subprocess, sys
p = "tools/disk_guard.py"; s = io.open(p, encoding="utf-8").read()
M = [
 ("git name case-sensitive", '    return name.casefold() == ".git"', '    return name == ".git"'),
 ("bare layout not checked", '    return "head" in names and "objects" in names and "refs" in names', '    return False'),
 ("nested reserved not kept", '            if e.name.casefold() in RESERVED:\n                return False, "reserved", entries\n', ''),
 ("fresh not kept", '            if est.st_mtime >= cutoff:\n                return False, "fresh", entries\n', ''),
 ("reparse not kept", '            if is_reparse(e.path):\n                return False, "reparse point", entries\n', ''),
 ("empty dirs not archived", '            if kind == "dir":\n                z.writestr(rel + "/", "")', '            if kind == "dir":\n                pass'),
 ("store reparse ancestor ok", '    if reparse_ancestor(recovery):\n        return False, "recovery store under a reparse point"\n', ''),
 ("no final identity (temp)", '        same = ok and identity(iso, entries2) == manifest', '        same = True'),
 ("temp record after removal", '    if not durable_append(ledger, rec):\n        put_back("ledger unavailable")\n        raise StopRun("ledger unavailable before removing " + path)\n    if hooks.get("before_remove"):', '    if hooks.get("before_remove"):'),
 ("no re-check after isolation", '    ok, why, entries = scan(iso, cutoff)\n    if not ok:\n        return put_back("changed after selection: " + why)', '    entries = scan(iso, 0, allow_top_git=True)[2] or [(iso, "dir")] + [(os.path.join(dp, x), "dir") for dp, dn, fn in os.walk(iso) for x in dn] + [(os.path.join(dp, x), "file") for dp, dn, fn in os.walk(iso) for x in fn]'),
 ("restore not verified", '    if not verify_restore(archive, manifest, recovery):', '    if False:'),
 ("no recovery store needed", '    if not recovery:\n        return False, "no recovery store"\n', '    recovery = recovery or tempfile.mkdtemp()\n'),
 ("ignored not checked", '"--porcelain", "--ignored", "--untracked-files=all"]', '"--porcelain"]'),
 ("skip flags not checked", '        if tag == "S" or (tag.isalpha() and tag.islower()):', '        if False:'),
 ("trusts tracking refs", '    if refs.get("refs/heads/" + branch) == head:', '    if refs.get("refs/heads/" + branch) == head or _git(["branch", "-r", "--contains", head], repo)[1].strip():'),
 ("reserved case-sensitive", '    return any(p.casefold() in RESERVED for p in parts)', '    return any(p in RESERVED for p in parts)'),
 ("no recheck after remote", '    ok, why, _st2, ids2 = _worktree_ok(repo, iso, cutoff, expect=st)\n    if not ok or ids2 != ids:\n        return put_back("changed after the remote check: " + (why or "path set differs"))', '    ids2 = ids'),
 ("no final identity (worktree)", '    ok, why, _st3, ids3 = _worktree_ok(repo, iso, cutoff, expect=st)         # the final identity check\n    if not ok or ids3 != ids:', '    if False:'),
 ("prune dry-run rc ignored", '    if rc != 0:\n        return 0, "failed: dry run exited %d" % rc\n', ''),
 ("prune entries unmatched ok", '        except OSError:\n            return 0, "kept: no gitdir record for " + name\n', '        except OSError:\n            continue\n'),
 ("prune rc ignored", '    if rc != 0:\n        return 0, "failed: prune exited %d: %s" % (rc, err.strip()[:120])\n', ''),
 ("prune parent not checked", '            return 0, "kept: a pruned entry\'s parent folder is missing (unmounted?): " + wt_path\n', '            pass\n'),
 ("launch not serialized", '        if not lock.acquire():\n            return None                                 # another writer is reserving now\n', ''),
 ("reservation after spawn", '        if not durable_write_json(state, {"reserved_at": now, "free_gb": round(g, 1)}):\n            return "disk guard not started: its launch reservation could not be written"\n', ''),
 ("run lock never blocks", '    if not lock.acquire():\n        res["stopped"] = "another run holds the lock"\n        return res\n', '    lock.acquire()\n'),
]
try:
    for n, a, b in M:
        if s.count(a) != 1:
            print("%-30s -> PATTERN NOT FOUND (%d)" % (n, s.count(a)), flush=True); continue
        io.open(p, "w", encoding="utf-8", newline="\n").write(s.replace(a, b))
        r = subprocess.run([sys.executable, "test_dg2_disk_guard.py"], capture_output=True, text=True, encoding="utf-8", timeout=900)
        fails = [l for l in r.stdout.splitlines() if l.startswith("FAIL")]
        print("%-30s -> rc %d, %d FAIL; first: %s" % (n, r.returncode, len(fails), (fails[:1] or ["(none; crash)" if r.returncode else "(none)"])[0][:100]), flush=True)
finally:
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("restored ->", subprocess.run([sys.executable, "test_dg2_disk_guard.py"], capture_output=True, text=True, encoding="utf-8").stdout.strip().splitlines()[-1])

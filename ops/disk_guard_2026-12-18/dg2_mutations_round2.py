# Kept 2026-12-18 by Claude as evidence for A565 (run from the worktree root; mutates tools/disk_guard.py and
# restores it in `finally`). The copy as run (scratch dg2_mut4.py) already passed encoding="utf-8"; at 843da762
# an edit for the encoding ratchet doubled that argument, so this file did not compile there (SyntaxError:
# keyword argument repeated). Restored to the copy as run (A565-KEPT-SCRIPT-COPY-2026-12-18).
import io, subprocess, sys
p = "tools/disk_guard.py"; s = io.open(p, encoding="utf-8").read()
temp_rec = '''    if not durable_append(ledger, rec):
        put_back("ledger unavailable")
        raise StopRun("ledger unavailable before removing " + path)
    if hooks.get("before_remove"):
        hooks["before_remove"](iso)
    # The final identity check'''
M = [
 ("temp record after removal", temp_rec, '''    if hooks.get("before_remove"):
        hooks["before_remove"](iso)
    # The final identity check''', "after"),
 ("temp names case-sensitive", '        n = e.name.casefold()', '        n = e.name'),
 ("top-level .git file allowed", '    if _is_git_name(os.path.basename(path)):\n        return False, "holds git", entries              # a .git folder OR pointer file, before the file return\n', ''),
 ("prune reserved not checked", '        if _reserved(wt_path):\n            return 0, "kept: a reserved path\'s metadata (another agent\'s): " + wt_path\n', ''),
 ("prune entries unmatched ok", '        except OSError:\n            return 0, "kept: no gitdir record for " + name\n', '        except OSError:\n            continue\n'),
]
try:
    for row in M:
        n, a, b = row[:3]
        if s.count(a) != 1:
            print("%-30s -> PATTERN NOT FOUND (%d)" % (n, s.count(a)), flush=True); continue
        t = s.replace(a, b)
        if len(row) > 3:   # put the record after the removal instead
            t = t.replace('''    try:
        _remove(iso)
    except OSError as e:
        return _keep_isolated(ledger, path, iso, "removal failed after the record (archive kept): %s" % e)''', '''    try:
        _remove(iso)
        durable_append(ledger, rec)
    except OSError as e:
        return _keep_isolated(ledger, path, iso, "removal failed after the record (archive kept): %s" % e)''')
        io.open(p, "w", encoding="utf-8", newline="\n").write(t)
        r = subprocess.run([sys.executable, "test_dg2_disk_guard.py"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        fails = [l for l in r.stdout.splitlines() if l.startswith("FAIL")]
        print("%-30s -> rc %d, %d FAIL; first: %s" % (n, r.returncode, len(fails), (fails[:1] or ["(none; crash)" if r.returncode else "(none)"])[0][:110]), flush=True)
finally:
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("restored ->", subprocess.run([sys.executable, "test_dg2_disk_guard.py"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip().splitlines()[-1])

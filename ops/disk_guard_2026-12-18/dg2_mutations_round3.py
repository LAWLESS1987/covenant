# Kept 2026-12-18 by Claude as evidence for A565 rule 9 (quorum dg2-nostore-v1). Run from the worktree root; each
# break rewrites one file and restores it in `finally`. Every break must turn a NAMED DG2 check to FAIL.
import io, subprocess, sys
G, T = "tools/disk_guard.py", "test_dg2_disk_guard.py"
M = [
 ("rule 9 removed (temp)", G, '    except Exception as e:                              # rule 9\n        _unexpected(ledger, path, track, e)\n\n\ndef _retire_temp(', '    except Exception as e:                              # rule 9\n        raise\n\n\ndef _retire_temp('),
 ("rule 9 removed (worktree)", G, '    except Exception as e:                              # rule 9\n        _unexpected(ledger, path, track, e)\n\n\ndef _retire_worktree(', '    except Exception as e:                              # rule 9\n        raise\n\n\ndef _retire_worktree('),
 ("rule 9 isolation not tracked (temp)", G, '        return False, "could not isolate"\n    track["iso"] = iso\n', '        return False, "could not isolate"\n'),
 ("rule 9 run continues", G, '    raise StopRun("%s (at %s)" % (why[:240], path)) from e\n', '    return False, why\n'),
]
# T2 cannot be broken alone: with no other fault nothing raises. It is shown as a PAIR: rule 9 removed in a path DG2
# drives directly (the worktree call raises out of the suite body), first with T2 (expect a named "suite itself
# raised" FAIL), then without it (expect no named FAIL: the crash T2 exists to name).
PAIR_A = ('    except Exception as e:                              # rule 9\n        _unexpected(ledger, path, track, e)\n\n\ndef _retire_worktree(',
          '    except Exception as e:                              # rule 9\n        raise\n\n\ndef _retire_worktree(')
PAIR_T = ("except Exception as e:\n    # T2 (quorum dg2-nostore-v1)", "except ZeroDivisionError as e:\n    # T2 (quorum dg2-nostore-v1)")
orig = {f: io.open(f, encoding="utf-8", newline="").read() for f in (G, T)}
try:
    for n, f, a, b in M:
        s = orig[f]
        if s.count(a) != 1:
            print("%-36s -> PATTERN NOT FOUND (%d)" % (n, s.count(a)), flush=True); continue
        io.open(f, "w", encoding="utf-8", newline="").write(s.replace(a, b))
        try:
            r = subprocess.run([sys.executable, T], capture_output=True, text=True, encoding="utf-8", timeout=900)
        finally:
            io.open(f, "w", encoding="utf-8", newline="").write(orig[f])
        fails = [l for l in r.stdout.splitlines() if l.startswith("FAIL")]
        last = (r.stdout.strip().splitlines() or ["?"])[-1]
        print("%-36s -> rc %d, %d FAIL, last %r; first: %s" % (n, r.returncode, len(fails), last[:30],
              (fails[:1] or ["(none)"])[0][:110]), flush=True)
    for n, edits in (("pair: rule 9 removed (worktree), T2 kept", [(G,) + PAIR_A]),
                     ("pair: rule 9 removed (worktree), T2 removed", [(G,) + PAIR_A, (T,) + PAIR_T])):
        try:
            for f, a, b in edits:
                assert orig[f].count(a) == 1, n
                io.open(f, "w", encoding="utf-8", newline="").write(orig[f].replace(a, b))
            r = subprocess.run([sys.executable, T], capture_output=True, text=True, encoding="utf-8", timeout=900)
        finally:
            for f in (G, T):
                io.open(f, "w", encoding="utf-8", newline="").write(orig[f])
        fails = [l for l in r.stdout.splitlines() if l.startswith("FAIL")]
        last = (r.stdout.strip().splitlines() or ["?"])[-1]
        print("%-44s -> rc %d, %d FAIL, last %r; named: %s" % (n, r.returncode, len(fails), last[:30],
              [f[:60] for f in fails if "suite itself" in f or "unexpected" in f]), flush=True)
finally:
    for f in (G, T):
        io.open(f, "w", encoding="utf-8", newline="").write(orig[f])
print("restored ->", subprocess.run([sys.executable, T], capture_output=True, text=True, encoding="utf-8").stdout.strip().splitlines()[-1])

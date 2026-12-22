"""MS1 (2026-12-19): the model server's shared files resolve to the MAIN checkout from a linked git worktree.

Found running the HF 192924 #55 surface test: a tool run from a worktree stamped its 3B use in the worktree's
ops/model_last_use.stamp, the node (main checkout) read only its own stamp, saw ten idle minutes and stopped the 3B
mid-run (logs/model_server.log 18:01:59, "reason=idle by pid 14776 (run_node.py)"); 56 asks raised. The weights and
llama-server are gitignored, so a worktree could not have restarted it either. covenant_model.lifecycle_root() now
reads a linked worktree's .git FILE and returns the main checkout; every other shape keeps the checkout itself.

Driven on throwaway folders (no git run, nothing live touched), then the module's own paths are checked against it.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_model as M   # noqa: E402

FAILURES = []
PASSED = [0]


def check(label, ok, detail=""):
    print("  %-76s %s%s" % (label, "OK" if ok else "*** FAIL ***", ("  " + str(detail)[:300]) if detail and not ok else ""))
    if ok:
        PASSED[0] += 1
    else:
        FAILURES.append(label)


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def main():
    print("MS1: the model server's files live in the main checkout, wherever the asker runs")
    with tempfile.TemporaryDirectory() as tmp:
        main_co = os.path.join(tmp, "main")
        _write(os.path.join(main_co, "covenant_model.py"), "# stand-in\n")
        os.makedirs(os.path.join(main_co, ".git", "worktrees", "wt1"))
        wt = os.path.join(tmp, "wt1")
        _write(os.path.join(wt, ".git"), "gitdir: %s\n" % os.path.join(main_co, ".git", "worktrees", "wt1"))
        n = lambda p: os.path.normcase(os.path.normpath(p))  # noqa: E731

        check("MS1a a linked worktree resolves to its main checkout",
              n(M.lifecycle_root(wt)) == n(main_co), M.lifecycle_root(wt))
        check("MS1b the main checkout itself (.git is a folder) keeps itself",
              n(M.lifecycle_root(main_co)) == n(main_co), M.lifecycle_root(main_co))
        plain = os.path.join(tmp, "staged")
        os.makedirs(plain)
        check("MS1c a copy with no .git (covenant_one's staged run) keeps itself",
              n(M.lifecycle_root(plain)) == n(plain), M.lifecycle_root(plain))
        sub = os.path.join(tmp, "submodule")
        _write(os.path.join(sub, ".git"), "gitdir: %s\n" % os.path.join(main_co, ".git", "modules", "sub"))
        check("MS1d a .git file that is not a worktree's (a submodule) keeps itself",
              n(M.lifecycle_root(sub)) == n(sub), M.lifecycle_root(sub))
        bare = os.path.join(tmp, "other_main")
        os.makedirs(os.path.join(bare, ".git", "worktrees", "wt2"))
        wt2 = os.path.join(tmp, "wt2")
        _write(os.path.join(wt2, ".git"), "gitdir: %s\n" % os.path.join(bare, ".git", "worktrees", "wt2"))
        check("MS1e a worktree of a checkout without covenant_model.py keeps itself",
              n(M.lifecycle_root(wt2)) == n(wt2), M.lifecycle_root(wt2))
        junk = os.path.join(tmp, "junk")
        _write(os.path.join(junk, ".git"), "not a gitdir line\n")
        check("MS1f an unreadable .git file keeps itself", n(M.lifecycle_root(junk)) == n(junk))
        rel = os.path.join(tmp, "relwt")
        _write(os.path.join(rel, ".git"), "gitdir: ../main/.git/worktrees/wt1\n")
        check("MS1g a relative gitdir resolves from the worktree", n(M.lifecycle_root(rel)) == n(main_co),
              M.lifecycle_root(rel))

    root = M.lifecycle_root(M.HERE)
    shared_paths = {"BIN": M.BIN, "MODELS": M.MODELS, "STATE": M.STATE, "LOG": M.LOG, "RUNTIME_LOG": M.RUNTIME_LOG,
                    "_REAL_USED": M._REAL_USED, "_REAL_ASKS": M._REAL_ASKS}
    off = {k: v for k, v in shared_paths.items()
           if not os.path.normcase(os.path.abspath(v)).startswith(os.path.normcase(os.path.abspath(root)) + os.sep)}
    check("MS1h every shared file of the module sits under lifecycle_root(HERE)", not off, off)
    check("MS1i SHARED is lifecycle_root(HERE)", os.path.normcase(M.SHARED) == os.path.normcase(root))

    print("%d passed, %d failed" % (PASSED[0], len(FAILURES)))
    if FAILURES:
        print("MS1 result: FAILED (%d)" % len(FAILURES))
        for f in FAILURES:
            print("  - %s" % f)
        return 1
    print("MS1 result: PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())

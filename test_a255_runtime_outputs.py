#!/usr/bin/env python3
"""test_a255_runtime_outputs.py -- A255: a ledger the system writes must not
be hashed as delivery.

WHY THIS EXISTS. verify_bundle.py's OUTPUTS list says it plainly: a manifest
must contain only inputs, and "adding a launcher that writes a report here
means adding its report to this list, always." That is a step a person has to
remember, and it was forgotten at least three times:

  A56     2026-09-06  the second student's outputs were not in OUTPUTS
  de33671 2026-09-28  nightly outputs committed by hand "so the manifest
                      repair can run"
  A255    2026-10-04  five tracked ledgers (ambassador_allies, moltbook_
                      candidates, outbound_overrides, tetsu_assist,
                      oa_sources) and RUN_WITHOUT.json, all written by
                      running processes, none in OUTPUTS

Each time G1 read BLOCKED, the highway's rehash_bundle refused (correctly --
the tree was dirty), and the sweep read RESULT: FAIL on zero failed checks.
Each fix added names and left nothing behind to catch the next one. This is
the thing left behind (CLAUDE.md rule 10: a forgotten step's tombstone is a
guard at the place it is forgotten).

WHAT IT PINS.

  P*  the population is real: git is reachable from this folder and tracks at
      least one .jsonl. With no git this suite says NOT RUN and exits 2 -- a
      population it cannot read is not a pass.
  C*  every tracked .jsonl the manifest would otherwise hash is classified:
      in OUTPUTS (written by the system, never hashed) or in INPUT_LEDGERS
      (hashed on purpose, with the reason).
  I*  every INPUT_LEDGERS entry names a tracked file and gives a reason, so
      the escape cannot rot into a list of names nobody can account for.
  E*  the consequence, measured the other way: verify_bundle.py run here
      reports no CHANGED/MISSING line for any .jsonl. C* reads the lists; E*
      reads what the gate actually does with them, so the two can disagree.
  M*  the checker is not vacuous: with one real ledger removed from OUTPUTS
      it flags that ledger, and it flags a planted unclassified one.
  Z*  A634 (2026-12-26): no tracked file, of any kind, is larger than SIZE_LIMIT, as git holds it or as it lies on
      disk. ops/moltbook_candidates.jsonl was in OUTPUTS, so C* was green, while it grew to 209 MB under git.
      Z3 drives it both ways in a scratch repo; Z4 keeps that one file out of git's list.
  U*  verify_bundle.uncommitted_inputs() against real git in a scratch repo.
  K*  the real pre-commit hook, installed in a scratch repo, both ways.
  L*  this suite's own incident (2026-10-04): run by stage_check from a
      commit in a linked worktree, its scratch `git init` inherited the hook's
      GIT_DIR and re-initialized the SHARED repository as bare. L1: through
      _git() it cannot; L2: without the scrub it does, on a throwaway repo.
  S*  stage_check strips git's repository-pinning variables from every suite
      it runs, and runs IN_PLACE suites in the folder as the runner does.

WHAT IT CANNOT SEE, said so it is not quoted as more. Only .jsonl is
classified, because every tracked .jsonl here was measured to be a ledger the
system appends. A generated report in another format -- RUN_WITHOUT.json was
one -- is invisible to C*, and still needs its name added to OUTPUTS by hand.
A .json policy and a .json report look the same to a filename; this does not
guess between them.

Run IN PLACE (covenant_one IN_PLACE): it is a claim about what git ships from
THIS folder, and the scratch copy has no .git.
Reads git and files; runs verify_bundle.py read-only (no --write). Changes
nothing.
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

results = []


def check(label, ok, detail=""):
    results.append(bool(ok))
    print("%s  %s%s" % ("ok  " if ok else "FAIL", label,
                        "" if ok else "  -- " + str(detail)[:300]), flush=True)


def tracked_jsonl():
    """Tracked .jsonl paths (repo-relative, '/'), or None if git cannot answer."""
    try:
        r = subprocess.run(["git", "ls-files", "-z", "--", "*.jsonl"], cwd=HERE,
                           capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return sorted(p.decode("utf-8", "replace") for p in r.stdout.split(b"\0") if p)


def unclassified(paths, outputs, inputs, skip_dir):
    """The paths the manifest would hash that are in neither list."""
    out_names = {n.lower() for n in outputs}
    in_names = {os.path.basename(n).lower() for n in inputs}
    bad = []
    for p in paths:
        parts = p.split("/")
        if any(d in skip_dir for d in parts[:-1]):
            continue                      # never shipped, so never hashed
        b = parts[-1].lower()
        if b in out_names or b in in_names or p in inputs:
            continue
        bad.append(p)
    return bad


# A634. The largest tracked file beside the one that was let go had 5.7 MB on 2026-12-26 (the laptop's live folder,
# 2,660 tracked files). A file this size is not refused by anything; it is named, so that a person decides.
SIZE_LIMIT = 25 * 1000 * 1000


def tracked_sizes(root):
    """({path: bytes}, [paths whose size could not be read]) for every file git tracks in `root`, or (None, why).
    The larger of two sizes: the copy git holds, and the file on disk. A ledger that grows between commits is large on
    disk first; one that was cut on disk is still large in git."""
    def ask(args, **kw):
        return subprocess.run(["git", "--no-optional-locks"] + args, cwd=root, capture_output=True, timeout=120, **kw)
    try:
        listed = ask(["ls-files", "-s", "-z"])
        if listed.returncode != 0:
            return None, "git ls-files: rc=%s" % listed.returncode
        rows = []
        for row in listed.stdout.split(b"\0"):
            if row:
                head, path = row.split(b"\t", 1)
                mode, sha, _stage = head.split()
                if mode != b"160000":                 # another repository's commit, not a file
                    rows.append((path.decode("utf-8", "replace"), sha))
        held = ask(["cat-file", "--batch-check=%(objectsize)"], input=b"".join(s + b"\n" for _p, s in rows))
    except (OSError, subprocess.SubprocessError) as e:
        return None, "git did not answer: %s" % e
    blobs = held.stdout.split(b"\n")[:-1]
    if held.returncode != 0 or len(blobs) != len(rows):
        return None, "git cat-file answered %d of %d (rc=%s)" % (len(blobs), len(rows), held.returncode)
    sizes, unread = {}, []
    for (path, _sha), blob in zip(rows, blobs):
        known = [int(blob)] if blob.isdigit() else []
        try:
            known.append(os.lstat(os.path.join(root, path)).st_size)
        except OSError:
            pass                                      # not checked out, or deleted here: git's own size stands
        if known:
            sizes[path] = max(known + [sizes.get(path, 0)])
        else:
            unread.append(path)
    return sizes, unread


def too_large(sizes, limit=SIZE_LIMIT):
    return sorted(((n, p) for p, n in sizes.items() if n > limit), reverse=True)


def size_checks():
    sizes, unread = tracked_sizes(HERE)
    if sizes is None:
        check("Z1 the size of every tracked file could be read", False, unread)
        return
    check("Z1 the size of every tracked file could be read (%d files)" % len(sizes),
          bool(sizes) and not unread, "not read: %s" % ", ".join(unread[:5]))
    large = too_large(sizes)
    check("Z2 no tracked file is larger than %d MB (largest: %.1f MB)" % (SIZE_LIMIT // 1000000, max(sizes.values()) / 1e6),
          not large, "%s. Either it is written by the running system: then git lets go of it (git rm --cached, a line in "
          ".gitignore, A634), once a second copy exists elsewhere. Or it belongs in git: then raise SIZE_LIMIT and say why"
          % ", ".join("%s %.1f MB" % (p, n / 1e6) for n, p in large))
    import tempfile
    with tempfile.TemporaryDirectory(prefix="a255_size_") as d:
        made = [_git(d, "init", "-q").returncode]
        for name, n in (("grows.jsonl", 10), ("shrinks.txt", 3000), ("small.md", 10)):
            with open(os.path.join(d, name), "wb") as f:
                f.write(b"x" * n)
        made += [_git(d, "add", "-A").returncode, _git(d, "commit", "-qm", "one").returncode]
        quiet = too_large(tracked_sizes(d)[0] or {"unread": SIZE_LIMIT + 1})
        with open(os.path.join(d, "grows.jsonl"), "r+b") as f:
            f.truncate(SIZE_LIMIT + 1)                # the real shape: small when committed, grown on disk since
        with open(os.path.join(d, "shrinks.txt"), "wb") as f:
            f.write(b"x")
        with open(os.path.join(d, "untracked.jsonl"), "wb") as f:
            f.truncate(SIZE_LIMIT + 1)
        now = tracked_sizes(d)[0] or {}
        check("Z3 one row over the limit on disk is named, the same size untracked is not, and small files are not",
              made == [0, 0, 0] and quiet == [] and too_large(now) == [(SIZE_LIMIT + 1, "grows.jsonl")],
              "git %s, before %s, after %s" % (made, quiet, too_large(now)))
        check("Z3b a file cut on disk still counts with the size git holds", now.get("shrinks.txt") == 3000,
              now.get("shrinks.txt"))
        os.remove(os.path.join(d, "untracked.jsonl"))
        with open(os.path.join(d, ".gitignore"), "w") as f:
            f.write("grows.jsonl\n")
        let_go = _git(d, "rm", "-q", "--cached", "grows.jsonl").returncode
        again = _git(d, "add", "-A").returncode
        after = tracked_sizes(d)[0] or {"unread": SIZE_LIMIT + 1}
        check("Z3c once git let go of it and it is ignored, `git add -A` does not take it back, and it is still on disk",
              (let_go, again) == (0, 0) and "grows.jsonl" not in after and too_large(after) == []
              and os.path.getsize(os.path.join(d, "grows.jsonl")) == SIZE_LIMIT + 1, sorted(after))
    name = "ops/moltbook_candidates.jsonl"
    ign = subprocess.run(["git", "check-ignore", "-q", "--no-index", name], cwd=HERE, capture_output=True, timeout=60).returncode
    check("Z4 git does not hold %s, and a commit of everything would not take it back (A634)" % name,
          name not in sizes and ign == 0, "tracked: %s, git check-ignore: %s" % (name in sizes, ign))


def gate_flags(cmd):
    """Run a verify_bundle command read-only; (stdout lines, CHANGED/MISSING paths).
    A parameter so the mutation harness can point it at another version of the gate."""
    r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, timeout=300)
    lines = (r.stdout or "").splitlines()
    flagged = [l.split(None, 1)[1].strip() for l in lines
               if l.strip().startswith("CHANGED/MISSING") and len(l.split(None, 1)) == 2]
    return r, lines, flagged


def _git(root, *args, env=None):
    # repo_env(): never inherit a hook's GIT_DIR into a scratch repository (A255's own incident,
    # 2026-10-04: this helper, run by stage_check from a linked worktree, re-initialized the shared
    # repository as bare).
    import verify_bundle as vb
    return subprocess.run(["git", "-c", "user.name=a255", "-c", "user.email=a255@invalid",
                           "-c", "core.autocrlf=false", "-c", "core.hooksPath=.git/hooks"] + list(args),
                          cwd=root, capture_output=True, text=True, timeout=180, env=vb.repo_env(env))


def _manifest_matches_head(root):
    """(ok, detail): every entry of HEAD:MANIFEST.sha256 hashes HEAD's own blob."""
    import hashlib
    man = _git(root, "show", "HEAD:MANIFEST.sha256").stdout
    bad = []
    for line in man.splitlines():
        if not line or line.startswith("#"):
            continue
        h, rel = line.split("  ", 1)
        blob = subprocess.run(["git", "show", "HEAD:" + rel], cwd=root, capture_output=True).stdout
        if hashlib.sha256(blob.replace(b"\r\n", b"\n")).hexdigest() != h:
            bad.append(rel)
    return not bad, bad


def scratch_repo_checks(vb):
    """U*: uncommitted_inputs() against real git; K*: the real pre-commit hook,
    driven both ways. A throwaway repository under the temp dir -- never this
    folder, whose hooks and manifest are live."""
    import shutil
    import tempfile
    root = tempfile.mkdtemp(prefix="a255_")
    try:
        if _git(root, "init", "-q").returncode != 0:
            print("  not measured: git init failed in %s -- U* and K* did not run" % root)
            return
        os.makedirs(os.path.join(root, "ops"))
        os.makedirs(os.path.join(root, "logs"))
        files = {"a.py": "A = 1\n", "b.py": "B = 1\n", "ops/verdicts.jsonl": "{}\n",
                 "logs/x.txt": "log\n", "MANIFEST.sha256": "# empty\n"}
        for rel, text in files.items():
            with open(os.path.join(root, rel), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        shutil.copy2(os.path.join(HERE, "verify_bundle.py"), root)
        _git(root, "add", "-A")
        _git(root, "commit", "-q", "-m", "base")

        def ui(against):
            return vb.uncommitted_inputs(against, root=root)

        check("U1 a clean scratch tree has no uncommitted inputs", ui("index") == [] and ui("HEAD") == [],
              "%r / %r" % (ui("index"), ui("HEAD")))
        with open(os.path.join(root, "ops", "verdicts.jsonl"), "a", encoding="utf-8") as fh:
            fh.write('{"x": 1}\n')
        with open(os.path.join(root, "MANIFEST.sha256"), "a", encoding="utf-8") as fh:
            fh.write("# touched\n")
        check("U2 a dirty OUTPUT and a dirty manifest do not count -- the manifest never hashes them",
              ui("HEAD") == [], repr(ui("HEAD")))
        with open(os.path.join(root, "a.py"), "a", encoding="utf-8") as fh:
            fh.write("A = 2\n")
        check("U3 an unstaged change to a hashed file counts, against the index and against HEAD",
              ui("index") == ["a.py"] and ui("HEAD") == ["a.py"], "%r / %r" % (ui("index"), ui("HEAD")))
        _git(root, "add", "a.py")
        check("U4 once staged it is what the commit holds (index: clean) but still in flight (HEAD: a.py)",
              ui("index") == [] and ui("HEAD") == ["a.py"], "%r / %r" % (ui("index"), ui("HEAD")))
        _git(root, "reset", "-q", "a.py")
        with open(os.path.join(root, "b.py"), "a", encoding="utf-8") as fh:
            fh.write("B = 2\n")
        _git(root, "add", "b.py")
        check("U5 THE A255 CASE: b.py staged, a.py modified and NOT staged -> a.py is named",
              ui("index") == ["a.py"], repr(ui("index")))

        # K*: the real hook, installed in the scratch repo, committing the U5 state.
        hook_src = os.path.join(HERE, "ops", "pre-commit.synchold")
        hook_dst = os.path.join(root, ".git", "hooks", "pre-commit")
        shutil.copy2(hook_src, hook_dst)
        # Git on Linux silently IGNORES a hook without the executable bit; Git for Windows does not
        # check it. ops/pre-commit.synchold was tracked 100644, so on CI's fresh clone the copy was
        # ignored and K1/K3 failed while K2/K4 passed on nothing (2026-10-04, 379315b, both
        # interpreters). Installing a hook means making it executable.
        os.chmod(hook_dst, 0o755)
        env = dict(os.environ)
        env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env.get("PATH", "")
        c = _git(root, "commit", "-m", "b only", env=env)
        said = (c.stdout or "") + (c.stderr or "")
        if c.returncode != 0:
            print("  not measured: the scratch commit failed (rc=%s) -- K* did not run: %s"
                  % (c.returncode, said[-200:]))
            return
        check("K0 the installed hook actually ran -- its 'pre-commit:' lines are in the commit's output. "
              "Without it K2 and K4 would pass on a manifest nothing wrote",
              "pre-commit:" in said, said[-240:])
        ok, bad = _manifest_matches_head(root)
        check("K1 the hook, committing b.py over an unstaged a.py, leaves the manifest alone and says why",
              "left alone" in said and "a.py" in said, said[-240:])
        check("K2 ...so the manifest that commit carries describes only committed bytes", ok,
              "entries hashing bytes no commit holds: %s" % ", ".join(bad))
        _git(root, "add", "a.py")
        c = _git(root, "commit", "-m", "a too", env=env)
        said = (c.stdout or "") + (c.stderr or "")
        ok, bad = _manifest_matches_head(root)
        man = _git(root, "show", "HEAD:MANIFEST.sha256").stdout
        check("K3 the other way: with everything staged the hook regenerates the manifest",
              "regenerated and staged" in said and "  a.py" in man and "  b.py" in man, said[-240:])
        check("K4 ...and it still describes only committed bytes, outputs and logs excluded",
              ok and "verdicts.jsonl" not in man and "logs/x.txt" not in man,
              "bad=%s; manifest names verdicts=%s logs=%s" % (bad, "verdicts.jsonl" in man, "logs/x.txt" in man))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def leak_checks(vb):
    """L*: a hook's GIT_DIR cannot reach a scratch repository through _git(); S*: stage_check strips it
    and runs IN_PLACE suites in the folder. Every repository here is a throwaway under the temp dir."""
    import importlib.util
    import shutil
    import tempfile
    base = tempfile.mkdtemp(prefix="a255_leak_")
    try:
        real = os.path.join(base, "real")
        other = os.path.join(base, "other")
        os.makedirs(other)
        raw = dict(vb.repo_env())
        g = lambda *a, cwd=None, env=None: subprocess.run(["git", "-c", "user.name=a255", "-c", "user.email=a255@invalid"]
                                                          + list(a), cwd=cwd, capture_output=True, text=True,
                                                          timeout=120, env=env or raw)
        g("init", "-q", real)
        with open(os.path.join(real, "f"), "w") as fh:
            fh.write("x\n")
        g("add", "f", cwd=real)
        g("commit", "-qm", "base", cwd=real)
        if g("worktree", "add", "-q", os.path.join(base, "wt"), "-b", "w", cwd=real).returncode != 0:
            print("  not measured: git worktree add failed -- L* did not run")
            return
        leaked = dict(raw)
        leaked["GIT_DIR"] = os.path.join(real, ".git", "worktrees", "wt")   # what a hook in wt exports

        def bare():
            return g("config", "--get", "core.bare", cwd=real).stdout.strip()

        _git(other, "init", "-q", env=leaked)
        check("L1 a scratch `git init` through _git() with a hook's linked-worktree GIT_DIR leaked leaves "
              "that repository non-bare", bare() == "false", "core.bare=%r" % bare())
        subprocess.run(["git", "init", "-q"], cwd=other, capture_output=True, env=leaked, timeout=60)
        check("L2 mutation: the same init WITHOUT the scrub turns it bare -- the incident, so L1 can fire",
              bare() == "true", "core.bare=%r: the leak no longer reproduces, so L1 proves nothing" % bare())
    finally:
        shutil.rmtree(base, ignore_errors=True)

    spec = importlib.util.spec_from_file_location("a255_stage_check", os.path.join(HERE, "tools", "stage_check.py"))
    sc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sc)
    env = sc.suite_env({"GIT_DIR": "x", "GIT_INDEX_FILE": "y", "GIT_COMMON_DIR": "z", "PATH": "p"})
    check("S1 stage_check runs suites without GIT_DIR, GIT_INDEX_FILE or GIT_COMMON_DIR, and keeps the rest",
          not ({"GIT_DIR", "GIT_INDEX_FILE", "GIT_COMMON_DIR"} & set(env)) and env.get("PATH") == "p", repr(env))
    seen = {}

    class P:
        returncode, stdout = 0, "x: 1/1 passed"

    def fake_run(t, w):
        seen[t] = w
        return P()

    staged = tempfile.mkdtemp(prefix="a255_staged_")
    try:
        sc.check(["test_a255_runtime_outputs.py", "test_h1_highway.py"], stage=lambda say: staged,
                 clean=lambda w: None, run=fake_run, say=lambda m: None)
    finally:
        shutil.rmtree(staged, ignore_errors=True)
    check("S2 stage_check runs an IN_PLACE suite in the folder and an ordinary one in the staged copy",
          seen.get("test_a255_runtime_outputs.py") == sc.HERE and seen.get("test_h1_highway.py") == staged,
          repr(seen))


def write_if_clean_head_checks(vb):
    """WIC*: the self-heal remedy's EXACT invocation -- `verify_bundle.py --write-if-clean=HEAD`
    as a subprocess -- against real git, both ways.

    WHY THIS EXISTS (2026-11-02). remedy_rehash_bundle AUTO-regenerates MANIFEST.sha256 (the
    tamper-evidence baseline). If it would rewrite the manifest over a tree whose hashed files
    differ from what is committed, it could paper over an alteration -- the self-heal engine
    silently healing the integrity record to match tampered content. The guard against that is
    the remedy's use of `--write-if-clean=HEAD` (against HEAD, because no commit is in progress),
    which refuses when any hashed file differs from HEAD, staged OR not. That end-to-end behaviour
    was only ever pinned with subprocess STUBBED (H1r) or via the hook's DIFFERENT index form (K*);
    the =HEAD main()-to-disk path the engine actually runs was unmeasured. These drive it for real.
    The index/HEAD distinction is load-bearing: WIC2 shows the index form WOULD write over the same
    staged change, so flipping the remedy back to it silently re-opens the masking hole.
    """
    import shutil
    import tempfile
    root = tempfile.mkdtemp(prefix="a255_wic_")

    def vb_run(*a):
        return subprocess.run([sys.executable, os.path.join(root, "verify_bundle.py")] + list(a),
                              cwd=root, capture_output=True, text=True, timeout=300, env=vb.repo_env())

    def manifest(root):
        p = os.path.join(root, "MANIFEST.sha256")
        return open(p, encoding="utf-8").read() if os.path.exists(p) else ""

    try:
        if _git(root, "init", "-q").returncode != 0:
            print("  not measured: git init failed in %s -- WIC* did not run" % root)
            return
        for rel, text in {"a.py": "A = 1\n", "b.py": "B = 1\n"}.items():
            with open(os.path.join(root, rel), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        shutil.copy2(os.path.join(HERE, "verify_bundle.py"), root)
        _git(root, "add", "-A")
        if vb_run("--write").returncode != 0 or "  a.py" not in manifest(root):
            print("  not measured: verify_bundle --write did not build a baseline manifest -- WIC* did not run")
            return
        _git(root, "add", "-A")
        _git(root, "commit", "-q", "-m", "base")

        # WIC1 -- THE POINT: a hashed file modified and STAGED (index clean, HEAD dirty). The engine's
        # =HEAD form must REFUSE and leave the manifest untouched -- it cannot heal over tampered bytes.
        with open(os.path.join(root, "a.py"), "a", encoding="utf-8", newline="\n") as fh:
            fh.write("A = 999\n")
        _git(root, "add", "a.py")
        before = manifest(root)
        r = vb_run("--write-if-clean=HEAD")
        said = (r.stdout + r.stderr)
        check("WIC1 a staged change to a hashed file: --write-if-clean=HEAD refuses (exit 3), leaves "
              "MANIFEST.sha256 untouched, and names the file -- it cannot mask tampering",
              r.returncode == 3 and manifest(root) == before and "a.py" in said,
              "rc=%s unchanged=%s names_a=%s: %s" % (r.returncode, manifest(root) == before,
                                                     "a.py" in said, said.strip()[-160:]))

        # WIC2 -- WHY =HEAD IS LOAD-BEARING (the contrast, driven as a live mutation): the hook's default
        # index form sees the staged file as clean and WOULD write. So reverting the remedy to the index
        # form re-opens the hole; this check fails if someone makes =HEAD and the index form behave alike.
        before2 = manifest(root)
        r2 = vb_run("--write-if-clean")
        check("WIC2 mutation: the index form (--write-if-clean) WRITES over the same staged change -- "
              "proving the remedy's =HEAD is what withholds the write, not the flag's mere presence",
              r2.returncode == 0 and manifest(root) != before2,
              "rc=%s changed=%s" % (r2.returncode, manifest(root) != before2))

        # WIC3 -- EARNED GREEN the other way: a tree clean vs HEAD with only the manifest out of step
        # (the legitimate post-commit case) DOES get rewritten, so WIC1 is a real refusal, not a block.
        _git(root, "reset", "--hard", "-q", "HEAD")
        with open(os.path.join(root, "MANIFEST.sha256"), "a", encoding="utf-8", newline="\n") as fh:
            fh.write("deadbeef  zzz_not_a_real_entry.py\n")       # manifest is an OUTPUT, never hashed (U2)
        before3 = manifest(root)
        r3 = vb_run("--write-if-clean=HEAD")
        check("WIC3 a tree clean vs HEAD (only the manifest stale): --write-if-clean=HEAD writes (exit 0) "
              "-- the legitimate heal still happens, so WIC1 refuses, it does not merely block",
              r3.returncode == 0 and manifest(root) != before3 and "  a.py" in manifest(root),
              "rc=%s rewritten=%s" % (r3.returncode, manifest(root) != before3))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main():
    import verify_bundle as vb

    paths = tracked_jsonl()
    if paths is None:
        print("NOT RUN: git ls-files did not answer from %s -- this suite measures what git ships, "
              "and without git there is no population. Not a pass." % HERE)
        return 2
    check("P1 git answers and tracks at least one .jsonl here (%d tracked .jsonl files)" % len(paths),
          len(paths) >= 1, "git tracks no .jsonl -- nothing would be checked")

    bad = unclassified(paths, vb.OUTPUTS, vb.INPUT_LEDGERS, vb.SKIP_DIR)
    for p in bad:
        print("      unclassified: %s -- add its name to OUTPUTS in verify_bundle.py if the system writes it, "
              "or to INPUT_LEDGERS with the reason if it is hashed on purpose" % p)
    check("C1 every tracked .jsonl the manifest would hash is classified as OUTPUT or INPUT_LEDGER "
          "(%d of %d classified)" % (len(paths) - len(bad), len(paths)),
          not bad, "%d unclassified: %s" % (len(bad), ", ".join(bad)))

    tracked = set(paths)
    stale = [k for k in vb.INPUT_LEDGERS if k not in tracked]
    blank = [k for k, v in vb.INPUT_LEDGERS.items() if not str(v or "").strip()]
    check("I1 every INPUT_LEDGERS entry names a tracked .jsonl (%d entries)" % len(vb.INPUT_LEDGERS),
          not stale, "not tracked: %s" % ", ".join(stale))
    check("I2 every INPUT_LEDGERS entry gives its reason", not blank, "no reason: %s" % ", ".join(blank))

    try:
        r, lines, flagged = gate_flags([sys.executable, os.path.join(HERE, "verify_bundle.py")])
    except (OSError, subprocess.SubprocessError) as e:
        lines = None
        check("E1 verify_bundle.py ran here", False, "%s: %s" % (type(e).__name__, e))
    if lines is not None:
        ledgers = [f for f in flagged if f.lower().endswith(".jsonl")]
        compared = any(re.match(r"\s*(CHANGED/MISSING|NOT IN MANIFEST)\b", l) for l in lines) \
            or "MANIFEST" in (r.stdout or "")
        check("E1 verify_bundle.py ran here and produced a comparison", compared,
              "no comparison in its output (rc=%s): %s" % (r.returncode, (r.stdout or r.stderr or "")[-200:]))
        check("E2 G1 cannot be BLOCKED by a ledger write: no CHANGED/MISSING line names a .jsonl "
              "(%d CHANGED/MISSING line(s) in all)" % len(flagged),
              not ledgers, "flagged: %s" % ", ".join(ledgers))

    probe = "ops/verdicts.jsonl"
    if probe in tracked:
        minus = set(vb.OUTPUTS) - {"verdicts.jsonl"}
        check("M1 with verdicts.jsonl removed from OUTPUTS the checker flags %s" % probe,
              probe in unclassified(paths, minus, vb.INPUT_LEDGERS, vb.SKIP_DIR),
              "it did not -- C1 would pass on a forgotten ledger")
    else:
        check("M1 the mutation target %s is tracked" % probe, False,
              "pick another tracked ledger for M1 -- this one is gone")
    planted = "ops/a255_planted_ledger.jsonl"
    check("M2 a planted unclassified ledger is flagged",
          planted in unclassified(paths + [planted], vb.OUTPUTS, vb.INPUT_LEDGERS, vb.SKIP_DIR),
          "it was not")
    check("M3 ...and a planted one under a never-shipped directory is not (no false alarm)",
          "logs/a255_planted.jsonl" not in unclassified(["logs/a255_planted.jsonl"], vb.OUTPUTS,
                                                         vb.INPUT_LEDGERS, vb.SKIP_DIR),
          "logs/ is in SKIP_DIR, so the manifest never hashes it")

    size_checks()
    scratch_repo_checks(vb)
    write_if_clean_head_checks(vb)
    leak_checks(vb)

    print("\n  not measured: generated files that are not .jsonl (RUN_WITHOUT.json was one). "
          "They still need a hand entry in OUTPUTS; see the docstring.")
    ok = sum(1 for x in results if x)
    print("\nA255: %d/%d passed" % (ok, len(results)))
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())

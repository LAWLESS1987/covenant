#!/usr/bin/env python3
"""test_hm1_hf_mirror.py -- HM1. tools/hf_mirror.py can no longer overwrite Hugging Face or bypass his opsec guard.

As first written it force-pushed every repo's full history from a hook-less clone (A396). Driven both ways here,
with local bare repositories standing in for Hugging Face (no network):
  HM1a  an empty remote receives the push; a remote that is an ancestor fast-forwards
  HM1b  a DIVERGED remote (it holds a commit we do not) is refused and left byte-for-byte as it was
  HM1c  a tag that would move on the remote is refused
  HM1d  a new commit carrying his LAN IP is refused by the opsec scan, and the remote is unchanged
  HM1e  an identifier the remote ALREADY holds is not re-scanned: a clean fast-forward on top of it goes through
  HM1f  covenant and threefold-memory are snapshot-only, never git-pushed
  HM1g  snapshot_to_hf refuses a file carrying his identifier before any upload
  HM1h  no `--force` remains in the tool's push path
  HM1i  A566: the staging folder is removed even when it holds read-only files (git's objects); Windows-only red
  HM1k  the snapshot scan gives the answer of "every value searched in every file", in every shape tried here
  HM1l  ...without doing that: a file that holds none of a value's letters is not searched for it
  HM1m  ...and for every file of every folder: the one that holds a value is found and named, wherever it lies
  HM1n  the sign-in for GitHub and Hugging Face reaches git and stands on no command line (2026-12-25)
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import hf_mirror as HM            # noqa: E402

_results = []


def check(label, cond, detail=""):
    _results.append(bool(cond))
    print(f"{'ok   ' if cond else 'FAIL '} {label}{('  -- ' + str(detail)[:300]) if detail and not cond else ''}")


def git(*args, cwd=None):
    p = subprocess.run(["git"] + list(args), cwd=cwd, capture_output=True, text=True)
    return p.stdout.strip()


def commit(work, name, body):
    with open(os.path.join(work, name), "w") as fh:
        fh.write(body)
    git("add", name, cwd=work)
    git("-c", "user.name=hm1", "-c", "user.email=hm1@example.invalid", "commit", "-q", "-m", name, cwd=work)
    return git("rev-parse", "HEAD", cwd=work)


class StubOpsec:
    """The real scan's shape, with one planted identifier, so the guard is tested whatever this machine holds."""
    MARK = "hm1-planted-identifier-7c1f"

    def __init__(self):
        sys.path.insert(0, os.path.join(HERE, "tools"))
        import opsec_scan as O
        self.O = O

    def pair(self):
        return self.O, [("lan-ip", self.MARK)]


def main():
    base = tempfile.mkdtemp(prefix="hm1_")
    ops = StubOpsec().pair()

    def fresh(n):
        work = os.path.join(base, "work%s" % n)
        remote = os.path.join(base, "remote%s.git" % n)
        git("init", "-q", "-b", "main", work)
        git("init", "-q", "--bare", "-b", "main", remote)
        return work, remote

    # HM1a
    work, remote = fresh("a")
    tip = commit(work, "a.txt", "one\n")
    ok, why = HM.guarded_push(os.path.join(work, ".git"), remote, opsec=ops)
    check("HM1a an empty remote receives the push", ok and git("rev-parse", "main", cwd=remote) == tip, why)
    tip2 = commit(work, "b.txt", "two\n")
    ok, why = HM.guarded_push(os.path.join(work, ".git"), remote, opsec=ops)
    check("HM1a ...and a remote that is an ancestor fast-forwards", ok and git("rev-parse", "main", cwd=remote) == tip2,
          why)

    # HM1b
    work, remote = fresh("b")
    commit(work, "a.txt", "one\n")
    HM.guarded_push(os.path.join(work, ".git"), remote, opsec=ops)
    other = os.path.join(base, "otherb")
    git("clone", "-q", remote, other)
    hf_only = commit(other, "card.md", "an HF-only commit\n")
    git("push", "-q", "origin", "main", cwd=other)
    commit(work, "c.txt", "ours\n")
    ok, why = HM.guarded_push(os.path.join(work, ".git"), remote, opsec=ops)
    check("HM1b a DIVERGED remote is refused (unify first), and its HF-only commit is still its tip",
          not ok and "DIVERGED" in why and git("rev-parse", "main", cwd=remote) == hf_only, why)

    # HM1c
    work, remote = fresh("c")
    t1 = commit(work, "a.txt", "one\n")
    git("tag", "v1", cwd=work)
    HM.guarded_push(os.path.join(work, ".git"), remote, opsec=ops)
    commit(work, "b.txt", "two\n")
    git("tag", "-f", "v1", cwd=work)
    ok, why = HM.guarded_push(os.path.join(work, ".git"), remote, opsec=ops)
    check("HM1c a tag that would move is refused, and the remote's tag is unchanged",
          not ok and "MOVE" in why and git("rev-parse", "v1", cwd=remote) == t1, why)

    # HM1d
    work, remote = fresh("d")
    t1 = commit(work, "a.txt", "clean\n")
    HM.guarded_push(os.path.join(work, ".git"), remote, opsec=ops)
    commit(work, "leak.txt", "the address is %s\n" % StubOpsec.MARK)
    ok, why = HM.guarded_push(os.path.join(work, ".git"), remote, opsec=ops)
    check("HM1d a new commit carrying his identifier is REFUSED by the opsec scan, and the remote is unchanged",
          not ok and "opsec REFUSED" in why and git("rev-parse", "main", cwd=remote) == t1, why)

    # HM1e
    work, remote = fresh("e")
    commit(work, "old.txt", "already public: %s\n" % StubOpsec.MARK)
    git("push", "-q", remote, "main", cwd=work)                     # it reached the remote before the guard
    t2 = commit(work, "new.txt", "clean\n")
    ok, why = HM.guarded_push(os.path.join(work, ".git"), remote, opsec=ops)
    check("HM1e what the remote already holds is not re-scanned: a clean fast-forward on top goes through",
          ok and git("rev-parse", "main", cwd=remote) == t2, why)

    # HM1f
    check("HM1f covenant and threefold-memory are snapshot-only (never git-pushed)",
          {"covenant", "threefold-memory"} <= HM.SNAPSHOT_ONLY)

    # HM1g
    snap = os.path.join(base, "snap")
    os.makedirs(snap)
    with open(os.path.join(snap, "x.md"), "w") as fh:
        fh.write("carries %s\n" % StubOpsec.MARK)
    uploads = []

    class StubApi:                                                # no network: HF is never reached from HM1
        def __init__(self, *a, **k):
            pass

        def list_repo_files(self, *a, **k):
            return []
    # A stand-in module, not the real library: public CI and the Linux pre-push have no huggingface_hub, and
    # snapshot_to_hf imports it inside the function, so the stub is what it finds either way.
    import types
    stub = types.ModuleType("huggingface_hub")
    stub.upload_folder = lambda **kw: uploads.append(kw)
    stub.HfApi = StubApi
    saved = sys.modules.get("huggingface_hub")
    sys.modules["huggingface_hub"] = stub
    try:
        ok, why = HM.snapshot_to_hf("covenant", snap, "nobody/covenant", "no-token", opsec=ops)
    except Exception as e:                                        # noqa: BLE001 -- a crash is an answer too
        ok, why = None, "CRASHED %s: %s" % (type(e).__name__, e)
    finally:
        if saved is None:
            sys.modules.pop("huggingface_hub", None)
        else:
            sys.modules["huggingface_hub"] = saved
    check("HM1g snapshot_to_hf refuses a file carrying his identifier, before any upload",
          not ok and "opsec REFUSED" in why and not uploads, (why, uploads))

    # HM1h
    src = open(os.path.join(HERE, "tools", "hf_mirror.py"), encoding="utf-8").read()
    code = "\n".join(l for l in src.splitlines() if not l.strip().startswith("#") and '"""' not in l)
    check("HM1h no `--force` argument remains in the tool's code", '"--force"' not in code)

    # HM1i (A566): a staging clone's .git/objects are read-only; on Windows rmtree(ignore_errors=True) left them,
    # 5 GB in a week. Built with a real read-only file (no git needed), removed by the tool's own helper.
    import stat as _stat
    st = tempfile.mkdtemp(prefix="hm1i-")
    ro = os.path.join(st, "repo.git", "objects", "pack")
    os.makedirs(ro)
    f = os.path.join(ro, "pack-0.pack")
    with open(f, "wb") as fh:
        fh.write(b"x" * 64)
    os.chmod(f, _stat.S_IREAD)
    gone = HM._rmtree_staging(st)
    if not gone:                                                  # never leave the probe behind
        os.chmod(f, _stat.S_IWRITE | _stat.S_IREAD)
        import shutil as _sh
        _sh.rmtree(st, ignore_errors=True)
    # Behaviour only (A74: G3 refuses a check that reads source). On Linux a read-only file in a writable folder
    # unlinks anyway, so this can go red only on Windows, where the leak was.
    check("HM1i a staging folder holding a read-only file (git's objects) is removed by the tool's helper",
          gone, (gone,))

    # HM1j (A573): the exit code. A run that mirrored nothing returned 0. The network and git are stubbed; main() is real.
    import contextlib, io, types

    def run_main(names, push=None, create=None, mode="push", clone=(True, "")):
        def fail(*_a, **_k):
            if create:
                raise RuntimeError(create)
        hub = types.ModuleType("huggingface_hub")
        hub.HfApi = lambda token=None: types.SimpleNamespace(whoami=lambda: {"name": "hm1"})
        hub.create_repo = fail
        rows = [{"name": n, "private": False, "full": "o/" + n, "clone_url": "x"} for n in names]
        stub = {"_gh_token": lambda: "t", "_hf_token": lambda: "t", "list_owned_repos": lambda t: list(rows),
                "read_feed": lambda: ({}, ""), "holds_mode": lambda n, f, e: (mode, "stub"),
                "_run": lambda a, redact=None: clone, "_git": lambda a, cfg=(): (True, "", ""),
                "guarded_push": lambda dest, url, **k: (push or {}).get(url.rsplit("/", 1)[1], (True, "pushed"))}
        keep, was = {k: getattr(HM, k) for k in stub}, sys.modules.get("huggingface_hub")
        out = io.StringIO()
        try:
            for k, v in stub.items():
                setattr(HM, k, v)
            sys.modules["huggingface_hub"] = hub
            with contextlib.redirect_stdout(out):
                return HM.main([]), out.getvalue()
        finally:
            for k, v in keep.items():
                setattr(HM, k, v)
            sys.modules.pop("huggingface_hub", None)
            if was is not None:
                sys.modules["huggingface_hub"] = was

    got = {"all mirrored": run_main(["a", "b"]), "one refused": run_main(["a", "b"], push={"b": (False, "opsec REFUSED")}),
           "create failed": run_main(["b"], create="403"), "held": run_main(["b"], mode="refuse"),
           "clone failed": run_main(["b"], clone=(False, "no"))}
    check("HM1j the mirror exits 0 only when every repo was mirrored, and names each one that was not",
          got["all mirrored"][0] == 0 and "NOT mirrored" not in got["all mirrored"][1]
          and all(got[k][0] == 1 and "NOT mirrored, reason above: b\n" in got[k][1] for k in got if k != "all mirrored"),
          {k: v[0] for k, v in got.items()})

    # HM1k, HM1l (2026-12-24). Every value was searched in every file, twice: 26 CPU minutes a pass, 14 passes a day, and two
    # passes at once. The scan now asks first whether the value's letters are there at all, with the push guard's own question
    # (_could_match). Made-up values only; the reference is the loop as it stood.
    O = ops[0]
    made_up = [("private-person", "Kit \u00c5ngstrand"), ("device-name", "Zz-Probe-Kiosk"), ("wallet-address", "0x" + "aB12" * 10),
               ("lan-ip", "233.252.91.212"), ("tailnet-ip", "fd7a:11::c3")]
    box = os.path.join(base, "box")
    os.makedirs(box)

    def says(data, scan=(O, made_up), folder=box, name="one.bin"):
        with open(os.path.join(folder, name), "wb") as fh:
            fh.write(data)
        was = sys.modules.get("huggingface_hub")
        sys.modules["huggingface_hub"] = stub
        try:
            return HM.snapshot_to_hf("covenant", folder, "nobody/covenant", "no-token", opsec=scan)
        finally:
            sys.modules.pop("huggingface_hub", None)
            if was is not None:
                sys.modules["huggingface_hub"] = was

    def reference(data):
        return any(O._pattern(c, v).search(data.decode(enc, "ignore")) for c, v in made_up for enc in ("utf-8", "utf-16-le"))

    shapes = [b"", b"nothing of anybody's\n"]
    for _c, v in made_up:
        for t in (v, v.upper(), v.lower(), v.casefold(), v.replace("0x", ""), "x%sy" % v, "1%s2" % v, "peer_%s_5001" % v, v[:-1],
                  v.replace("K", "\u212a"), v.replace("i", "\u0131"), v.replace("s", "\u017f"), v.replace("\u00c5", "\u212b")):
            shapes += [t.encode("utf-8"), t.encode("utf-16-le"), b"\xff\x9c\x00" + t.encode("utf-8") + b"\xfe\x01",
                       b"\x9c\xff" + t.encode("utf-16-le")]
    wrong = [d[:60] for d in shapes if says(d)[0] is reference(d)]           # ok must be the opposite of "a value is there"
    held = sum(reference(d) for d in shapes)
    check("HM1k the snapshot scan answers as the full search does, in %d shapes" % len(shapes),
          not wrong and 60 < held < len(shapes) - 40, (len(wrong), wrong[:2], held, len(shapes)))

    class Counting:
        """The real scan, counting the searches its patterns make."""
        n = 0
        _literal, _could_match = staticmethod(O._literal), staticmethod(O._could_match)

        @classmethod
        def _pattern(cls, c, v):
            real = O._pattern(c, v)

            def search(text):
                cls.n += 1
                return real.search(text)
            return types.SimpleNamespace(flags=real.flags, search=search)

    clean = says(b"nothing of anybody's\n" * 50, (Counting, made_up)), Counting.n
    Counting.n = 0
    found = says(b"seen on zz-probe-kiosk today\n", (Counting, made_up)), Counting.n
    check("HM1l a clean file is not searched value by value, and one that holds a value is",
          clean[0][0] is True and clean[1] == 0 and found[0][0] is False and "device-name" in found[0][1] and found[1] >= 1,
          (clean, found))

    many = os.path.join(base, "many")
    places = [os.path.join(*x) for x in (("a.txt",), ("b.txt",), ("below", "a.txt"), ("below", "b.txt"))]
    os.makedirs(os.path.join(many, "below"))
    first = [says(b"nothing of anybody's\n", folder=many, name=x)[0] for x in places]
    named = []
    for x in places:
        named.append(says(b"seen on zz-probe-kiosk today\n", folder=many, name=x))
        says(b"nothing of anybody's\n", folder=many, name=x)
    check("HM1m one value in one of four files, in two folders: it is found and named, whichever it is",
          all(first) and [r[0] for r in named] == [False] * 4 and all(" %s carries" % x in r[1] for x, r in zip(places, named)),
          (first, named))

    lines, real = [], subprocess.run

    def seen(args, **k):
        lines.append(" ".join(args))
        return real(args, **k)
    head = "http.extraHeader=" + HM._auth_header("someone", "made-up-token")
    kept = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith("GIT_CONFIG_")}
    subprocess.run = seen
    try:
        os.environ.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="hm1.kept", GIT_CONFIG_VALUE_0="yes")
        ask = ["config", "--get-regexp", "^(http.extraheader|hm1.kept|core.eol)$"]
        by_git = HM._git(ask, cfg=["-c", head, "-c", "core.eol=lf"])[1]
        by_run = HM._run(["git", "-c", head, "-c", "core.eol=lf"] + ask)[1]
        clone = HM._sign_in_apart(HM.snapshot_clone_args(head, "https://example.invalid/x.git", "work"))[0]
    finally:
        subprocess.run = real
        for k in ("GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0"):
            os.environ.pop(k, None)
        os.environ.update(kept)
    want = ["core.eol lf", "hm1.kept yes", "http.extraheader " + head.split("=", 1)[1]]
    check("HM1n the sign-in reaches git, with every other setting, and is on no command line",
          [sorted(x.splitlines()) for x in (by_git, by_run)] == [want, want] and len(lines) == 2
          and not any("Basic" in x or "extraheader=" in x.lower() for x in lines + clone) and "core.autocrlf=false" in clone,
          (by_git, by_run, lines, clone))

    passed, total = sum(_results), len(_results)
    print(f"\nHM1: {passed}/{total} checks passed")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())

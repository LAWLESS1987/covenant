"""TG1 -- covenant_one's staged copies cannot fill a small temp folder (A547, 2026-12-13; Lawrence: "Yes, add
the guard"). WSL's /tmp, a 3.8 GB RAM tmpfs, filled with covenant_one_<pid> copies on 2026-12-05 and 2026-12-13.

  TG1.1  with room to spare on a disk, nothing is pruned, even an ended, old copy
  TG1.2  short of room, an ended copy older than an hour loses its staged tree and keeps logs/ and a note
  TG1.3  a copy whose run is still alive is kept
  TG1.4  a copy younger than an hour is kept, even when its run has ended
  TG1.5  this run's own copy is never touched
  TG1.6  names that are not covenant_one_<digits> are never touched (old fixed name, other tools, a file)
  TG1.7  a copy already pruned is not pruned again, and its note is not rewritten
  TG1.8  pressure: under 1 GiB free, or under a quarter free, is short; plenty of both is not
  TG1.9  _pid_alive: this process is alive; a finished child is not
  TG1.10 stage() runs the guard on its temp folder with its own copy as work (run, not read: A74)
  TG1.11 a temp folder that lives in memory is cleared without waiting for pressure, by the same limits (A633)
  TG1.12 which folder lives in memory is read from the system's list of mounts, the deepest one that holds it
"""
import collections
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_one as C  # noqa: E402

checks = []


def check(label, ok, detail=""):
    checks.append(bool(ok))
    print("  %s %s%s" % ("ok  " if ok else "FAIL", label, ("  -- %s" % (detail,)) if detail and not ok else ""))


U = collections.namedtuple("U", "total used free")
GiB = 1 << 30
SHORT = lambda p: U(4 * GiB, int(3.9 * GiB), int(0.1 * GiB))       # noqa: E731
ROOMY = lambda p: U(100 * GiB, 10 * GiB, 90 * GiB)                  # noqa: E731
NOW = 2_000_000_000.0


def make_copy(tmp, name, age_s, files=("covenant_unified_v8.py", "docs/x.md")):
    d = os.path.join(tmp, name)
    os.makedirs(os.path.join(d, "logs"))
    with open(os.path.join(d, "logs", "test_x.py.log"), "w") as f:
        f.write("suite log\n")
    for rel in files:
        p = os.path.join(d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write("x" * 100)
    t = NOW - age_s
    os.utime(d, (t, t))
    return d


def stripped(d):
    return set(os.listdir(d)) == {"logs", C.PRUNED_NOTE} and os.path.isfile(os.path.join(d, "logs", "test_x.py.log"))


def intact(d):
    return "covenant_unified_v8.py" in os.listdir(d) and C.PRUNED_NOTE not in os.listdir(d)


dead = lambda pid: False      # noqa: E731
live = lambda pid: True       # noqa: E731

with tempfile.TemporaryDirectory() as tmp:
    work = os.path.join(tmp, "covenant_one_1")
    os.makedirs(work)
    old = make_copy(tmp, "covenant_one_4242", 3 * 3600)

    got = C.prune_stale_stages(tmp, work, now=NOW, usage=ROOMY, alive=dead, in_memory=lambda p: False)
    check("TG1.1 room to spare on a disk: nothing pruned", got == [] and intact(old), got)

    got = C.prune_stale_stages(tmp, work, now=NOW, usage=SHORT, alive=dead, in_memory=lambda p: False)
    note = open(os.path.join(old, C.PRUNED_NOTE), encoding="utf-8").read() if os.path.exists(
        os.path.join(old, C.PRUNED_NOTE)) else ""
    check("TG1.2 short of room: ended, old copy stripped to logs/ + note",
          got == ["covenant_one_4242"] and stripped(old) and "A547" in note and "logs/ is kept" in note,
          (got, sorted(os.listdir(old))))

with tempfile.TemporaryDirectory() as tmp:
    work = os.path.join(tmp, "covenant_one_1")
    os.makedirs(work)
    d = make_copy(tmp, "covenant_one_777", 5 * 3600)
    got = C.prune_stale_stages(tmp, work, now=NOW, usage=SHORT, alive=live)
    check("TG1.3 a live run's copy is kept", got == [] and intact(d), got)

with tempfile.TemporaryDirectory() as tmp:
    work = os.path.join(tmp, "covenant_one_1")
    os.makedirs(work)
    d = make_copy(tmp, "covenant_one_778", 59 * 60)
    got = C.prune_stale_stages(tmp, work, now=NOW, usage=SHORT, alive=dead)
    check("TG1.4 a copy under an hour old is kept", got == [] and intact(d), got)

with tempfile.TemporaryDirectory() as tmp:
    own = make_copy(tmp, "covenant_one_9001", 9 * 3600)
    got = C.prune_stale_stages(tmp, own, now=NOW, usage=SHORT, alive=dead)
    check("TG1.5 this run's own copy is never touched", got == [] and intact(own), got)

with tempfile.TemporaryDirectory() as tmp:
    work = os.path.join(tmp, "covenant_one_1")
    os.makedirs(work)
    others = [make_copy(tmp, n, 9 * 3600) for n in ("covenant_one", "covenant_one_x12", "covenant_onex_5",
                                                     "prepush_123")]
    with open(os.path.join(tmp, "covenant_one_55"), "w") as f:
        f.write("a file, not a copy")
    os.utime(os.path.join(tmp, "covenant_one_55"), (NOW - 9 * 3600, NOW - 9 * 3600))
    got = C.prune_stale_stages(tmp, work, now=NOW, usage=SHORT, alive=dead)
    check("TG1.6 other names and plain files untouched",
          got == [] and all(intact(o) for o in others) and os.path.isfile(os.path.join(tmp, "covenant_one_55")), got)

with tempfile.TemporaryDirectory() as tmp:
    work = os.path.join(tmp, "covenant_one_1")
    os.makedirs(work)
    d = make_copy(tmp, "covenant_one_4343", 3 * 3600)
    first = C.prune_stale_stages(tmp, work, now=NOW, usage=SHORT, alive=dead)
    before = open(os.path.join(d, C.PRUNED_NOTE), encoding="utf-8").read()
    os.utime(d, (NOW - 3 * 3600, NOW - 3 * 3600))
    again = C.prune_stale_stages(tmp, work, now=NOW + 60, usage=SHORT, alive=dead)
    after = open(os.path.join(d, C.PRUNED_NOTE), encoding="utf-8").read()
    check("TG1.7 pruned once, not again; note unchanged", first == ["covenant_one_4343"] and again == []
          and before == after, (first, again))

s1 = C.temp_pressure(".", usage=lambda p: U(100 * GiB, 99.5 * GiB, int(0.5 * GiB)))[0]
s2 = C.temp_pressure(".", usage=lambda p: U(8 * GiB, int(6.5 * GiB), int(1.5 * GiB)))[0]   # 1.5 GiB but 19% free
s3 = C.temp_pressure(".", usage=ROOMY)[0]
s4 = C.temp_pressure(".", usage=lambda p: U(4 * GiB, 2 * GiB, 2 * GiB))[0]
check("TG1.8 pressure: <1 GiB short, <25% short, roomy not, half-free 4 GiB not", s1 and s2 and not s3 and not s4,
      (s1, s2, s3, s4))

p = subprocess.Popen([sys.executable, "-c", "pass"])
p.wait()
time.sleep(0.2)
check("TG1.9 _pid_alive: self alive, a finished child not", C._pid_alive(os.getpid()) and not C._pid_alive(p.pid),
      (C._pid_alive(os.getpid()), C._pid_alive(p.pid)))

# TG1.10 runs stage() itself (A74: reading the source is not a check). The guard is replaced by a recorder that
# stops stage() before it copies anything, and the temp folder is a sandbox, so no real copy is made or swept.
class _Called(Exception):
    pass


seen = []


with tempfile.TemporaryDirectory() as tmp:
    old, live, young = (make_copy(tmp, "covenant_one_%d" % n, age) for n, age in ((11, 7200), (12, 7200), (13, 600)))
    own = make_copy(tmp, "covenant_one_14", 7200)
    asked = []
    kept = C.prune_stale_stages(tmp, own, now=NOW, usage=ROOMY, alive=lambda p: p == 12, in_memory=lambda p: asked.append(p))
    check("TG1.11 room to spare on a disk: nothing goes, and the folder itself was asked about", kept == [] and intact(old) and asked == [tmp], (kept, asked))
    got = C.prune_stale_stages(tmp, own, now=NOW, usage=ROOMY, alive=lambda p: p == 12, in_memory=lambda p: True)
    check("TG1.11 the same room, but in memory: the ended, hour-old copy keeps its logs/ only; a live one, a young one and this run's own stay",
          got == ["covenant_one_11"] and stripped(old) and intact(live) and intact(young) and intact(own), got)
    with open(os.path.join(old, C.PRUNED_NOTE), encoding="utf-8") as f:
        note = f.read()
    check("TG1.11 and the note says why", "lives in memory" in note and "short of room" not in note, note)

with tempfile.TemporaryDirectory() as tmp:
    real = os.path.realpath(tmp).replace("\\", "/")
    table = os.path.join(tmp, "mounts")

    def kind(*rows):
        with open(table, "w", encoding="utf-8") as f:
            f.write("".join("dev %s %s rw 0 0\n" % r for r in rows))
        return C.lives_in_memory(tmp, mounts=table)
    up = os.path.dirname(real)
    check("TG1.12 a tmpfs that holds the folder is memory; a disk is not; a neighbour's tmpfs says nothing",
          kind(("/", "ext4"), (real, "tmpfs")) and kind(("/", "ext4"), (up, "ramfs")) and not kind(("/", "ext4"), (real, "ext4"))
          and not kind(("/", "ext4"), (real + "x", "tmpfs")) and not kind(("/", "ext4"), (real[:-1], "tmpfs")))
    check("TG1.12 the deepest mount decides, and of two at one place the later",
          not kind((up, "tmpfs"), (real, "ext4")) and kind((up, "ext4"), (real, "tmpfs")) and not kind((real, "tmpfs"), (real, "ext4")))
    check("TG1.12 a list that cannot be read, or is empty, is no reason to clear anything",
          not C.lives_in_memory(tmp, mounts=os.path.join(tmp, "none")) and not kind())


def _recorder(tmp, work, *a, **k):
    seen.append((tmp, work))
    raise _Called


saved_fn, saved_td = C.prune_stale_stages, tempfile.tempdir
with tempfile.TemporaryDirectory() as sandbox:
    try:
        C.prune_stale_stages, tempfile.tempdir = _recorder, sandbox
        try:
            C.stage(lambda m: None)
        except _Called:
            pass
    finally:
        C.prune_stale_stages, tempfile.tempdir = saved_fn, saved_td
check("TG1.10 stage() calls the guard on its own temp folder, with its own copy as work",
      len(seen) == 1 and seen[0][0] == sandbox
      and os.path.basename(seen[0][1]) == "covenant_one_%d" % os.getpid(), seen)

print("TG1: %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)

#!/usr/bin/env python3
"""HB1 (A607, 2026-12-24): the copy of this PC's records on another machine, end to end, with a key made for the test.

  HB1a  what goes and what does not: secrets, links, caches and what the config leaves out stay
  HB1b  a part reaches the receiver, cannot be read on the way, and opens to the same bytes
  HB1c  only what was received counts as copied; next time only what changed goes
  HB1d  the receiver stores and does nothing else: cut short, altered, too large, no room, a name with a path
  HB1g  the key: only with a passphrase that is typed twice, and nothing opens without it
  HB1f  the same bytes go once, and every file still comes back
  HB1h  a log sends only its new end, and the copies plus the passphrase are enough on another machine
  HB1e  a damaged part, or one without its list, is not called whole; nothing is written outside the folder
  HB1i  nights that go wrong: what is refused, locked, shut, missing or cut is named, and the rest still goes
  HB1j  a restore is the state of the last run: what was deleted by then is set aside, not back in its place
  HB1k  another key: a new whole copy that it opens; and no part goes where no key was received
  HB1l  an answer that was lost, or a record that was spoiled, leaves nothing out of the next copies
  HB1m  only what is really gone is taken for deleted; a new case of a name, a file that became a folder
  HB1n  one file that cannot be read does not end the run; what was written anew since the walk comes whole
  HB1o  a database at rest is left without new files beside it; one that SQLite cannot copy is named
  HB1p  a restore by somebody who has nothing else: what is missing is said in words
  HB1q  the nightly tells its owner that the copy is late, and is silent where no key was made

Offline. Every file is in a temp folder; the receiver runs as a program on this machine, without SSH.
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
R = []


def check(name, cond, detail=None):
    R.append(bool(cond))
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else "  -- %r" % (detail,)))


def put(path, data, mode="wb"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode) as fh:
        fh.write(data)


def stored():
    """What the receiver's folder holds, without the file it locks and its list."""
    return [x for x in os.listdir(STORE) if x not in (".lock", "SHA256SUMS")]


T = tempfile.mkdtemp(prefix="hb1_", dir="/tmp" if os.name != "nt" else None)      # short: gpg's socket path has a limit
os.environ["COVENANT_HOME_BACKUP"] = B = os.path.join(T, "b")
import home_backup as HB   # noqa: E402

if HB.BASE != B:
    # 2026-12-25: a harness around this suite loaded the tool before the line above, and the suite made its test key in the owner's own folder.
    sys.exit("HB1: the tool works in %s and not in this suite's folder. Nothing was done." % HB.BASE)

HB.HOME, RECV = os.path.join(T, "home"), os.path.join(HERE, "tools", "home_backup_receive.py")
STORE = os.path.join(T, "tower")
os.environ["HOME_BACKUP_KEEP_FREE"] = "0"
HB.KEEP_FREE, floor = 0, HB.KEEP_FREE
GPG = shutil.which("gpg") or r"C:\Program Files\Git\usr\bin\gpg.exe"
if not os.path.exists(GPG):
    print("HB1: NO RESULT -- there is no gpg on this machine")
    sys.exit(0)
os.makedirs(os.path.join(B, "gnupg"), mode=0o700)
conf = {"recipient": "hb1@test.invalid", "part_mb": 1, "send": [sys.executable, RECV, STORE], "gpg": GPG,
        "roots": [{"path": "records"}, {"path": "code", "skip_under": ["data/big"], "skip_files": ["*.apk"]}]}
put(os.path.join(B, "config.json"), json.dumps(conf).encode())
WORD = "four plain t\u00east words"
said = []
check("HB1g too weak a passphrase makes no key", HB.make_key(lambda _p: "longenoughbutoneword-xxxx", said.append) == 1 and not os.path.exists(os.path.join(B, HB.LOCKED)))
turns = iter([WORD, WORD + "x"])
check("HB1g two that differ make no key", HB.make_key(lambda _p: next(turns), said.append) == 1 and not os.path.exists(os.path.join(B, HB.LOCKED)))
check("HB1g the key is made, and tried", HB.make_key(lambda _p: WORD, said.append) == 0, said)
lock0 = open(os.path.join(B, HB.LOCKED), "rb").read()
check("HB1g a second time changes nothing", HB.make_key(lambda _p: WORD, said.append) == 1 and open(os.path.join(B, HB.LOCKED), "rb").read() == lock0)
q0 = HB.gpg(conf, "--list-secret-keys", stdout=subprocess.PIPE, stderr=subprocess.PIPE)
check("HB1g this PC keeps no private half that opens without the passphrase", b"sec" not in q0.communicate()[0]
      and not os.path.isdir(os.path.join(B, "gnupg", "private-keys-v1.d")) or not os.listdir(os.path.join(B, "gnupg", "private-keys-v1.d")))
check("HB1g the passphrase is in no file here", not any(WORD.encode() in open(os.path.join(d0, f0), "rb").read() for d0, _s, fs in os.walk(B) for f0 in fs
                                                        if not f0.startswith("S.")))
conf["recipient"] = HB.config()["recipient"]
HB.stop_agent(conf, B)

H = HB.HOME
put(H + "/records/sends.jsonl", b'{"n": 1}\n' * 1000)
put(H + "/records/na\u00efve name.md", "caf\u00e9".encode())
put(H + "/records/empty.txt", b"")
put(H + "/code/a.py", b"print(1)\n")
for n in ("records/node.key", "records/.env", "records/my_tokens.json", "code/.ssh/id", "code/node_modules/x.js", "code/data/big/set.bin", "code/app.apk"):
    put(H + "/" + n, b"MUST-NOT-GO")
put(H + "/records/noise.bin", os.urandom(1500000))                # over one part
db = sqlite3.connect(H + "/records/mem.db")
db.execute("create table t(x)")
db.execute("insert into t values ('kept')")
db.commit()                                                       # and left open, as a running program would
try:
    os.symlink(H + "/code/data", H + "/records/link", target_is_directory=True)
except OSError:
    pass
names = sorted(r + "/" + rel for r, rel, *_ in HB.walk(conf))
check("HB1a what goes", names == ["code/a.py", "records/empty.txt", "records/mem.db", "records/na\u00efve name.md", "records/noise.bin",
                                  "records/sends.jsonl"], names)

log = []
rc = HB.run(say=log.append)
parts = [os.path.join(STORE, f) for f in sorted(stored())]
check("HB1b everything was received, in more than one part", rc == 0 and len(parts) > 1 and "6 of 6" in log[-1], (rc, log))
check("HB1b copying starts no helper that could outlive it", not os.path.exists(os.path.join(B, "gnupg", "S.gpg-agent")), os.listdir(os.path.join(B, "gnupg")))
raw = b"".join(open(x, "rb").read() for x in parts)
check("HB1b neither names nor words can be read in what was stored", b"sends.jsonl" not in raw and b'{"n": 1}' not in raw and b"HOME_BACKUP" not in raw)
out = os.path.join(T, "back")
check("HB1b it opens whole", HB.restore(parts, out, WORD, say=log.append) == 0, log[-3:])
same = [n for n in names if n != "records/mem.db" and open(os.path.join(out, n), "rb").read() == open(os.path.join(H, n), "rb").read()]
check("HB1b and holds the same bytes", len(same) == 5, same)
con = sqlite3.connect(os.path.join(out, "records", "mem.db"))
check("HB1b the open database is a whole one", con.execute("select x from t").fetchall() == [("kept",)])
con.close()
db.close()
try:
    HB.restore(parts, out, WORD, say=log.append)
    check("HB1b a folder that is not empty is refused", False)
except SystemExit:
    check("HB1b a folder that is not empty is refused", True)

n0 = len(stored())
HB.run(say=log.append)
check("HB1c nothing new: nothing goes", len(stored()) == n0 and "0 of 0" in log[-1], log[-1])
put(H + "/records/sends.jsonl", b'{"n": 2}\n', "ab")
good = conf["send"]
for bad, what in (([sys.executable, "-c", "import sys; sys.stdin.buffer.read(); print('OK x 1 ' + 'a' * 64)"], "a wrong answer"),
                  ([sys.executable, "-c", "raise SystemExit(3)"], "a receiver that hangs up"),
                  ([sys.executable, "-c", "import sys; sys.stdin.buffer.read()"], "no answer")):
    conf["send"] = bad
    put(os.path.join(B, "config.json"), json.dumps(conf).encode())
    rc = HB.run(say=log.append)
    check("HB1c %s: not counted as copied, and it says so" % what, rc == 1 and "0 of 1" in log[-1] and "not received" in log[-1], log[-1])
conf["send"] = good
put(os.path.join(B, "config.json"), json.dumps(conf).encode())
rc = HB.run(say=log.append)
new = sorted(set(os.path.join(STORE, f) for f in stored()) - set(parts))
check("HB1c then only the changed file goes", rc == 0 and "1 of 1" in log[-1] and len(new) == 1, log[-1])
out2 = os.path.join(T, "back2")
HB.restore(parts + new, out2, WORD, say=log.append)
check("HB1c older parts and the newer one together give today's file", open(out2 + "/records/sends.jsonl", "rb").read() == open(H + "/records/sends.jsonl", "rb").read())
check("HB1c the runs are on record", [json.loads(x)["kind"] for x in open(os.path.join(B, "runs.jsonl"), encoding="utf-8")].count("run") == 6)
HB.KEEP_FREE = 10**18
put(H + "/records/late.txt", b"late")
rc = HB.run(say=log.append)
check("HB1c a nearly full disk here: nothing goes, and it says so", floor == 5e9 and rc == 1 and "is free here" in log[-1], (floor, log[-1]))
HB.KEEP_FREE = 0

# HB1f: the same bytes go once, also when the first holder changes afterwards
BLOCK = os.urandom(300000)
put(H + "/records/first.bin", BLOCK)
put(H + "/code/copy1.bin", BLOCK)
s0 = set(stored())
HB.run(say=log.append)
got = set(stored()) - s0
check("HB1f two equal files in one run: their bytes go once", len(got) == 1 and os.path.getsize(os.path.join(STORE, *got)) < 400000)
put(H + "/code/copy2.bin", BLOCK)
s1 = set(stored())
HB.run(say=log.append)
check("HB1f an equal file later: only its name goes", os.path.getsize(os.path.join(STORE, *(set(stored()) - s1))) < 5000)
for name in ("records/first.bin", "code/copy1.bin", "code/copy2.bin"):
    put(H + "/" + name, name.encode() * 100)                      # every holder of the block changes, and in the same run it comes back elsewhere
put(H + "/code/again.bin", BLOCK)
HB.run(say=log.append)
put(H + "/code/later.bin", BLOCK)
HB.run(say=log.append)
out3 = os.path.join(T, "back3")
rc = HB.restore([os.path.join(STORE, f) for f in stored()], out3, WORD, say=log.append)
now = {r + "/" + rel: open(full, "rb").read() for r, rel, full, *_ in HB.walk(conf) if not rel.endswith("mem.db")}
check("HB1f all parts together, in any order given, are today's files", rc == 0 and len(now) == 11
      and all(open(os.path.join(out3, n), "rb").read() == v for n, v in now.items()), (rc, log[-3:], len(now)))

# HB1h: a log that grew sends its end; one that was rewritten goes whole
LOG = os.urandom(400000)
put(H + "/records/big.log", LOG)
put(H + "/records/rewritten.log", LOG[::-1])
HB.run(say=log.append)
put(H + "/records/big.log", b"new line\n", "ab")
s2 = set(stored())
HB.run(say=log.append)
check("HB1h a log that grew: only its end goes", os.path.getsize(os.path.join(STORE, *(set(stored()) - s2))) < 5000)
put(H + "/records/rewritten.log", os.urandom(400000) + b"longer")
s3 = set(stored())
HB.run(say=log.append)
last = os.path.join(STORE, *(set(stored()) - s3))
check("HB1h one that is longer but starts otherwise goes whole", os.path.getsize(last) > 390000)
put(H + "/records/big.log", b"another\n", "ab")
HB.run(say=log.append)
end = os.path.join(STORE, sorted(x for x in stored() if "LOCKED" not in x)[-1])
check("HB1h an end without its start is not called whole", HB.restore([end], os.path.join(T, "o8"), WORD, say=log.append) == 1)
out4, every = os.path.join(T, "back4"), [os.path.join(STORE, f) for f in stored()]
check("HB1h the locked key was stored too, once", sum("LOCKED-KEY" in x for x in every) == 1)
rc = HB.restore([STORE], out4, WORD, say=log.append, base=os.path.join(T, "another-machine"))
now = {r + "/" + rel: open(full, "rb").read() for r, rel, full, *_ in HB.walk(conf) if not rel.endswith("mem.db")}
check("HB1h on a machine that has only the copies and the passphrase, all of today's files come back", rc == 0 and len(now) == 13
      and all(open(os.path.join(out4, n), "rb").read() == v for n, v in now.items()), (rc, log[-4:], len(now)))

conf["receiver_limit_gb"] = HB.kept_there(B) / 1e9 / 0.8
put(os.path.join(B, "config.json"), json.dumps(conf).encode())
HB.run(say=log.append)
check("HB1h it warns while there is still room", any(x.startswith("WARNING") for x in log[-3:]), log[-3:])
conf["receiver_limit_gb"] = 45
put(os.path.join(B, "config.json"), json.dumps(conf).encode())
seen = len(log)
HB.run(say=log.append)
check("HB1h and not before", not any(x.startswith("WARNING") for x in log[seen:]))
s5 = set(stored())
rc = HB.run(say=log.append, fresh=True)
only = [os.path.join(STORE, f) for f in set(stored()) - s5]
out5 = os.path.join(T, "back5")
rc2 = HB.restore(only, out5, WORD, say=log.append)
check("HB1h a fresh copy needs none of the older parts, and the old record is kept", rc == rc2 == 0 and any(x.startswith("state-until") for x in os.listdir(B))
      and all(open(os.path.join(out5, n), "rb").read() == v for n, v in now.items()), log[-3:])
whole = sum(os.path.getsize(x) for x in only) / 1e9
put(os.path.join(B, "config.json"), json.dumps(dict(conf, receiver_limit_gb=whole / 0.7)).encode())
HB.run(say=log.append)
soon, seen = HB.notes(B)[-1]["filling"], len(log)
put(os.path.join(B, "config.json"), json.dumps(dict(conf, receiver_limit_gb=whole / 0.8)).encode())
HB.run(say=log.append)
check("HB1h once the older parts were moved away and a new whole copy began, only that one counts, and the warning says how to do it", not soon and HB.kept_there(B) / 1e9 > whole
      and any(x.startswith("WARNING") and "move all parts into another folder there first, then run --fresh" in x for x in log[seen:]), (soon, whole, HB.kept_there(B), log[seen:]))
put(os.path.join(B, "config.json"), json.dumps(conf).encode())
b2 = os.path.join(T, "one-second")
os.makedirs(b2)
for n, whole_copy in ((5, 1), (7, 2)):                             # GitHub, 2026-12-25: two copies in one second were counted together
    HB.note({"kind": "part", "bytes": n, "copy": whole_copy}, b2)
check("HB1h parts of an older whole copy are not counted, noted in the same second too", (HB.kept_there(b2, 2), HB.kept_there(b2)) == (7, 12), (HB.kept_there(b2, 2), HB.kept_there(b2)))


def recv(data, *extra, **env):
    r = subprocess.run([sys.executable, RECV, STORE, *extra], input=data, capture_output=True, env=dict(os.environ, **env))
    return r.returncode, r.stdout.decode()


body = b"x" * 1000
d = hashlib.sha256(body).hexdigest()
head = lambda label="t", size=1000, dig=d: ("covenant-backup 1 %s %d %s\n" % (label, size, dig)).encode()   # noqa: E731
before = sorted(stored())
for what, data, env in (("cut short", head() + body[:500], {}), ("altered", head() + b"y" * 1000, {}), ("too large", head(size=7 * 10**9) + body, {}),
                        ("no room", head() + body, {"HOME_BACKUP_KEEP_FREE": str(10**18)}), ("the folder is at its limit", head() + body, {"HOME_BACKUP_MAX_FOLDER": "900000"}), ("a label with a path", head(label="../x") + body, {}),
                        ("no header", body, {}), ("nothing", b"", {})):
    code, said = recv(data, **env)
    check("HB1d %s: refused, and nothing is left behind" % what, code != 0 and said.startswith("NO") and sorted(stored()) == before, (code, said))
code, said = recv(head() + body)
same = [recv(head("twin", 1000, hashlib.sha256(x).hexdigest()) + x) for x in (b"1" * 1000, b"2" * 1000)]
check("HB1d two with one label, one after the other, are both stored", all(c0 == 0 for c0, _s in same), same)
os.environ["HOME_BACKUP_MAX_FOLDER"] = "1000"
put(H + "/records/late2.txt", b"late too")
rc = HB.run(say=log.append)
del os.environ["HOME_BACKUP_MAX_FOLDER"]
check("HB1d a refusal is a failed run, and the reason is passed on", rc == 1 and "the folder has reached its limit" in log[-1], log[-1])
check("HB1d a whole one is stored", code == 0 and said.startswith("OK ") and len(stored()) == len(before) + 3, said)
p1 = subprocess.Popen([sys.executable, RECV, STORE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=dict(os.environ, HOME_BACKUP_IDLE="4"))
p1.stdin.write(head("slow") + body[:10])
p1.stdin.flush()
for _ in range(100):
    if any(x.endswith(".part") for x in stored()):
        break
    time.sleep(0.05)
check("HB1d a second one while one is coming in: refused", recv(head("second") + body)[1].startswith("NO another part"))
if os.name == "nt":
    p1.communicate()                                              # no idle limit on Windows: the sender hangs up
    check("HB1d the one that hung up left nothing", p1.returncode != 0 and not any(x.endswith(".part") for x in stored()))
else:
    said = p1.stdout.read().decode()                              # the sender stays on the line and says nothing
    check("HB1d a sender that falls silent is cut off, and nothing is left", p1.wait() != 0 and "NO nothing came" in said
          and not any(x.endswith(".part") for x in stored()), said)
    try:
        p1.stdin.close()
    except OSError:
        pass
    check("HB1d only its owner can read the folder's parts", all(os.stat(os.path.join(STORE, x)).st_mode & 0o077 == 0 for x in stored()))
check("HB1d after that the next one is taken", recv(head("next") + body)[0] == 0)
src = open(RECV, encoding="utf-8").read()
check("HB1d what the sender asks for is never looked at", "SSH_ORIGINAL_COMMAND" not in src and "subprocess" not in src)

check("HB1g with a wrong passphrase nothing opens", HB.restore(parts, os.path.join(T, "o9"), "four other words here", say=log.append) == 1)
hurt = os.path.join(T, "hurt.gpg")
b = bytearray(open(new[0], "rb").read())
b[len(b) // 2] ^= 1
put(hurt, bytes(b))
check("HB1e one changed bit: not whole", HB.restore([hurt], os.path.join(T, "o3"), WORD, say=log.append) == 1)
put(hurt, open(new[0], "rb").read()[:-200])
check("HB1e a cut part: not whole", HB.restore([hurt], os.path.join(T, "o4"), WORD, say=log.append) == 1)


def handmade(members, listed):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data, *start in members + ([("HOME_BACKUP_MANIFEST.json", json.dumps({"files": listed}).encode())] if listed is not None else []):
            ti = tarfile.TarInfo(name)
            ti.pax_headers = {"HB.from": str(start[0])} if start else {}
            ti.size = len(data)
            tar.addfile(ti, io.BytesIO(data))
    with open(hurt, "wb") as fh:
        q = HB.gpg(conf, "--trust-model", "always", "--recipient", conf["recipient"], "--encrypt", stdin=subprocess.PIPE, stdout=fh)
        q.communicate(buf.getvalue())


handmade([("../outside.txt", b"no")], [])
check("HB1e a name that leaves the folder is not written", HB.restore([hurt], os.path.join(T, "o5"), WORD, say=log.append) == 1
      and not os.path.exists(os.path.join(T, "outside.txt")))
handmade([("records/a", b"1")], [["records/a", 1, hashlib.sha256(b"2").hexdigest()]])
check("HB1e a file that differs from the list: not whole", HB.restore([hurt], os.path.join(T, "o7"), WORD, say=log.append) == 1)
handmade([("records/a", b"1")], None)
check("HB1e a part without its list: not whole", HB.restore([hurt], os.path.join(T, "o6"), WORD, say=log.append) == 1)

# HB1i (laptop audit, 2026-12-24). A home, a receiver and a state of their own; the key is the one from above.
B2, H, TOWER2 = os.path.join(T, "b2"), os.path.join(T, "home2"), os.path.join(T, "tower2")
shutil.copytree(B, B2, ignore=shutil.ignore_patterns("state*", "runs*", "stage", "S.*"))
HB.HOME, HB.LOCKED_FOR = H, 1
conf2 = dict(conf, largest_gb=0.004, left_alone=["old-*"], send=[sys.executable, RECV, TOWER2],
             roots=[{"path": "a"}, {"path": "gone"}, {"path": "b", "only_files": True}, {"path": "c"}, {"path": "shut"}])


def night(**changed):
    """One run: its exit code, or the name of what it raised, and the note it left."""
    put(os.path.join(B2, "config.json"), json.dumps(dict(conf2, **changed)).encode())
    try:
        rc = HB.run(say=log.append, base=B2)
    except Exception as e:                                        # noqa: BLE001
        rc = type(e).__name__
    return rc, (HB.notes(B2) or [{}])[-1]


def copied(name):
    """(rows, sum) of a database in a restore of everything the receiver has."""
    where = tempfile.mkdtemp(prefix="r", dir=T)
    HB.restore([TOWER2], where, WORD, say=log.append)
    beside = [x for x in os.listdir(os.path.join(where, "a")) if x.startswith(os.path.basename(name) + "-")]
    con = sqlite3.connect(os.path.join(where, name))
    try:
        return con.execute("select count(*), sum(x) from t").fetchone() + (beside,)
    except sqlite3.Error as e:
        return repr(e)
    finally:
        con.close()


put(H + "/a/noise.bin", os.urandom(3000000))
put(H + "/b/huge.bin", os.urandom(5000000))
put(H + "/b/under/x.txt", b"in a folder of b")
put(H + "/c/after.txt", b"after the huge one")
put(H + "/shut/x.txt", b"in a folder that cannot be read")
for x in ("old-work", "new-work"):
    os.makedirs(os.path.join(H, x))
put(H + "/a-worktree/.git", b"gitdir: elsewhere")
live = sqlite3.connect(H + "/a/live.db", isolation_level=None)
live.execute("pragma journal_mode=wal")
live.execute("create table t(x integer primary key, y)")
live.executemany("insert into t values(?, ?)", [(i, "early" * 60) for i in range(300)])
held = sqlite3.connect(H + "/a/held.db", isolation_level=None)
held.execute("create table t(x)")
held.execute("begin exclusive")

os.environ["HOME_BACKUP_MAX_FOLDER"] = str(len(lock0) + 1000)
rc, n = night()
del os.environ["HOME_BACKUP_MAX_FOLDER"]
check("HB1i the key goes before all else, also when the parts are refused", any("LOCKED-KEY" in x for x in os.listdir(TOWER2)), os.listdir(TOWER2))
check("HB1i a refusal is a failed run, and the note says why", rc == 1 and "the folder has reached its limit" in n["why"], (rc, n))
put(os.path.join(T, "rude.py"), b"import sys\nsys.stdin.buffer.readline()\nprint('NO the folder has reached its limit')\nsys.exit(3)\n")
said = HB.send({"send": [sys.executable, "-I", os.path.join(T, "rude.py")]}, H + "/a/noise.bin", "x", "0" * 64, 3000000)
check("HB1i a refusal in the middle of a part gives its reason, not only a broken pipe", said == (False, "it said: the folder has reached its limit"), said)
real = os.scandir


def scandir(path):
    if str(path).endswith("shut"):
        raise PermissionError(13, "shut")
    return real(path)


os.scandir = scandir
rc, n = night()
os.scandir = real
took = HB.load_state(B2)["files"]
check("HB1i a file larger than a part is named, and what comes after it goes", rc == 0 and ["b/huge.bin", "larger than one part, 0.0 GB"] in n["unread_names"] and "c/after.txt" in took, (rc, n))
check("HB1i a database that a program holds locked is named and does not hold up the run", ["a/held.db", "TimeoutError"] in n["unread_names"] and "a/held.db" not in took, n)
check("HB1i a folder that is not there, and one that cannot be read, are named", n["missed_names"] == [["gone", "FileNotFoundError"], ["shut", "PermissionError"]], n)
check("HB1i of a root with only_files its folders stay", "b/under/x.txt" not in took and n["not_listed"] == ["new-work"], (sorted(took), n))
live.execute("insert into t values(1000, 'only in the -wal')")
held.execute("rollback")
rc, n = night()
check("HB1i rows that are only in the -wal are seen and copied", copied("a/live.db") == (301, sum(range(300)) + 1000, []), copied("a/live.db"))
check("HB1i and the one that was locked goes when it is free", rc == 0 and "a/held.db" in HB.load_state(B2)["files"], n)
live.executemany("insert into t values(?, ?)", [(i, "later" * 60) for i in range(2000, 2600)])
live.execute("delete from t where x < 100")
live.execute("vacuum")
right = live.execute("select count(*), sum(x) from t").fetchone()
live.close()                                                      # the -wal is folded in and is gone
held.close()
rc, n = night()
check("HB1i a database comes back as it was last, not as an old -wal says", copied("a/live.db") == right + ([],), (right, copied("a/live.db")))
subprocess.run([sys.executable, "-c", "import os, sqlite3, sys\nc = sqlite3.connect(sys.argv[1], isolation_level=None)\nc.execute('create table t(x, y)')\n"
                "c.executemany('insert into t values(?, ?)', [(1, 'a' * 900)] * 400)\nc.execute('pragma cache_size=2')\nc.execute('begin')\n"
                "c.execute('update t set x = 2, y = upper(y)')\nos._exit(0)", H + "/a/died.db"], check=True)
check("HB1i (a program that died in mid-write left its journal)", os.path.getsize(H + "/a/died.db-journal") > 0)
rc, n = night()
check("HB1i a half write is undone in the copy, and the original is left as it was", copied("a/died.db") == (400, 400, []) and os.path.exists(H + "/a/died.db-journal"), copied("a/died.db"))
shutil.copyfile(H + "/a/died.db", H + "/a/trap.db")               # SQLite deletes the file that a journal names at its end, after undoing
put(os.path.join(T, "kept.txt"), b"no business of the database")
other, page = os.fsencode(os.path.join(T, "kept.txt")), 0x40000000 // 4096 + 1
with open(H + "/a/died.db-journal", "rb") as fh0:
    put(H + "/a/trap.db-journal", fh0.read() + page.to_bytes(4, "big") + other + len(other).to_bytes(4, "big") + sum(other).to_bytes(4, "big") + bytes.fromhex("d9d505f920a163d7"))
rc, n = night()
check("HB1i a journal that names another file is not obeyed: that file stays, and the database is named as not taken",
      os.path.exists(os.path.join(T, "kept.txt")) and any(x[0] == "a/trap.db" for x in n["unread_names"]), (rc, n["unread_names"], os.listdir(T)))
os.remove(H + "/a/trap.db")
os.remove(H + "/a/trap.db-journal")
put(os.path.join(B2, "runs.jsonl"), b'{"t": "2026-12-24T03:0', "ab")
put(os.path.join(B2, "state.json"), b"\0" * 500)
put(H + "/a/one.txt", b"one more")
rc, n = night()
check("HB1i a note and a state that a power cut spoiled do not stop the next run", rc == 0 and n.get("ok") and n["files"] < 5 and "a/one.txt" in HB.load_state(B2)["files"], (rc, n))
check("HB1i after a good run it stands well, for two days", HB.standing(B2)[0] == 0 and HB.standing(B2, now=time.time() + 47 * 3600)[0] == 0
      and HB.standing(B2, now=time.time() + 49 * 3600)[0] == 1, HB.standing(B2))
check("HB1i it names what was not taken, and gives counts only when others read it", all(x in HB.standing(B2)[1] for x in ("huge.bin", "gone", "new-work"))
      and not any(x in HB.standing(B2, names=False)[1] for x in ("huge", "gone", "work")), (HB.standing(B2), HB.standing(B2, names=False)))
# HB1j: a branch of git whose loose file was packed away came back at its old commit, and a grant that was withdrawn by removing its file came back
for x in ("a/GRANT", "shut/x.txt"):
    put(os.path.join(H, x), b"granted " * 50)
night()
os.remove(H + "/a/GRANT")
os.scandir = scandir                                              # and one folder cannot be read that night: its files are not gone
rc, n = night()
os.scandir = real
where = os.path.join(T, "last")
rc2 = HB.restore([TOWER2], where, WORD, say=log.append)
check("HB1j what was deleted before the last run is set aside in a restore", rc == rc2 == 0 and not os.path.exists(where + "/a/GRANT")
      and os.path.exists(os.path.join(where, HB.GONE, "a", "GRANT")) and '1 that were deleted before the last copy are in' in log[-1], (rc, rc2, log[-1]))
check("HB1j what lies in a folder that could not be read is not taken for deleted", os.path.exists(where + "/shut/x.txt") and "shut/x.txt" in HB.load_state(B2)["files"])
put(H + "/a/GRANT", b"granted " * 50)
night()
where = os.path.join(T, "last2")
HB.restore([TOWER2], where, WORD, say=log.append)
check("HB1j and it is in its place again when it was made anew", open(where + "/a/GRANT", "rb").read() == b"granted " * 50)
sent2 = sorted(os.path.join(TOWER2, x) for x in os.listdir(TOWER2) if x.endswith(".gpg") and "LOCKED" not in x)
log.clear()
rc = HB.restore([x for x in sent2 if "-00003" not in x], os.path.join(T, "gap"), WORD, say=log.append)
check("HB1j a part that is not there is named, whether or not a later one needs it", rc == 1 and any("part 3 -- not here" in x for x in log), log)
put(H + "/a/two.txt", b"two more")
rc, n = night(recipient="nobody@test.invalid")
check("HB1i a run that fails with an exception leaves a note", isinstance(rc, str) and n.get("ok") is False and "failed" in HB.standing(B2)[1], (rc, n))
check("HB1i where no key was made it is not in use, and says so", HB.standing(os.path.join(T, "none")) == (0, "home backup: not in use on this machine"))



# HB1k to HB1q (read again by two others, 2026-12-25). Most of these went wrong with the tool as it was after HB1j; some are here because a fault that was
# planted on purpose went unseen.
def bench(name, **more):
    """A home, a state and a receiver of their own, with the key from above: their folders, and one run as a function."""
    h, b, r = (os.path.join(T, name, x) for x in "hbr")
    shutil.copytree(B, b, ignore=shutil.ignore_patterns("state*", "runs*", "stage", "S.*"))
    c0 = dict(dict(conf, send=[sys.executable, RECV, r], roots=[{"path": "a"}]), **more)

    def night(fresh=False, minutes=None, **changed):
        HB.HOME = h
        while os.path.isdir(r) and any(x.startswith(time.strftime("%Y%m%dT%H%M%S", time.gmtime())) for x in os.listdir(r)):
            time.sleep(0.05)                                      # the receiver names what it stores by the second, and nights are not that near to each other
        put(os.path.join(b, "config.json"), json.dumps(dict(c0, **changed)).encode())
        try:
            rc = HB.run(minutes, say=log.append, base=b, fresh=fresh)
        except Exception as e:                                    # noqa: BLE001
            rc = "%s: %s" % (type(e).__name__, str(e)[:100])
        return rc, (HB.notes(b) or [{}])[-1]
    return h, b, r, night


def under(top):
    """{name: bytes} of every file under a folder."""
    out, top = {}, HB._long(top)
    for d, _s, fs in os.walk(top):
        for f in fs:
            with open(os.path.join(d, f), "rb") as fh:
                out[os.path.join(d, f)[len(top) + 1:].replace(os.sep, "/")] = fh.read()
    return out


def back(parts, word=WORD):
    """A restore on a machine that has nothing but these files and the passphrase: exit code, what it says, what is in its place, what was set aside."""
    where, say = tempfile.mkdtemp(prefix="r", dir=T), []
    try:
        rc = HB.restore(parts, where, word, say=say.append, base=os.path.join(T, "another-machine"))
    except (Exception, SystemExit) as e:                          # noqa: BLE001
        rc = "%s: %s" % (type(e).__name__, str(e)[:200])
    got = under(where)
    return rc, say, {k: v for k, v in got.items() if not k.startswith(HB.GONE)}, {k: v for k, v in got.items() if k.startswith(HB.GONE)}


h, b, r, night = bench("k")
os.replace(os.path.join(b, HB.LOCKED), os.path.join(b, "elsewhere.asc"))
put(h + "/a/one.txt", b"one")
put(h + "/a/grows.log", LOG)
rc, n = night()
check("HB1k where the locked key is not at hand and was never received, nothing goes, and status says so", rc == 1 and "locked key" in n["why"] and not os.path.exists(r)
      and "not in use" not in HB.standing(b)[1], (rc, n, HB.standing(b)))
os.replace(os.path.join(b, "elsewhere.asc"), os.path.join(b, HB.LOCKED))
rc = night(send=[sys.executable, "-c", "raise SystemExit(255)"])[0]
rc = rc, night()[0]
check("HB1k a key that was not received goes the next night", rc == (1, 0) and sum("LOCKED-KEY" in x for x in os.listdir(r)) == 1, (rc, os.listdir(r)))
again, HB.KEY_AGAIN = HB.KEY_AGAIN, 0
night()
HB.KEY_AGAIN = again
night()
check("HB1k the locked key goes once more after a week, as its folder may have been emptied", again == 7 * 86400 and sum("LOCKED-KEY" in x for x in os.listdir(r)) == 2, os.listdir(r))
os.replace(os.path.join(b, HB.LOCKED), os.path.join(b, "forgotten.asc"))
OTHER = "five quite other new words"
rc = HB.make_key(lambda _p: OTHER, log.append, base=b)
put(h + "/a/grows.log", b"one more line\n", "ab")
rc = rc, night()[0]
rc2, told, got, aside = back([r], OTHER)
check("HB1k when the owner made another key, the next run is a whole copy that it opens", rc == (0, 0) and got == under(h) and not aside, (rc, told, sorted(got)))
check("HB1k and the part it cannot open is named as that", rc2 == 1 and any("locked with a key that this passphrase does not open" in x for x in told), told)

h, b, r, night = bench("l")
for x, data in (("grows.log", LOG), ("away.txt", b"away for a night" * 9), ("stays.txt", b"stays")):
    put(h + "/a/" + x, data)
was = os.stat(h + "/a/away.txt")
night()
put(h + "/a/grows.log", b"second\n", "ab")
put(h + "/a/short-lived.txt", b"only in the part without an answer" * 9)
os.remove(h + "/a/away.txt")
mute = [sys.executable, "-c", "import subprocess, sys; subprocess.run(sys.argv[1:], stdout=subprocess.DEVNULL)", sys.executable, RECV, r]
rc, n = night(send=mute)
os.remove(h + "/a/short-lived.txt")
put(h + "/a/away.txt", b"away for a night" * 9)
os.utime(h + "/a/away.txt", ns=(was.st_mtime_ns, was.st_mtime_ns))
put(h + "/a/grows.log", b"third\n", "ab")
rc2, n = night()
put(h + "/a/grows.log", b"fourth\n", "ab")
liar = "import sys; h = sys.stdin.buffer.readline().split(); sys.stdin.buffer.read(); print('OK x', %s)"
lies = [night(send=[sys.executable, "-c", liar % x]) for x in ("h[3].decode(), 'a' * 64", "int(h[3]) - 1, h[4].decode()")]
check("HB1l an answer with the right size and another sha256 does not count, nor one the other way round", [(x, n["files"]) for x, n in lies] == [(1, 0)] * 2, lies)
asleep = night(send=[sys.executable, "-c", "raise SystemExit(255)"])[0]
night()
raw = [x["raw"] for x in HB.notes(b) if x.get("kind") == "part"][-1]
check("HB1l a night without an answer does not make the next one send a log whole again", asleep == 1 and raw < 100, (asleep, raw))
rc3, told, got, aside = back([r])
check("HB1l a part that was stored and whose answer was lost: later copies are whole all the same", (rc, rc2, rc3) == (1, 0, 0) and got == under(h), (rc, rc2, rc3, told))
check("HB1l and what was only in it, and is deleted since, is not back", HB.GONE + "/a/short-lived.txt" in aside, list(aside))
put(h + "/a/short-lived.txt", b"and once more" * 30)
night()
os.remove(h + "/a/short-lived.txt")
put(os.path.join(b, "state.json"), b"\0" * 500)
put(h + "/a/grows.log", b"fifth\n", "ab")
rc = night()[0]
rc2, told, got, aside = back([r])
check("HB1l the same when a power cut spoiled the record of the last part", rc == rc2 == 0 and got == under(h), (rc, rc2, told, sorted(got)))
st = HB.load_state(b)
check("HB1l the record holds only what is there now, so it does not grow for ever", set(st["have"]) == {x[2] for x in st["files"].values()}, len(st["have"]))
for x in ("early.bin", "late.bin"):
    put(h + "/a/" + x, os.urandom(900000))
old = set(os.listdir(r))
night(fresh=True)
rc, told = back([os.path.join(r, x) for x in os.listdir(r) if x in old or "-00001_" not in x])[:2]
check("HB1l the first part of a newer whole copy is missed as well", rc == 1 and any("part 1 -- not here" in x for x in told), told)
for x in ("state.json", "state.json.before"):
    put(os.path.join(b, x), b"\0" * 500)
os.remove(h + "/a/late.bin")
rc = night()[0]
rc2, told, got, aside = back([r])
check("HB1l when nothing of the record can be read, a new whole copy goes by itself, and what the last part held and is deleted since is not back", rc == rc2 == 0
      and got == under(h) and HB.GONE + "/a/late.bin" in aside, (rc, rc2, told, sorted(aside)))

h, b, r, night = bench("row")
put(h + "/a/stays.log", LOG)
put(h + "/a/twin1.bin", BLOCK)
os.utime(h + "/a/twin1.bin", (1.6e9, 1.6e9))
night()
put(h + "/a/in-part-2.txt", b"received, and deleted later" * 9)
put(h + "/a/twin2.bin", BLOCK)
os.utime(h + "/a/twin2.bin", (1.7e9, 1.7e9))
night()
put(h + "/a/in-part-3.txt", b"stored, and nobody here knows" * 9)
put(h + "/a/stays.log", b"second\n", "ab")
night(send=[sys.executable, "-c", "import subprocess, sys; subprocess.run(sys.argv[1:], stdout=subprocess.DEVNULL)", sys.executable, RECV, r])
for x in ("a/in-part-2.txt", "a/in-part-3.txt"):
    os.remove(h + "/" + x)
put(os.path.join(b, "state.json"), b"\0" * 500)
put(h + "/a/stays.log", b"third\n", "ab")
rc = night()[0]
rc2, told, got, aside = back([r])
check("HB1l an answer that is lost, and then a spoiled record: no part is called missing that is there, and what was deleted is not back", rc == rc2 == 0 and got == under(h)
      and {HB.GONE + "/a/in-part-2.txt", HB.GONE + "/a/in-part-3.txt"} <= set(aside), (rc, rc2, told, sorted(aside)))
where = os.path.join(T, "times")
HB.restore([r], where, WORD, say=log.append)
apart = {x: os.stat(os.path.join(where, x)).st_mtime - os.stat(os.path.join(h, x)).st_mtime for x in under(h)}
check("HB1l every file has its own time again, one that grew and one that was only listed too", len(apart) == 3 and all(abs(x) < 0.001 for x in apart.values()), apart)
key = [os.path.join(r, x) for x in os.listdir(r) if "LOCKED" in x]
for what in ("begun by its owner", "begun because the record is lost"):
    old = set(os.listdir(r))
    if "lost" in what:
        for x in ("state.json", "state.json.before"):
            put(os.path.join(b, x), b"\0" * 500)
    rc = night(fresh="owner" in what)[0]
    put(h + "/a/after.txt", what.encode() * 9)
    rc = rc, night()[0]
    rc2, told, got, aside = back(key + [os.path.join(r, x) for x in os.listdir(r) if x not in old and "LOCKED" not in x])
    check("HB1l a newer whole copy, %s, needs nothing of the older one, on later nights either" % what, (rc, rc2) == ((0, 0), 0) and got == under(h), (rc, rc2, told))
stores = HB.send


def dies(c, path, label, *a):
    stores(c, path, label, *a)
    raise RuntimeError("the power went")


put(h + "/a/in-the-last.txt", b"stored in the moment the power went" * 9)
HB.send = dies
rc = night()[0]
HB.send = stores
os.remove(h + "/a/in-the-last.txt")
night()
got, aside = back([r])[2:]
check("HB1l a run that ends while its part is on the way: what was only in it, and is deleted since, is not back", str(rc).startswith("RuntimeError") and got == under(h)
      and HB.GONE + "/a/in-the-last.txt" in aside, (rc, sorted(got), sorted(aside)))
was, data = os.stat(h + "/a/stays.log"), under(h)["a/stays.log"]
put(h + "/a/stays.log", b"for one night\n", "ab")
night(send=[sys.executable, "-c", "import subprocess, sys; subprocess.run(sys.argv[1:], stdout=subprocess.DEVNULL)", sys.executable, RECV, r])
put(h + "/a/stays.log", data)
os.utime(h + "/a/stays.log", ns=(was.st_mtime_ns, was.st_mtime_ns))
rc = night()[0]
rc2, told, got, aside = back([r])
check("HB1l a log that went longer without an answer, and is since as it was before, to its size and time, goes again", rc == rc2 == 0 and got == under(h), (rc, rc2, told))
put(h + "/a/shut/kept.txt", b"as it was " * 40)
night()
was, data = os.stat(h + "/a/shut/kept.txt"), under(h)["a/shut/kept.txt"]
put(h + "/a/shut/kept.txt", b"longer for one night\n", "ab")
put(h + "/a/shut/short-lived.txt", b"in a part without an answer" * 9)
mute, rc = [sys.executable, "-c", "import subprocess, sys; subprocess.run(sys.argv[1:], stdout=subprocess.DEVNULL)", sys.executable, RECV, r], []
for x in (b"first", b"second", b"third"):
    put(h + "/a/day.txt", x * 99)
    rc.append(night(send=mute)[0])
    os.scandir = lambda p: (_ for _ in ()).throw(PermissionError(13, "shut")) if str(p).endswith("shut") else real(p)
os.scandir = real
put(h + "/a/shut/kept.txt", data)
os.utime(h + "/a/shut/kept.txt", ns=(was.st_mtime_ns, was.st_mtime_ns))
os.remove(h + "/a/shut/short-lived.txt")
rc.append(night()[0])
rc2, told, got, aside = back([r])
check("HB1l the same after three nights without an answer, on two of which nobody could look at it, and what was deleted since is not back", rc == [1, 1, 1, 0] and rc2 == 0
      and got == under(h) and HB.GONE + "/a/shut/short-lived.txt" in aside, (rc, rc2, told, sorted(aside)))
put(h + "/a/older.txt", b"in the older copy only" * 20)
night()
for x in (b"fourth", b"fifth"):                                   # the names of the last two parts are kept beside the record: it is in neither
    put(h + "/a/day.txt", x * 99)
    night()
os.remove(h + "/a/older.txt")
rc = night(fresh=True, send=[sys.executable, "-c", "raise SystemExit(255)"])[0], night()[0]
rc2, told, got, aside = back([r])
check("HB1l a new whole copy that begins on a night without an answer: the next night goes on with it, and what was deleted before is not back", rc == (1, 0) and rc2 == 0
      and got == under(h) and HB.GONE + "/a/older.txt" in aside, (rc, rc2, told, sorted(aside)))

h, b, r, night = bench("own")
for x in (b"one", b"two", b"three", b"four"):
    put(h + "/a/day.txt", x * 99)
    night()
with open(os.path.join(b, "runs.jsonl"), "ab") as fh:
    fh.write(b'{"t": "2026-12-25T0')                              # the power went while a note was written
n = len(HB.notes(b))
night()
check("HB1h a note that follows one which a power cut left half written is not lost", len(HB.notes(b)) == n + 1, HB.notes(b)[-2:])
rc = night(fresh=True)[0]
put(h + "/a/day.txt", b"five" * 99)
rc = rc, night()[0]
rc2, told, got, aside = back([r])
check("HB1l a newer whole copy of one part has its own numbers, though the older one had four", (rc, rc2) == ((0, 0), 0) and got == under(h), (rc, rc2, told))

h, b, r, night = bench("m", roots=[{"path": "a"}, {"path": "code/.git"}, {"path": "doc"}])
for x in ("a/Name.txt", "a/.hidden/deep/x", "a/file-then-folder", "a/folder-then-file/y", "a/z-last.txt", "code/.git/HEAD", "doc/d.txt", "a/twice"):
    put(h + "/" + x, x.encode() * 40)
night()
os.replace(h + "/a/Name.txt", h + "/a/name")
os.replace(h + "/a/name", h + "/a/NAME.txt")
for x in ("a/file-then-folder", "a/twice"):
    os.remove(h + "/" + x)
    put(h + "/" + x + "/new", b"new " * 99)
shutil.rmtree(h + "/a/folder-then-file")
put(h + "/a/folder-then-file", b"new too " * 50)
os.scandir = lambda p: (_ for _ in ()).throw(PermissionError(13, "shut")) if str(p).endswith((".hidden", ".git")) else real(p)
rc, n = night(roots=[{"path": "a"}, {"path": "code/.git"}])       # and a folder that is taken off the list
os.scandir = real
check("HB1m a folder with a dot that cannot be read is named as it is called", n["missed_names"] == [["a/.hidden", "PermissionError"], ["code/.git", "PermissionError"]], n)
rc2, told, got, aside = back([r])
check("HB1m what cannot be read, is off the list, or has only another case, is not taken for deleted", (rc, rc2) == (0, 0) and got == under(h), (rc, rc2, told, sorted(got)))
check("HB1m a file that became a folder and a folder that became a file: the old ones are set aside", {x[len(HB.GONE) + 1:] for x in aside} - {"a/Name.txt"}
      == {"a/file-then-folder", "a/folder-then-file/y", "a/twice"}, sorted(aside))
shutil.rmtree(h + "/a/twice")
night()
rc, told, got, aside = back([r])
check("HB1m gone as a file and gone as a folder: both are kept, and the restore goes on", rc == 0 and got == under(h) and len([x for x in aside if "/a/twice" in x]) == 2, (rc, told, sorted(aside)))
os.replace(h + "/doc", h + "/unplugged")                          # as with a drive that is not there for one night
os.makedirs(h + "/a/passing")
put(h + "/a/that-night.txt", b"new that night")
os.scandir = lambda p: (str(p).endswith("passing") and os.rmdir(h + "/a/passing"), real(p))[1]      # listed, and gone before its turn
rc, n = night()
os.scandir = real
os.replace(h + "/unplugged", h + "/doc")
rc2, told, got, aside = back([r])
check("HB1m a folder that is not there for one night is named and not taken for deleted; one that is gone for good is not named", rc == rc2 == 0
      and n["missed_names"] == [["doc", "FileNotFoundError"]] and got == under(h), (rc, n, rc2, told))
check("HB1m and the restore says of it that it was not looked at", any("could not be copied" in x and "doc (FileNotFoundError)" in x for x in told), told)
was = os.stat(h + "/a/that-night.txt")
os.replace(h + "/a/that-night.txt", h + "/out-of-the-list")
os.remove(h + "/a/folder-then-file")
put(h + "/a/folder-then-file/inside", b"nobody can look at this one")
os.scandir = lambda p: (_ for _ in ()).throw(PermissionError(13, "shut")) if str(p).endswith("folder-then-file") else real(p)
rc, n = night()
os.scandir = real
rc2, told, got, aside = back([r])
check("HB1m a file whose place a folder has taken is gone, also when nobody can look into the folder, which is named", rc == rc2 == 0 and "a/folder-then-file" not in got
      and any("a/folder-then-file (PermissionError)" in x for x in told), (rc, rc2, told, sorted(got)))
os.replace(h + "/out-of-the-list", h + "/a/that-night.txt")
rc, n = night()
rc2, told, got, aside = back([r])
check("HB1m a file that was deleted and is back as it was, to its size and time, goes again", os.stat(h + "/a/that-night.txt").st_mtime_ns == was.st_mtime_ns and rc == rc2 == 0
      and got == under(h) and not any("could not be copied" in x for x in told), (rc, rc2, told, sorted(got)))
put(h + "/a/within/both.txt", b"in a folder of the list that lies in another one " * 9)
rc, n = night(roots=[{"path": "a"}, {"path": "a/within"}])
rc2, told, got, aside = back([r])
check("HB1m a file that two folders of the list hold goes once, and a restore finds nothing wrong with it", (rc, n["files"], rc2) == (0, 1, 0) and got["a/within/both.txt"] == under(h)["a/within/both.txt"],
      (rc, n, rc2, told))
rc, n = night(roots=[{"path": "a"}] + [{"path": "not-%d" % i} for i in range(HB.NAMED + 1)])
check("HB1m a night on which more places could not be looked at than the note can name is not a good one", rc == 1 and not n["ok"] and "could not be looked at" in n["why"], (rc, n))
os.remove(h + "/a/z-last.txt")
rc, n = night(minutes=-1)
check("HB1m a run whose time is up before the list of what is gone went is not a good one", rc == 1 and n["why"] == "time is up", (rc, n))


class Torn:
    """A file that opens and cannot be read: a bad place on the disk, or a piece of it that a program holds locked."""
    def __init__(self, fh):
        self.fh = fh

    def __getattr__(self, k):
        return getattr(self.fh, k)

    def read(self, *_a):
        raise OSError(5, "cannot be read")

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        self.fh.close()


h, b, r, night = bench("n")
for x in ("1.txt", "held", "z-last.txt", "longer.json", "shorter.json", "open.log"):
    put(h + "/a/" + x, b"x")
odd = "a/b%s.txt" % ("\ud800" if os.name == "nt" else "\udcff")     # a name that is not valid text
try:
    put(h + "/" + odd, b"x" * 300)
except OSError:
    odd = None                                                    # this disk takes no such name
HB.open = lambda p, *a, **k: Torn(open(p, *a, **k)) if "held" in str(p) else open(p, *a, **k)
rc, n = night()
took = set(HB.load_state(b)["files"])
check("HB1n a file that cannot be read, and one whose name is not text, are named, and the rest goes", rc == 0 and {"a/1.txt", "a/z-last.txt"} <= took and n["unread"] == (2 if odd else 1)
      and ["a/held", "OSError"] in n["unread_names"], (rc, n))
for i in range(HB.NAMED):
    put(h + "/a/held%d" % i, b"x")
rc, n = night()
check("HB1n a night on which more could not be read than the note can name is not a good one", rc == 1 and not n["ok"] and "could not be read" in n["why"], (rc, n))
del HB.open
for x in [x for x in os.listdir(h + "/a") if x.startswith(("held", "b"))]:
    os.remove(h + "/a/" + x)
grows = open(h + "/a/open.log", "ab", buffering=0)                # a program holds it open, and Windows' listing of the folder keeps its old size
grows.write(b"line\n" * 50)
wait = HB.waiting


def waiting(*a):
    found = wait(*a)
    put(h + "/a/longer.json", b'{"written": "anew", "between": "the walk and the packing"}')
    put(h + "/a/shorter.json", b"")
    return found


put(h + "/a/longer.json", b'{"at": "the walk"}')
put(h + "/a/shorter.json", b'{"at": "the walk"}')
HB.waiting = waiting
rc, n = night()
HB.waiting = wait
rc2, told, got, aside = back([r])
check("HB1n a file that was written anew after the walk comes whole, neither cut nor filled up", rc == rc2 == 0 and {x: got[x] for x in got if "json" in x} == {x: v for x, v in under(h).items() if "json" in x}, got)
check("HB1n a log that a program keeps open comes with its newest lines", got["a/open.log"] == b"x" + b"line\n" * 50, len(got["a/open.log"]))
grows.close()
rc, n = night()
check("HB1n and none of it goes a second time", rc == 0 and n["files"] == 0, n)
put(h + "/a/rows.jsonl", LOG[:80000])
night()
put(h + "/a/rows.jsonl", b"new\n" * 9, "ab")
opened = HB._content


def content(full, *a):
    got = opened(full, *a)
    if full.endswith("rows.jsonl"):                               # its program begins to write it anew just now
        with open(full, "r+b") as fh0:
            fh0.truncate(10)
    return got


HB._content = content
rc, n = night()
HB._content = opened
told = back([r])[1]
check("HB1n a file that is cut while it is read is named, by the run and by the restore", n["unread_names"] == [["a/rows.jsonl", "cut while it was read"]]
      and any("a/rows.jsonl (cut while it was read)" in x for x in told), (n, told))
put(h + "/a/rows.jsonl", LOG[:80000] + b"new\n" * 19)
rc = night()[0]
rc2, told, got, aside = back([r])
check("HB1n and it is whole again the next night, although it has its old beginning", rc == rc2 == 0 and got == under(h), (rc, rc2, told))



class Once(Torn):
    """A file that is read to its end once, and then no more."""
    turns = 0

    def seek(self, *a):
        self.turns += a == (0,)
        return self.fh.seek(*a)

    def read(self, *a):
        return self.fh.read(*a) if self.turns < 3 else super().read()


put(h + "/a/one-reading", b"read once " * 99)
put(h + "/a/z-after", b"what comes after it")
HB.open = lambda p, *a, **k: Once(open(p, *a, **k)) if "one-reading" in str(p) else open(p, *a, **k)
rc, n = night()
del HB.open
rc = rc, night()[0]
rc2, told, got, aside = back([r])
check("HB1n a file that cannot be read a second time does not end the run, and goes again the next night, though nothing about it changed", rc == (0, 0) and n["files"] == 1
      and n["unread_names"] == [["a/one-reading", "cut while it was read"]] and rc2 == 0 and got == under(h), (rc, n, rc2, told))
put(h + "/a/zz-large.bin", os.urandom(200000))
rc, n = night(largest_gb=0.0001)
rc2, told, got, aside = back([r])
check("HB1n what could not be taken is said by a restore also when nothing else went that night", rc == rc2 == 0 and n["files"] == 0
      and any("a/zz-large.bin (larger than one part" in x for x in told), (rc, n, rc2, told))

def went(*a):
    found = wait(*a)
    os.remove(h + "/a/passing.tmp")                               # between the walk and its turn
    return found


put(h + "/a/passing.tmp", b"a program's file for a moment")
HB.waiting = went
rc, n = night()
HB.waiting = wait
told = back([r])[1]
put(h + "/a/another-day.txt", b"another day")
rc = rc, night()[0]
rc2, told2, got, aside = back([r])
check("HB1n a file that went before its turn is said by a restore of that night, and not for ever", rc == (0, 0) and n["unread_names"][0] == ["a/passing.tmp", "FileNotFoundError"]
      and any("a/passing.tmp (FileNotFoundError)" in x for x in told) and rc2 == 0 and got == under(h) and not any("passing" in x for x in told2), (rc, n, told, told2))

h, b, r, night = bench("first-of-two")
put(h + "/a/1-held.txt", b"nobody may read it tonight")
for x in ("2.bin", "3.bin"):
    put(h + "/a/" + x, os.urandom(900000))
HB.open = lambda p, *a, **k: Torn(open(p, *a, **k)) if "1-held" in str(p) else open(p, *a, **k)
rc = night()[0]
del HB.open
parts = sorted(x for x in os.listdir(r) if x.endswith(".gpg") and "LOCKED" not in x)
rc2, told = back([r])[:2]
check("HB1n what the first of two parts of a run could not take is said by a restore, too", rc == rc2 == 0 and len(parts) == 2 and any("1-held.txt" in x for x in told), (rc, rc2, parts, told))
night()
large = [x for x in sorted(os.listdir(r)) if os.path.getsize(os.path.join(r, x)) > 800000][-1]       # the one with 3.bin
with open(os.path.join(r, large), "r+b") as fh:
    fh.truncate(450000)
rc, told = back([r])[:2]
check("HB1p of a part that was cut short, the file in which it breaks off is named, not only the part", rc == 1 and any("a/3.bin -- " in x and "breaks off" in x for x in told), (rc, told))

h, b, r, night = bench("o")
put(h + "/a/x.txt", b"x")
rests = sqlite3.connect(h + "/a/rests.db")
rests.execute("pragma journal_mode=wal")
rests.execute("create table t(x)")
rests.execute("insert into t values (7)")
rests.commit()
rests.close()
before = sorted(os.listdir(h + "/a"))
rc, n = night()
rc2, told, got, aside = back([r])
put(os.path.join(T, "rests.db"), got["a/rests.db"])
con = sqlite3.connect(os.path.join(T, "rests.db"))
check("HB1o a database at rest comes back whole, and no file was left beside it", rc == rc2 == 0 and con.execute("select x from t").fetchall() == [(7,)]
      and sorted(os.listdir(h + "/a")) == before, (rc, rc2, before, sorted(os.listdir(h + "/a"))))
con.close()
check("HB1o and it does not go again the next night", night()[1]["files"] == 0, HB.notes(b)[-1])
busy = sqlite3.connect(h + "/a/busy.db", isolation_level=None)
busy.execute("pragma journal_mode=wal")
busy.execute("create table t(x)")
busy.executemany("insert into t values (?)", [(i,) for i in range(200)])
copy = HB._sqlite_copy


def no_room(*_a):
    raise sqlite3.OperationalError("database or disk is full")


HB._sqlite_copy = no_room
rc, n = night()
HB._sqlite_copy = copy
check("HB1o one that SQLite cannot copy is named, and its bytes without its newest rows are not taken for it", ["a/busy.db", "OSError"] in n["unread_names"]
      and "a/busy.db" not in HB.load_state(b)["files"], n)
put(h + "/a/early.db", b"")                                       # just made, and its program has not written into it yet
put(h + "/a/early.db-wal", b"raw " * 99)
HB.open = lambda p, *a, **k: Torn(open(p, *a, **k)) if str(p).endswith("busy.db") else open(p, *a, **k)      # its program lets nobody read it tonight
rc, n = night()
del HB.open
check("HB1o what lies beside a database that cannot be read is named, and does not go without it", rc == 0 and "a/busy.db-wal" not in HB.load_state(b)["files"]
      and ["a/busy.db-wal", "the file it belongs to cannot be read"] in n["missed_names"], (rc, n))
os.remove(h + "/a/early.db-wal")
early = sqlite3.connect(h + "/a/early.db", isolation_level=None)
early.execute("pragma journal_mode=wal")
early.execute("create table t(x)")
early.executemany("insert into t values (?)", [(i,) for i in range(100)])
moves = sqlite3.connect(h + "/a/moves.db", isolation_level=None)
moves.execute("pragma journal_mode=wal")
moves.execute("create table t(x, y)")
moves.executemany("insert into t values (?, ?)", [(i, "y" * 200) for i in range(2000)])
moves.close()
copies = shutil.copyfile


def between(src, dst, **k):
    """A copy that takes its time: when it is half way, a program changes the database."""
    if not str(src).endswith("moves.db"):
        return copies(src, dst, **k)
    with open(src, "rb") as fh:
        first = fh.read(os.path.getsize(src) // 2)
        con = sqlite3.connect(h + "/a/moves.db", isolation_level=None)
        con.execute("update t set x = x + 5000")
        con.close()
        fh.seek(len(first))
        put(dst, first + fh.read())
    return dst


shutil.copyfile = between
rc, n = night()
shutil.copyfile = copies
rc2, told, got, aside = back([r])
have = {}
for x in ("early.db", "busy.db", "moves.db"):
    put(os.path.join(T, "sides", x), got["a/" + x])
    con = sqlite3.connect(os.path.join(T, "sides", x))
    try:
        have[x] = con.execute("select count(*), min(x) from t").fetchone() + con.execute("pragma integrity_check").fetchone()
    except sqlite3.Error as e:
        have[x] = str(e)
    con.close()
check("HB1o a side file that went before there was a database is set aside in a restore", rc == rc2 == 0 and "a/early.db-wal" not in got and HB.GONE + "/a/early.db-wal" in aside
      and have["early.db"] == (100, 0, "ok") and have["busy.db"] == (200, 0, "ok"), (rc, rc2, told, have, sorted(got)))
check("HB1o a database that changes while its bytes are copied comes back whole", have["moves.db"] == (2000, 5000, "ok"), have)
early.close()
busy.close()

two = [os.path.join(T, "two", "20270101T00000%dZ.gpg" % i) for i in (1, 2)]
os.makedirs(os.path.dirname(two[0]))
for i, (data, *start) in enumerate(((LOG[:70010],), (b"other end", 70000))):
    whole = LOG[:70000] + data if start else data
    handmade([("records/a", data, *start)], [["records/a", len(whole), hashlib.sha256(whole).hexdigest()]])
    shutil.copy(hurt, two[i])
key = shutil.copy(os.path.join(B, HB.LOCKED), os.path.join(T, "two", "LOCKED-KEY.gpg"))
rc, told, got, aside = back([os.path.join(T, "two")])
check("HB1p an end that belongs further up than an older part went is put there", rc == 0 and got == {"records/a": LOG[:70000] + b"other end"}, (rc, told))
names = [["records/x.git/%s" % x, 1, hashlib.sha256(b"1").hexdigest()] for x in ("HEAD", "config", "packed-refs", "objects/pack/one")]
handmade([(x[0], b"1") for x in names], names)
where = os.path.join(T, "repository")
rc = HB.restore([hurt, key], where, WORD, say=log.append, base=os.path.join(T, "another-machine"))
check("HB1p a git repository whose branches were all packed has its empty folder again, without which git does not know it", rc == 0 and os.path.isdir(where + "/records/x.git/refs"), rc)
mkdir = os.mkdir
os.mkdir = lambda p, *a, **k: (_ for _ in ()).throw(OSError(28, "the disk is full")) if str(p).endswith("refs") else mkdir(p, *a, **k)
rc, told, got, aside = back([hurt, key])
os.mkdir = mkdir
check("HB1p and when that cannot be made, the restore says so and still ends with its report", rc == 1 and len(got) == 4 and any("x.git/refs" in x for x in told), (rc, told))
names = [["records/%s" % x, 1, hashlib.sha256(b"1").hexdigest()] for x in ("nul", "what?.txt", "last", "x", "x.")]
handmade([(x[0], b"1") for x in names], names)
rc, told, got, aside = back([hurt, key])
check("HB1p names that Windows does not like: what can be written is, the one that cannot is named, the rest goes on",
      (rc, len(got)) == ((1, 4) if os.name == "nt" else (0, 5)) and {"records/nul", "records/last", "records/x", "records/x."} <= set(got), (rc, told, sorted(got)))
names = [["records/%s" % x, 1, hashlib.sha256(x.encode()).hexdigest()] for x in ("a", "A")]
handmade([(x[0], x[0][-1].encode()) for x in names], names)
rc, told, got, aside = back([hurt, key])
check("HB1p two names that differ only in case, on a disk that holds them as one: it says so", (rc, len(got)) in ((0, 2), (1, 1)) and (rc == 0 or any("as one file" in x for x in told)), (rc, told))
h, b, r, night = bench("half")
for i in range(4):
    put(h + "/a/%d.bin" % i, os.urandom(900000))
turns, stores = iter((1, 1, 1)), HB.send                          # the key and two parts, and then the line is dead
HB.send = lambda *a: stores(*a) if next(turns, 0) else (False, "the line is dead")
rc = night()[0]
HB.send = stores
rc2, told, got, aside = back([r])
check("HB1p this PC is lost before the copy was complete: a restore says how many files were still to come", rc == 1 and rc2 == 0 and len(got) == 2
      and any("2 file(s) were still to come" in x for x in told), (rc, rc2, told, sorted(got)))
rc = night()[0]
rc2, told, got, aside = back([r])
check("HB1p and says nothing of the kind when the newest run went to its end", rc == rc2 == 0 and got == under(h) and not any("to come" in x for x in told), (rc, rc2, told))
data = os.urandom(200000)
put(h + "/a/0-state", data)
night()
put(h + "/a/0-state", b"written anew")
put(h + "/a/1-fills-the-part", os.urandom(900000))
put(h + "/a/2-has-them-now", data)
rc, n = night()
rc2, told, got, aside = back([r])
check("HB1f the bytes that another file had until tonight go with the one that has them now", rc == rc2 == 0 and n["files"] == 3 and got == under(h), (rc, n, rc2, told))
put(h + "/a/3-waits", b"waits")
lies = len(HB.notes(b)), len(os.listdir(r))
with open(os.path.join(b, "run.lock"), "a+b") as fh:              # as a run that is still going on
    if os.name == "nt":
        import msvcrt
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    q = subprocess.run([sys.executable, os.path.join(HERE, "tools", "home_backup.py"), "run"], capture_output=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, COVENANT_HOME_BACKUP=b, HOME=h, USERPROFILE=h))
check("HB1h a second run at the same time leaves the first alone", q.returncode == 0 and "another run is going on" in q.stdout
      and lies == (len(HB.notes(b)), len(os.listdir(r))), (q.stdout, q.stderr[-300:]))
rc, told, got, aside = back([x for x in sent2 if "-00001_" not in x])
check("HB1p without the key: a sentence that says which file is wanted", str(rc).startswith("SystemExit") and "LOCKED-KEY" in str(rc) and not got, rc)
rc = back([os.path.join(T, "nowhere")])[0]
check("HB1p a folder that is not there: a sentence, too", str(rc).startswith("SystemExit") and "is not there" in str(rc), rc)
which, exists = shutil.which, os.path.exists
shutil.which, os.path.exists = lambda *_a, **_k: None, lambda p: "gpg.exe" not in str(p) and exists(p)
rc = back([TOWER2])[0]
shutil.which, os.path.exists = which, exists
check("HB1p no GnuPG to be found: what to do about it", str(rc).startswith("SystemExit") and "GnuPG" in str(rc) and "PATH" in str(rc), rc)
rc, told, got, aside = back([TOWER2])
check("HB1p what the runs could not take is said, as nobody would miss it otherwise", any("could not be copied" in x and "b/huge.bin (larger than one part" in x for x in told), told)
q = subprocess.run([sys.executable, os.path.join(HERE, "tools", "home_backup.py"), "restore", "--help"], capture_output=True, encoding="utf-8",
                   errors="replace")
check("HB1p the printed help leads somebody through who has nothing but the copies", all(x in q.stdout for x in ("WITH NOTHING BUT THE COPIES", "LOCKED-KEY", "GnuPG", "--out")), q.stdout[-300:])

os.environ["COVENANT_CONTACT_OUTBOX"] = os.path.join(T, "outbox.jsonl")      # no word of this suite on his line
import covenant_contact   # noqa: E402
import covenant_nightly   # noqa: E402
if covenant_contact.OUTBOX != os.environ["COVENANT_CONTACT_OUTBOX"]:
    sys.exit("HB1: the line works in %s and not in this suite's folder. Nothing was said." % covenant_contact.OUTBOX)
lines, now, HB.BASE = [], time.time(), os.path.join(T, "q")
os.makedirs(HB.BASE)


class Clock:
    """What his line takes for the time, so many hours from now."""
    def __init__(self, hours):
        self.time = lambda: now + hours * 3600

    def __getattr__(self, k):
        return getattr(time, k)


def after(hours):
    """The nightly's step so many hours from now: its code, and how many messages lie on his line then."""
    covenant_contact.time = Clock(hours)
    return covenant_nightly.backup_step(lines.append, now + hours * 3600), len(covenant_contact._rows())


check("HB1q the nightly is silent where no key was made", after(1000) == (0, 0) and "not in use" in lines[-1], lines)
shutil.copy(os.path.join(B, HB.LOCKED), os.path.join(HB.BASE, HB.LOCKED))
os.utime(os.path.join(HB.BASE, HB.LOCKED), (now, now))
got = after(1), after(49), after(73), after(97)
check("HB1q when no run was good for two days it tells its owner, once and not every night, in words that his line lets through", got == ((0, 0), (1, 1), (1, 1), (1, 1))
      and "is late" in covenant_contact._rows()[-1]["text"] and "last good run never" in covenant_contact._rows()[-1]["text"], (got, covenant_contact._rows()))
check("HB1q and once more when it is still late a week later", after(50 + 7 * 24) == (1, 2), covenant_contact._rows())
HB.note({"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 230 * 3600)), "kind": "run", "ok": True, "unread": 1, "unread_names": [["records/of-his.txt", "OSError"]]},
        HB.BASE)
got = after(231), after(279)
check("HB1q after a good run it is silent, and the next time it is late is told again", got == ((0, 2), (1, 3)), (got, covenant_contact._rows()))
check("HB1q neither the report nor the message names a file of his", not any("of-his" in x for x in lines + [y["text"] for y in covenant_contact._rows()]), lines)
os.replace(os.path.join(HB.BASE, "runs.jsonl"), os.path.join(HB.BASE, "aside"))
os.makedirs(os.path.join(HB.BASE, "runs.jsonl"))
check("HB1q notes that cannot be read are not taken for a good run", after(280)[0] == 1 and "cannot be read" in lines[-1], lines[-1])
covenant_contact.time, HB.BASE = time, B

# HB1t (tower H, 2026-12-26): the receiver on a USB stick, when its disk says no, and what it writes down beside the parts; a lost answer and a clock put back.
def receiver(what_fails, data):
    """The receiver on a disk where one call fails: what it says, and what its folder holds then."""
    code = "import os, runpy, sys\n%s\nsys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')" % what_fails
    p = subprocess.run([sys.executable, "-c", code, RECV, STORE], input=data, capture_output=True)
    return p.returncode, p.stdout.decode(), p.stderr[-200:]


def newest(folder):
    return max(x for x in os.listdir(folder) if x.endswith(".gpg") and "LOCKED" not in x)


code, said, err = receiver("def no(*a, **k): raise PermissionError(1, 'Operation not permitted')\nos.link = no", head("stick") + body)
name = (said.split() + ["", ""])[1]
check("HB1t a stick as it is sold (FAT, exFAT: no second name for a file) takes a part", code == 0 and name in stored() and open(os.path.join(STORE, name), "rb").read() == body, (code, said, err))
was = sorted(stored())
code, said, err = receiver("def no(*a, **k): raise OSError(28, 'No space left on device')\nos.fsync = no", head("full") + body)
check("HB1t when the disk there says no, the receiver says NO and why, and leaves nothing", code != 0 and said.startswith("NO ") and "No space left" in said and sorted(stored()) == was, (code, said, err))

h, b, r, night = bench("t1")
put(h + "/a/first.txt", b"written first")
rc = night()[0]
with open(os.path.join(r, "SHA256SUMS"), "ab") as fh:
    fh.write(b"0" * 30)                                           # a power cut there, in the middle of a line
put(h + "/a/last.txt", b"written last")
rc, x = (rc, night()[0]), newest(r)
rc2, told = back([r])[:2]
check("HB1t a line of the list that a power cut left open does not spoil the next one", rc == (0, 0) and rc2 == 0, (rc, rc2, told))
os.replace(os.path.join(r, x), os.path.join(T, "lost.gpg"))
rc2, told = back([r])[:2]
check("HB1t the newest part was lost where it lay: its number cannot tell it, the list beside it does", rc2 == 1 and any(x in y and "not here any more" in y for y in told), (rc2, told))
os.replace(os.path.join(T, "lost.gpg"), os.path.join(r, x))
other = x.replace(x.split("_")[1], "2099" + x.split("_")[1][4:])
shutil.copyfile(os.path.join(r, x), os.path.join(r, other))
rc2, told = back([r])[:2]
check("HB1t a part that nobody stored there is named", rc2 == 1 and any(other in y and "another folder" in y for y in told), (rc2, told))
os.remove(os.path.join(r, other))
rest = open(os.path.join(r, "SHA256SUMS"), "rb").read()
put(os.path.join(r, "SHA256SUMS"), bytes(len(rest)))
rc2, told, got, aside = back([r])
check("HB1t a list of which only zeros are left is named, and the files come back", rc2 == 1 and got == under(h) and any("SHA256SUMS" in y and "damaged" in y for y in told), (rc2, told))

h, b, r, night = bench("t2")
put(h + "/a/log.txt", b"as it was at first")
rc = night()[0]
lost_answer = [sys.executable, "-c", "import subprocess, sys; subprocess.run([sys.executable] + sys.argv[1:], stdout=subprocess.DEVNULL); sys.exit(255)", RECV, r]
put(h + "/a/log.txt", b"what it said when the line dropped")
rc = rc, night(send=lost_answer)[0]                               # it is stored, and nobody here knows
put(h + "/a/log.txt", b"what it says now")
back_then = time.gmtime(time.time() - 7200)
HB.time = type("PutBack", (), {"__getattr__": lambda _s, k: getattr(time, k), "gmtime": lambda _s, *a: time.gmtime(*a) if a else back_then})()
rc += (night()[0],)
HB.time = time
rc2, told, got, aside = back([r])
check("HB1t an answer was lost and then the clock here was put back: the newest version wins all the same", rc == (0, 1, 0) and len(os.listdir(r)) > 4 and rc2 == 0 and got == under(h), (rc, rc2, told, got))

h, b, r, night = bench("t3")
put(h + "/a/twin.txt", b"the same words in two files " * 40)
put(h + "/a/z/twin.txt", b"the same words in two files " * 40)
rc, names = night(same_from=1e18)[0], []
with HB.Opener(conf, WORD, b) as key:
    p = key.start(os.path.join(r, newest(r)))
    with tarfile.open(fileobj=p.stdout, mode="r|gz") as tar:
        names = [ti.name for ti in tar]
    p.stdout.close()
    p.wait()
check("HB1t in a copy that GnuPG and tar alone have to open, no file is only a mention", rc == 0 and {"a/twin.txt", "a/z/twin.txt"} <= set(names), (rc, names))

h, b, r, night = bench("t5")
put(h + "/a/twin.txt", b"the same words in two files " * 40)
put(h + "/a/z/twin.txt", b"the same words in two files " * 40)
dumps = json.dumps
HB.json.dumps = lambda x, **k: dumps(dict(x, same=[y[:4] for y in x["same"]]) if isinstance(x, dict) and "same" in x and "gone" in x else x, **k)
rc = night()[0]
HB.json.dumps = dumps
rc2, told, got, aside = back([r])
check("HB1t a part whose list of twins has no times, as the version of pull request 284 (8484f2fc) wrote it, opens", rc == rc2 == 0 and got == under(h), (rc, rc2, told))

b = os.path.join(T, "t4")
put(os.path.join(b, "config.json"), json.dumps(dict(conf, recipient="")).encode())
said = [HB.standing(b)]
put(os.path.join(b, "config.json"), json.dumps(conf).encode())
said += [HB.standing(b), HB.standing(b, time.time() + 49 * 3600)]
check("HB1t a key was named, its locked half never came and no run was ever made: after two days status says so", [x[0] for x in said] == [0, 0, 1] and "not in use" in said[0][1]
      and "never" in said[2][1], said)

# HB1s (tower H, 2026-12-25): a pipe, a line that stands still, clocks that go back, and who may read what comes back.
TWICE = b"the same words in two files " * 40


class StoodStill(Exception):
    pass


def stand_still(*_a):
    raise StoodStill()


def no_modes(*_a, **_k):
    raise PermissionError(1, "Operation not permitted")


if os.name == "nt":
    print("  --   HB1s a pipe in a listed folder, and who may read what comes back: not on Windows")
else:
    h, b, r, night = bench("s1")
    put(h + "/a/run.sh", b"#!/bin/sh")
    put(h + "/a/private.txt", b"private")
    os.chmod(h + "/a/run.sh", 0o755)
    os.chmod(h + "/a/private.txt", 0o600)
    rc, was, where = night()[0], os.umask(0o022), os.path.join(T, "modes")
    rc2 = HB.restore([r], where, WORD, say=log.append, base=os.path.join(T, "another-machine"))
    os.umask(was)
    modes = {x: "%o" % (os.stat(os.path.join(where, x)).st_mode & 0o777) for x in ("", "a/run.sh", "a/private.txt")}
    check("HB1s what comes back can be read by its owner only, and a program is still one", rc == rc2 == 0 and modes == {"": "700", "a/run.sh": "700", "a/private.txt": "600"}, (rc, rc2, modes))
    real, os.chmod = os.chmod, no_modes
    rc = back([r])[0]
    os.chmod = real
    check("HB1s a disk that knows no modes takes the files all the same", rc == 0, rc)
    for x in ("twin", "twin of it"):
        put(h + "/a/%s.txt" % x, TWICE)
        os.chmod(h + "/a/%s.txt" % x, 0o600)
    rc, was, where = night()[0], os.umask(0o022), os.path.join(T, "twins")
    rc2 = HB.restore([r], where, WORD, say=log.append, base=os.path.join(T, "another-machine"))
    os.umask(was)
    modes = ["%o" % (os.stat(os.path.join(where, "a", x + ".txt")).st_mode & 0o777) for x in ("twin", "twin of it")]
    check("HB1s nor can others read a file that was only mentioned, as its bytes lay in another one", rc == rc2 == 0 and modes == ["600", "600"], (rc, rc2, modes))
    os.mkfifo(h + "/a/pipe")
    put(h + "/a/more.txt", b"more")
    was = signal.signal(signal.SIGALRM, stand_still)
    signal.alarm(60)                                              # opening a pipe waits for ever for somebody at its other end
    rc, n = night()
    signal.alarm(0)
    signal.signal(signal.SIGALRM, was)
    check("HB1s a pipe in a listed folder does not hold up the run, and is counted", rc == 0 and n["files"] == 1 and n["left_out"].get("pipe or socket") == 1, (rc, n))
    os.mkfifo(h + "/a/x")
    put(h + "/a/x-wal", b"an ordinary file, beside a pipe that has the name of its database")
    was = signal.signal(signal.SIGALRM, stand_still)
    signal.alarm(60)
    rc, n = night()
    signal.alarm(0)
    signal.signal(signal.SIGALRM, was)
    check("HB1s nor does one that has the name of a database, and the file beside it is taken", rc == 0 and n["files"] == 1 and n["left_out"].get("pipe or socket") == 2, (rc, n))

put(os.path.join(T, "mute.py"), b"import time\ntime.sleep(40)\n")
put(os.path.join(T, "big.bin"), os.urandom(3000000))              # more than a pipe holds, so that the writing itself stands still
t0 = time.time()
said = HB.send({"send": [sys.executable, os.path.join(T, "mute.py")]}, os.path.join(T, "big.bin"), "x", "0" * 64, 3000000, timeout=3)
check("HB1s a line that takes nothing is given up after the time limit, and it says so", said == (False, "it took nothing for 3 seconds") and time.time() - t0 < 30, (said, time.time() - t0))

put(os.path.join(T, "behind.py"), b"""import os, runpy, sys, time
real, sys.argv = time.gmtime, sys.argv[1:]
n = len(os.listdir(sys.argv[1])) if os.path.isdir(sys.argv[1]) else 0
time.gmtime = lambda *a: real(*(a or (time.time() - 3600 * n,)))
runpy.run_path(sys.argv[0], run_name="__main__")
""")
h, b, r, night = bench("s2")
late = [sys.executable, os.path.join(T, "behind.py"), RECV, r]    # the receiver's clock is an hour further back with every part that it has
put(h + "/a/0.txt", TWICE)
for i in (1, 2, 3):
    put(h + "/a/%d.bin" % i, os.urandom(900000))
put(h + "/a/z.txt", TWICE)                                        # in the last part, and only mentioned there
rc, now = night(send=late)[0], under(h)
rc2, told, got, aside = back([r])
check("HB1s the receiver's clock runs backwards between the parts of one run: it opens whole", rc == rc2 == 0 and got == now, (rc, rc2, told))
put(h + "/a/0.txt", b"what it says since the next night")
rc = night(send=late)[0]
rc2, told, got, aside = back([r])
check("HB1s and between two nights: the newer version wins", rc == rc2 == 0 and got == under(h), (rc, rc2, told, got.get("a/0.txt")))


class PutBack:
    """The clock of the sender, which somebody puts back while a run is going on."""
    off = 0

    def __getattr__(self, name):
        return getattr(time, name)

    def gmtime(self, *a):
        return time.gmtime(*(a or (time.time() + self.off,)))


h, b, r, night = bench("s3")
put(h + "/a/0.txt", TWICE)
for i in (1, 2, 3):
    put(h + "/a/%d.bin" % i, os.urandom(900000))
put(h + "/a/z.txt", TWICE)
clock, sender, sent = PutBack(), HB.send, []


def put_back(*a, **k):
    answer = sender(*a, **k)
    sent.append(1)
    clock.off = -7200 if len(sent) > 1 else 0                     # after the key and the first part
    return answer


HB.time, HB.send = clock, put_back
rc = night()[0]
HB.time, HB.send = time, sender
rc2, told, got, aside = back([r])
check("HB1s the sender's clock is put back by two hours in the middle of a run: it opens whole", len(sent) > 3 and rc == rc2 == 0 and got == under(h), (rc, rc2, told))

h, b, r, night = bench("s6")
put(h + "/a/x.txt", b"the old text")
rc = night()[0]
put(h + "/a/x.txt", b"the new text")
clock.off, HB.time = -86400, clock
rc = rc, night(fresh=True)[0]
HB.time = time
rc2, told, got, aside = back([r])
check("HB1s a new whole copy that begins after the sender's clock was put back still comes after the old one", rc == (0, 0) and rc2 == 0 and got == {"a/x.txt": b"the new text"}, (rc, rc2, told, got))

h, b, r, night = bench("s4")
put(h + "/a/one.txt", b"one")
rc, dumps = night()[0], json.dumps
put(h + "/a/two.txt", b"two")
HB.json.dumps = lambda x, **k: dumps({"filfs" if n == "files" else n: v for n, v in x.items()} if "files" in x and "gone" in x else x, **k)      # one word of it spoiled
rc = rc, night()[0]
HB.json.dumps = dumps
put(h + "/a/three.txt", b"three")
rc += (night()[0],)
rc2, told, got, aside = back([r])
check("HB1s a list that can be read and is spoiled ends its own part, not the restore", rc == (0, 0, 0) and rc2 == 1 and got.get("a/three.txt") == b"three" and got.get("a/one.txt") == b"one", (rc, rc2, told))

# HB1u (tower H, 2026-12-26): the key without its lock never stays behind in silence, an answer without end does not fill the disk here, and no name writes on the screen.
put(os.path.join(T, "endless.py"), b"import sys, time\nwhile True:\n    sys.stdout.write('x' * (1 << 20))\n    sys.stdout.flush()\n    time.sleep(0.02)\n")
said = HB.send({"send": [sys.executable, os.path.join(T, "endless.py")]}, os.path.join(T, "big.bin"), "x", "0" * 64, 3000000, timeout=20)
check("HB1u an answer without end is cut off, and it says so", said == (False, "it answered without end"), said)

whole, asked, ends = HB.restore, HB.getpass.getpass, {x: signal.getsignal(getattr(signal, x)) for x in ("SIGINT", "SIGHUP", "SIGTERM", "SIGBREAK") if hasattr(signal, x)}      # main() sets these
HB.restore, HB.getpass.getpass = (lambda parts, out, word, say=print, **k: say("\x1b[2J0 problem(s)\nnext")), (lambda *_a: WORD)
with contextlib.redirect_stdout(io.StringIO()) as words:
    HB.main(["restore", "x", "--out", "y"])
HB.restore, HB.getpass.getpass = whole, asked
for x, was in ends.items():
    signal.signal(getattr(signal, x), was)
check("HB1u a name in a copy cannot clear the screen and write on it", words.getvalue() == "?[2J0 problem(s)\nnext\n", words.getvalue())

really, tries = shutil.rmtree, []


def held(p, *a, **k):
    """What Windows does while a virus scanner reads a new file: the first deletions do nothing."""
    tries.append(p)
    if len(tries) > 3:
        really(p, *a, **k)


def opened():
    """What is said when the locked key is opened, and the folder in which that was done."""
    with contextlib.redirect_stdout(io.StringIO()) as words, HB.Opener(conf, WORD, B) as key:
        pass
    return words.getvalue(), key.base


def unlocked(*tops):
    """The private keys that lie there without a lock."""
    return [os.path.join(d, x) for top in tops for d, _s, fs in os.walk(top) for x in fs if x.endswith(".key") and os.path.basename(d) == "private-keys-v1.d"]


HB.shutil.rmtree = held
words, where = opened()
HB.shutil.rmtree = really
check("HB1u the unlocked key goes, also when its folder cannot be deleted at once", len(tries) > 3 and not os.path.exists(where), (where, words))
left = tempfile.mkdtemp(prefix="hb_", dir=os.path.dirname(where))
inner = os.path.join(left, "gnupg", "private-keys-v1.d")
put(os.path.join(inner, "0123.key"), b"(protocol without a lock)")
words = opened()[0]
check("HB1u an unlocked key that a killed restore left behind is named at the next one", left in words and os.path.isdir(inner), words)
other = tempfile.mkdtemp(prefix="hb_", dir=os.path.dirname(where))                # somebody else's folder of that name, a month old
put(os.path.join(other, "their.key"), b"not ours")
os.utime(other, (time.time() - 2600000,) * 2)
os.utime(inner, (time.time() - 90000,) * 2)
words = opened()[0]
check("HB1u and after a day it is taken away, and nothing else of that name", not os.path.exists(left) and os.path.exists(os.path.join(other, "their.key")) and other not in words, words)
really(other)


def broken_off(*_a, **_k):
    raise KeyboardInterrupt()


words, popen, where = [], HB.gpg, []


def imports(c, *a, base=None, **k):
    """gpg, until the key was imported. Then Ctrl-C."""
    p = popen(c, *a, base=base, **k)
    if a[0] == "--import":
        where.append(base)
        p.communicate(b"")
        put(os.path.join(base, "gnupg", "private-keys-v1.d", "0123.key"), b"(protocol without a lock)")
        broken_off()
    return p


HB.gpg = imports
try:
    opened()
except KeyboardInterrupt:
    words.append("ended")
HB.gpg = popen
check("HB1u broken off in the moment in which the key is unlocked: it does not stay", words == ["ended"] and len(where) == 1 and not os.path.exists(where[0]), (words, where))
key, stop = HB.Opener(conf, WORD, B), HB.stop_agent
HB.stop_agent = lambda *a: (signal.raise_signal(signal.SIGINT), stop(*a))
try:
    with key:
        pass
except KeyboardInterrupt:
    pass
HB.stop_agent = stop
check("HB1u Ctrl-C in the moment in which the key is cleared away: it goes all the same", not os.path.exists(key.base), key.base)
b, feed, words = os.path.join(T, "u2"), HB._feed, []
put(os.path.join(b, "config.json"), json.dumps(conf).encode())
HB._feed = lambda *_a: words.extend(unlocked(b)) or broken_off()
try:
    HB.make_key(lambda _p: WORD, log.append, base=b)
except KeyboardInterrupt:
    words.append("ended")
HB._feed = feed
check("HB1u broken off while a new key is made: it does not stay without its lock", len(words) > 1 and words[-1] == "ended" and not unlocked(b), (words, unlocked(b)))
for how, till in (("for longer than the first try", 25), ("for good", 10 ** 9)):      # another program holds the new key: what is said last must be true
    b, log2, tries = os.path.join(T, "u3-%d" % till), [], []
    put(os.path.join(b, "config.json"), json.dumps(conf).encode())
    HB.shutil.rmtree = lambda p, *a, **k: None if os.path.basename(p) == "private-keys-v1.d" and (tries.append(p) or len(tries) <= till) else really(p, *a, **k)
    HB.time = type("NoWait", (), {"__getattr__": lambda _s, k: getattr(time, k), "sleep": lambda _s, x: time.sleep(x / 20)})()
    with contextlib.redirect_stdout(io.StringIO()):
        rc = HB.make_key(lambda _p: WORD, log2.append, base=b)
    HB.shutil.rmtree, HB.time = really, time
    good = rc == 0 and log2[-1].startswith("Done") and not unlocked(b) if till == 25 else rc == 1 and "WITHOUT ITS LOCK" in log2[-1] and not any("Done" in x for x in log2) and unlocked(b)
    check("HB1u a new key that another program holds %s: \"Done\" is said only when it is gone" % how, bool(good) and len(tries) > 20, (rc, log2, len(tries)))
if os.name == "nt":
    print("  --   HB1u a restore whose window is closed: not on Windows, which ends the program at once. The next restore names what stayed")
else:
    CHILD = """import sys, time
sys.path.insert(0, sys.argv[1])
import home_backup as HB
HB.getpass.getpass = lambda *_a: sys.stdin.buffer.read().decode("utf-8")
stop = HB.stop_agent
def wait(key, _part):
    print(key.base, flush=True)
    time.sleep(60)
def slowly(c, base):
    print("clearing away", flush=True)
    time.sleep(1)
    stop(c, base)
HB.Opener.start, HB.stop_agent = wait, slowly
HB.main(["restore", sys.argv[2], "--out", sys.argv[3]])
"""
    for how in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):    # each twice: a shell passes on what the closing window tells it, and then the window tells it itself
        p = subprocess.Popen([sys.executable, "-c", CHILD, os.path.join(HERE, "tools"), r, os.path.join(T, "ended-%d" % how)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        p.stdin.write(WORD.encode("utf-8"))
        p.stdin.close()
        where = next((x for x in iter(p.stdout.readline, b"") if not x.startswith((b"home_backup", b"clearing"))), b"").decode().strip()      # not what is said of an older one
        there = bool(where) and os.path.isdir(where)
        p.send_signal(how)
        for line in iter(p.stdout.readline, b""):
            if line.startswith(b"clearing"):
                time.sleep(0.2)
                p.send_signal(how)
        p.wait(timeout=60)
        check("HB1u a restore that %s ends leaves no unlocked key, said twice too" % signal.Signals(how).name, there and not os.path.exists(where), (where, p.returncode))
        p.stdout.close()

HB.stop_agent(conf, B)
shutil.rmtree(HB._long(T), ignore_errors=True)                    # by its long name: Windows does not find "x." and "nul" by the short one, and they stayed
print("HB1: %d/%d passed" % (sum(R), len(R)))
sys.exit(0 if all(R) else 1)

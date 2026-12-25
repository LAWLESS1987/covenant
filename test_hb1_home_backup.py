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

Offline. Every file is in a temp folder; the receiver runs as a program on this machine, without SSH.
"""
import hashlib
import io
import json
import os
import shutil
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
    """What the receiver's folder holds, without the file it locks."""
    return [x for x in os.listdir(STORE) if x != ".lock"]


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
        for name, data in members + ([("HOME_BACKUP_MANIFEST.json", json.dumps({"files": listed}).encode())] if listed is not None else []):
            ti = tarfile.TarInfo(name)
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

HB.stop_agent(conf, B)
shutil.rmtree(T, ignore_errors=True)
print("HB1: %d/%d passed" % (sum(R), len(R)))
sys.exit(0 if all(R) else 1)

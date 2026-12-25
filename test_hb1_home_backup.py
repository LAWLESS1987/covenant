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

HB.stop_agent(conf, B)
shutil.rmtree(T, ignore_errors=True)
print("HB1: %d/%d passed" % (sum(R), len(R)))
sys.exit(0 if all(R) else 1)

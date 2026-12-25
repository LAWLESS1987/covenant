#!/usr/bin/env python3
"""home_backup.py -- what exists only on this PC, encrypted, to another machine of its owner (A607, 2026-12-24).

WHY. Records git does not hold sat on one disk and nothing copied them. His words, 2026-12-24: "If it's not a waste of space, do so.
Anything on the Windows PCs should be copied elsewhere, just in case, though."

HOW IT WORKS
  * A private config (never in this repository) names the folders, what to leave out, and the machine that receives.
  * Each run takes only the files that are new or changed since they were last RECEIVED, and packs them into parts. A part is a
    whole archive of its own: tar, gzip, then GnuPG to a public key. This PC holds the public half only, so it can write
    copies and cannot open them. Any GnuPG with the private half opens a part, without this program.
  * The receiver takes a part and answers with the SHA-256 of what it wrote. Only a matching answer marks the files as copied. No
    answer, a wrong one, or a run cut short: the same files go again next time.
  * The same bytes are sent once. A file equal to one that was already received is only listed, with its name and digest, so
    restoring needs ALL parts, in the order of their names.
  * A file that only grew, as a log does, sends its new end. The start is read and compared with what was received first.
  * The private half, locked with the owner's passphrase, is stored beside the copies, so the loss of this PC does not lose it.
  * It never deletes or overwrites, here or there. Every version that was sent stays, under its date.

LIMITS
  * A file that is written to while it is read is taken up to the size it had; a log loses at most its newest lines until the next run.
    SQLite files are taken through SQLite's own backup, so they are whole.
  * What is deleted here is NOT deleted there. That is the point of it, and it is also a cost: removing something for good means removing it there.
  * Names that look like keys or passwords are left out (SECRET). A secret inside an ordinary file is not noticed; it goes encrypted.
  * While the key is made, and while copies are opened, the private half is unlocked in a folder of its own for those moments.
  * An answered SHA-256 shows that the bytes arrived. That a part can be opened is shown by "restore", which needs the private key.

  python tools/home_backup.py key                       once, by the owner: asks for a passphrase and makes the key pair
  python tools/home_backup.py plan                      what would go, by folder; nothing is written
  python tools/home_backup.py run [--minutes N]         pack and send; stops cleanly after N minutes and goes on next time
                                                        --fresh begins a new whole copy that needs none of the older parts
  python tools/home_backup.py restore PART.. --out DIR  open parts, or a folder of them, into an EMPTY folder; check every file (asks for the passphrase)
  python tools/home_backup.py status                    the last run and what is still waiting
"""
import argparse
import fnmatch
import getpass
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time

HOME = os.path.expanduser("~")
BASE = os.environ.get("COVENANT_HOME_BACKUP") or os.path.join(HOME, ".covenant-continuity", "backup")
MAGIC = "covenant-backup 1"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
SECRET = ("*.key", "*.pem", "*.pfx", "*.p12", "*.kdbx", ".env", ".env.*", "id_rsa*", "id_ed25519*", "*credentials*", "auth.json", "*recovery*code*",
          "*token*.json", "*secret*.json", "*api_key*", "*apikey*", "*passphrase*", "*password*")
SECRET_DIRS = {".covenant-keys", ".ssh", ".gnupg", "gnupg"}
SKIP_DIRS = {".venv", "venv", "node_modules", "__pycache__", ".cache", "site-packages", ".pytest_cache", ".gradle", "target"}
KEEP_FREE = 5e9                                                   # bytes that stay free on this PC
GROWN_FROM = 65536                                                # bytes; a smaller file goes whole
SAME_FROM = 256                                                   # bytes; under this a second copy costs less than its mention
SQLITE = b"SQLite format 3\x00"


def config(base=None, whole=True):
    with open(os.path.join(base or BASE, "config.json"), encoding="utf-8") as fh:
        c = json.load(fh)
    for k in ("roots", "recipient", "send") if whole else ("roots",):
        if not c.get(k):
            raise SystemExit("home_backup: the config has no %r" % k)
    return c


def load_state(base=None):
    try:
        with open(os.path.join(base or BASE, "state.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {"files": {}, "have": {}, "parts": 0}


def save_state(st, base=None):
    p = os.path.join(base or BASE, "state.json")
    with open(p + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(st, fh, ensure_ascii=False)
    os.replace(p + ".tmp", p)


def _long(p):
    p = os.path.abspath(p)
    return "\\\\?\\" + p if os.name == "nt" and not p.startswith("\\\\") else p


def is_secret(name):
    n = name.lower()
    return any(fnmatch.fnmatch(n, pat) for pat in SECRET) and not n.endswith((".py", ".md"))


def walk(c):
    """(root's name, path from the root, full path, size, mtime) of every file the config asks for. Links are never followed."""
    for r in c["roots"]:
        top, skip_d = os.path.join(HOME, r["path"]), set(r.get("skip_dirs") or []) | SKIP_DIRS | SECRET_DIRS
        skip_f = [x.lower() for x in (r.get("skip_files") or []) + (c.get("skip_files") or [])]
        skip_under = [x.replace("\\", "/").lower() for x in r.get("skip_under") or []]
        stack = [_long(top)]
        while stack:
            d = stack.pop()
            try:
                entries = sorted(os.scandir(d), key=lambda e: e.name)
            except OSError:
                continue
            for e in entries:
                try:
                    st = e.stat(follow_symlinks=False)
                    if e.is_symlink() or getattr(st, "st_file_attributes", 0) & 0x400 or getattr(st, "st_file_attributes", 0) & 0x400000:
                        continue                                  # a link, or a cloud file that is not on this disk
                    rel = os.path.relpath(e.path, _long(top)).replace("\\", "/")
                    if e.is_dir(follow_symlinks=False):
                        if e.name not in skip_d and rel.lower() not in skip_under:
                            stack.append(e.path)
                    elif not is_secret(e.name) and not any(fnmatch.fnmatch(e.name.lower(), x) for x in skip_f):
                        yield r["path"], rel, e.path, st.st_size, st.st_mtime_ns
                except OSError:
                    continue


def waiting(c, st):
    """The files that were never received as they are now. Small first: the records come before the bulk."""
    out = []
    for root, rel, full, size, mt in walk(c):
        if (st["files"].get(root + "/" + rel) or [])[:2] != [size, mt]:
            out.append((root, rel, full, size, mt))
    order = {r["path"]: i for i, r in enumerate(c["roots"])}
    return sorted(out, key=lambda x: (order[x[0]], x[1]))


def _content(full, size, tmp):
    """(open file, size) of what to pack: the first `size` bytes, or SQLite's own whole copy of a database."""
    fh = open(full, "rb")
    if size >= 100 and fh.read(16) == SQLITE:
        copy = os.path.join(tmp, "db")
        if os.path.exists(copy):
            os.remove(copy)
        try:
            src = sqlite3.connect("file:%s?mode=ro" % full.replace("\\\\?\\", "").replace("\\", "/").replace("%", "%25").replace("?", "%3f")
                                  .replace("#", "%23"), uri=True, timeout=5)
            dst = sqlite3.connect(copy)
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
            fh.close()
            return open(copy, "rb"), os.path.getsize(copy)
        except sqlite3.Error:
            pass                                                  # not a database after all, or locked: its bytes as they are
    fh.seek(0)
    return fh, size


class _Hashed(io.RawIOBase):
    """Reads at most n bytes, hashes them, and fills with zeros if the file shrank meanwhile, as a tar member must have its size."""
    def __init__(self, fh, n):
        self.fh, self.left, self.h, self.short = fh, n, hashlib.sha256(), 0

    def h_left(self, whole):
        """How many bytes went by so far."""
        return whole - self.left

    def read(self, k=-1):
        k = self.left if k is None or k < 0 else min(k, self.left)
        b = self.fh.read(k)
        if len(b) < k:
            self.short += k - len(b)
            b += b"\0" * (k - len(b))
        self.left -= len(b)
        self.h.update(b)
        return b


def gpg(c, *args, base=None, **kw):
    exe = c.get("gpg") or shutil.which("gpg") or r"C:\Program Files\Git\usr\bin\gpg.exe"
    home = os.path.join(base or BASE, "gnupg")
    if os.name == "nt" and "Git" in exe:                          # Git's gpg reads /c/..., not C:\...
        home = "/" + home[0].lower() + home[2:].replace("\\", "/")
    return subprocess.Popen([exe, "--homedir", home, "--batch", "--yes", "--quiet", *args], creationflags=NO_WINDOW, **kw)


LOCKED = "private-key-locked.asc"
OWNER = "home-backup@invalid"


def _feed(c, args, passphrase, base, data=b""):
    """gpg with the passphrase on its standard input, never on its command line and never in a file. (exit code, output, errors)"""
    p = gpg(c, "--pinentry-mode", "loopback", "--passphrase-fd", "0", *args, base=base, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = p.communicate(passphrase.encode("utf-8") + b"\n" + data)
    return p.returncode, out, err.decode("utf-8", "replace")


def stop_agent(c, base):
    """gpg starts a small helper that remembers passphrases. It is not left running."""
    exe = shutil.which("gpgconf") or os.path.join(os.path.dirname(c.get("gpg") or r"C:\Program Files\Git\usr\bin\gpg.exe"), "gpgconf.exe")
    home = os.path.join(base, "gnupg")
    if os.name == "nt":
        home = "/" + home[0].lower() + home[2:].replace("\\", "/")
    for _ in range(3):                                            # under load the first word is sometimes not heard
        try:
            subprocess.run([exe, "--homedir", home, "--kill", "all"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=20, creationflags=NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired):
            pass
        if not os.path.exists(os.path.join(base, "gnupg", "S.gpg-agent")):
            break
        time.sleep(0.5)


def make_key(ask, say=print, base=None):
    """The pair, made on the owner's own word. What stays on this PC: the public half, and the private half locked with the passphrase, as one file
    that may be kept anywhere, beside the copies too. Nobody can open a copy without the passphrase, and nobody can bring it back."""
    base = base or BASE
    locked, home = os.path.join(base, LOCKED), os.path.join(base, "gnupg")
    if os.path.exists(locked):
        say("There is a key already (%s). Nothing was changed: copies made with it need it." % locked)
        return 1
    one = ask("Choose a passphrase (six or more random words, used nowhere else; write it on paper, never in a chat): ")
    if len(one) < 20 or len(one.split()) < 4 or "\n" in one:
        say("Too short: whoever has the copies can guess without limit. Nothing was made; run it again.")
        return 1
    if ask("The same once more: ") != one:
        say("The two differ. Nothing was made; run it again.")
        return 1
    os.makedirs(home, mode=0o700, exist_ok=True)
    c = config(base, whole=False)
    try:
        # RSA, on purpose. A cv25519 key that GnuPG 2.4.8 exported and read back answered "Bad secret key" to every message in one test on
        # Linux (1,107 of 1,107) and now and then in others; RSA failed 0 of 1,082 in the same test. Such copies could never be opened (A607).
        with open(os.path.join(home, "make.txt"), "w", encoding="ascii") as fh:
            fh.write("%no-protection\nKey-Type: RSA\nKey-Length: 3072\nSubkey-Type: RSA\nSubkey-Length: 4096\nName-Email: " + OWNER
                     + "\nExpire-Date: 0\n%commit\n")
        with open(os.path.join(home, "make.txt"), "rb") as fh:
            p = gpg(c, "--gen-key", base=base, stdin=fh, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            err = p.communicate()[1].decode("utf-8", "replace")
        if p.returncode:
            raise RuntimeError("the key could not be made: " + err.strip()[-200:])
        p = gpg(c, "--export-secret-keys", OWNER, base=base, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        clear = p.communicate()[0]
        code, asc, err = _feed(c, ["--armor", "--symmetric", "--cipher-algo", "AES256", "--s2k-digest-algo", "SHA512", "--s2k-count", "65011712"], one, base, clear)
        if p.returncode or not clear or code or b"PGP MESSAGE" not in asc:
            raise RuntimeError("the key could not be locked: " + err.strip()[-200:])
        with open(locked + ".tmp", "wb") as fh:
            fh.write(asc)
        shutil.rmtree(os.path.join(home, "private-keys-v1.d"), ignore_errors=True)     # made a moment ago, and kept in the locked file
        stop_agent(c, base)
        for _ in range(3):                                        # through the file itself, each time in a new folder, before it counts
            p = gpg(c, "--trust-model", "always", "--recipient", OWNER, "--encrypt", base=base, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            sealed = p.communicate(b"it opens")[0]
            with Opener(c, one, base, locked + ".tmp") as op:
                if op.read(sealed) != b"it opens":
                    raise RuntimeError("the new key does not open what it locked")
        os.replace(locked + ".tmp", locked)
    except Exception:
        stop_agent(c, base)
        shutil.rmtree(os.path.join(home, "private-keys-v1.d"), ignore_errors=True)
        os.replace(home, home + "-failed-" + time.strftime("%Y%m%dT%H%M%S"))           # moved aside, so the next try starts clean
        raise
    c = config(base, whole=False)
    c["recipient"] = OWNER
    with open(os.path.join(base, "config.json.tmp"), "w", encoding="utf-8") as fh:
        json.dump(c, fh, indent=1)
    os.replace(os.path.join(base, "config.json.tmp"), os.path.join(base, "config.json"))
    say("Done, and tried: the key opens what it locks. Keep the passphrase somewhere that is not this PC. Without it no copy can be opened, by anybody.")
    return 0


class Opener:
    """The locked key, opened in a folder of its own that is gone afterwards."""
    def __init__(self, c, passphrase, base=None, locked=None):
        self.c, self.word, self.locked = c, passphrase, locked or os.path.join(base or BASE, LOCKED)

    def __enter__(self):
        self.base = tempfile.mkdtemp(prefix="hb_", dir="/tmp" if os.name != "nt" else None)
        os.makedirs(os.path.join(self.base, "gnupg"), mode=0o700)
        with open(self.locked, "rb") as fh:
            clear = _feed(self.c, ["--decrypt"], self.word, self.base, fh.read())[1]
        self.opened = bool(clear)
        if clear:
            gpg(self.c, "--import", base=self.base, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).communicate(clear)
        return self

    def __exit__(self, *_a):
        stop_agent(self.c, self.base)
        shutil.rmtree(self.base, ignore_errors=True)

    def read(self, data):
        p = gpg(self.c, "--decrypt", base=self.base, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        return p.communicate(data)[0]

    def start(self, path):
        """gpg opening the part at `path`; the clear archive is on its stdout."""
        with open(path, "rb") as fh:
            return gpg(self.c, "--decrypt", base=self.base, stdin=fh, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


def digest_of(fh, size):
    h, left = hashlib.sha256(), size
    while left:
        b = fh.read(min(left, 1 << 20))
        if not b:
            return None                                           # it shrank: it is packed as it is now
        h.update(b)
        left -= len(b)
    fh.seek(0)
    return h.hexdigest()


def pack(c, files, out, base=None, deadline=None, known=None, before=None):
    """One part from the front of `files`. known(sha256) is the name of a received file that holds those bytes and does not change in
    this run, or None: such a file is listed under "same" and its bytes stay out. before(name) is [size, time, sha256] as last received, or
    None: a file that still starts with those bytes sends only what follows. Unreadable files are named."""
    limit, taken, listed, unread, raw = int(c.get("part_mb", 512)) * 1000000, [], [], [], 0
    same, here = [], {}
    with tempfile.TemporaryDirectory(prefix="hb_") as tmp, open(out, "wb") as sink, tempfile.TemporaryFile() as errs:
        # No helper is started (locking needs none), and gpg's words go to a file. A helper that outlives gpg keeps a pipe open, and who
        # reads that pipe to its end waits for ever; the test runs on Windows stood still that way.
        p = gpg(c, "--no-autostart", "--trust-model", "always", "--compress-algo", "none", "--recipient", c["recipient"], "--encrypt", base=base,
                stdin=subprocess.PIPE, stdout=sink, stderr=errs)
        n = 0
        with gzip.GzipFile(fileobj=p.stdin, mode="wb", compresslevel=4, filename="", mtime=0) as gz, \
                tarfile.open(fileobj=gz, mode="w|", format=tarfile.PAX_FORMAT) as tar:      # "w|gz" takes no level before Python 3.12
            for f in files:
                root, rel, full, size, mt = f
                if taken and (raw + size > limit or len(taken) >= 40000 or (deadline and time.time() > deadline)):
                    break
                n += 1
                try:
                    fh, size2 = _content(full, size, tmp)
                except OSError as e:
                    unread.append([root + "/" + rel, type(e).__name__])
                    continue
                with fh:
                    if size2 >= SAME_FROM:
                        d = digest_of(fh, size2)
                        fh.seek(0)
                        twin = d and (here.get(d) or (known(d) if known else None))
                        if twin:
                            same.append([root + "/" + rel, size2, d, twin])
                            taken.append((f, d))
                            continue
                    src, start = _Hashed(fh, size2), 0
                    ti = tarfile.TarInfo(root + "/" + rel)
                    old = before(ti.name) if before else None
                    if old and GROWN_FROM <= old[0] < size2:
                        while src.h_left(size2) < old[0]:
                            src.read(min(1 << 20, old[0] - src.h_left(size2)))
                        if src.h.hexdigest() == old[2] and not src.short:
                            start = old[0]
                            ti.pax_headers = {"HB.from": str(start)}
                        else:
                            fh.seek(0)
                            src = _Hashed(fh, size2)
                    ti.size, ti.mtime = size2 - start, mt / 1e9
                    tar.addfile(ti, src)
                    raw += size2 - start
                listed.append([root + "/" + rel, size2, src.h.hexdigest()] + (["short by %d" % src.short] if src.short else []))
                here.setdefault(src.h.hexdigest(), root + "/" + rel)
                taken.append((f, src.h.hexdigest()))
            m = json.dumps({"made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "files": listed, "same": same, "unread": unread}, ensure_ascii=False).encode("utf-8")
            ti = tarfile.TarInfo("HOME_BACKUP_MANIFEST.json")
            ti.size, ti.mtime = len(m), time.time()
            tar.addfile(ti, io.BytesIO(m))
        p.stdin.close()
        if p.wait() != 0:
            errs.seek(0)
            raise RuntimeError("gpg did not encrypt: " + errs.read().decode("utf-8", "replace").strip()[:200])
    h = hashlib.sha256()
    with open(out, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest(), os.path.getsize(out), taken, n, unread, raw, len(same)


def send(c, path, label, digest, size, timeout=3600):
    """True when the receiver answers with the digest of what it stored. The first line says what comes; the rest is the part."""
    cmd = [x.replace("{home}", HOME) for x in c["send"]]
    with tempfile.TemporaryFile() as ans:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=ans, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        try:
            p.stdin.write(("%s %s %d %s\n" % (MAGIC, label, size, digest)).encode("ascii"))
            with open(path, "rb") as fh:
                shutil.copyfileobj(fh, p.stdin, 1 << 20)
            p.stdin.close()
            p.wait(timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as e:
            p.kill()
            p.wait()
            return False, type(e).__name__
        ans.seek(0)
        text = ans.read(4000).decode("utf-8", "replace")
    m = re.search(r"^OK (\S+) (\d+) ([0-9a-f]{64})\s*$", text, re.M)
    ok = p.returncode == 0 and bool(m) and int(m[2]) == size and m[3] == digest
    no = re.search(r"^NO ([ -~]{1,120})", text, re.M)
    return ok, m[1] if ok else ("it said: " + no[1].strip()) if no else "no matching answer (exit %s)" % p.returncode


def note(row, base=None):
    row = dict({"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, **row)
    with open(os.path.join(base or BASE, "runs.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def kept_there(base):
    """Bytes of all parts the receiver has answered for. What its owner removes there is not known here."""
    try:
        with open(os.path.join(base, "runs.jsonl"), encoding="utf-8") as fh:
            return sum(r["bytes"] for r in map(json.loads, fh) if r["kind"] == "part")
    except FileNotFoundError:
        return 0


def run(minutes=None, say=print, base=None, fresh=False):
    base = base or BASE
    if fresh and os.path.exists(os.path.join(base, "state.json")):    # set aside: the next parts are a whole copy that needs none of the older ones
        os.replace(os.path.join(base, "state.json"), os.path.join(base, "state-until-%s.json" % time.strftime("%Y%m%dT%H%M%S")))
    c, st = config(base), load_state(base)
    deadline = time.time() + 60 * float(minutes) if minutes else None
    todo = waiting(c, st)
    total = len(todo)
    say("home backup: %d file(s) to copy, %.2f GB before packing" % (total, sum(f[3] for f in todo) / 1e9))
    stage = os.path.join(base, "stage")
    os.makedirs(stage, exist_ok=True)
    done = sent = 0
    changing = {f[0] + "/" + f[1] for f in todo}                  # a twin must still hold the bytes when its part is opened

    def known(d):
        name = st["have"].get(d)
        return name if name and name not in changing and (st["files"].get(name) or [0, 0, None])[2] == d else None
    why, unread_all = "", []
    while todo and not (deadline and time.time() > deadline):
        if shutil.disk_usage(stage).free < KEEP_FREE:
            why = "less than %.0f GB is free here" % (KEEP_FREE / 1e9)
            break
        part = os.path.join(stage, "part.gpg")
        digest, size, taken, n, unread, raw, twins = pack(c, todo, part, base, deadline, known, st["files"].get)
        unread_all += unread
        if taken:
            label = time.strftime("%Y%m%dT%H%M%S", time.gmtime()) + "-%05d" % (st["parts"] + 1)
            ok, what = send(c, part, label, digest, size)
            if not ok:
                why = "the part was not received: " + what
                break
            for (root, rel, _full, fsize, mt), d in taken:
                name = root + "/" + rel
                st["files"][name], st["have"][d] = [fsize, mt, d], name
                changing.discard(name)                            # it went, and it goes only once a run
            st["parts"] += 1
            save_state(st, base)
            note({"kind": "part", "label": label, "stored_as": what, "sha256": digest, "bytes": size, "raw": raw, "files": len(taken), "same": twins}, base)
            done, sent = done + len(taken), sent + size
            say("  part %d received: %d files (%d of them listed, their bytes were there), %.0f MB packed from %.0f MB" % (st["parts"], len(taken), twins, size / 1e6, raw / 1e6))
        todo = todo[n:]
    if st["parts"] and not st.get("key_kept") and not why and os.path.exists(os.path.join(base, LOCKED)):
        with open(os.path.join(base, LOCKED), "rb") as fh:
            key = fh.read()
        ok, what = send(c, os.path.join(base, LOCKED), "LOCKED-KEY", hashlib.sha256(key).hexdigest(), len(key))
        if ok:
            st["key_kept"] = what
            save_state(st, base)
        else:
            why = "the locked key was not received: " + what
    left = len(todo)
    why = why or ("time is up" if left else "")
    there, most = kept_there(base), float(c.get("receiver_limit_gb", 45)) * 1e9
    if there > 0.75 * most:
        say("WARNING: the copies fill %.0f of %.0f GB at the receiver. Before it is full, its owner has to decide which old ones go." % (there / 1e9, most / 1e9))
    note({"kind": "run", "there": there, "filling": there > 0.75 * most, "ok": not why, "why": why, "files": done, "bytes": sent, "waiting": left, "unread": len(unread_all),
          "unread_names": unread_all[:20]}, base)
    say("home backup: %d of %d file(s) received, %.0f MB sent, %d waiting, %d could not be read%s"
        % (done, total, sent / 1e6, left, len(unread_all), (" -- " + why) if why else ""))
    return 0 if not why else 1


def restore(parts, out, passphrase, say=print, base=None, locked=None):
    """Open parts into an empty folder and check every file against the part's own list. Later parts win, as they are newer."""
    try:
        c = config(base, whole=False)
    except FileNotFoundError:
        c = {}                                                    # another machine: the parts and the passphrase are enough
    if os.path.isdir(out) and os.listdir(out):
        raise SystemExit("home_backup: %s is not empty; nothing was written" % out)
    os.makedirs(out, exist_ok=True)
    top, good, bad = os.path.realpath(out), 0, []
    parts = [y for x in parts for y in ([os.path.join(x, n) for n in os.listdir(x) if n.endswith(".gpg")] if os.path.isdir(x) else [x])]
    keys = [x for x in parts if "LOCKED-KEY" in os.path.basename(x)]
    parts = [x for x in parts if x not in keys]
    if keys and not locked and not os.path.exists(os.path.join(base or BASE, LOCKED)):
        locked = keys[0]                                          # the PC that made it is gone; its key came with the copies
    with Opener(c, passphrase, base, locked) as key:
        if not key.opened:
            say("restore: that passphrase does not open the key; nothing was written")
            return 1
        for part in sorted(parts, key=os.path.basename):
            p = key.start(part)
            seen, listed, same = {}, None, []
            try:
                with tarfile.open(fileobj=p.stdout, mode="r|gz") as tar:
                    for ti in tar:
                        fh = tar.extractfile(ti)
                        if ti.name == "HOME_BACKUP_MANIFEST.json":
                            m = json.loads(fh.read().decode("utf-8"))
                            listed, same = m["files"], m.get("same") or []
                            continue
                        dst = os.path.realpath(os.path.join(top, ti.name))
                        if not ti.isfile() or os.path.commonpath([top, dst]) != top:
                            bad.append([ti.name, "not a plain file inside the folder"])
                            continue
                        os.makedirs(_long(os.path.dirname(dst)), exist_ok=True)
                        h, start = hashlib.sha256(), int(ti.pax_headers.get("HB.from", 0))
                        if start:
                            if not os.path.exists(_long(dst)) or os.path.getsize(_long(dst)) != start:
                                bad.append([ti.name, "the part with its first %d bytes is missing" % start])
                                continue
                            with open(_long(dst), "rb") as fh0:
                                for b in iter(lambda: fh0.read(1 << 20), b""):
                                    h.update(b)
                        with open(_long(dst), "ab" if start else "wb") as w:
                            for b in iter(lambda: fh.read(1 << 20), b""):
                                h.update(b)
                                w.write(b)
                        os.utime(_long(dst), (ti.mtime, ti.mtime))
                        seen[ti.name] = [start + ti.size, h.hexdigest()]
            except (tarfile.TarError, OSError, EOFError) as e:
                bad.append([os.path.basename(part), "%s: %s" % (type(e).__name__, str(e)[:100])])
            p.stdout.close()
            if p.wait() != 0:
                bad.append([os.path.basename(part), "gpg did not open it whole"])
            if listed is None:
                bad.append([os.path.basename(part), "its list is missing: the part is cut short"])
                continue
            for name, size, digest, *_ in listed:
                if seen.get(name) == [size, digest]:
                    good += 1
                else:
                    bad.append([name, "differs from the list"])
            for name, size, digest, twin in same:
                src, dst = (os.path.realpath(os.path.join(top, x)) for x in (twin, name))
                try:
                    if any(os.path.commonpath([top, x]) != top for x in (src, dst)):
                        raise OSError("outside the folder")
                    with open(_long(src), "rb") as fh:
                        if os.path.getsize(_long(src)) != size or digest_of(fh, size) != digest:
                            raise OSError("its twin holds something else")
                    os.makedirs(_long(os.path.dirname(dst)), exist_ok=True)
                    shutil.copy2(_long(src), _long(dst))
                    good += 1
                except (OSError, ValueError) as e:
                    bad.append([name, "its bytes are those of %s: %s" % (twin, str(e)[:80])])
    say("restore: %d file(s) whole, %d problem(s)" % (good, len(bad)))
    for b in bad[:20]:
        say("  %s -- %s" % tuple(b))
    return 0 if good and not bad else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=("key", "plan", "run", "restore", "status"))
    ap.add_argument("parts", nargs="*")
    ap.add_argument("--minutes", type=float)
    ap.add_argument("--fresh", action="store_true", help="begin a new whole copy, which needs none of the older parts")
    ap.add_argument("--out")
    ap.add_argument("--key", help="the locked key file, when it is not in its usual place")
    a = ap.parse_args(argv)
    if a.what == "restore":
        if not a.parts or not a.out:
            ap.error("restore needs the parts and --out DIR")
        return restore(a.parts, a.out, getpass.getpass("The passphrase of the copies: "), locked=a.key)
    if a.what == "key":
        return make_key(getpass.getpass)
    if a.what == "status":
        try:
            with open(os.path.join(BASE, "runs.jsonl"), encoding="utf-8") as fh:
                runs = [r for r in map(json.loads, fh) if r["kind"] == "run"]
        except FileNotFoundError:
            runs = []
        print(json.dumps(runs[-1], ensure_ascii=False) if runs else "no run yet")
        return 0
    if a.what == "plan":
        c, st = config(whole=False), load_state()
        by = {}
        for root, _rel, _full, size, _mt in waiting(c, st):
            n, b = by.get(root, (0, 0))
            by[root] = (n + 1, b + size)
        for r in c["roots"]:
            n, b = by.get(r["path"], (0, 0))
            print("%9.1f MB %7d files  %s" % (b / 1e6, n, r["path"]))
        print("%9.1f MB %7d files  in all, before packing" % (sum(b for _n, b in by.values()) / 1e6, sum(n for n, _b in by.values())))
        return 0
    lock = os.path.join(BASE, "run.lock")                         # held by the system for as long as this process lives (A459)
    fh = open(lock, "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("home backup: another run is going on")
        return 0
    return run(a.minutes, fresh=a.fresh)


if __name__ == "__main__":
    sys.exit(main())

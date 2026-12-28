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
    restoring needs ALL parts, in the order of their names. They are numbered, and a restore names the numbers that are missing.
    After a part without an answer the next one has the same number; a restore takes both.
  * A file that only grew, as a log does, sends its new end. The start is read and compared with what was received first.
  * The private half, locked with the owner's passphrase, is stored beside the copies, so the loss of this PC does not lose it. It goes first, and
    once more every seven days. When the owner made another one, a new whole copy begins: the older parts cannot be opened with it.
  * It never deletes or overwrites, here or there. Every version that was sent stays, under its date.

WITHOUT A PERSON (A638, 2026-12-27). His words: "I don't want to hold it myself. If something happens to me, I want the system to persist."
  The secret that locks the private half can be made here and cut into six pieces (Shamir's secret sharing). Any three rebuild it; two tell nothing about it.
  Each piece is locked for one machine, so the six files may lie anywhere, beside the copies too. To restore: this program, the receiver's folder, the
  six piece files, and three machines that still hold their own key. Each of the three runs "piece" for the machine that restores.
  When only four holders are left, make a new key while three can still open the old copies.

WITH NOTHING BUT THE COPIES (this PC is lost)
  Any machine with Python 3.10 or newer and GnuPG (Git for Windows brings it) and this one file will do. Bring ALL files of the receiver's folder into one
  folder; at least one has LOCKED-KEY in its name. Then:  python home_backup.py restore THAT-FOLDER --out A-NEW-FOLDER  and type the passphrase.
  It names every file that is not whole, every part that is missing before the newest one, and what the newest run could not take, and counts the files
  that were still to come.

LIMITS
  * A file that is written to while it is read is taken up to the size it had when it was opened; a log loses at most its newest lines until the next run.
    SQLite files are taken through SQLite's own backup, so they are whole; one that a program holds locked is named and taken next time.
  * A file larger than one part (LARGEST), a file or folder that cannot be read and a folder that is not there are named, not copied: in the parts, for a
    restore, and in the run's note. The note names NAMED of each kind; a run with more of them is not a good one.
  * Links are not followed, and files of a cloud that are not on this disk are not fetched: the note counts both. Empty folders are not copied.
  * The receiver only stores. Nobody here can see that its folder was emptied: the restore says so then, by the numbers of the parts. When the last parts
    are missing, no number tells it: look at the day in the name of the newest one, which the restore prints.
  * What is deleted here is NOT deleted there. That is the point of it, and it is also a cost: removing something for good means removing it there.
    A restore puts what was already gone at the last run into a folder of its own (GONE): left in place, a permission that was withdrawn by removing
    its file would be back, and a git branch would stand at an old commit.
  * Names that look like keys or passwords are left out (SECRET). A secret inside an ordinary file is not noticed; it goes encrypted.
  * While the key is made, and while copies are opened, the private half is unlocked in a folder of its own for those moments. When a restore is broken off by
    a kill or a power cut, or on Windows by closing its window, that folder stays (hb_ and some letters, where temporary files go): delete it then. The next
    restore names it, and takes it away when it is a day old.
  * While a file is read, Windows lets no other program put a new one in its place. That is a moment for most files, and seconds for the largest.
  * An answered SHA-256 shows that the bytes arrived. That a part can be opened is shown by "restore", which needs the private key.

  python tools/home_backup.py holder NAME               on each machine that is to hold a piece: makes its own key pair and prints the public half
  python tools/home_backup.py key --holders SIX FILES   makes the key pair with a secret nobody sees, in six pieces, one for each holder; any three open the copies
  python tools/home_backup.py piece FILE --to PUBLIC    on a holder: opens its own piece and locks it again for the machine that restores
  python tools/home_backup.py restore PART.. --out DIR --pieces THREE FILES        with three pieces that were locked for this machine
  python tools/home_backup.py key                       the other way, by the owner: asks for a passphrase and makes the key pair
  python tools/home_backup.py plan                      what would go, by folder; nothing is written
  python tools/home_backup.py run [--minutes N]         pack and send; stops cleanly after N minutes and goes on next time
                                                        --fresh begins a new whole copy that needs none of the older parts
  python tools/home_backup.py restore PART.. --out DIR  open parts, or a folder of them, into an EMPTY folder; check every file (asks for the passphrase)
  python tools/home_backup.py status                    one line on the last run and what it did not take; exit 1 when no run was good for two days
"""
import argparse
import calendar
import fnmatch
import getpass
import glob
import gzip
import hashlib
import io
import itertools
import json
import os
import re
import secrets
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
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
GONE = "NO LONGER THERE"                                          # in a restore: files that were deleted here before the last run
SAME_FROM = 256                                                   # bytes; under this a second copy costs less than its mention
SQLITE = b"SQLite format 3\x00"
BESIDE = ("-wal", "-shm", "-journal")                             # SQLite's own files next to a database: their content is in the copy it makes
LARGEST = 5.9                                                     # GB of one file; the receiver takes a part of 6 (home_backup_receive.MAX_BYTES)
LOCKED_FOR = 30                                                   # seconds to wait for a database that a program holds locked
STALE_H = 48                                                      # hours without a good run before `status` says so with its exit code
NAMED = 20                                                        # names of each kind in a run's note
ENDS = [getattr(signal, x) for x in ("SIGINT", "SIGHUP", "SIGTERM", "SIGBREAK") if hasattr(signal, x)]      # Ctrl-C, a closed window, logging out
KEY_AGAIN = 7 * 86400                                             # seconds, after which the locked key goes once more


def config(base=None, whole=True):
    with open(os.path.join(base or BASE, "config.json"), encoding="utf-8") as fh:
        c = json.load(fh)
    for k in ("roots", "recipient", "send") if whole else ("roots",):
        if not c.get(k):
            raise SystemExit("home_backup: the config has no %r" % k)
    return c


def new_state(maybe=()):
    """A whole copy begins. "copy" tells what was written down for it from what was written down for an earlier one."""
    return {"files": {}, "have": {}, "parts": 0, "maybe": sorted(maybe), "copy": time.time_ns()}


def load_state(base=None):
    """What was received. If a power cut spoiled the newest, the one before it; if neither can be read, a new whole copy begins. What is in a part is written
    down before it goes, and kept until the one after the next. When the record does not say that such a part was received, it may lie there all the same. Its
    names are "maybe" there: they go again, or are gone as well. Of these only a file that went as its new end keeps its record, as either way what lies there
    begins with those bytes."""
    base, st = base or BASE, None
    for x in ("state.json", "state.json.before"):
        try:
            with open(os.path.join(base, x), encoding="utf-8") as fh:
                st = json.load(fh)
            break
        except (FileNotFoundError, ValueError):
            continue
    lost, st = not st, dict(new_state(), **(st or {}))
    parts, maybe = st["parts"], set(st["maybe"])
    for x in ("names.json.before", "names.json"):
        try:
            with open(os.path.join(base, "stage", x), encoding="utf-8") as fh:
                copy, number, went, *stamp = json.load(fh)        # the stamp: since 2026-12-26
        except (FileNotFoundError, ValueError):
            continue
        if not lost:
            if copy != st["copy"] or number <= parts:
                continue
            st["parts"] = max(st["parts"], number - 1)            # the numbers go on where they were: a restore would miss parts that are there
        maybe |= set(went)
        st["stamp"] = max([st.get("stamp", "")] + stamp)          # what goes next has to come after it, also when the clock was put back since
        for name, start in went.items():
            if not start or st["files"].get(name, [None])[0] != start:
                st["files"].pop(name, None)
    st["maybe"] = sorted(maybe)
    st["have"] = {x[2]: name for name, x in st["files"].items()}  # only what is there now: with every digest there ever was, this record would grow for ever
    return st


def save(what, *path):
    """Written whole beside its place and then put there. The one that was there stays as .before."""
    p = os.path.join(*path)
    with open(p + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(what, fh, ensure_ascii=False)
        fh.flush()
        os.fsync(fh.fileno())
    if os.path.exists(p):
        os.replace(p, p + ".before")
    os.replace(p + ".tmp", p)


def _long(p):
    p = os.path.abspath(p)
    return "\\\\?\\" + p if os.name == "nt" and not p.startswith("\\\\") else p


def is_secret(name):
    n = name.lower()
    return any(fnmatch.fnmatch(n, pat) for pat in SECRET) and not n.endswith((".py", ".md"))


def _time_of(p):
    try:
        return os.stat(p).st_mtime_ns
    except OSError:
        return 0                                                  # it went a moment ago


def _filled(p):
    try:
        return os.path.getsize(p) > 0
    except OSError:
        return False


def _is_database(p):
    """None when a file is there and cannot be read just now."""
    try:
        if not stat.S_ISREG(os.stat(p).st_mode):                  # opening a pipe waits, without end, for somebody who writes to it
            return False
        with open(p, "rb") as fh:
            return fh.read(16) == SQLITE
    except OSError:
        return None if os.path.isfile(p) else False


def walk(c, seen=None):
    """(root's name, path from the root, full path, size, mtime) of every file the config asks for. Links are never followed. `seen` is told what could
    not be looked at ("missed": [name, why]) and how many files stay here on purpose ("left_out": {why: count}). A root with "only_files" gives the
    files that lie in it, and none of its folders."""
    seen = {} if seen is None else seen
    missed, left = seen.setdefault("missed", []), seen.setdefault("left_out", {})
    for r in c["roots"]:
        top, skip_d = os.path.join(HOME, r["path"]), set(r.get("skip_dirs") or []) | SKIP_DIRS | SECRET_DIRS
        skip_f = [x.lower() for x in (r.get("skip_files") or []) + (c.get("skip_files") or [])]
        skip_under = [x.replace("\\", "/").lower() for x in r.get("skip_under") or []]
        base = _long(top)
        stack = [base]
        while stack:
            d = stack.pop()
            try:
                entries = sorted(os.scandir(d), key=lambda e: e.name)
            except OSError as err:
                rel = d[len(base):].replace(os.sep, "/").strip("/")
                if not rel or os.path.lexists(d):                 # not one that went a moment ago
                    missed.append([r["path"] + ("/" + rel if rel else ""), type(err).__name__])
                continue
            beside = {e.name for e in entries if e.name.endswith(BESIDE)}
            for e in entries:
                rel = e.path[len(base):].replace(os.sep, "/").strip("/")       # not relpath: Windows takes a dot or a space off the end of a name there
                try:
                    st = e.stat(follow_symlinks=False)
                    if e.is_symlink() or getattr(st, "st_file_attributes", 0) & 0x400 or getattr(st, "st_file_attributes", 0) & 0x400000:
                        left["link or cloud"] = left.get("link or cloud", 0) + 1
                        continue                                  # a link, or a cloud file that is not on this disk
                    if e.is_dir(follow_symlinks=False):
                        if e.name not in skip_d and rel.lower() not in skip_under and not r.get("only_files"):
                            stack.append(e.path)
                        else:
                            left["folder"] = left.get("folder", 0) + 1
                    elif not stat.S_ISREG(st.st_mode):            # opening a pipe waits, without end, for somebody who writes to it
                        left["pipe or socket"] = left.get("pipe or socket", 0) + 1
                    elif is_secret(e.name) or any(fnmatch.fnmatch(e.name.lower(), x) for x in skip_f):
                        why = "secret by its name" if is_secret(e.name) else "kind of file"
                        left[why] = left.get(why, 0) + 1
                    else:
                        # A -wal that is copied raw comes back beside a later copy of its database, and SQLite plays it over the newer rows
                        # without a word (shown 2026-12-24: 400 rows came back of 1,000, integrity "ok"). Its time counts as the database's.
                        own = e.name in beside and _is_database(e.path.rpartition("-")[0])
                        if own is None:
                            missed.append([r["path"] + "/" + rel, "the file it belongs to cannot be read"])
                        if own is not False:
                            continue
                        st = os.stat(e.path, follow_symlinks=False)   # Windows' listing keeps the old size and time of a file that a program holds open
                        mt = st.st_mtime_ns
                        if e.name + "-wal" in beside:
                            mt = max(mt, _time_of(e.path + "-wal"))
                        yield r["path"], rel, e.path, st.st_size, mt
                except FileNotFoundError:
                    continue                                      # it went a moment ago
                except OSError as err:
                    missed.append([r["path"] + "/" + rel, type(err).__name__])


def not_listed(c):
    """Folders in the home folder that the config neither takes nor names under "left_alone" (patterns allowed): nobody has decided on those yet.
    A worktree of git is not named: what is committed in it lies in its repository."""
    known = {x["path"].replace("\\", "/").split("/")[0].lower() for x in c["roots"]}
    no = [x.lower() for x in c.get("left_alone") or []]
    links = (0xA0000003, 0xA000000C)                              # Windows' own junctions in a home folder; one that lives in a cloud is named
    return sorted(e.name for e in os.scandir(HOME) if e.is_dir(follow_symlinks=False) and getattr(e.stat(follow_symlinks=False), "st_reparse_tag", 0) not in links
                  and e.name.lower() not in known and not any(fnmatch.fnmatch(e.name.lower(), x) for x in no)
                  and not os.path.isfile(os.path.join(e.path, ".git")))


def _in_order(path):
    """Parts go by the time and number the SENDER gave them. The receiver's clock is in the name too, and may have been wrong for a while."""
    m = re.search(r"_(\d{8}T\d{6}-\d{5})_", os.path.basename(path))
    return m[1] if m else "", os.path.basename(path)


def _went(name, new):
    """True when a received file is not there any more. Not when it is only out of reach, or when the config leaves it out now: a restore would set it aside."""
    if os.name == "nt" and name.lower() in new:                   # only its case changed, and Windows would find it under the old name too
        return True
    p = _long(os.path.join(HOME, name))
    if name.endswith(BESIDE) and _is_database(p.rpartition("-")[0]):      # it went raw before that was a database: in place it would spoil its copy
        return True
    try:
        return not stat.S_ISREG(os.lstat(p).st_mode)              # a folder or a link has taken its place
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:
        return False


def waiting(c, st, seen=None):
    """The files that were never received as they are now. Small first: the records come before the bulk. `seen` is also told which received files are
    "gone" since; nothing is said about those in a folder that could not be looked at. st["maybe"] is for names from a part without an answer, or from before
    a new whole copy (load_state)."""
    out, seen, maybe = {}, {} if seen is None else seen, set(st["maybe"])       # by name: the list may hold a folder and one that lies in it
    gone = set(st["files"]) | maybe
    for root, rel, full, size, mt in walk(c, seen):
        name = root + "/" + rel
        gone.discard(name)
        if name in maybe or (st["files"].get(name) or [])[:2] != [size, mt]:
            out[name] = (root, rel, full, size, mt)
    new = {x.lower() for x in out}
    seen["gone"] = sorted(n for n in gone if not any(n.startswith(x + "/") for x, _why in seen["missed"]) and _went(n, new))
    order = {r["path"]: i for i, r in enumerate(c["roots"])}
    return sorted(out.values(), key=lambda x: (order[x[0]], x[1]))


def _sqlite_copy(src, copy, mode):
    """SQLite's own whole copy. Python's backup() waits for a locked database without end, so the limit is kept here."""
    if os.path.exists(copy):
        os.remove(copy)
    end = time.time() + LOCKED_FOR

    def step(status, _left, _all):
        if status in (5, 6) and time.time() > end:                # SQLITE_BUSY, SQLITE_LOCKED
            raise TimeoutError("a program holds it locked")
    a = sqlite3.connect("file:%s?mode=%s" % (src.replace("\\\\?\\", "").replace("\\", "/").replace("%", "%25").replace("?", "%3f").replace("#", "%23"), mode),
                        uri=True, timeout=min(5, LOCKED_FOR))
    b = sqlite3.connect(copy)
    try:
        a.backup(b, progress=step)
    finally:
        b.close()
        a.close()


def _content(full, size, mt, tmp):
    """(open file, its size, what to remember as its size and time) of what to pack: the bytes it has now, or SQLite's own whole copy of a database. The size
    from the walk is up to hours old: a state file that was written anew since would come back cut, or with zeros behind it."""
    fh = open(full, "rb")
    now = os.fstat(fh.fileno())
    head = fh.read(20) if now.st_size >= 100 else b""
    if head[:16] == SQLITE:
        copy, own = os.path.join(tmp, "db"), os.path.join(tmp, "own")
        if head[18] == 2 and not _filled(full + "-wal") and not _filled(full + "-journal"):
            # At rest, and in the mode with a -wal: whole as it is, and SQLite would leave two files beside it in the owner's folder for having looked.
            shutil.copyfile(full, copy)
            then = os.stat(full)
            if (then.st_size, then.st_mtime_ns) == (now.st_size, now.st_mtime_ns) and not _filled(full + "-wal"):
                fh.close()
                return open(copy, "rb"), now.st_size, (size, mt)
        for mode in ("ro", "rw"):
            try:
                if mode == "rw":                                  # its program died in mid-write: SQLite undoes that, in a copy of all its files
                    for x in ("",) + BESIDE:
                        if os.path.exists(own + x):
                            os.remove(own + x)
                        if os.path.exists(full + x):
                            shutil.copyfile(full + x, own + x)
                    if _filled(own + "-journal"):                 # its end may name a file, and SQLite DELETES that file after undoing: not on the word of a file that lies in a folder
                        with open(own + "-journal", "rb") as j:
                            j.seek(max(0, os.path.getsize(own + "-journal") - 8))
                            if j.read() == b"\xd9\xd5\x05\xf9 \xa1c\xd7":
                                raise OSError("its journal names another file")
                _sqlite_copy(full if mode == "ro" else own, copy, mode)
                fh.close()
                return open(copy, "rb"), os.path.getsize(copy), (size, mt)
            except TimeoutError:
                fh.close()
                raise
            except sqlite3.Error:
                pass                                              # the second time: not a database after all, so its bytes as they are
        if _filled(full + "-wal") or _filled(full + "-journal"):  # but not when it has more to it than its bytes: they would pass for the whole
            fh.close()
            raise OSError("SQLite could not copy it")
    fh.seek(0)
    return fh, now.st_size, (size, mt) if head[:16] == SQLITE else (now.st_size, now.st_mtime_ns)


class _Hashed(io.RawIOBase):
    """Reads at most n bytes, hashes them, and fills with zeros if the file shrank meanwhile, as a tar member must have its size."""
    def __init__(self, fh, n):
        self.fh, self.left, self.h, self.short = fh, n, hashlib.sha256(), 0

    def h_left(self, whole):
        """How many bytes went by so far."""
        return whole - self.left

    def read(self, k=-1):
        k = self.left if k is None or k < 0 else min(k, self.left)
        try:
            b = self.fh.read(k)
        except OSError:                                           # it was read to its end a moment ago: the same as if it had been cut
            b = b""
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


def take_away(c, base, p):
    """gpg's helper ends, and the folder `p` goes, and with it the key that lies without its lock in `base`/gnupg. It goes for certain, or it is said: Windows does not
    delete a file that another program has open for a moment, as a virus scanner does with every new one. Nothing ends this in the middle."""
    was = [(x, signal.signal(x, signal.SIG_IGN)) for x in ENDS] if threading.current_thread() is threading.main_thread() else []
    stop_agent(c, base)
    for _ in range(20):
        shutil.rmtree(p, ignore_errors=True)
        if not glob.glob(os.path.join(glob.escape(base), "gnupg", "private-keys-v1.d", "*.key")):
            break
        time.sleep(0.5)
    else:
        print("home_backup: the key lies WITHOUT ITS LOCK in %s and could not be deleted. Delete that folder now." % p)
    for x, how in was:
        signal.signal(x, how)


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
        take_away(c, base, os.path.join(home, "private-keys-v1.d"))                    # made a moment ago, and kept in the locked file
        for _ in range(3):                                        # through the file itself, each time in a new folder, before it counts
            p = gpg(c, "--trust-model", "always", "--recipient", OWNER, "--encrypt", base=base, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            sealed = p.communicate(b"it opens")[0]
            with Opener(c, one, base, locked + ".tmp") as op:
                if op.read(sealed) != b"it opens":
                    raise RuntimeError("the new key does not open what it locked")
        os.replace(locked + ".tmp", locked)
    except BaseException:                                         # Ctrl-C and a closed window too: until here the key lies without its lock
        take_away(c, base, os.path.join(home, "private-keys-v1.d"))
        os.replace(home, home + "-failed-" + time.strftime("%Y%m%dT%H%M%S"))           # moved aside, so the next try starts clean
        raise
    c = config(base, whole=False)
    c["recipient"] = OWNER
    with open(os.path.join(base, "config.json.tmp"), "w", encoding="utf-8") as fh:
        json.dump(c, fh, indent=1)
    os.replace(os.path.join(base, "config.json.tmp"), os.path.join(base, "config.json"))
    left = os.path.join(home, "private-keys-v1.d")
    if glob.glob(os.path.join(glob.escape(left), "*.key")):       # it was held the first time. What is said last is what is read: no "Done" over a key without its lock
        take_away(c, base, left)
        if glob.glob(os.path.join(glob.escape(left), "*.key")):
            say("NOT DONE YET. The key is made and opens what it locks, but it also lies WITHOUT ITS LOCK in %s, and another program keeps it from being deleted. "
                "Restart this PC and delete that folder, before anything is copied." % left)
            return 1
    say("Done, and tried: the key opens what it locks. Keep the passphrase somewhere that is not this PC. Without it no copy can be opened, by anybody. "
        "Write beside it where the copies are, and the name of this program: home_backup.py restore.")
    return 0


# --- the secret in pieces (A638) ------------------------------------------------------------------------------------
PIECES, NEEDED = 6, 3                                            # the laptop, the TETSU PC, three towers, and the phone, which leaves the house
PIECE = re.compile(r"covenant-key-piece 1 set=([0-9a-f]{16}) piece=([0-9]{1,3}) needed=([0-9]{1,3}) of=([0-9]{1,3}) data=((?:[0-9a-f]{2})+) check=([0-9a-f]{16})")


def _times(a, b):
    """Two bytes multiplied in the field of 256 elements (the polynomial of AES)."""
    out = 0
    while b:
        if b & 1:
            out ^= a
        a = a << 1 ^ (0x11B if a & 0x80 else 0)
        b >>= 1
    return out


def _over(a, b):
    """a divided by b, b not 0: b to the power of 254 is its inverse."""
    inverse = 1
    for _ in range(254):
        inverse = _times(inverse, b)
    return _times(a, inverse)


def split(secret, needed=NEEDED, pieces=PIECES):
    """`secret` (bytes) as lines of text. Any `needed` of them give it back; fewer fit every secret of that length equally well."""
    if not secret or not 2 <= needed <= pieces <= 255:
        raise ValueError("not a secret, or not a number of pieces that works")
    lines, name = [bytearray() for _ in range(pieces)], secrets.token_hex(8)
    for byte in secret:
        curve = [byte] + list(secrets.token_bytes(needed - 1))    # a new curve for every byte; at 0 it is the byte itself
        for x, line in enumerate(lines, 1):
            y = 0
            for part in reversed(curve):
                y = _times(y, x) ^ part
            line.append(y)
    out = []
    for x, line in enumerate(lines, 1):
        text = "covenant-key-piece 1 set=%s piece=%d needed=%d of=%d data=%s" % (name, x, needed, pieces, line.hex())
        out.append(text + " check=" + hashlib.sha256(text.encode("ascii")).hexdigest()[:16])
    return out


def join(lines):
    """The secret from enough pieces of one set. ValueError says in words what is wrong; it never holds a piece's content."""
    sets = {}
    for n, line in enumerate(lines, 1):
        m = PIECE.fullmatch(line.strip())
        if not m or hashlib.sha256(line.strip().rsplit(" check=", 1)[0].encode("ascii")).hexdigest()[:16] != m[6]:
            raise ValueError("number %d of what was given is not a whole piece" % n)
        x, y = int(m[2]), bytes.fromhex(m[5])
        had = sets.setdefault((m[1], int(m[3]), int(m[4]), len(y)), {})
        if not 1 <= x <= int(m[4]) or had.setdefault(x, y) != y:
            raise ValueError("piece %d is there twice and differs, or its number cannot be" % x)
    if len(sets) != 1:
        raise ValueError("no piece was given" if not sets else "the pieces are of %d different keys" % len(sets))
    (_name, needed, _of, size), had = next(iter(sets.items()))
    if needed < 2 or len(had) < needed:
        raise ValueError("%d different pieces are here and %d are needed" % (len(had), needed))

    def at(xs, where):
        """The curves through the pieces `xs`, read at `where`."""
        out = bytearray(size)
        for i in xs:
            share = 1
            for j in xs:
                if i != j:
                    share = _times(share, _over(where ^ j, i ^ j))
            for k in range(size):
                out[k] ^= _times(had[i][k], share)
        return bytes(out)
    xs = sorted(had)[:needed]
    for x in sorted(had)[needed:]:                                # more than enough: then they must all lie on the same curves
        if at(xs, x) != had[x]:
            raise ValueError("the pieces do not belong together: one is wrong. Try them %d at a time" % needed)
    return at(xs, 0)


def _path_for(c, p):
    """A file's path as gpg reads it: Git's gpg on Windows wants /c/..., not C:\\..."""
    p = os.path.abspath(p)
    exe = c.get("gpg") or shutil.which("gpg") or r"C:\Program Files\Git\usr\bin\gpg.exe"
    return "/" + p[0].lower() + p[2:].replace("\\", "/") if os.name == "nt" and "Git" in exe else p


def _gpg_of(base):
    try:
        return {k: v for k, v in config(base, whole=False).items() if k == "gpg"}
    except (OSError, ValueError, KeyError, SystemExit):           # a machine that only holds a piece has no config
        return {}


def holder(name, base=None):
    """This machine's own key pair, made once; the private half never leaves it. Gives the public half, which anybody may see."""
    if not re.fullmatch("[a-z0-9-]{1,20}", name):
        raise SystemExit("home_backup: a holder's name is small letters, digits and -")
    base = base or BASE
    c, own = _gpg_of(base), os.path.join(base, "holder")
    os.makedirs(os.path.join(own, "gnupg"), mode=0o700, exist_ok=True)
    try:
        def public():
            return gpg(c, "--armor", "--export", base=own, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).communicate()[0]
        out = public()
        if not out:
            p = gpg(c, "--gen-key", base=own, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)      # RSA: see make_key
            err = p.communicate(("%%no-protection\nKey-Type: RSA\nKey-Length: 3072\nSubkey-Type: RSA\nSubkey-Length: 4096\nName-Email: %s@invalid\nExpire-Date: 0\n"
                                 "%%commit\n" % name).encode("ascii"))[1]
            out = public()
            if p.returncode or not out:
                raise SystemExit("home_backup: the holder's key could not be made: " + err.decode("utf-8", "replace").strip()[-200:])
        return out.decode("ascii")
    finally:
        stop_agent(c, own)


def _lock_for(c, public, data, base):
    p = gpg(c, "--no-autostart", "--trust-model", "always", "--armor", "--recipient-file", _path_for(c, public), "--encrypt", base=base,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = p.communicate(data)
    if p.returncode or b"PGP MESSAGE" not in out:
        raise SystemExit("home_backup: nothing could be locked for %s: %s" % (os.path.basename(public), err.decode("utf-8", "replace").strip()[-200:]))
    return out


def _own_piece(c, path, base):
    """A piece that was locked for this machine, opened with this machine's own key."""
    own = os.path.join(base, "holder")
    try:
        with open(path, "rb") as fh:
            return gpg(c, "--decrypt", base=own, stdin=fh, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).communicate()[0].decode("ascii", "replace")
    finally:
        stop_agent(c, own)


def hand_on(path, public, base=None):
    """On a holder: its piece, locked for the machine that restores. The piece itself is never shown and never written."""
    base = base or BASE
    c = _gpg_of(base)
    line = _own_piece(c, path, base)
    if not PIECE.fullmatch(line.strip()):
        raise SystemExit("home_backup: this machine cannot open %s: it is another holder's piece, or damaged" % os.path.basename(path))
    return _lock_for(c, public, line.encode("ascii"), os.path.join(base, "holder")).decode("ascii")


def from_pieces(paths, base=None):
    """The secret, from pieces that were locked for this machine."""
    base = base or BASE
    c = _gpg_of(base)
    try:
        return join([_own_piece(c, x, base) for x in paths]).decode("ascii")
    except ValueError as e:
        raise SystemExit("home_backup: %s; nothing was written" % e) from None


def make_key_in_pieces(holders, say=print, base=None):
    """The pair, locked with a secret that is made here, cut into pieces, and shown to nobody. The pieces are ready before the key counts: a key without them
    could never be opened."""
    base = base or BASE
    c, names, seen = config(base, whole=False), [], set()
    if os.path.exists(os.path.join(base, LOCKED)):
        say("There is a key already (%s). Nothing was changed: copies made with it need it." % os.path.join(base, LOCKED))
        return 1
    os.makedirs(os.path.join(base, "gnupg"), mode=0o700, exist_ok=True)      # gpg reads nothing without its folder
    for x in holders:
        shown_ = gpg(c, "--show-keys", "--with-colons", _path_for(c, x), base=base, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                     stderr=subprocess.DEVNULL).communicate()[0].decode("utf-8", "replace") if os.path.isfile(x) else ""
        prints = [y.split(":")[9] for y in shown_.splitlines() if y.startswith("fpr:")]
        if shown_.count("pub:") != 1 or "sec:" in shown_ or not prints:
            say("%s is not the public half of one holder. Nothing was made." % x)
            return 1
        names.append(os.path.splitext(os.path.basename(x))[0])
        seen.add(prints[0])
    if len(holders) != PIECES or len(seen) != PIECES or len(set(names)) != PIECES:
        say("%d different holders are needed, each with its own key and file name. Nothing was made." % PIECES)
        return 1
    secret = " ".join(secrets.token_hex(8) for _ in range(4))     # 256 bits
    lines = split(secret.encode("ascii"))
    if any(join(some).decode("ascii") != secret for some in itertools.combinations(lines, NEEDED)):
        raise RuntimeError("the pieces do not give the secret back; nothing was made")
    folder = os.path.join(base, "pieces")
    if os.path.exists(folder):
        os.replace(folder, folder + "-before-" + time.strftime("%Y%m%dT%H%M%S"))
    os.makedirs(folder, mode=0o700)
    for x, name, line in zip(holders, names, lines):
        with open(os.path.join(folder, name + ".piece.asc"), "wb") as fh:
            fh.write(_lock_for(c, x, line.encode("ascii"), base))
    said = []
    if make_key(lambda _p: secret, said.append, base):
        say(" ".join(said))
        return 1
    say("Done, and tried: the key opens what it locks, and any %d of the %d pieces in %s open the key. Bring each holder its piece, and keep all of them beside the "
        "copies: each opens on its own machine only. Before the first copy, let three machines open one for a test." % (NEEDED, PIECES, folder))
    return 0


class Opener:
    """The locked key, or each of several that the passphrase opens, in a folder of its own that is gone afterwards."""
    def __init__(self, c, passphrase, base=None, locked=None):
        self.c, self.word, self.locked = c, passphrase, [locked] if isinstance(locked, str) else locked or [os.path.join(base or BASE, LOCKED)]

    def __enter__(self):
        top = "/tmp" if os.name != "nt" else tempfile.gettempdir()
        for keys in {os.path.dirname(x) for x in glob.glob(os.path.join(glob.escape(top), "hb_*", "gnupg", "private-keys-v1.d", "*.key"))}:
            old = os.path.dirname(os.path.dirname(keys))          # of an opening that was killed: the key lies there without its lock
            if time.time() - _time_of(keys) / 1e9 > 86400:
                take_away(self.c, old, old)
            else:
                print("home_backup: the key lies without its lock in %s, from an opening that was cut off or is still going on. If nothing else is being opened now, "
                      "delete that folder." % old)
        self.base = tempfile.mkdtemp(prefix="hb_", dir=top)
        try:
            return self._open()
        except BaseException:                                     # ended in these moments: nobody calls __exit__ then
            self.__exit__()
            raise

    def _open(self):
        os.makedirs(os.path.join(self.base, "gnupg"), mode=0o700)
        self.opened, tried = 0, set()
        for x in self.locked:
            with open(x, "rb") as fh:
                sealed = fh.read()
            clear = b"" if sealed in tried else _feed(self.c, ["--decrypt"], self.word, self.base, sealed)[1]
            tried.add(sealed)
            if clear:
                gpg(self.c, "--import", base=self.base, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).communicate(clear)
                self.opened += 1
        return self

    def __exit__(self, *_a):
        take_away(self.c, self.base, self.base)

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


def pack(c, files, out, base=None, deadline=None, known=None, before=None, gone=(), missed=(), run=0):
    """One part from the front of `files`. known(sha256) is the name of a received file that holds those bytes and does not change in
    this run, or None: such a file is listed under "same" and its bytes stay out. before(name) is [size, time, sha256] as last received, or
    None: a file that still starts with those bytes sends only what follows. Unreadable files are named, and so is what is `gone` or was `missed`.
    `run` is the same in all parts of one run, and "to_come" counts the files that were not in this part or an earlier one: a restore says what was left.
    What was taken comes back as (file, its sha256, how many bytes of it were there already); no sha256 when it was cut while it was read."""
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
                if size > 1e9 * float(c.get("largest_gb", LARGEST)):   # the receiver would refuse it, and everything after it would wait for ever
                    unread.append([root + "/" + rel, "larger than one part, %.1f GB" % (size / 1e9)])
                    continue
                fh = None
                try:
                    (root + "/" + rel).encode("utf-8")
                    fh, size2, was = _content(full, size, mt, tmp)
                    d = digest_of(fh, size2)                      # to its end, before it gets its place: one that cannot be read must not end the run
                except (OSError, UnicodeEncodeError) as e:
                    if fh:
                        fh.close()
                    unread.append([(root + "/" + rel).encode("utf-8", "backslashreplace").decode("utf-8"), type(e).__name__])
                    continue
                f = (root, rel, full) + was
                with fh:
                    if size2 >= c.get("same_from", SAME_FROM):    # out of reach in a copy that GnuPG and tar alone must open: there no file is only a mention
                        twin = d and (here.get(d) or (known(d) if known else None))
                        if twin:
                            same.append([root + "/" + rel, size2, d, twin, was[1]])
                            taken.append((f, d, 0))
                            continue
                    fh.seek(0)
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
                    ti.size, ti.mtime = size2 - start, was[1] / 1e9
                    ti.mode = 0o700 if os.fstat(fh.fileno()).st_mode & 0o100 else 0o600
                    tar.addfile(ti, src)
                    raw += size2 - start
                listed.append([root + "/" + rel, size2, src.h.hexdigest()] + (["short by %d" % src.short] if src.short else []))
                if src.short:
                    unread.append([root + "/" + rel, "cut while it was read"])
                else:
                    here.setdefault(src.h.hexdigest(), root + "/" + rel)
                taken.append((f, None if src.short else src.h.hexdigest(), start))
            m = json.dumps({"made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "files": listed, "same": same, "unread": unread, "gone": list(gone),
                            "missed": list(missed), "run": run, "to_come": len(files) - n}, ensure_ascii=False).encode("utf-8", "backslashreplace")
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
    """True when the receiver answers with the digest of what it stored. The first line says what comes; the rest is the part. `timeout` is how long the other
    end may take nothing, or keep its answer back."""
    cmd = [x.replace("{home}", HOME) for x in c["send"]]
    with tempfile.TemporaryFile() as ans:
        p, gone = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=ans, stderr=subprocess.STDOUT, creationflags=NO_WINDOW), ""
        moved = [time.monotonic(), ""]                            # not time(): a clock that is put right must not look like a line that stands still

        def watch():                                              # a write to a line that takes nothing waits without end, and no time limit reaches it
            while p.poll() is None:
                if time.monotonic() - moved[0] > timeout:
                    moved[1] = "it took nothing for %d seconds" % timeout
                    p.kill()
                try:
                    if os.fstat(ans.fileno()).st_size > 1 << 20:  # an answer is one line. One without end would fill the disk here
                        moved[1] = "it answered without end"
                        p.kill()
                except ValueError:                                # it is over, and its answer was read
                    return
                time.sleep(0.5)
        threading.Thread(target=watch, daemon=True).start()
        try:
            p.stdin.write(("%s %s %d %s\n" % (MAGIC, label, size, digest)).encode("ascii"))
            with open(path, "rb") as fh:
                for b in iter(lambda: fh.read(1 << 20), b""):
                    p.stdin.write(b)
                    moved[0] = time.monotonic()
            p.stdin.close()
            p.wait(timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as e:
            gone = type(e).__name__
            try:
                p.wait(timeout=20 if isinstance(e, OSError) else 0)    # it hung up in the middle: why, may still be on its way
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        ans.seek(0)
        text = ans.read(4000).decode("utf-8", "replace")
    m = re.search(r"^OK (\S+) (\d+) ([0-9a-f]{64})\s*$", text, re.M)
    ok = not gone and p.returncode == 0 and bool(m) and int(m[2]) == size and m[3] == digest
    no = re.search(r"^NO ([ -~]{1,120})", text, re.M)
    return ok, m[1] if ok else ("it said: " + no[1].strip()) if no else moved[1] or gone or "no matching answer (exit %s)" % p.returncode


def note(row, base=None):
    row = dict({"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, **row)
    with open(os.path.join(base or BASE, "runs.jsonl"), "a+b") as fh:
        if fh.seek(0, os.SEEK_END) and (fh.seek(-1, os.SEEK_END), fh.read(1))[1] != b"\n":
            fh.write(b"\n")                                       # a line a power cut left open must not spoil this one too
        fh.write(json.dumps(row, ensure_ascii=False).encode("utf-8", "backslashreplace") + b"\n")


def notes(base=None):
    """The notes of all runs. A line that cannot be read is passed over: it must not stop the runs after it."""
    out = []
    try:
        with open(os.path.join(base or BASE, "runs.jsonl"), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if isinstance(r, dict):
                    out.append(r)
    except FileNotFoundError:
        pass
    return out


def kept_there(base, copy=0):
    """Bytes of the parts the receiver has answered for in this whole copy (its "copy", which every note of a part names), or in all. By the clock
    a part of an older copy, noted in the second the new one began, was counted too. What the receiver's owner moves is not known here."""
    return sum(r.get("bytes", 0) for r in notes(base) if r.get("kind") == "part" and (not copy or r.get("copy") == copy))


def standing(base=None, now=None, names=True):
    """(exit code, one line): when a run last was good, and what it did not take. 1 when the copies are in use and no run was good for STALE_H hours.
    names=False for a report that others can read: counts only."""
    base = base or BASE
    runs, locked = [r for r in notes(base) if r.get("kind") == "run"], os.path.join(base, LOCKED)
    if not runs and not os.path.exists(locked):
        try:                                                      # a key was named, and its locked half never came here: that is no copy either, and is said
            locked = os.path.join(base, "config.json" if config(base, whole=False).get("recipient") else LOCKED)
        except (OSError, ValueError, SystemExit):
            pass
        if not os.path.exists(locked):
            return 0, "home backup: not in use on this machine"
    good, last = [r for r in runs if r.get("ok")], runs[-1] if runs else {}
    first = (good[-1:] or runs[:1]) if good or not os.path.exists(locked) else []
    began = calendar.timegm(time.strptime(first[0]["t"], "%Y-%m-%dT%H:%M:%SZ")) if first else os.path.getmtime(locked)
    line = "last good run %s, %d file(s) waiting" % (good[-1]["t"] if good else "never", last.get("waiting", 0))
    if runs and not last.get("ok"):
        line += "; the newest run " + ("ended on its time limit" if last.get("why") == "time is up" else "failed" + (": %s" % last.get("why") if names else ""))
    for k, what in (("unread", "not taken"), ("missed", "not looked at")):
        if last.get(k):
            line += "; %d %s" % (last[k], what) + (": " + ", ".join("%s (%s)" % tuple(x) for x in last.get(k + "_names", [])[:3]) if names else "")
    if last.get("not_listed"):
        line += "; %d folder(s) at home in neither list" % len(last["not_listed"]) + (": " + ", ".join(last["not_listed"][:5]) if names else "")
    if last.get("filling"):
        line += "; the receiver is filling up, %.0f GB" % (last["there"] / 1e9)
    late = (time.time() if now is None else now) - began > STALE_H * 3600
    return int(late), "home backup %s" % ("FAIL: " if late else "ok: ") + line


def run(minutes=None, say=print, base=None, fresh=False):
    """One run, and a note of it whatever happens: without one, `status` would go on showing the last that was good."""
    try:
        return _run(minutes, say, base or BASE, fresh)
    except Exception as e:                                        # noqa: BLE001
        note({"kind": "run", "ok": False, "why": "%s: %s" % (type(e).__name__, " ".join(str(e).split())[:160])}, base)
        raise


def _run(minutes, say, base, fresh):
    c, key = config(base), b""
    if os.path.exists(os.path.join(base, LOCKED)):
        with open(os.path.join(base, LOCKED), "rb") as fh:
            key = fh.read()
    keyed = hashlib.sha256(key).hexdigest()
    st = load_state(base)
    if key and st.get("key_sha") not in (None, keyed):
        say("home backup: the key was made anew. Its passphrase opens no older part, so a new whole copy begins.")
        fresh = True
    if fresh:                                                     # set aside: the next parts are a whole copy that needs none of the older ones
        for x in ("state.json", "state.json.before"):
            if os.path.exists(os.path.join(base, x)):
                os.replace(os.path.join(base, x), os.path.join(base, "state-until-%s%s" % (time.strftime("%Y%m%dT%H%M%S"), x[5:])))
        was, form = st.get("stamp"), "%Y%m%dT%H%M%S"             # its parts have to come after all that lie there
        st = new_state(set(st["files"]) | set(st["maybe"]))
        st["stamp"] = time.strftime(form, time.gmtime(calendar.timegm(time.strptime(was, form)) + 1)) if was else ""
    if st["maybe"]:
        save(st, base, "state.json")
    deadline, began, seen = time.time() + 60 * float(minutes) if minutes else None, time.time_ns(), {}
    todo = waiting(c, st, seen)
    total = len(todo)
    say("home backup: %d file(s) to copy, %.2f GB before packing" % (total, sum(f[3] for f in todo) / 1e9))
    stage = os.path.join(base, "stage")
    os.makedirs(stage, exist_ok=True)
    done = sent = 0
    gone, maybe = seen["gone"], set(st["maybe"])
    changing = {f[0] + "/" + f[1] for f in todo} | set(gone) | maybe      # a twin must still hold the bytes when its part is opened

    def known(d):
        name = st["have"].get(d)
        return name if name and name not in changing and (st["files"].get(name) or [0, 0, None])[2] == d else None
    why, unread_all = "", []
    if not key and not st.get("key_kept"):
        why = "the locked key (%s) is not here and was never received, and nobody could open the copies without it" % LOCKED
    elif key and not (st.get("key_kept") and 0 <= time.time() - st.get("key_time", 0) < KEY_AGAIN):      # before all else, for the same reason
        ok, what = send(c, os.path.join(base, LOCKED), "LOCKED-KEY", keyed, len(key))
        if ok:
            st["key_kept"], st["key_sha"], st["key_time"] = what, keyed, int(time.time())
            save(st, base, "state.json")
        else:
            why = "the locked key was not received: " + what
    while (todo or gone) and not why and not (deadline and time.time() > deadline):
        if shutil.disk_usage(stage).free < KEEP_FREE:
            why = "less than %.0f GB is free here" % (KEEP_FREE / 1e9)
            break
        part = os.path.join(stage, "part.gpg")
        digest, size, taken, n, unread, raw, twins = pack(c, todo, part, base, deadline, known, st["files"].get, gone, seen["missed"], began)
        unread_all += unread
        if taken or gone or unread:                               # also when it has nothing but names: a restore could not say them otherwise
            st["stamp"] = max(st.get("stamp", ""), time.strftime("%Y%m%dT%H%M%S", time.gmtime()))      # it orders the parts: never back, when the clock is
            label = st["stamp"] + "-%05d" % (st["parts"] + 1)
            save([st["copy"], st["parts"] + 1, dict([(f[0] + "/" + f[1], start) for f, _d, start in taken] + [(x, 0) for x in gone]), st["stamp"]],
                 stage, "names.json")                             # before it goes: see load_state
            ok, what = send(c, part, label, digest, size)
            if not ok:
                why = "the part was not received: " + what
                break
            for (root, rel, _full, fsize, mt), d, _start in taken:
                name = root + "/" + rel
                if not d:                                         # cut while it was read. What lies there is no copy: it goes again, and whole
                    st["files"].pop(name, None)
                    maybe.add(name)
                    continue
                st["files"][name], st["have"][d] = [fsize, mt, d], name
                changing.discard(name)                            # it went, and it goes only once a run
                maybe.discard(name)
            for name in gone:
                st["files"].pop(name, None)                       # should it come back, it goes whole
                maybe.discard(name)
            gone, st["maybe"] = [], sorted(maybe)
            st["parts"] += 1
            save(st, base, "state.json")
            whole = sum(1 for _f, d, _start in taken if d)
            note({"kind": "part", "copy": st["copy"], "label": label, "stored_as": what, "sha256": digest, "bytes": size, "raw": raw, "files": whole, "same": twins}, base)
            done, sent = done + whole, sent + size
            say("  part %d received: %d files (%d of them listed, their bytes were there), %.0f MB packed from %.0f MB" % (st["parts"], whole, twins, size / 1e6, raw / 1e6))
        todo = todo[n:]
    left = len(todo)
    why = why or ("time is up" if left or gone else "")
    if not why and max(len(unread_all), len(seen["missed"])) > NAMED:
        why = "%d file(s) could not be read and %d place(s) could not be looked at, more than the note can name" % (len(unread_all), len(seen["missed"]))
    there, most = kept_there(base, st["copy"]), float(c.get("receiver_limit_gb", 45)) * 1e9
    if there > 0.75 * most:
        say("WARNING: the copies fill %.0f of %.0f GB at the receiver. A new whole copy has to begin before it is full, and it will not fit beside this one: move "
            "all parts into another folder there first, then run --fresh. A restore needs every one of them until the new copy is complete."
            % (there / 1e9, most / 1e9))
    note({"kind": "run", "there": there, "filling": there > 0.75 * most, "ok": not why, "why": why, "files": done, "bytes": sent, "waiting": left, "unread": len(unread_all),
          "unread_names": unread_all[:NAMED], "missed": len(seen["missed"]), "missed_names": seen["missed"][:NAMED], "left_out": seen["left_out"],
          "gone": len(seen["gone"]), "not_listed": not_listed(c)[:40]}, base)
    say("home backup: %d of %d file(s) received, %.0f MB sent, %d waiting, %d could not be read%s%s%s"
        % (done, total, sent / 1e6, left, len(unread_all), ", %d folder(s) or file(s) not looked at" % len(seen["missed"]) if seen["missed"] else "",
           ", %d deleted here since" % len(seen["gone"]) if seen["gone"] else "",
           (" -- " + why) if why else ""))
    return 0 if not why else 1


def _missing(folder):
    """{name: why} of what the receiver's own list, SHA256SUMS, tells of its folder: it names every part before the part gets its name there. Looked at from
    the newest whole copy on, as older parts may have been cleared away. Of a part that came twice, because its answer was lost, the later one counts."""
    def parts(names):
        return sorted((x for x in names if x.endswith(".gpg") and "LOCKED-KEY" not in x), key=_in_order)
    try:
        with open(os.path.join(folder, "SHA256SUMS"), encoding="ascii", errors="replace") as fh:
            named = re.findall(r"(?m)^[0-9a-f]{64}  ([\w.-]+)$", fh.read(1 << 24))
    except OSError:
        return {}                                                 # from before there was a list, or only the parts were brought here
    if not named:
        return {"SHA256SUMS": "is there and names no part: it is damaged"}
    named, have = parts(named), parts(os.listdir(folder))
    now = named[max((i for i, x in enumerate(named) if "-00001_" in x), default=0):]
    last = {_in_order(x)[0][-5:]: x for x in now}
    out = {x: "was stored here once and is not here any more, and neither is what was only in it" for x in last.values() if x not in have}
    out.update((x, "lies here and is not in SHA256SUMS: it belongs to another folder") for x in have if named and x not in named and _in_order(x) > _in_order(named[0]))
    return out


def restore(parts, out, passphrase, say=print, base=None, locked=None):
    """Open parts into an empty folder and check every file against the part's own list. Later parts win, as they are newer. A file that cannot be written is
    named, and the rest goes on."""
    try:
        c = config(base, whole=False)
    except FileNotFoundError:
        c = {}                                                    # another machine: the parts and the passphrase are enough
    if os.path.isdir(out) and os.listdir(out):
        raise SystemExit("home_backup: %s is not empty; nothing was written" % out)
    for x in list(parts) + ([locked] if locked else []):
        if not os.path.exists(x):
            raise SystemExit("home_backup: %s is not there; nothing was written" % x)
    lost = {n: why for x in parts if os.path.isdir(x) for n, why in _missing(x).items()}
    parts = [y for x in parts for y in ([os.path.join(x, n) for n in os.listdir(x) if n.endswith(".gpg")] if os.path.isdir(x) else [x])]
    here = os.path.join(base or BASE, LOCKED)                     # of the PC that made it; if that is gone, its key came with the copies
    keys = [locked] if locked else [x for x in parts if "LOCKED-KEY" in os.path.basename(x)] + ([here] if os.path.exists(here) else [])
    parts = sorted((x for x in parts if "LOCKED-KEY" not in os.path.basename(x) and os.path.basename(x) != "SHA256SUMS"), key=_in_order)
    if not keys or not parts:
        raise SystemExit("home_backup: %s; nothing was written" % ("no part is among these files" if keys else
                         "the locked key is not among these files (its name has LOCKED-KEY in it) and not on this machine. Name it with --key FILE"))
    if not (c.get("gpg") or shutil.which("gpg") or os.path.exists(r"C:\Program Files\Git\usr\bin\gpg.exe")):
        raise SystemExit("home_backup: no GnuPG was found here. Git for Windows brings one, in its folder usr/bin; on Linux it is the package gnupg. If you have it, "
                         "put its folder on the PATH")
    os.makedirs(out, mode=0o777 if os.name == "nt" else 0o700, exist_ok=True)
    top, whole, bad, never, aside = _long(out), set(), lost, {}, 0

    def path(name, under=()):
        """The place for a file of that name. Only plain files are written and the folder was empty, so no link can lead out of it."""
        bits = [x for x in re.sub("^([A-Za-z]):/", r"\1/", name).split("/") if x not in ("", ".")]      # C:/x, a folder that was listed by its whole path, is C/x
        if not bits or ".." in bits or os.name == "nt" and any(x in '\\:*?"<>|' or x < " " for x in "".join(bits)):
            raise OSError("not a place inside the folder, or not a name for this system")
        return os.path.join(top, *under, *bits)

    def own(p, mode):
        """To be read by its owner only, and a program if it was one. A disk that knows no modes takes the file all the same."""
        try:
            os.chmod(p, 0o700 if mode & 0o100 else 0o600)
        except OSError:
            pass

    def set_aside(p, name):
        """Into GONE. What was once a file and once a folder cannot lie there twice under one name: then into a second one."""
        for n in range(1, 10):
            dst = path(name, [GONE + (" %d" % n if n > 1 else "")])
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                return os.replace(p, dst)
            except OSError as e:
                why = e
        raise why

    def place(name):
        """The same, free to write. A file where a folder is needed now, or a folder where a file is, was gone before this one came."""
        p, ups = path(name), name.split("/")
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
        except OSError:
            up = next((x for x in ("/".join(ups[:n]) for n in range(1, len(ups))) if x and os.path.isfile(path(x))), None)
            if not up:
                raise
            set_aside(path(up), up)
            os.makedirs(os.path.dirname(p), exist_ok=True)
        if os.path.isdir(p):
            set_aside(p, name)
        return p

    with Opener(c, passphrase, base, keys) as key:
        if not key.opened:
            say("restore: that passphrase does not open the key; nothing was written")
            return 1
        last, run, missed, to_come = 0, None, [], 0
        for part in parts:
            file = os.path.basename(part)
            number = int((re.search(r"-(\d{5})(?!\d)", file) or [0, 0])[1])
            if number > last + 1 or 1 < number < last:            # up by one, or the same again after a lost answer; a new whole copy (--fresh) begins at 1
                first = last + 1 if number > last else 1
                bad["part %d%s" % (first, " to %d" % (number - 1) if number > first + 1 else "")] = "not here, and neither is what was only in it"
            last = number or last
            p = key.start(part)
            seen, listed, same, gone, doing = {}, None, [], [], None
            try:
                with tarfile.open(fileobj=p.stdout, mode="r|gz") as tar:
                    for ti in tar:
                        fh = tar.extractfile(ti)
                        if ti.name == "HOME_BACKUP_MANIFEST.json":
                            m = json.loads(fh.read().decode("utf-8"))
                            listed, same, gone, missed = m["files"], m.get("same") or [], m.get("gone") or [], m.get("missed") or []
                            if m.get("run") != run:               # what an older run could not take, this one tried again, or it is not there any more
                                never.clear()
                            run, to_come = m.get("run"), m.get("to_come") or 0
                            never.update((x[0], x[1]) for x in m.get("unread") or [])
                            continue
                        doing = ti.name
                        bad.pop(ti.name, None)                    # of an older version of it
                        try:
                            if not ti.isfile():
                                raise OSError("not a plain file")
                            dst = place(ti.name)
                            h, start = hashlib.sha256(), int(ti.pax_headers.get("HB.from", 0))
                            if start:
                                if not os.path.isfile(dst) or os.path.getsize(dst) < start:
                                    raise OSError("the part with its first %d bytes is missing" % start)
                                with open(dst, "rb") as fh0:
                                    for b in iter(lambda: fh0.read(min(1 << 20, start - fh0.tell())), b""):
                                        h.update(b)
                            with open(dst, "r+b" if start else "wb") as w:
                                w.seek(start)
                                for b in iter(lambda: fh.read(1 << 20), b""):
                                    h.update(b)
                                    w.write(b)
                                w.truncate()                      # a part that got no answer may have brought a longer one
                            os.utime(dst, (ti.mtime, ti.mtime))
                            own(dst, ti.mode)
                            seen[ti.name] = [start + ti.size, h.hexdigest()]
                        except (OSError, ValueError, OverflowError) as e:
                            bad[ti.name] = "%s: %s" % (type(e).__name__, str(e)[:100])
                        doing = None
            except (tarfile.TarError, OSError, EOFError, ValueError, LookupError, TypeError, AttributeError) as e:
                bad[file] = "%s: %s" % (type(e).__name__, str(e)[:100])
                if doing:
                    whole.discard(doing)
                    bad[doing] = "the part breaks off in the middle of it"
            p.stdout.close()
            code = p.wait()
            if listed is None:
                bad[file] = ("its list is missing: the part is cut short or damaged" if seen or doing else
                             "nothing in it can be opened: it is damaged, or locked with a key that this passphrase does not open")
                continue
            if code:
                bad[file] = "gpg did not open it whole"
            for name, size, digest, *cut in listed:
                if seen.get(name) == [size, digest] and not cut:
                    whole.add(name)
                    never.pop(name, None)
                else:
                    whole.discard(name)
                    bad.setdefault(name, "it was cut while it was copied, " + cut[0] if cut else "differs from the list")
            for name, size, digest, twin, *mtime in same:         # the version of pull request 284 wrote no time
                bad.pop(name, None)
                try:
                    src, dst = path(twin), place(name)
                    with open(src, "rb") as fh:
                        if os.path.getsize(src) != size or digest_of(fh, size) != digest:
                            raise OSError("its twin holds something else")
                    shutil.copyfile(src, dst)
                    if mtime:
                        os.utime(dst, ns=(mtime[0], mtime[0]))
                    own(dst, os.stat(src).st_mode)
                    whole.add(name)
                    never.pop(name, None)
                except (OSError, ValueError, OverflowError) as e:
                    whole.discard(name)
                    bad[name] = "its bytes are those of %s: %s" % (twin, str(e)[:80])
            now = {x.lower(): x for x in list(seen) + [x[0] for x in same]}
            for name in gone:
                whole.discard(name)
                bad.pop(name, None)
                never.pop(name, None)
                try:
                    src, new = path(name), now.get(name.lower())
                    if not os.path.isfile(src):
                        continue
                    if new and os.path.samefile(src, path(new)):  # only its case changed, and this disk holds both names as one
                        os.replace(src, path(new))
                        continue
                    set_aside(src, name)
                    aside += 1
                except (OSError, ValueError) as e:
                    bad[name] = "it was deleted before the last copy, and is still in its place: %s" % str(e)[:80]
    lower = {}
    for name in sorted(whole):
        other = lower.setdefault(name.lower(), name)
        if other != name and os.path.samefile(path(other), path(name)):
            bad[other] = "this disk holds it and %s as one file" % name
    for d, dirs, files in os.walk(top):
        if "HEAD" in files and "objects" in dirs and "refs" not in dirs:
            try:
                os.mkdir(os.path.join(d, "refs"))                 # empty when git has packed its branches, so not copied; without it git knows no repository there
            except OSError as e:
                bad[d[len(top) + 1:].replace(os.sep, "/") + "/refs"] = "a folder that git needs could not be made: %s" % type(e).__name__
    say("restore: %d part(s), the newest is %s" % (len(parts), os.path.basename(parts[-1])))
    never.update((x[0], x[1]) for x in missed)
    if never:
        say("restore: %d file(s) or folder(s) could not be copied when they were last tried, so what is here of them is older or missing: %s"
            % (len(never), ", ".join("%s (%s)" % x for x in never.items())))
    if to_come:
        say("restore: %d file(s) were still to come when the newest part was made, so what is here of them is older or missing" % to_come)
    say("restore: %d file(s) whole, %d problem(s)%s" % (len(whole), len(bad), '; %d that were deleted before the last copy are in "%s"' % (aside, GONE) if aside else ""))
    for x in bad.items():
        say("  %s -- %s" % x)
    return 0 if whole and not bad else 1


def shown(text):
    """Without the signs that a terminal obeys: a name in a list that somebody changed could clear the screen and write "0 problem(s)" on it."""
    return "".join(x if x.isprintable() or x == "\n" else "?" for x in text)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")         # a name that this console cannot show must not end what it reports on
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("holder", "key", "piece", "plan", "run", "restore", "status"))
    ap.add_argument("parts", nargs="*")
    ap.add_argument("--minutes", type=float)
    ap.add_argument("--fresh", action="store_true", help="begin a new whole copy, which needs none of the older parts")
    ap.add_argument("--out", help="restore: a new or empty folder that the files are written into")
    ap.add_argument("--key", help="the locked key file, when it is not in its usual place")
    ap.add_argument("--holders", nargs="+", help="key: the public halves of the machines that get a piece")
    ap.add_argument("--to", help="piece: the public half of the machine that restores")
    ap.add_argument("--pieces", nargs="+", help="restore: pieces that were locked for this machine")
    a = ap.parse_args(argv)

    def ended(*_a):
        for x in ENDS:                                            # once is enough: a window that is closed says it twice, the shell in it and then the terminal
            signal.signal(x, signal.SIG_IGN)
        raise SystemExit("home_backup: broken off")
    if a.what in ("restore", "key"):                              # the key without its lock goes first (see Opener)
        for x in ENDS:
            signal.signal(x, ended)
    if a.what == "restore":
        if not a.parts or not a.out:
            ap.error("restore needs the parts and --out DIR")
        return restore(a.parts, a.out, from_pieces(a.pieces) if a.pieces else getpass.getpass("The passphrase of the copies: "), say=lambda text: print(shown(text)), locked=a.key)
    if a.what == "key":
        return make_key_in_pieces(a.holders) if a.holders else make_key(getpass.getpass)
    if a.what == "holder":
        if len(a.parts) != 1:
            ap.error("holder needs one name for this machine")
        print(holder(a.parts[0]))
        return 0
    if a.what == "piece":
        if len(a.parts) != 1 or not a.to:
            ap.error("piece needs this machine's piece and --to PUBLIC-HALF")
        print(hand_on(a.parts[0], a.to))
        return 0
    if a.what == "status":
        code, line = standing()
        print(line)
        return code
    if a.what == "plan":
        c, st, seen = config(whole=False), load_state(), {}
        by = {}
        for root, _rel, _full, size, _mt in waiting(c, st, seen):
            n, b = by.get(root, (0, 0))
            by[root] = (n + 1, b + size)
        for r in c["roots"]:
            n, b = by.get(r["path"], (0, 0))
            print("%9.1f MB %7d files  %s" % (b / 1e6, n, r["path"]))
        print("%9.1f MB %7d files  in all, before packing" % (sum(b for _n, b in by.values()) / 1e6, sum(n for n, _b in by.values())))
        print("left out: %s" % json.dumps(seen["left_out"]))
        for x in seen["missed"]:
            print("not looked at: %s (%s)" % tuple(x))
        print("folders at home in neither list: %s" % (", ".join(not_listed(c)) or "none"))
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

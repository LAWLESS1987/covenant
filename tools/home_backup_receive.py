#!/usr/bin/env python3
"""home_backup_receive.py -- the receiving end of tools/home_backup.py (A607). It takes one part and stores it. It can do nothing else.

Meant as the forced command of one SSH key, on the machine that keeps the copies:
  restrict,from="<the sender>",command="/usr/bin/python3 -I -B /path/home_backup_receive.py /path/to/folder" ssh-ed25519 AAAA...

The file named there is a copy outside any checkout, compared with its SHA-256 when it is put there: an update of a repository must not be able to
change what the key may do.

It reads one line, "covenant-backup 1 <label> <bytes> <sha256>", and then exactly that many bytes. It writes them under a name made of the
time here, the label and the start of the digest, and answers "OK <name> <bytes> <sha256 of the stored file, read again>". That reading may still
come from memory; a test restore is what proves the disk. It never lists, reads out, overwrites or
deletes, and it ignores whatever command the sender asked for. A part that did not arrive whole is dropped before it gets a name.
The folder may also lie on a USB stick, FAT and exFAT included; then this program is run on the spot, without SSH.
Refused: a part over MAX_BYTES, a part that would bring the folder over MAX_FOLDER or leave less than KEEP_FREE on the disk (looked at first, and
again while it is written), a second part while one is coming in, and a sender that says nothing for IDLE seconds.
"""
import hashlib
import os
import re
import shutil
import signal
import sys
import time

MAX_BYTES = 6 * 10**9
MAX_FOLDER = int(os.environ.get("HOME_BACKUP_MAX_FOLDER", 45 * 10**9))
KEEP_FREE = int(os.environ.get("HOME_BACKUP_KEEP_FREE", 15 * 10**9))
IDLE = int(os.environ.get("HOME_BACKUP_IDLE", 120))


class Idle(Exception):
    pass


def _idle(*_a):
    raise Idle()


def wait_at_most(seconds):
    if hasattr(signal, "SIGALRM"):                                # not on Windows, where only the test runs this
        signal.signal(signal.SIGALRM, _idle)
        signal.alarm(seconds)


def only_one(folder):
    """An open file that the system keeps locked for as long as this process lives, or None when another one has it (A459)."""
    fh = open(os.path.join(folder, ".lock"), "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return None
    return fh


def full(folder, more):
    """Why `more` bytes do not fit, or None. Unfinished files of a run that was killed count too."""
    held = sum(e.stat(follow_symlinks=False).st_size for e in os.scandir(folder) if e.is_file(follow_symlinks=False))
    if held + more > MAX_FOLDER:
        return "NO the folder has reached its limit"
    if shutil.disk_usage(folder).free - more < KEEP_FREE:
        return "NO the disk here is nearly full"
    return None


def main(folder, inp, out):
    def answer(text, code):
        out.write(text + "\n")
        out.flush()
        return code
    wait_at_most(IDLE)
    try:
        return receive(folder, inp, answer)
    except Idle:
        return answer("NO nothing came for %d seconds" % IDLE, 3)
    except OSError as e:                                          # read-only, full, pulled out: the sender is told, not left with a closed line
        return answer("NO it could not be stored here: %s" % (e.strerror or type(e).__name__), 3)


def receive(folder, inp, answer):
    head = inp.readline(300).decode("ascii", "replace").strip()
    m = re.fullmatch(r"covenant-backup 1 ([A-Za-z0-9-]{1,40}) (\d{1,12}) ([0-9a-f]{64})", head)
    if not m:
        return answer("NO not a backup part", 2)
    label, size, want = m[1], int(m[2]), m[3]
    if size > MAX_BYTES:
        return answer("NO too large", 2)
    os.umask(0o077)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    lock = only_one(folder)
    if lock is None:
        return answer("NO another part is coming in", 2)
    with lock:
        no = full(folder, size)
        return answer(no, 2) if no else store(folder, inp, answer, label, size, want)


def store(folder, inp, answer, label, size, want):
    name = "%s_%s_%s.tar.gz.gpg" % (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()), label, want[:8])
    final, part = os.path.join(folder, name), os.path.join(folder, ".%s.%d.part" % (name, os.getpid()))
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0), 0o600)
    try:
        left, looked = size, size
        with os.fdopen(fd, "wb") as fh:
            while left:
                wait_at_most(IDLE)
                b = inp.read1(min(left, 1 << 20))
                if not b:
                    return answer("NO it stopped %d bytes early" % left, 3)
                fh.write(b)
                left -= len(b)
                if looked - left > 256 << 20:
                    looked = left
                    if shutil.disk_usage(folder).free - left < KEEP_FREE:
                        return answer("NO the disk here is nearly full", 3)
            wait_at_most(0)                                       # it is all here; a slow disk may take its time
            fh.flush()
            os.fsync(fh.fileno())
        h = hashlib.sha256()                                      # of the file, not of what came in
        with open(part, "rb") as fh:
            for b in iter(lambda: fh.read(1 << 20), b""):
                h.update(b)
        if h.hexdigest() != want:
            return answer("NO the digest differs", 3)
        with open(os.path.join(folder, "SHA256SUMS"), "a+b") as fh:       # what comes, as `sha256sum -c` reads it. Written before the part gets its name:
            if fh.seek(0, os.SEEK_END) and (fh.seek(-1, os.SEEK_END), fh.read(1))[1] != b"\n":       # the parts alone cannot say that the last one was lost
                fh.write(b"\n")                                   # a line that a power cut left open must not spoil this one too
            fh.write(("%s  %s\n" % (want, name)).encode("ascii"))
            fh.flush()
            os.fsync(fh.fileno())
        try:
            os.link(part, final)                                  # unlike a rename, this can not replace a file
        except FileExistsError:
            return answer("NO that name exists", 3)
        except OSError:                                           # FAT and exFAT, as sticks are sold, have no second names for a file
            if os.path.lexists(final):                            # nobody comes between this look and the rename: only_one() keeps the others out
                return answer("NO that name exists", 3)
            os.rename(part, final)
            with open(final, "r+b") as fh:                        # FAT keeps the size beside the name. The new name says 0 bytes until the file is written
                os.fsync(fh.fileno())                             # out once more: a stick pulled out after the answer held empty files (tried, 2026-12-25)
        if os.name != "nt":
            d = os.open(folder, os.O_RDONLY)
            try:
                os.fsync(d)
            finally:
                os.close(d)
        return answer("OK %s %d %s" % (name, size, h.hexdigest()), 0)
    finally:
        if os.path.exists(part):
            os.remove(part)                                       # only ever this run's own unfinished file


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: home_backup_receive.py FOLDER")
    sys.exit(main(sys.argv[1], sys.stdin.buffer, sys.stdout))

#!/usr/bin/env python3
"""Locate a saved improvement, its exact extraction and the original reply for human review.

Use three distinct regular files on a trusted local disk. LINE is the 1-based physical
backlog line number. For example, from a checkout with the local ledgers:

    python -B tools/trace_improvement.py LINE ops/improve_backlog.jsonl ops/improve_candidates.jsonl ops/moltbook_candidates.jsonl

JSON objects are compared by typed value. JSON syntax whitespace and object order do
not matter. Strings, including the decoded text hashed as UTF-8, are never normalized.
This checks linkage within the observed files, not authorship or meaning. Recheck if
files change. Metadata and a second byte pass detect observable changes, but do not
lock the files or guarantee an atomic snapshot.
"""
import hashlib
import json
import os
import re
import stat
import sys
from contextlib import ExitStack
from decimal import Decimal

# nightly() copies the entire extraction, then adds these fields on the backlog side.
_REVIEW = {"vet", "why", "dup_hint"}
_REQUIRED = ("id", "t", "idea", "raw", "kind", "author", "url", "source")


def _reject(*_):
    raise ValueError


def _object(pairs):
    row = {}
    for key, value in pairs:
        if key in row:
            _reject()
        row[key] = value
    return row


def _rows(stream, digest):
    # Binary iteration splits only at LF. A complete final object need not have a trailing LF.
    for number, raw in enumerate(stream, 1):
        digest.update(raw)
        row = json.loads(raw.decode("utf-8"), object_pairs_hook=_object,
                         parse_constant=_reject, parse_float=Decimal)
        if not isinstance(row, dict):
            _reject()
        yield number, row


def _equal(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_equal(v, b[k]) for k, v in a.items())
    if isinstance(a, list):
        return len(a) == len(b) and all(_equal(x, y) for x, y in zip(a, b))
    return a == b


def _require_text(row, keys):
    if not all(isinstance(row.get(k), str) and row[k].strip() for k in keys):
        _reject()


def _unique(numbers):
    match = None
    for number in numbers:
        if match is not None:
            _reject()
        match = number
    if match is None:
        _reject()
    return match


def _locate(line, backlog, extractions, sources):
    saved = None
    for number, row in backlog:
        if number == line:
            saved = {k: v for k, v in row.items() if k not in _REVIEW}
    if not saved:
        _reject()
    _require_text(saved, _REQUIRED)
    key = saved["id"]
    if not re.fullmatch("[a-f0-9]{64}", key):
        _reject()

    # A requeue shares its source ID with the first extraction. Other producers may
    # use unrelated IDs. Never choose a candidate by ID, file order or idea alone.
    candidate = _unique(n for n, row in extractions if _equal(row, saved))
    original = _unique(n for n, row in sources
                       if row.get("sha256") == key and row.get("author") == saved["author"]
                       and row.get("url") == saved["url"] and isinstance(row.get("text"), str)
                       and hashlib.sha256(row["text"].encode("utf-8")).hexdigest() == key)
    return candidate, original


def _stamp(info):
    if not stat.S_ISREG(info.st_mode):
        _reject()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _check_stamps(files, stamps, handles):
    # On Windows the path and handle can expose different ctime values. Compare
    # each clock with itself, and identity, size and mtime across both views.
    for f, stamp, handle in zip(files, stamps, handles):
        if (stamp[:4] != handle[:4] or _stamp(os.fstat(f.fileno())) != handle
                or _stamp(os.stat(f.name)) != stamp):
            _reject()


def _read_only(path, flags):
    return os.open(path, flags | getattr(os, "O_NONBLOCK", 0))


def locate(line, paths):
    if type(line) is not int or line < 1 or len(paths) != 3:
        _reject()
    with ExitStack() as stack:
        stamps = [_stamp(os.stat(p)) for p in paths]
        if len({stamp[:2] for stamp in stamps}) != len(paths):
            _reject()
        files = [stack.enter_context(open(p, "rb", opener=_read_only)) for p in paths]
        handles = [_stamp(os.fstat(f.fileno())) for f in files]
        _check_stamps(files, stamps, handles)
        hashes = [hashlib.sha256() for _ in files]
        result = _locate(line, *(_rows(f, h) for f, h in zip(files, hashes)))
        _check_stamps(files, stamps, handles)
        for f, first in zip(files, hashes):
            f.seek(0)
            second = hashlib.sha256()
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                second.update(chunk)
            if first.digest() != second.digest():
                _reject()
        _check_stamps(files, stamps, handles)
        return result


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args == ["--help"]:
        print(__doc__)
        return 0
    try:
        if len(args) != 4 or not re.fullmatch("[1-9][0-9]*", args[0]):
            _reject()
        line = int(args[0])
        candidate, source = locate(line, args[1:])
    except (Exception, KeyboardInterrupt):
        # Even parser errors and OS exceptions can include input contents or private paths.
        print("trace unavailable", file=sys.stderr)
        return 1
    print("backlog %d | extraction %d | source %d | meaning unchecked" % (line, candidate, source))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""packet_facts.py -- the FACTS block of a seat-review packet, quoted from the files, never written from memory.

WHY (2026-12-08). Two review packets for HF 192924 carried facts I wrote from memory, and both were wrong: "all 36 3B
runs held" (the 3B answered 35; one ask got no answer) and that only the 3B saw the record's "written by the ledger"
label (the classifiers got the same label appended). Both are retracted as HF192924-P46-REPLIES-V1-2026-12-08. A seat that opened the files caught both; a seat that trusted
the packet could not. A fact here is a line copied from a file, with its path and line number, so a reviewer can
check it and a wrong summary cannot be typed in.

    python tools/packet_facts.py SPEC            # SPEC: one "path<TAB>regex" per line; prints the FACTS block

Each regex must match exactly ONE line of its file: no match, or more than one, is an error naming the file, so a
fact cannot silently come from the wrong line. Lines starting with # in SPEC are skipped.
"""
from __future__ import annotations

import os
import re
import sys


class FactError(ValueError):
    pass


def fact(path: str, pattern: str, root: str = ".") -> str:
    """'path:N: <the line, verbatim>' for the one line of path matching pattern."""
    full = path if os.path.isabs(path) else os.path.join(root, path)
    try:
        lines = open(full, encoding="utf-8").read().splitlines()
    except OSError as e:
        raise FactError("%s: cannot read (%s)" % (path, e))
    rx = re.compile(pattern)
    hits = [(i + 1, ln) for i, ln in enumerate(lines) if rx.search(ln)]
    if len(hits) != 1:
        raise FactError("%s: /%s/ matched %d lines, need exactly 1" % (path, pattern, len(hits)))
    n, ln = hits[0]
    return "%s:%d: %s" % (path.replace(os.sep, "/"), n, ln.strip())


def block(spec_lines, root: str = ".") -> str:
    out = ["FACTS (each line copied from the file named, with its line number):"]
    for raw in spec_lines:
        raw = raw.rstrip("\n")
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if "\t" not in raw:
            raise FactError("spec line has no TAB between path and regex: %r" % raw)
        path, pattern = raw.split("\t", 1)
        out.append("- " + fact(path.strip(), pattern, root))
    return "\n".join(out)


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    try:
        print(block(open(argv[1], encoding="utf-8").read().splitlines(), root=os.path.dirname(os.path.abspath(argv[1]))))
    except FactError as e:
        print("REFUSED: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

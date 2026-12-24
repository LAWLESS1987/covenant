#!/usr/bin/env python3
"""tools/measure_a588_a589.py -- the counts behind A588 and A589, from the records on this machine. Reads only; asks no
model, fetches nothing, prints numbers and never a word of anyone's memory. Seconds, not minutes.

    python tools/measure_a588_a589.py [--root PATH]     # PATH: the folder whose ops/ and private/ to read (default: this one)

A588  unit: one recorded OpenAlex read (ops/web_reads.jsonl). "cut" = the answer reached the web door's byte limit.
A589  unit: one past ask of a partner, its prompt rebuilt from only what it had said before that ask, with the setting
      off and on, by the real build_system, video recall off. What it cannot see: whether the answer would be better.
"""
import argparse
import collections
import json
import os
import shutil
import sys
import tempfile
import urllib.parse

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import covenant_partners as P  # noqa: E402
import covenant_web as W  # noqa: E402


def rows(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]
    except OSError:
        return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=HERE)
    ap.add_argument("--context", type=int, default=P.CONTEXT_CHARS, help="the window in characters the partners run with")
    a = ap.parse_args()
    P.CONTEXT_CHARS = a.context
    import covenant_feed as F
    lines = {t[3]: t[0] for t in F.TOPICS if t[2] == "papers"}
    c = collections.defaultdict(collections.Counter)
    for r in rows(os.path.join(a.root, "ops", "web_reads.jsonl")):
        if "openalex.org/works" in r.get("url", "") and "per-page=75" in r["url"]:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(r["url"]).query).get("search", [""])[0]
            c[lines.get(q, "other")]["refused" if not r.get("ok") else "cut" if r.get("bytes", 0) >= W.MAX_BYTES else "whole"] += 1
    print("A588 OpenAlex reads of 75 works, by line:")
    for name, k in sorted(c.items()):
        print("  %-28s cut %3d  whole %3d  refused %3d" % (name, k["cut"], k["whole"], k["refused"]))
    print("A589 past asks replayed (window %d characters):" % a.context)
    reg = json.loads(json.dumps(P.load_registry()))
    tmp = tempfile.mkdtemp(prefix="a589m_")
    try:
        for pid, p in reg["partners"].items():
            mem = os.path.join(a.root, "private", "partners", pid)
            ex, notes = rows(os.path.join(mem, "exchanges.jsonl")), rows(os.path.join(mem, "notes.jsonl"))
            os.makedirs(os.path.join(tmp, pid))
            n = collections.Counter()
            grew = []
            for i, e in enumerate(ex):
                if not i:
                    continue
                for f, rs in (("exchanges", ex[:i]), ("notes", [x for x in notes if x["t"] < e["t"]])):
                    with open(os.path.join(tmp, pid, f + ".jsonl"), "w", encoding="utf-8") as fh:
                        fh.writelines(json.dumps(r) + "\n" for r in rs)
                got = []
                try:
                    for on in (False, True):
                        p["recent_fill"] = on
                        got.append(P.build_system(pid, reg, mem_root=tmp, question_chars=len(e["q"])))
                except P.QuestionTooLong:
                    n["too long"] += 1
                    continue
                n["asks"] += 1
                none = ["RECENT EXCHANGES\n(none yet)" in s for s in got]
                n["off: none shown"] += none[0]
                n["on: none shown"] += none[1]
                free = P.system_budget(len(e["q"])) - len(got[0].split("YOUR RECENT EXCHANGES\n")[0]) - 22 - 80
                n["off: none shown, 240 or more free"] += none[0] and free >= P.RECENT_MIN
                n["on: none shown, 240 or more free"] += none[1] and free >= P.RECENT_MIN
                n["over budget"] += len(got[1]) > P.system_budget(len(e["q"]))
                grew.append(len(got[1]) - len(got[0]))
            print("  %-15s %s; prompt longer by a median %d characters" % (pid, dict(n), sorted(grew)[len(grew) // 2] if grew else 0))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

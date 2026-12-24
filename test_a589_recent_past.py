"""A589 -- a partner with "recent_fill": true is shown its own latest past, dated, in room that was left empty.

Hermetic: temp memory, no model.
  * absent, false, or anything but true: the prompt is byte for byte what the old rule builds, at every room
  * on: newest first, dated, whole while they fit; the first that does not fit is shown in part and marked as a part
  * never over the budget; never the other partner's; what is not shown is still counted; nothing on disk changes
  * Cipher's own condition stands: its newest exchange is secured before any video recall, date included
Run:  python test_a589_recent_past.py
"""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import covenant_partners as P  # noqa: E402

checks = []


def check(name, cond, got=""):
    checks.append(bool(cond))
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else "   got: %s" % str(got)[:400]))


def reg(**kw):
    return {"partners": {"a-27b": dict({"model": "m", "name": "Ash", "agreed": True, "rules_card": False}, **kw),
                         "b-27b": {"model": "m", "name": "Bee", "agreed": True, "rules_card": False}}}


tmp = tempfile.mkdtemp(prefix="a589_")


def write(rows, pid="a-27b"):
    d = os.path.join(tmp, pid)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "exchanges.jsonl"), "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)


def row(i, q=40, a=60):
    w = "word%d " % i
    return {"t": "2026-12-%02dT0%d:30:00Z" % (i, i % 10), "q": "ask%d " % i + (w * 200)[:q], "a": "say%d " % i + (w * 300)[:a]}


def past(s):
    return s.split("YOUR RECENT EXCHANGES\n")[1]


def old_rule(s_on, ex, room):
    """The rule as it was before A589, written out here so the comparison does not lean on the code under test."""
    kept, used = [], 0
    for e in reversed(ex):
        line = "Q: %s\nA: %s" % (e["q"][:600], (e.get("a") or "")[:900])
        if used + len(line) + 1 > room:
            break
        kept.append(line)
        used += len(line) + 1
    out = "\n---\n".join(reversed(kept)) or "(none yet)"
    if len(kept) < len(ex):
        out += "\n(%d older exchange(s) not shown here; they are kept, not deleted)" % (len(ex) - len(kept))
    return out


try:
    ex = [row(i) for i in range(1, 6)] + [row(6, 700, 1000)]
    write(ex)
    write([row(9, 40, 60)], "b-27b")
    off = P.build_system("a-27b", reg(), mem_root=tmp)

    # ---- absent = exactly as before
    same = []
    for qc in range(0, 14000 - 3600 - 5200, 200):
        s = P.build_system("a-27b", reg(), mem_root=tmp, question_chars=qc)
        budget = P.system_budget(qc)
        head = s[:len(s) - len(past(s))]
        same.append(s == (head + old_rule(s, ex, max(0, budget - len(head) - 80)))[:budget])
    check("with the setting absent the past is the old rule's, at %d sizes of question" % len(same), len(same) > 20 and all(same), same)
    check("false, null and the word 'true' are all off",
          all(P.build_system("a-27b", reg(recent_fill=v), mem_root=tmp) == off for v in (False, None, "true", 1)))
    check("no partner in the shipped registry has it on",
          not any("recent_fill" in p for p in P.load_registry()["partners"].values()))

    # ---- the pure rule
    small = [row(i) for i in range(1, 4)]
    got = P.recent_past(small, 5000)
    check("whole and oldest first when all fit", len(got) == 3 and "ask1" in got[0] and "ask3" in got[2] and "part of it" not in "".join(got), got)
    check("each carries its date and time", got[2].startswith("[2026-12-03 03:30] Q: ask3"), got[2][:40])
    check("no date on record is said, not invented", P.recent_past([{"q": "x", "a": "y"}], 500)[0].startswith("[no date] Q: x"))
    big = [row(1), row(2, 900, 2000)]
    got = P.recent_past(big, 700)
    check("a newest exchange too long to fit is shown in part, dated and marked", len(got) == 1 and got[0].startswith("[2026-12-02 02:30] (part of it, for room) Q: ask2"), got)
    check("...its answer gets most of the room, and the cut is marked", "\nA: say2" in got[0] and len(got[0].split("\nA: ")[1]) > 380 and got[0].endswith(" ..."), got)
    check("...and an older one never jumps over it", "ask1" not in "".join(got))
    words = set("ask2 say2 word2 ... Q: A: (part of it, for room) [2026-12-02 02:30]".split())
    check("...cut between words, never inside one", set(got[0].split()) <= words, set(got[0].split()) - words)
    check("too little room shows nothing rather than a scrap", P.recent_past(big, P.RECENT_MIN - 1) == [] and P.recent_past(big, P.RECENT_MIN) != [])
    over = [(r, len(P.RECENT_SEP.join(P.recent_past(ex, r)))) for r in range(0, 3000, 7)]
    check("never more than the room, at %d rooms" % len(over), all(n <= r for r, n in over), [x for x in over if x[1] > x[0]][:3])
    long_word = [{"t": "2026-12-01T00:00:00Z", "q": "z" * 900, "a": "z" * 900}]
    check("a question that is one long word does not break it", all(len("".join(P.recent_past(long_word, r))) <= r for r in range(0, 2000, 13)))
    check("an exchange with no answer does not break it", P.recent_past([{"t": "2026-12-01T00:00:00Z", "q": "why", "a": None}], 400) == ["[2026-12-01 00:00] Q: why\nA: "])
    got = P.recent_past([{"t": "2026-12-01T00:00:00Z", "q": "why " * 200, "a": None}], 400)
    check("...nor when its question is too long to fit", len(got) == 1 and got[0].endswith(" ...\nA: ") and "(part of it" in got[0], got)

    # ---- in the prompt
    tight = None
    for qc in range(0, 5200, 50):                                               # a size where the old rule shows nothing and leaves room
        s = P.build_system("a-27b", reg(), mem_root=tmp, question_chars=qc)
        if past(s).startswith("(none yet)") and P.system_budget(qc) - len(s) > 400:
            tight = qc
            break
    check("the fault is reproduced: nothing shown while over 400 characters are free", tight is not None)
    before = open(os.path.join(tmp, "a-27b", "exchanges.jsonl"), "rb").read()
    s_on = P.build_system("a-27b", reg(recent_fill=True), mem_root=tmp, question_chars=tight or 0)
    check("on, the same ask shows the latest exchange, dated", "[2026-12-06 06:30] (part of it, for room) Q: ask6" in past(s_on), past(s_on)[:200])
    check("...what is left out is still counted", "(5 older exchange(s) not shown here; they are kept, not deleted)" in s_on, s_on[-200:])
    sizes = [(q, P.build_system("a-27b", reg(recent_fill=True), mem_root=tmp, question_chars=q)) for q in range(0, 5200, 200)]
    check("...inside the budget at every size of question", all(len(s) <= P.system_budget(q) for q, s in sizes))
    # Each exchange shown has one date; the ones without must be counted, and that line is last and whole.
    left = [(q, 6 - past(s).count("[2026-12-"), s[-70:]) for q, s in sizes]
    check("...and what is left out is counted right, in a line the budget never cuts, at every size",
          any(n for _q, n, _e in left) and any(not n for _q, n, _e in left)
          and all(e.endswith("\n(%d older exchange(s) not shown here; they are kept, not deleted)" % n) if n else "older exchange" not in e
                  for _q, n, e in left), left)
    check("everything before the past is unchanged", s_on[:len(s_on) - len(past(s_on))] == (lambda s: s[:len(s) - len(past(s))])(
        P.build_system("a-27b", reg(), mem_root=tmp, question_chars=tight or 0)))
    check("the other partner's past never appears", "ask9" not in s_on and "say9" not in s_on)
    check("the other partner's prompt does not change", P.build_system("b-27b", reg(recent_fill=True), mem_root=tmp) == P.build_system("b-27b", reg(), mem_root=tmp))
    check("nothing on disk changed", open(os.path.join(tmp, "a-27b", "exchanges.jsonl"), "rb").read() == before)
    shutil.rmtree(os.path.join(tmp, "a-27b"))
    check("no history yet still reads (none yet)", past(P.build_system("a-27b", reg(recent_fill=True), mem_root=tmp)) == "(none yet)")

    # ---- Cipher's condition: the newest exchange first, then recall
    write([row(6, 300, 300)])
    line = P._exchange_line(row(6, 300, 300))
    gives = []
    for kw in ({}, {"recent_fill": True}):
        tr = {}
        P.video_recall("a-27b", dict({"video_recall": True}, **kw), "question", 1300, tmp, tr)
        gives.append(tr["give"])
    head = len(P.RECALL_HEAD % "")
    check("recall leaves the newest exchange its room, and with the setting its date too",
          gives == [1300 - len(line) - 1 - head, 1300 - len("[2026-12-06 06:30] " + line) - 1 - head], gives)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("A589 %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)

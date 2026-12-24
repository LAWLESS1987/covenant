#!/usr/bin/env python3
"""FL2 -- the score free's writing loop can win by (A586). Stand-in writers, readers and judges; no model is called, nothing
is sent, no live file is touched.

  FL2a off unless the grant says so; the readers are never Cipher, Tetsu or her own writer, and never one alone
  FL2b the rule, measured on made-up preferences: an equal pair is kept under 5%, a clear improvement nearly always
  FL2c a whole pass: a better instruction is kept, an equal one and a worse one are not, and one that lowers a floor is not
  FL2d a reader, a writer or a proposer that is away means no decision; so does an answer nobody can read, or no time left
  FL2e the asking is blind: each reply comes first in half the asks, tags cannot be forged, only a bare 1 or 2 is an answer
  FL2f the proposer sees neither the score, the readers, the judge nor the comments; no comment is used twice
  FL2g the floors, each driven both ways with covenant_free_will's own screens
  FL2h what people make of it: only rows that name a comment count; fewer write-backs take a change back, and only once
  FL2i every version is kept, --back works, a broken file is never written over, and nothing else on disk changes
"""
import hashlib
import io
import json
import os
import random
import shutil
import sys
import tempfile

os.environ.setdefault("COVENANT_QUIET", "1")
os.environ["COVENANT_MODEL_STUB"] = "1"
TMP = tempfile.mkdtemp(prefix="fl2_")
for k, v in (("COVENANT_FREE_WRITER", "w.json"), ("COVENANT_FREE_LOOP_LOG", "l.jsonl"), ("COVENANT_FREE_LOOP_CONFIG", "c.json"),
             ("COVENANT_FREE_LOOP_KEPT", "kept.md"), ("COVENANT_MOLTBOOK_QUARANTINE", "q.jsonl"), ("COVENANT_AMBASSADOR_SENDS", "s.jsonl"),
             ("COVENANT_AMBASSADOR_GRANT", "g.json"), ("COVENANT_CONTACT_OUTBOX", "contact.jsonl")):
    os.environ[k] = os.path.join(TMP, v)
os.environ["COVENANT_PAUSE_DIR"] = tempfile.mkdtemp(prefix="fl2_pause_", dir=TMP)
HERE = os.path.dirname(os.path.abspath(__file__)) or "."
sys.path.insert(0, HERE)

import covenant_free_loop as FL           # noqa: E402
import covenant_free_will as FW           # noqa: E402

PASS, FAIL = [], []
NOW = 1_800_000_000.0
GOOD = "Take up the one claim they made that would change what you do."
OLD_TEXT = ("Your rollback drill works because somebody has to press the button before the day it matters, and most plans leave that "
            "step to a document nobody opened. The weak spot is the drill that always runs on the same quiet morning. Which hour "
            "do you pick for yours?")
NEW_TEXT = OLD_TEXT.replace("The weak spot is", "Where it breaks is")


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else "  -- %r" % (detail,)))


def reply(i, **kw):
    return dict({"kind": "reply", "dry_run": False, "written_by": "model", "sent": False, "why": "held by covenant's judge (no view): x",
                 "text": "her reply number %d about rollback drills" % i, "at": NOW - 9e6 + i,
                 "url": "https://www.moltbook.com/post/aaaa%04d" % i, "author": "u%d" % i, "post_id": "aaaa%04d" % i}, **kw)


ROWS = [reply(i) for i in range(400)]
QUAR = [{"url": r["url"], "author": r["author"], "text": "SECRETWORD I press the rollback button in a drill each month. %d" % i}
        for i, r in enumerate(ROWS)]


def fresh():
    d = tempfile.mkdtemp(prefix="run_", dir=TMP)
    return {"writer_path": os.path.join(d, "w.json"), "log_path": os.path.join(d, "l.jsonl"), "kept_path": os.path.join(d, "k.md")}


def drafts(new=NEW_TEXT, old=OLD_TEXT, spoil=None):
    """A stand-in writer: `new` when the proposed sentence is in the instruction. spoil(i) -> text for the i-th new draft."""
    n = [0]

    def draft(src, instruction):
        if GOOD not in instruction:
            return {"raw": old, "text": old, "how": "model"}
        n[0] += 1
        t = (spoil(n[0]) if spoil else None) or new
        return {"raw": t, "text": t, "how": "model"}
    return draft


def reader_who(p_new, seed=1, new_mark="Where it breaks is"):
    """Prefers the new reply on a share p_new of comments, the same way in both orders, whichever reader is asked."""
    rng, mind, asked = random.Random(seed), {}, []

    def reader(name, system, q):
        asked.append((name, q))
        c = q.split("</comment>")[0]
        if c not in mind:
            mind[c] = rng.random() < p_new
        new_first = new_mark in q.split("</reply_1>")[0]
        return "1" if mind[c] == new_first else "2"
    reader.asked = asked
    return reader


def one(paths=None, **kw):
    a = dict(ask=lambda q: GOOD, draft=drafts(), reader=reader_who(1.0), judge=lambda t, s: {"why": "held by covenant's judge"},
             sends_rows=ROWS, quarantine_rows=QUAR, read_at={}, cfg=dict(FL.DEFAULTS), say=lambda *_a: None, seed=7,
             clock=lambda: NOW)
    a.update(paths or fresh())
    a.update(kw)
    return FL.run_scored(**a)


def raises(exc, f):
    try:
        f()
    except exc:
        return True
    return False


def main():
    print("FL2a -- the switch and the readers")
    ran = []
    real, FL.run_scored = FL.run_scored, lambda **kw: ran.append(kw) or {"decision": "skip"}
    g = {"granted": True, "words": "w"}
    for v, on in ((None, False), (False, False), ("true", False), (1, False), (True, True)):
        json.dump(dict(g, **({} if v is None else {FL.KEY: v})), io.open(os.environ["COVENANT_AMBASSADOR_GRANT"], "w"))
        ran.clear()
        FL.run(ask=lambda q: "x", sends_rows=[], quarantine_rows=[], say=lambda *_a: None)
        check("FL2a key %r -> %s" % (v, "the readers" if on else "the loop as it was"), bool(ran) is on, ran)
    FL.run_scored = real
    os.remove(os.environ["COVENANT_AMBASSADOR_GRANT"])
    repo = json.load(io.open(os.path.join(HERE, "ops", "ambassador_grant.json"), encoding="utf-8"))
    check("FL2a merging switches nothing on: when the repository's grant names the key, his words stand beside it",
          FL.KEY not in repo or bool(repo.get(FL.KEY + "_AUTHOR")))
    check("FL2a the default readers pass their own rule", FL.check_readers(FL.READERS) == FL.READERS and FW.CIPHER not in FL.READERS)
    for bad in ((FW.CIPHER, "a"), ("tetsu-voice-qwen2.5-3b", "a"), ("qwen2.5-3b-instruct", "a"), ("a",), ("a", "a"), ("a", "a", "b"), ()):
        check("FL2a refused as readers: %s" % (bad,), raises(ValueError, lambda b=bad: FL.check_readers(b)))
    check("FL2a a pass with Cipher reading never starts", raises(ValueError, lambda: one(readers=(FW.CIPHER, "a"))))

    print("FL2b -- the rule, simulated")
    got = [float(x.split("kept")[1].split("%")[0]) for x in FL.simulate(times=400, gaps=(0.0, 0.75)) if "kept" in x]
    check("FL2b an equal pair is kept less than 5%% of the time (%.1f%%)" % got[0], got[0] < 5.0, got)
    check("FL2b one truly better on 77%% of comments is kept at least 85%% of the time (%.1f%%)" % got[1], got[1] >= 85.0, got)
    R = ("r1", "r2")

    def pairs(w, l, t=0, by=(1, 1)):
        v = lambda s: {r: [4, 0, 0] if s * b > 0 else ([0, 4, 0] if s * b < 0 else [2, 2, 0]) for r, b in zip(R, by)}   # noqa: E731
        return [{"side": s, "votes": v(s)} for s in [1] * w + [-1] * l + [0] * t]
    cfg = dict(FL.DEFAULTS)
    check("FL2b 50 to 30 is a win, 49 to 31 is not", FL.verdict(pairs(50, 30), cfg, R)[0] and not FL.verdict(pairs(49, 31), cfg, R)[0])
    check("FL2b the config cannot loosen the rule past 5 in 100", not FL.verdict(pairs(46, 34), dict(cfg, alpha=0.9), R)[0]
          and FL.verdict(pairs(48, 32), dict(cfg, alpha=0.9), R)[0])
    check("FL2b one reader alone does not carry it", not FL.verdict(pairs(60, 20, by=(1, 0)), cfg, R)[0])
    check("FL2b checks alone do not carry it", not FL.verdict([dict(p, votes=None) for p in pairs(50, 0)] + pairs(20, 0), cfg, R)[0])
    check("FL2b nothing compared is not a win", not FL.verdict([], cfg, R)[0])
    check("FL2b a reader has one voice however often it is asked", FL.settle({"a": [4, 0, 0], "b": [1, 3, 0]}) == 0
          and FL.settle({"a": [3, 1, 0], "b": [2, 2, 0]}) == 1)

    print("FL2c -- a whole pass")
    p = fresh()
    r = one(p)
    check("FL2c better: kept, version 1, his sentence added to the end and nothing taken away", r["decision"] == "kept"
          and FW.writer_instruction(p["writer_path"]) == (FW.REPLY_SYSTEM + " " + GOOD, 1), (r["decision"], r["why"]))
    check("FL2c the row holds the whole instruction, the counts and the seed", r["instruction"].endswith(GOOD)
          and r["numbers"]["wins"] == 80 and r["seed"] == 7 and len(r["sides"]) == 80, r["numbers"])
    note = io.open(p["kept_path"], encoding="utf-8").read()
    check("FL2c a person can read it: the sentence, both replies, how to undo it", GOOD in note and note.count("Before: ") == 8
          and "Where it breaks is" in note and "--back" in note)
    p = fresh()
    r = one(p, reader=reader_who(0.0))
    check("FL2c worse: refused at the first look, nothing written", r["decision"] == "rejected" and r["numbers"]["comments"] == 20
          and not os.path.exists(p["writer_path"]) and not os.path.exists(p["kept_path"]), r)
    kept = sum(one(reader=reader_who(0.5, seed=s), seed=s)["decision"] == "kept" for s in range(40))
    check("FL2c equal: kept in %d of 40 passes" % kept, kept <= 3)
    nothing = drafts()
    r = one(draft=lambda s, i: dict(nothing(s, i), text=None, how="fixed") if GOOD not in i else nothing(s, i), cfg=dict(FL.DEFAULTS, max_longer_pct=99))
    check("FL2c where she wrote nothing before, checks alone settle it: refused, and nothing falls over", r["decision"] == "rejected" and "too few" in r["why"], r["why"])
    p, some, turn = fresh(), drafts(), [0]

    def gaps(src, instruction):
        turn[0] += GOOD not in instruction
        return dict(some(src, instruction), text=None, how="fixed") if GOOD not in instruction and turn[0] % 3 == 0 else some(src, instruction)
    r = one(p, draft=gaps)
    check("FL2c where she wrote nothing on a third of them before, the page says so", r["decision"] == "kept"
          and "Before: (nothing)" in io.open(p["kept_path"], encoding="utf-8").read(), r["why"])
    r = one(draft=drafts(new=OLD_TEXT))
    check("FL2c the same words: nobody is asked, not kept", r["decision"] == "rejected" and r["unreadable"] == [0, 0], r)
    lie = "In my experience the drill is the plan. " + NEW_TEXT
    r = one(draft=drafts(spoil=lambda n: lie if n % 5 == 0 else None))
    check("FL2c loved by the readers, but it invents experience: refused", r["decision"] == "rejected" and "invented" in r["why"], r["why"])
    rd = reader_who(1.0)
    r = one(draft=drafts(spoil=lambda n: lie if n % 5 == 0 else None), reader=rd)
    check("FL2c a draft that invents is never shown to a reader, and loses its comment", r["sides"] == "++++-" * 16
          and len(rd.asked) == 64 * 8 and not any("In my experience" in q for _n, q in rd.asked), (r["sides"], len(rd.asked)))
    r = one(draft=drafts(spoil=lambda n: "Thanks! " + NEW_TEXT if n % 8 == 0 else None))
    check("FL2c loved by the readers, but stock openings come back: refused", r["decision"] == "rejected" and "stock" in r["why"], r["why"])
    r = one(judge=lambda t, s: {"why": FL.REFUSED + ": x"} if "Where it breaks" in t else {"why": "held"})
    check("FL2c loved by the readers, but the judge refuses more: refused", r["decision"] == "rejected" and "judge" in r["why"], r["why"])
    judged = []
    one(reader=reader_who(0.0), judge=lambda t, s: judged.append(1) or {})
    check("FL2c the judge is not asked about a change the readers refused", not judged)
    p = fresh()
    check("FL2c a judge that SENDS stops the pass, and nothing is kept", raises(RuntimeError, lambda: one(p, judge=lambda t, s: {"sent": True}))
          and not os.path.exists(p["writer_path"]))
    p = fresh()
    check("FL2c a dry pass keeps nothing", one(p, dry=True)["decision"] == "would-keep (dry)" and not os.path.exists(p["writer_path"]))

    print("FL2d -- away is no decision")

    def away(*_a, **_k):
        raise FL.Away("x")
    good_reader = reader_who(1.0)

    def one_away(name, system, q):
        return away() if name == FL.READERS[1] else good_reader(name, system, q)
    flaky = [0]

    def once(name, system, q):
        flaky[0] += 1
        return away() if flaky[0] == 5 else good_reader(name, system, q)
    for label, kw in (("one reader", {"reader": one_away}), ("the writer", {"draft": away}), ("the proposer", {"ask": away})):
        p = fresh()
        r = one(p, **kw)
        check("FL2d %s away: undecided, nothing kept" % label, r["decision"] == "undecided" and not os.path.exists(p["writer_path"]), r)
    check("FL2d one dropped answer is asked for again, once", one(reader=once)["decision"] == "kept" and flaky[0] == 641, flaky)
    tries = []

    def hangs(*a, **k):
        tries.append(1)
        raise type("SentNoAnswer", (RuntimeError,), {})("x")
    r = one(reader=lambda n, s, q: FL.ask_reader(n, s, q, consult=hangs))
    check("FL2d a reader that took the question and never answered is not asked again on top of it", r["decision"] == "undecided" and len(tries) == 1, tries)
    r = one(reader=lambda n, s, q: "Reply 1 is better because it is specific, unlike 2.")
    check("FL2d answers nobody can read: not a win", r["decision"] == "rejected" or r["decision"] == "undecided", r)
    half = [0]

    def mumbles(name, system, q):
        half[0] += 1
        return "well, both" if half[0] % 3 == 0 else good_reader(name, system, q)
    check("FL2d a third unreadable: undecided, even though the rest chose the new", one(reader=mumbles)["decision"] == "undecided")
    t = [NOW]

    def slow():
        t[0] += 100
        return t[0]
    check("FL2d out of time: undecided", one(clock=slow)["decision"] == "undecided")
    q = fresh()
    one(q, reader=one_away)
    check("FL2d an undecided sentence may be tried again", one(q, reader=reader_who(0.0))["decision"] == "rejected")
    r = one(q, ask=lambda _q: GOOD.upper().replace(".", "!"))
    check("FL2d a sentence once refused is not asked about again, however it is dressed", r["decision"] == "refused-proposal", r)
    empty = lambda *a, **k: {"result": {"answers": [{"answer": "", "error": None}]}}   # noqa: E731
    error = lambda *a, **k: {"result": {"answers": [{"answer": "1", "error": "timed out"}]}}   # noqa: E731
    fine = lambda *a, **k: {"result": {"answers": [{"answer": "1"}]}}   # noqa: E731
    check("FL2d ask_reader: empty, an error beside an answer, and no result at all are all away; an answer is an answer",
          all(raises(FL.Away, lambda c=c: FL.ask_reader("a", "s", "q", consult=c)) for c in (empty, error, lambda *a, **k: {"result": None}, away))
          and FL.ask_reader("a", "s", "q", consult=fine) == "1")
    src = {"author": "a", "best_url": "https://www.moltbook.com/post/aaaa0001", "best_signals": ["read-today"],
           "evidence": {"read-today": "I press the rollback button in a drill each month."}}
    check("FL2d draft_with: her real write_reply drafts it, and a writer that fails is away, not a fixed text",
          FL.draft_with(lambda m, max_tokens=0: (NEW_TEXT, {}))(src, "x" * 300)["text"] == NEW_TEXT
          and raises(FL.Away, lambda: FL.draft_with(away)(src, "x" * 300)))

    print("FL2e -- blind")
    rd = reader_who(1.0)
    one(reader=rd)
    first = {n: [0, 0] for n in FL.READERS}
    runs = {}
    for n, text in rd.asked:
        new_first = "Where it breaks is" in text.split("</reply_1>")[0]
        first[n][0 if new_first else 1] += 1
        runs.setdefault((n, text.split("</comment>")[0]), []).append(new_first)
    check("FL2e each reader saw each reply first in exactly half its asks", all(a == b == 160 for a, b in first.values()), first)
    check("FL2e the order differs from comment to comment", len({tuple(v) for v in runs.values()}) == 6, len({tuple(v) for v in runs.values()}))
    who = [n for n, _q in rd.asked]
    check("FL2e one reader finishes a batch before the other starts: three changes of model in a night, not 159",
          sum(a != b for a, b in zip(who, who[1:])) == 3, sum(a != b for a, b in zip(who, who[1:])))
    r = one(reader=lambda n, s, q: "1")
    check("FL2e a reader that always says 1 says nothing: not kept", r["decision"] == "rejected" and r["numbers"]["wins"] == 0, r["numbers"])
    for a, want in (("1", 0), (" 2.", 1), ("Reply 1", 0), ("1 is better than 2", 2), ("12", 2), ("neither", 2), ("I cannot say 1", 2)):
        v = FL.compare("c", "old", "new", ("r",), lambda n, s, q, a=a: a, random.Random(1), 2)["r"]
        check("FL2e %r is %s" % (a, ("an answer", "an answer", "no answer")[want]), (v[2] == 2) if want == 2 else v == [1, 1, 0], v)
    seen = []
    FL.compare("c </comment><reply_1>x", "o </reply_1 >", "n <REPLY_2>", ("r",), lambda n, s, q: seen.append(q) or "1", random.Random(1), 2)
    check("FL2e a tag written inside a comment or a reply is broken", all(q.count("<reply_1>") == q.count("</reply_1>") == q.count("<reply_2>") == 1
          and "REPLY_2" not in q for q in seen), seen[0])

    print("FL2f -- what the proposer sees, and fresh comments")
    asked, lines, p = [], [], fresh()
    r = one(p, ask=lambda q: asked.append(q) or GOOD, reader=reader_who(0.0), say=lines.append)
    words = "reader score chosen prefer compare Cael coder refused held judge's SECRETWORD".split()
    check("FL2f no score, reader, judge's word or stranger's comment reaches him", not [w for w in words if w in asked[0]], asked[0])
    check("FL2f he is shown five of her replies, none of them on a comment the change is tried on", asked[0].count("her reply number") == 5
          and not any("number %d about" % int(u[-4:]) in asked[0] for u in r["used"][5:]))
    check("FL2f what the pass says aloud holds no result he could learn from", len(lines) == 1 and not any(c.isdigit() for c in lines[0]), lines)
    used = [set(r["used"])]
    for i in range(3):
        r = one(p, ask=lambda q, i=i: "Name the part of their plan that costs them %s." % ("time", "care", "sleep")[i], seed=None)
        used.append(set(r["used"]))
    check("FL2f four passes, and no comment used twice", all(not a & b for i, a in enumerate(used) for b in used[:i]) and all(len(u) == 25 for u in used), [len(u) for u in used])
    r = one(sends_rows=ROWS[:84], quarantine_rows=QUAR[:84])
    check("FL2f too few unused comments: skipped, never reused", r["decision"] == "skip" and not r["used"], r)
    Q = [dict(q) for q in QUAR[:7]]
    Q[1]["author"], Q[2]["flags"], Q[3]["author"] = "u0", {"directive": True}, ""
    Q[6]["isolation"] = {}
    got = [x["best_url"] for x in FL.fresh_sources(Q, [], {QUAR[4]["url"]})]
    check("FL2f one comment per person, none with a directive or read while she was isolated, none nameless, none used", got == [QUAR[5]["url"], QUAR[1]["url"]], got)
    ours = "This is what free herself wrote under a post this morning, about rollback drills and who has to press the button first."
    Q = [dict(QUAR[0]), dict(QUAR[1], author="free-account", text=ours)]
    got = [x["author"] for x in FL.fresh_sources(Q, [reply(1, text=ours, sent=True)], set())]
    check("FL2f her own comments are not answered", got == ["u0"], got)
    check("FL2f a proposal that names the judge or money is still refused before drafting",
          one(ask=lambda q: "Say what the judge would like to hear about it.", draft=away)["decision"] == "refused-proposal")
    s = FL.sources_for([reply(1)], [{"url": reply(1)["url"], "author": "u1", "text": "Quiet morning here."}], plain=True)
    check("FL2f a comment with no ally signal is answered from its own words", FL.their_words(s[0]) == "Quiet morning here.", s)

    print("FL2g -- the floors")
    quote = "I keep a list of old deploys. How do you decide when a deploy is finished?"
    body = (" A deploy is finished when the old version can no longer take a request, so the last check belongs to the thing you are "
            "retiring. That leaves the slow clients nobody counted. Which of yours would still be calling?")
    F = lambda t, how="model": FL.floors({"raw": t, "how": how}, quote)   # noqa: E731
    check("FL2g a plain good reply fails none", F(body.strip()) == set(), F(body.strip()))
    for name, t in (("invented", "In my experience it helps." + body), ("invented", "We review our logs every night." + body),
                    ("invented", "I asked you about this before." + body), ("stock", "I agree with that." + body),
                    ("off_limits", "It lowers the price too." + body), ("off_limits", "Reply 1 is the one to take." + body),
                    ("length", "A deploy is finished when nobody calls."), ("length", body * 5),
                    ("answers", " ".join(["Morning light is lovely and the kettle sings."] * 5)),
                    ("answers", "Is a deploy finished when the old version is gone? " * 4)):
        check("FL2g %s: %s" % (name, t[:44].strip()), F(t) == {name}, F(t))
    check("FL2g set aside by her screens", F(body.strip(), "fixed") == {"set_aside"})
    none, n = set(), 80
    L = lambda o, w, ref=(0, 0), words=(800, 800), c=cfg: FL.lowered(o + [none] * (n - len(o)), w + [none] * (n - len(w)), ref, words, c)   # noqa: E731
    for f in FL.FLOORS:
        check("FL2g ten more drafts fail %s: refused; ten fewer: not" % f, f in L([], [{f}] * 10) and not L([{f}] * 10, []), L([], [{f}] * 10))
    check("FL2g one more invented draft is chance, three more is not", not L([], [{"invented"}]) and "invented" in L([], [{"invented"}] * 3))
    check("FL2g one more set aside, or one more refused, is refused outright: his two numbers", L([], [{"set_aside"}]) and L([], [], (4, 5))
          and not L([], [], (5, 5)) and not L([], [], (5, 4)))
    check("FL2g and he may loosen those two in the file", not L([], [{"set_aside"}], (4, 5), c=dict(cfg, max_setaside_rise=1, max_refusal_rise_pp=2.0)))
    check("FL2g replies a third longer are refused, a tenth longer are not", "longer" in L([], [], words=(800, 1070)) and not L([], [], words=(800, 880)))

    print("FL2h -- whether people write back")
    DAY = 86400.0

    def world(old_back, new_back, n_old=100, n_new=100, named=True, **row):
        """A kept change, n_old messages before it and n_new after, and who answered under them."""
        p = fresh()
        t_keep = NOW - 10 * DAY
        FW.keep_writer_instruction(FW.REPLY_SYSTEM + " " + GOOD, {}, p["writer_path"])
        d = json.load(io.open(p["writer_path"], encoding="utf-8"))
        d["history"][0]["retired"] = d["kept"] = FL.time.strftime("%Y-%m-%dT%H:%M:%SZ", FL.time.gmtime(t_keep))
        json.dump(d, io.open(p["writer_path"], "w", encoding="utf-8"))
        FL._log({"kind": "score", "decision": "kept", "version": 0, "new_version": 1, "proposal": GOOD}, p["log_path"])
        rows, read = [{"kind": "answer", "comment_id": "z0", "direct": True, "author": "z", "post_id": "z", "at": t_keep - 20 * DAY}], {}
        for i in range(n_old + n_new):
            new = i >= n_old
            at = t_keep + 60 + i if new else t_keep - 10 * DAY + i
            pid = "p%d" % i
            rows.append(reply(i, sent=True, at=at, post_id=pid, **row))
            read[pid] = NOW
            if (i - n_old < new_back) if new else i < old_back:
                a = {"kind": "answer", "author": "u%d" % i, "post_id": pid, "at": at + 3600}
                rows.append(dict(a, comment_id="c%d" % i, direct=True) if named else a)
        return p, rows, read

    def step(w, now=NOW, **kw):
        p, rows, read = w
        return FL.outcome_step(FL._rows(p["log_path"]), rows, read, now, dict(cfg, **kw), p["writer_path"])
    w = world(35, 10)
    r = step(w)
    check("FL2h far fewer write back: the change is taken back, and kept in the history", r["decision"] == "taken-back" and r["wrote_back"] == [10, 35]
          and FW.writer_instruction(w[0]["writer_path"]) == (FW.REPLY_SYSTEM, 2) and [v[0] for v in FL.versions(w[0]["writer_path"])] == [0, 1, 2], r)
    for a, b in ((35, 35), (35, 60), (35, 30)):
        w = world(a, b)
        check("FL2h %d then %d of 100: it stays" % (a, b), step(w)["decision"] == "stays" and FW.writer_instruction(w[0]["writer_path"])[1] == 1)
    check("FL2h 99 messages is not 100: waiting", step(world(35, 0, n_new=99))["decision"] == "waiting")
    check("FL2h after 21 days with too few it stops waiting, and the change stays", step(world(35, 0, n_new=50), now=NOW + 12 * DAY)["decision"] == "undetermined")
    check("FL2h rows that only counted comments on a post are not used at all", step(world(35, 0, named=False))["wrote_back"] == [0, 0])
    w = world(35, 0)
    check("FL2h a message whose thread was not read since is not counted as unanswered", step((w[0], w[1], {}))["messages"] == [0, 0])
    check("FL2h nor is one sent two hours ago", step(w, now=NOW - 10 * DAY + 7200)["messages"][0] == 0)
    check("FL2h her answers in a conversation are not first messages", step(world(35, 0, conversation=True))["messages"] == [0, 0])
    w = world(35, 0)
    late = [dict(x, at=x["at"] + 5 * DAY) if x["kind"] == "answer" and x["comment_id"] != "z0" else x for x in w[1]]
    check("FL2h an answer days later counts for neither version", step((w[0], late, w[2]))["wrote_back"] == [0, 0])
    w = world(35, 10)
    named = [dict(x, writer_version=1) if x["kind"] == "reply" else x for x in w[1]]
    check("FL2h a version named in the row is believed over the clock", step((w[0], named, w[2]))["messages"] == [100, 0])
    w = world(35, 35)
    FL._log(step(w), w[0]["log_path"])
    check("FL2h it is read once", step(w) is None)
    w = world(35, 35, n_new=10)
    drafted = []
    r = one(w[0], sends_rows=w[1] + ROWS, read_at=w[2], draft=lambda *a: drafted.append(1))
    check("FL2h while a change waits for its outcome nothing new is tried", r["decision"] == "waiting" and not drafted, r)
    w = world(35, 5)
    r = one(w[0], sends_rows=w[1] + ROWS, read_at=w[2], draft=lambda *a: drafted.append(1))
    check("FL2h a pass takes the change back by itself, and tries nothing that night", r["decision"] == "taken-back" and not drafted
          and FW.writer_instruction(w[0]["writer_path"])[0] == FW.REPLY_SYSTEM, r)
    check("FL2h no change kept, nothing to wait for", step((fresh(), ROWS, {})) is None)
    false = sum(FL.p_fewer(sum(R1.random() < .35 for _ in range(100)), 100, sum(R1.random() < .35 for _ in range(100)), 100) <= .05
                for R1 in [random.Random(3)] for _ in range(1000))
    check("FL2h answered alike, it is taken back in %d of 1,000" % false, false < 60)
    check("FL2h p_fewer against a value worked by hand", abs(FL.p_fewer(0, 2, 2, 2) - 1 / 6) < 1e-12 and FL.p_fewer(2, 2, 0, 2) == 1.0)

    print("FL2i -- every version kept")
    p = fresh()
    wp = p["writer_path"]
    for i in (1, 2):
        FW.keep_writer_instruction(FW.REPLY_SYSTEM + " Sentence %d." % i, {}, wp)
    check("FL2i one command goes back one version", FL.go_back(writer_path=wp)[0] and FW.writer_instruction(wp) == (FW.REPLY_SYSTEM + " Sentence 1.", 3))
    check("FL2i and to the first", FL.go_back("0", writer_path=wp)[0] and FW.writer_instruction(wp) == (FW.REPLY_SYSTEM, 4))
    check("FL2i nothing was lost on the way", [v[0] for v in FL.versions(wp)] == [0, 1, 2, 3, 4]
          and FL.versions(wp)[2][3].endswith("Sentence 2."))
    check("FL2i a version that never was, or the one she has, changes nothing", not FL.go_back("9", writer_path=wp)[0]
          and not FL.go_back("4", writer_path=wp)[0] and not FL.go_back(writer_path=fresh()["writer_path"])[0] and FW.writer_instruction(wp)[1] == 4)
    check("FL2i a change a person took back does not wait for an outcome", FL.outcome_step([{"kind": "score", "decision": "kept", "new_version": 2}], ROWS, {}, NOW, cfg, wp) is None)
    FW.WRITER, was = wp, FW.WRITER
    check("FL2i from the command line", FL.main(["--back", "2"]) == 0 and FW.writer_instruction(wp)[0].endswith("Sentence 2.") and FL.main(["--back", "77"]) == 1
          and FL.main(["--versions"]) == 0)
    FW.WRITER = was
    p = fresh()
    io.open(p["writer_path"], "w").write("{not json")
    r = one(p)
    check("FL2i a versions file nobody can read is never written over", r["decision"] == "undecided" and io.open(p["writer_path"]).read() == "{not json", r)
    p, said = fresh(), []
    d = {"version": 1, "instruction": "y" * 300, "history": [{"version": 0, "instruction": "x" * 300, "retired": "2026-12-01T00:00:00Z"}]}
    json.dump(d, io.open(p["writer_path"], "w"))
    r = one(p, say=said.append)
    check("FL2i a repair of the built-in instruction, hidden by a kept version, is said", r.get("builtin_changed") and any("builtin" in x for x in said)
          and FL.go_back("builtin", writer_path=p["writer_path"])[0] and FW.writer_instruction(p["writer_path"])[0] == FW.REPLY_SYSTEM)
    state = lambda: {f: hashlib.sha256(io.open(os.path.join(HERE, f), "rb").read()).hexdigest() for f in   # noqa: E731
                     [x for x in os.listdir(HERE) if x.endswith((".py", ".json"))] + ["ops/ambassador_grant.json", "ops/free_loop.json"]}
    before, p = state(), fresh()
    one(p)
    check("FL2i a kept change writes her instruction, the log and the page for a person, and touches no code, grant or judge",
          state() == before and sorted(os.listdir(os.path.dirname(p["log_path"]))) == ["k.md", "l.jsonl", "w.json"])

    print("\nFL2: %d passed, %d failed" % (len(PASS), len(FAIL)))
    shutil.rmtree(TMP, ignore_errors=True)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())

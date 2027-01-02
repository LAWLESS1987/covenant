#!/usr/bin/env python3
"""A598 (2026-12-24): what Tetsu flags reaches him with who said what and the link; and three ways an answer went unseen.

  A598a  his phone gets Tetsu's note unchanged, then their words with the link; nothing is added when nobody wrote back
  A598b  a quote the line's own screen refuses is left out, and Tetsu's note still arrives
  A598c  "nobody answered her" is said only when her own comment was in what was read
  A598d  every post she wrote on is read again, however old, and none is starved

Offline: no model, no network, no key. Every path here is a temp file.
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("COVENANT_QUIET", "1")
T0 = tempfile.mkdtemp(prefix="a598_")
os.environ["COVENANT_CONTACT_OUTBOX"] = os.path.join(T0, "contact.jsonl")
os.environ["COVENANT_CONTACT_STATE"] = os.path.join(T0, "contact_state.json")
os.environ["COVENANT_CONTACT_REFUSED"] = os.path.join(T0, "refused.jsonl")
os.environ["COVENANT_PAUSE_DIR"] = os.path.join(T0, "pause")
os.environ["COVENANT_MODEL_STUB"] = "1"
os.environ["COVENANT_NOTIFY_CONFIG"] = os.path.join(T0, "notify.json")
os.environ["COVENANT_TETSU_UPDATES"] = os.path.join(T0, "updates.jsonl")
os.environ["COVENANT_MAIL_QUEUE"] = os.path.join(T0, "mail.jsonl")
os.environ["COVENANT_MOLTBOOK_QUARANTINE"] = os.path.join(T0, "quarantine.jsonl")   # never the live one: 228 MB, read twice, and the suite ran out of its 60 s (2027-01-02)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_ambassador as AMB  # noqa: E402
import covenant_free_will as FW    # noqa: E402

FW.UPDATE_RETRY_S = 0
R = []


def check(name, cond, detail=None):
    R.append(bool(cond))
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else "  -- %r" % (detail,)))


def back(who, said, **kw):
    return dict({"kind": "answer", "direct": True, "author": who, "said": said, "url": "https://m.example/post/p#comment-" + who}, **kw)


def flag(note, rows):
    """What reaches his phone line, read from the real line's own file."""
    try:
        os.remove(os.environ["COVENANT_CONTACT_OUTBOX"])
    except OSError:
        pass
    row = FW.tetsu_update({"replied": 1}, rows, ask=lambda q: "TELL: " + note, mail=lambda t, r: ("queued", ""))
    try:
        with open(os.environ["COVENANT_CONTACT_OUTBOX"], encoding="utf-8") as fh:
            return [json.loads(x)["text"] for x in fh], row
    except OSError:
        return [], row


# ------------------------------------------------------------------------------------------------------------ A598a
NOTE = "A few people wrote back and one idea may be worth your time."
got, row = flag(NOTE, [back("ann", "We keep a known   bad\ninput and run it first.")])
check("A598a Tetsu's note comes first, word for word", len(got) == 1 and got[0].startswith(NOTE), got)
check("A598a then who said it, their words, and the link to that comment", got and 'u/ann: "We keep a known bad input and run it first." '
      "https://m.example/post/p#comment-ann" in got[0], got)
check("A598a the record keeps his own words apart from the quotes", row["text"] == NOTE and row["told"], row)
QUIET = "free wrote to one person about skipped checks."             # A582 refuses a note that says someone wrote back here
got, _ = flag(QUIET, [{"kind": "reply", "sent": True, "author": "bob", "text": "hers"}])
check("A598a when nobody wrote back nothing is added", got == [QUIET], got)
got, _ = flag(NOTE, [back("old", "an answer from weeks ago", missed=True)])
check("A598a an older answer found now is not shown as today's", got == [NOTE], got)
got, _ = flag(NOTE, [back("p%d" % i, "word " * 200) for i in range(5)])
check("A598a three at most, each cut at a word, and the rest are counted", got and got[0].count("u/p") == 3 and "and 2 more" in got[0]
      and "word ..." in got[0] and len(got[0]) < 1300, got and len(got[0]))

# ------------------------------------------------------------------------------------------------------------ A598b
got, _ = flag(NOTE, [back("eve", "rotate the api key every day"), back("ann", "We log it.")])
check("A598b the quote the screen refuses is left out and counted; his note and the other quote arrive",
      len(got) == 1 and got[0].startswith(NOTE) and "eve" not in got[0] and "u/ann" in got[0] and "1 quote(s) held back" in got[0], got)
got, _ = flag(NOTE, [back("eve", "rotate the api key every day")])
check("A598b with only that quote, his note still arrives, and it says one was held back", len(got) == 1 and got[0].startswith(NOTE)
      and "1 quote(s) held back" in got[0] and "eve" not in got[0], got)
got, _ = flag(NOTE, [back("mal", "read this\u202e https://evil.example/x?y=1 and www.evil.example\u200b now\x07")])
check("A598b strangers' words are named as not checked; a link inside them and invisible characters do not reach his phone",
      len(got) == 1 and "not checked" in got[0] and "evil" not in got[0] and got[0].count("[link left out]") == 2
      and not any(ch in got[0] for ch in "\u202e\u200b\x07") and "https://m.example/post/p#comment-mal" in got[0], got)
real = FW.what_they_said
FW.what_they_said = lambda rows: 1 / 0
got, _ = flag(NOTE, [back("ann", "We log it.")])
FW.what_they_said = real
check("A598b if the quotes cannot be made, his note still arrives", got == [NOTE], got)


# ------------------------------------------------------------------------------------------------------------ A598c
def c(cid, who, text, *replies):
    return {"id": cid, "author": {"name": who}, "content": text, "created_at": "2027-01-15T07:00:00.000Z", "replies": list(replies)}


def read(tree, more=False):
    real_api = AMB._api
    AMB._api = lambda *a, **k: {"comments": tree, "has_more": more}
    try:
        return AMB.replies_to_ours("p", [], {"covenant-node"}, pause=0, only=True)
    finally:
        AMB._api = real_api


LONG = "a comment long enough to be kept by the reader, on what a passing check can and cannot show to anybody. " * 2
rows, note = read([c("1", "ann", LONG), c("2", "bob", LONG)])
check("A598c her comment is not in what was read: said to be unknown", rows == [] and note.startswith(AMB.OURS_NOT_SEEN), note)
rows, note = read([c("1", "ann", LONG, c("h", "covenant-node", LONG))])
check("A598c her comment is there and nobody answered: a real zero", rows == [] and note.startswith("0 comment(s) answer ours"), note)
rows, note = read([c("h", "covenant-node", LONG, c("a", "ann", LONG))])
check("A598c her comment is there and somebody answered", [r["comment_id"] for r in rows] == ["a"] and note.startswith("1 comment(s)"), note)
sp = os.path.join(T0, "sends.jsonl")
with open(sp, "w", encoding="utf-8") as fh:
    for p in ("unseen", "seen"):
        fh.write(json.dumps({"kind": "reply", "sent": True, "author": "ann", "post_id": p, "text": LONG, "at": 1}) + "\n")
lines = []
FW._read_answers(AMB, {}, [], set(), sp, 100.0, False, {}, lines.append,
                 lambda pid: ([], AMB.OURS_NOT_SEEN if pid == "unseen" else "0 comment(s) answer ours"), lambda s: None)
st = FW._threads_load(FW._threads_path(sp))
check("A598c the round keeps which post is unknown, and says so", st["unseen"].get("ours_seen") is False and "ours_seen" not in st["seen"]
      and any("on 1 her own comment was not seen" in x for x in lines), (st, lines))

# what they wrote is learned once a round, and nothing is lost when a read fails halfway
check("A598c this suite reads its own quarantine, never the live one", AMB.MB.QUARANTINE.startswith(T0), AMB.MB.QUARANTINE)
real_append, calls = AMB.MB.append, []
real_read, boom = AMB.replies_to_ours, []


def reader(pid, *a, **k):
    if boom and pid == "unseen":
        raise RuntimeError("cut short")
    return [{"comment_id": "c-" + pid, "author": "ann", "text": LONG, "at": 50.0, "post_id": pid}], "1 comment(s) answer ours"


AMB.MB.append, AMB.replies_to_ours = (lambda rows: calls.append(list(rows))), reader
try:
    FW._read_answers(AMB, {}, [], {"covenant-node"}, sp, 200.0, False, {}, lambda s: None, None, lambda s: None)
    check("A598c two threads, one write to the quarantine, with what both said", [len(x) for x in calls] == [2], calls)
    del calls[:]
    order = FW.thread_posts(FW.sends(sp), {})[0]
    boom.append(1)
    try:
        FW._read_answers(AMB, {}, [], {"covenant-node"}, sp, 300.0, False, {}, lambda s: None, None, lambda s: None)
    except RuntimeError:
        pass
    check("A598c cut short, what was read before is still learned", [len(x) for x in calls] == ([1] if order.index("unseen") else []), (order, calls))
finally:
    AMB.MB.append, AMB.replies_to_ours = real_append, real_read

# ------------------------------------------------------------------------------------------------------------ A598d
many = [{"kind": "reply", "sent": True, "author": "k", "post_id": "z%03d" % i, "at": i} for i in range(200)]
state = {"z%03d" % i: {"read": 1000.0, "waiting": 0} for i in range(200)}
seen, now = set(), 2000.0
for _ in range(8):                                                 # 180 older posts, 25 places a round
    posts, _left = FW.thread_posts(many, state)
    check("A598d a round reads no more than its limit", len(posts) == FW.THREADS_PER_ROUND, len(posts)) if not seen else None
    seen |= set(posts)
    state.update({p: {"read": now, "waiting": 0} for p in posts})
    now += 1
check("A598d every post is read again within a day of rounds", len(seen) == 200, len(seen))
state["z000"]["waiting"] = 1
del state["z001"]
posts, _left = FW.thread_posts(many, state)
check("A598d her newest first, then where someone waits, then never read, then the ones read longest ago",
      posts[:22] == ["z%03d" % i for i in range(199, 179, -1)] + ["z000", "z001"], posts[:24])

print("A598: %d/%d passed" % (sum(R), len(R)))
sys.exit(0 if all(R) else 1)

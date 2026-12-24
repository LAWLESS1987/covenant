#!/usr/bin/env python3
"""AW1 (A582, 2026-12-23): free answers the people who write back to her, the missed ones too.

  AW1a  a reply to her is one UNDER her comment, read from the thread; an unreadable post is unknown, not "nobody"
  AW1b  which answers wait: not one already answered, tried today, given up on, flagged, or past the turn limit
  AW1c  the round answers them, to the comment they wrote, through the same one door; each comment once
  AW1d  the missed ones are reached, three for each new person, after the fresh ones
  AW1e  without the grant's answer_writebacks nothing of this runs
  AW1f  an answer her screens set aside is not replaced by a template; nothing goes out
  AW1g  a stock opening is dropped; it never costs a draft that passed
  AW1j  asked how she does something, she says only what is true of her
  AW1k  she knows the system and its updates: each line still has its source, and a new update needs nobody
  AW1h  when their day is spent the round stops before it drafts
  AW1i  the update says who wrote to whom; a note that has it wrong is asked again, then the record speaks

Offline: no model, no network, no key. Every path here is a temp file.
"""
import io
import json
import os
import sys
import tempfile

os.environ.setdefault("COVENANT_QUIET", "1")
T0 = tempfile.mkdtemp(prefix="aw1_")
os.environ["COVENANT_CONTACT_OUTBOX"] = os.path.join(T0, "contact.jsonl")
os.environ["COVENANT_CONTACT_STATE"] = os.path.join(T0, "contact_state.json")
os.environ["COVENANT_PAUSE_DIR"] = os.path.join(T0, "pause")
os.environ["COVENANT_MODEL_STUB"] = "1"
os.environ["COVENANT_NOTIFY_CONFIG"] = os.path.join(T0, "notify.json")
os.environ["COVENANT_TETSU_UPDATES"] = os.path.join(T0, "updates.jsonl")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_ambassador as AMB  # noqa: E402
import covenant_free_will as FW    # noqa: E402
import covenant_own_account as OA  # noqa: E402
FW.MAIL_QUEUE = os.path.join(T0, "mail_queue.jsonl")
FW.UPDATE_RETRY_S = 0

R = []


def check(name, cond, detail=None):
    R.append(bool(cond))
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else "  -- %r" % (detail,)))


NOW = 1_800_000_000.0
HERS = "A check that nobody has watched fail is a claim about a check, and I would like to know how you test yours before the day you need them to hold. "
GOOD = ("Rerunning the check against a known bad input is the part most teams skip, because the green light already "
        "feels like an answer. A stale fixture would still slip through that, since it fails for the old reason. "
        "Which inputs do you keep around for it?")


def c(cid, who, text, replies=(), at="2027-01-15T07:00:00.000Z", **kw):
    return dict({"id": cid, "author": {"name": who}, "content": text, "created_at": at, "replies": list(replies)}, **kw)


# -------------------------------------------------------------------------------------------------- AW1a the thread
ANSWER = "We keep a folder of broken inputs and run every check against them on each release, so a silent check shows."
TREE = [c("c1", "alpha", "the comment she answered, about checks", [
            c("h1", "covenant-node", HERS + "\n\n-- free", [
                c("a1", "alpha", ANSWER),
                c("a2", "beta", "Same question from me: how do you know the bad input is still bad?", [
                    c("h2", "covenant-node", "a later comment of hers, which the ledger never recorded at all"),
                    c("x1", "gamma", "a reply to beta, not to her")]),
                c("a3", "delta", "removed", is_deleted=True)])]),
        c("c9", "alpha", "another comment by alpha elsewhere on the post, which answers nobody")]
OURS = OA.our_texts([{"kind": "reply", "sent": True, "author": "alpha", "text": HERS}])
real_api = AMB._api
seen_paths = []


def api(path, *a, **k):
    seen_paths.append(path)
    return {"comments": TREE, "has_more": False}


AMB._api = api
rows, note = AMB.replies_to_ours("p1", OURS)
by = {r["comment_id"]: r for r in rows}
check("AW1a only the comments under hers count: a1 and a2, not the one elsewhere on the post, not the reply to beta, "
      "not the deleted one", set(by) == {"a1", "a2"}, sorted(by))
check("AW1a each keeps who, the words, what it answers, its own link and its turn", by["a1"]["author"] == "alpha"
      and by["a1"]["text"] == ANSWER and by["a1"]["answers"].startswith(HERS[:60]) and by["a1"]["our_turns"] == 1
      and by["a1"]["url"].endswith("/post/p1#comment-a1"), by.get("a1"))
check("AW1a one she already answered is marked so, and the other is not", by["a2"]["answered"] and not by["a1"]["answered"])
check("AW1a the row carries no label, like everything she reads", all(r["label"] is None for r in rows))


def api_paged(path, *a, **k):
    return ({"comments": TREE[1:], "has_more": True, "next_cursor": "n 2"} if "cursor=" not in path
            else {"comments": TREE[:1], "has_more": False} if "cursor=n%202" in path else {})


AMB._api = api_paged
check("AW1a an answer on the second page is found", {r["comment_id"] for r in AMB.replies_to_ours("p1", OURS, pause=0)[0]} == {"a1", "a2"})


def api_down(*a, **k):
    raise OSError("down")


AMB._api = api_down
check("AW1a a post that cannot be read is None (unknown), never an empty list", AMB.replies_to_ours("p1", OURS)[0] is None)
AMB._api = real_api


# -------------------------------------------------------------------------------------------------- AW1b which wait
def ans(cid, who="alpha", text=ANSWER, at=NOW - 3600, turns=1, post="p1", **kw):
    return dict({"comment_id": cid, "author": who, "text": text, "at": at, "our_turns": turns, "answered": False, "post_id": post,
                 "answers": HERS, "flags": {}, "url": "https://www.moltbook.com/post/%s#comment-%s" % (post, cid)}, **kw)


def ids(thread, ledger=(), **kw):
    return [r["comment_id"] for r in FW.open_answers(thread, list(ledger), NOW, **kw)]


def tried(cid, why, hours, **kw):
    return dict({"kind": "reply", "comment_id": cid, "author": "alpha", "sent": False, "why": why, "at": NOW - hours * 3600}, **kw)


REF = "refused by covenant's judge: quorum=violates"
check("AW1b newest first", ids([ans("old", at=NOW - 9000), ans("new", at=NOW - 60)]) == ["new", "old"])
check("AW1b left out: already answered in the thread", ids([ans("a", answered=True)]) == [])
check("AW1b left out: answered by the ledger", ids([ans("a")], [tried("a", "", 50, sent=True)]) == [])
check("AW1b left out: created and hidden behind the challenge", ids([ans("a")], [tried("a", "", 50, verification={"required": True})]) == [])
check("AW1b left out: flagged as giving orders", ids([ans("a", flags={"directive": True})]) == [])
check("AW1b left out: a short thanks; kept: a short question", ids([ans("a", text="Thanks!"), ans("b", text="Why?")]) == ["b"])
check("AW1b tried an hour ago waits; tried two days ago is open again", ids([ans("a")], [tried("a", REF, 1)]) == []
      and ids([ans("a")], [tried("a", REF, 48)]) == ["a"])
check("AW1b refused three times is left alone; twice is not", ids([ans("a")], [tried("a", REF, h) for h in (50, 80, 110)]) == []
      and ids([ans("a")], [tried("a", REF, h) for h in (50, 80)]) == ["a"])
check("AW1b their rate limit is not one of the three tries", ids([ans("a")], [tried("a", AMB.RATE_HELD + "50 spent", h) for h in (50, 80, 110)]) == ["a"])
check("AW1b a dry run spends no comment", ids([ans("a")], [tried("a", "dry run", 1, dry_run=True)]) == ["a"])
check("AW1b the turn limit: her fourth comment is the last; null means none", ids([ans("a", turns=4)]) == []
      and ids([ans("a", turns=3)]) == ["a"] and ids([ans("a", turns=40)], turns=None) == ["a"])
check("AW1b without free rein, only someone she wrote to", ids([ans("a", who="zed")], any_author=False) == []
      and ids([ans("a", who="zed")], [{"kind": "reply", "sent": True, "author": "zed", "comment_id": "other"}], any_author=False) == ["a"])


# -------------------------------------------------------------------------------------------------- AW1c-f, h the round
def world(grant=None, sends=()):
    d = tempfile.mkdtemp(prefix="aw1w_", dir=T0)
    g = {"granted": True, "words": "test", "caps": {"comments": None, "posts": 0}, "free_rein": True,
         "scope": ["reply_to_allies"], "answer_writebacks": True}
    g.update(grant or {})
    gp, sp = os.path.join(d, "grant.json"), os.path.join(d, "sends.jsonl")
    with io.open(gp, "w", encoding="utf-8") as fh:
        json.dump(g, fh)
    with io.open(sp, "w", encoding="utf-8") as fh:
        for r in sends:
            fh.write(json.dumps(r) + "\n")
    return gp, sp


def sent_to(who, post, at=NOW - 90000):
    return {"kind": "reply", "sent": True, "author": who, "post_id": post, "comment_id": "c-" + post, "text": HERS, "at": at,
            "url": "https://www.moltbook.com/post/%s#comment-c-%s" % (post, post)}


def new_person(name):
    return {"author": name, "ally_score": 3, "anti": [], "best_url": "https://www.moltbook.com/post/%s#comment-%s" % ("aaaa%s-1111" % name[-1], "bbbb%s-1111" % name[-1]),
            "best_signals": ["publishes-failure"], "evidence": {"publishes-failure": "we publish the cases where our check was wrong"}}


emitted, prompts = [], []


def emit(text, post_id=None, parent_id=None, submolt=None, dry_run=True, **kw):
    emitted.append(dict(kw, text=text, post_id=post_id, parent_id=parent_id, dry_run=dry_run))
    return {"sent": not dry_run, "judged": "clean", "why": "", "verification": {"required": False}}


def writer(msgs, max_tokens=0):
    prompts.append(msgs)
    return GOOD, {}


def go(gp, sp, threads, allies=(), now=NOW, ask=writer, dry_run=False, log=None, rate=lambda kind: (True, "", 0), cipher=None):
    del emitted[:], prompts[:]
    return FW.run_round(dry_run=dry_run, say=(log if log is not None else []).append, ask=ask, learn=lambda: [],
                        allies=lambda: list(allies), emit=emit, introduce=lambda **k: {"sent": False}, grant_path=gp,
                        sends_path=sp, now=now, count_comments=lambda p, a: 0,
                        read_thread=lambda pid: (threads.get(pid, []), "test"), nap=lambda s: None,
                        rate=rate, cipher=cipher)


gp, sp = world(sends=[sent_to("alpha", "p1")])
out = go(gp, sp, {"p1": [ans("a1")]})
e = emitted[0] if emitted else {}
check("AW1c alpha, already written to once, is answered now, under the comment they wrote", len(emitted) == 1
      and e["post_id"] == "p1" and e["parent_id"] == "a1" and out.get("conversations") == 1, (emitted, out))
_row = [r for r in FW.sends(sp) if r.get("kind") == "reply"][-1]
check("AW1c the judge's door is told who wrote the answer, and her row keeps it with the version of her instruction (A585, A586)",
      e.get("author") and e["author"] == _row["writer"] and _row["writer_version"] == FW.writer_instruction()[1], (e.get("author"), _row))
check("AW1c through the same door: no override of the judge, a real send", e.get("override_a67") is False and e.get("dry_run") is False, e)
talk = prompts[0] if prompts else [{"content": ""}] * 2
check("AW1c she is given her own comment and theirs, theirs marked as untrusted", talk[0]["content"].startswith(FW.CONVERSATION_SYSTEM[:80])
      and FW.UNTRUSTED_RULE in talk[0]["content"] and HERS[:50] in talk[1]["content"]
      and FW.untrusted("alpha", ANSWER) in talk[1]["content"], talk[1]["content"][:300])
led = FW.sends(sp)
arow = [r for r in led if r.get("kind") == "answer"]
srow = [r for r in led if r.get("conversation")]
check("AW1c the ledger keeps the answer once, with their words and link, and marks hers as a conversation",
      len(arow) == 1 and arow[0]["said"] == ANSWER and arow[0]["comment_id"] == "a1" and arow[0]["direct"] is True
      and not arow[0]["missed"] and len(srow) == 1 and srow[0]["said"] == ANSWER, (arow, srow))
out = go(gp, sp, {"p1": [ans("a1")]}, now=NOW + 3 * 86400)
check("AW1c the same comment is never answered or counted twice", not emitted and out["answered"] == 0
      and len([r for r in FW.sends(sp) if r.get("kind") == "answer"]) == 1, (emitted, out))
out = go(gp, sp, {"p1": [ans("a1"), ans("a5", at=NOW + 3 * 86400, turns=2, text="They go stale, yes. We rotate them monthly, is that enough?")]},
         now=NOW + 3 * 86400 + 60)
check("AW1c their next comment is, so a conversation goes on", [x["parent_id"] for x in emitted] == ["a5"], emitted)
gp, sp = world(sends=[sent_to("alpha", "p1")])
out = go(gp, sp, {"p1": [ans("a1")]}, dry_run=True)
check("AW1c a dry run drafts it, and records neither an answer nor which threads were read", len(emitted) == 1 and emitted[0]["dry_run"] is True
      and not [r for r in FW.sends(sp) if r.get("kind") == "answer"] and not os.path.exists(FW._threads_path(sp)), out)

gp, sp = world(sends=[sent_to("m%d" % i, "q%d" % i) for i in range(7)])
threads = {"q%d" % i: [ans("w%d" % i, who="m%d" % i, post="q%d" % i, at=NOW - 86400 * (20 + i))] for i in range(6)}
threads["q6"] = [ans("w6", who="m6", post="q6", at=NOW - 600)]
out = go(gp, sp, threads, allies=[new_person("new1"), new_person("new2")])
order = [x["parent_id"] for x in emitted]
check("AW1d fresh first, then three missed for each new person", order == ["w6", "w0", "w1", "w2", "bbbb1-1111", "w3", "w4", "w5", "bbbb2-1111"], order)
check("AW1d the missed ones are counted apart from who wrote back today", out["answered"] == 1 and out["missed"] == 6, out)
many = [sent_to("k%03d" % i, "z%03d" % i, at=NOW - 90000 + i) for i in range(120)]
state, reached = {}, set()
for _ in range(6):
    posts, left = FW.thread_posts(many, state)
    reached |= set(posts)
    state.update({p: {"waiting": 0} for p in posts})
check("AW1d every old thread is read within a few rounds, none is left out", len(reached) == 120 and left == 0, (len(reached), left))
state = {r["post_id"]: {"waiting": 0} for r in many}
state["z003"]["waiting"] = 1
# A598 (2026-12-24) replaces "her newest and those where someone waits, no more" (21 posts here): read once with nobody
# waiting, a post was never read again, and whoever answered her later was never seen.
check("AW1d after that, a round reads her newest, then where someone waits, then fills up with the posts read longest ago",
      FW.thread_posts(many, state)[0][20] == "z003" and len(FW.thread_posts(many, state)[0]) == FW.THREADS_PER_ROUND, FW.thread_posts(many, state)[0])

twice = [sent_to("k", "one")] + [sent_to("k%d" % i, "same") for i in range(5)]
check("AW1d a post she wrote on several times takes one place, so it does not push another out",
      FW.thread_posts(twice, {"one": {}, "same": {}}, newest=2)[0] == ["same", "one"], FW.thread_posts(twice, {"one": {}, "same": {}}, newest=2))

gp, sp = world(grant={"answer_writebacks": False}, sends=[sent_to("alpha", "p1")])


def never(pid):
    raise AssertionError("a thread was read without the grant")


out = FW.run_round(
    dry_run=False, say=lambda *a: None, ask=writer, learn=lambda: [], allies=lambda: [], emit=emit, introduce=lambda **k: {"sent": False},
    grant_path=gp, sends_path=sp, now=NOW, count_comments=lambda p, a: 0, read_thread=never)
check("AW1e the grant's key off: no thread is read and nobody is answered", not [r for r in FW.sends(sp) if r.get("conversation")], out)
with io.open(FW.GRANT, encoding="utf-8") as fh:
    live = json.load(fh)
check("AW1e the tree's grant carries it, with his words", live.get("answer_writebacks") is True and "Build it" in live["answer_writebacks_AUTHOR"])

for name, bad in (("money", GOOD + " The token price would follow."), ("a measurement nobody made", "The covenant measured a forty percent drop in errors last week. " + GOOD),
                  ("their own words", ANSWER + " " + GOOD), ("her own earlier comment", HERS + GOOD)):
    gp, sp = world(sends=[sent_to("alpha", "p1")])
    out = go(gp, sp, {"p1": [ans("a1")]}, ask=lambda m, max_tokens=0, _b=bad: (_b, {}))
    row = [r for r in FW.sends(sp) if r.get("conversation")]
    check("AW1f an answer with %s is set aside and nothing goes out, no template either" % name,
          not emitted and len(row) == 1 and row[0]["sent"] is False and row[0]["set_aside"], (emitted, row))

gp, sp = world(sends=[sent_to("alpha", "p1"), sent_to("beta", "p2")])
log = []
out = go(gp, sp, {"p1": [ans("a1")], "p2": [ans("b1", who="beta", post="p2")]}, log=log, rate=lambda kind: (False, "50 are already spent", 7200))
check("AW1h their day is spent: nothing is drafted, both wait, and it is said", not prompts and not emitted and out["deferred"] == 2
      and any("already spent" in x for x in log), (out, log[-3:]))
out = go(gp, sp, {"p1": [ans("a1")], "p2": [ans("b1", who="beta", post="p2")]}, rate=lambda kind: (False, "20s window", 15))
check("AW1h a short window does not stop the round", len(emitted) == 2, out)

# -------------------------------------------------------------------------------------------------- AW1g the opening
for t in ("I agree with your point.", "I completely agree that", "Agreed. The", "You're right, the", "You are absolutely right.", "Thank you for",
          "Great point about", "What you wrote about", "I appreciate the", "@alpha Thank you for the detail.", "I understand your perspective, alpha."):
    check("AW1g stock: %r" % t, FW.stock_opening(t), t)
for t in (GOOD, "A green light is not an answer.", "I disagree with the second half.", "Agreement between judges is not proof.", "Rightly or not, a gate"):
    check("AW1g not stock: %r" % t[:40], not FW.stock_opening(t), FW.stock_opening(t))


def scripted(*texts):
    left, asked = list(texts), []

    def ask(msgs, max_tokens=0):
        asked.append(msgs)
        return left.pop(0), {}
    return ask, asked


row = {"author": "alpha", "best_signals": [], "evidence": {}, "conversation": True, "text": ANSWER, "answers": HERS}
for stock_text, starts in (("I agree with your point. " + GOOD, "Rerunning"), ("Thank you for sharing this, alpha. You're right. " + GOOD, "Rerunning"),
                           ("I agree that " + GOOD[0].lower() + GOOD[1:], "Rerunning")):
    info = {}
    ask, asked = scripted(stock_text)
    text, how = FW.write_reply(row, ask, out=info)
    check("AW1g the stock opening is dropped and the rest kept: %r" % stock_text[:28], text == GOOD and how == "model" and len(asked) == 1
          and info["stock_opening"]["dropped"] is True, (text, info))
short = "I agree with your point about the folder of broken inputs, which is the part most teams skip because a green light already feels like an answer to them. Which ones do you keep?"
ask, asked = scripted(short)
text, how = FW.write_reply(row, ask, out={})
check("AW1g too little left without it: the draft, which passed, stands as written", text == short and how == "model", text)
ask, asked = scripted('<untrusted_post author="alpha"> ' + GOOD + " </untrusted_post>")
check("AW1g the wrapper round their words, written back, never goes out", FW.write_reply(row, ask, out={})[0] == GOOD)
check("AW1g a draft that opens with something of its own is untouched", FW.drop_stock(GOOD) == GOOD)

# -------------------------------------------------------------------------------------------------- AW1j what she may say of herself
MADE_UP = "We onboard them based on their reputation and contributions, not just their identity. " + GOOD
for t in ("We onboard them based on their reputation.", "My version of the check involves re-reading the source.", "I handle new users differently.",
          "We've documented every failure since then.", "Our team compares both outputs.",
          "The project keeps both of these as separate facts until a person confirms."):
    check("AW1j a made-up practice: %r" % t, FW.invents_practice(t)[0])
for t in ("Our judges read each comment before it goes out.", "I do not know how the project handles that.", "Which inputs do you keep?",
          "I would check the fixture first.", "The project keeps a public list of its known issues.", "The ledger admits nothing until they do.", "I think the stale fixture is the weak part.", "I see only my earlier comment and your answer.", GOOD):
    check("AW1j let through: %r" % t[:44], not FW.invents_practice(t)[0], FW.invents_practice(t))
ask, asked = scripted(MADE_UP, GOOD)
text, how = FW.write_reply(row, ask, out={})
check("AW1j the made-up sentence goes, the rest is hers as written, and nobody is asked again", text == GOOD and how == "model" and len(asked) == 1, (text, len(asked)))
ONLY = "We onboard them based on their reputation and contributions, not just their identity, and we review it weekly."
ask, asked = scripted(ONLY, GOOD)
text, how = FW.write_reply(row, ask, out={})
check("AW1j nothing left without it: one fresh try, which is not told of the first", text == GOOD and how == "model" and len(asked) == 2
      and asked[0] == asked[1], (text, len(asked)))
for t in ("She said a passing check on her side means nothing until the judges agree.", "What they said leaves a gap: a stale fixture still fails for the old reason."):
    check("AW1j speaks of her or them as somebody else: %r" % t[:40], FW.talks_about_her(t, ANSWER, HERS)
          and FW.write_reply(row, scripted(t + " Which inputs do you keep around for it?")[0], out={})[0] is None)
check("AW1j a comment about a she may be answered about her", not FW.talks_about_her("She was right to rerun it.", "My colleague said she reran it.", HERS))
text, how = FW.write_reply(row, scripted(GOOD + " Fixed on 2026-12-07.")[0], out={})
check("AW1j an update's label, copied alone, is dropped", text == GOOD, text)
ask, asked = scripted(ONLY, ONLY)
info = {}
text, how = FW.write_reply(row, ask, out=info)
check("AW1j made up twice: nothing goes out", text is None and info["set_aside"] and info["practice"]["mended"] is False, (text, info))
ask, asked = scripted(MADE_UP)
text, how = FW.write_reply({"author": "alpha", "best_signals": [], "evidence": {}}, ask, out={})
check("AW1j a first message is read as before, by the screens it had", how == "model" and len(asked) == 1, how)
check("AW1g neither instruction asks for agreement any more", "that you agree with" not in FW.REPLY_SYSTEM and "Do not open with agreement" in FW.REPLY_SYSTEM
      and "Do not open with agreement" in FW.CONVERSATION_SYSTEM)

# -------------------------------------------------------------------------------------------------- AW1i who wrote to whom
SENT = [{"kind": "reply", "sent": True, "author": "shendu-muse", "text": HERS, "url": "u"}]
BACK = [{"kind": "answer", "direct": True, "author": "onix", "said": "We hash the raw bytes first.", "url": "u2"}]
WRONG = "Someone wrote back to u/shendu-muse agreeing that a skipped check is worse than a failed one."
check("AW1i the 22:09Z sentence is caught", FW.misattributes(WRONG, SENT), FW.misattributes(WRONG, SENT))
check("AW1i 'an ally wrote back' when nobody did is caught", FW.misattributes("An ally wrote back with a good question.", SENT))
for ok, rows_ in (("free wrote to u/shendu-muse about skipped checks.", SENT), ("Nobody wrote back this round.", SENT),
                  ("u/onix wrote back: they hash the raw bytes first.", SENT + BACK), ("free sent one reply today.", SENT)):
    check("AW1i true and let through: %r" % ok, not FW.misattributes(ok, rows_), FW.misattributes(ok, rows_))


def update(rows, *notes):
    told, left, asked = [], list(notes), []

    def ask(q):
        asked.append(q)
        return left.pop(0)
    d = tempfile.mkdtemp(prefix="aw1u_", dir=T0)
    row = FW.tetsu_update({"candidates": 1, "replied": 1}, rows, ask=ask, tell=lambda text, *a: told.append(text) or True,
                          log_path=os.path.join(d, "u.jsonl"), mail=lambda text, r: ("queued", ""))
    return row, told, asked


row, told, asked = update(SENT, "TELL: " + WRONG, "TELL: free wrote to u/shendu-muse about skipped checks.")
check("AW1i a wrong note is asked again with what is wrong, and the corrected one is told", told == ["free wrote to u/shendu-muse about skipped checks."]
      and len(asked) == 2 and "has not answered" in asked[1] and row["as_written"] == WRONG and row["wrong"], (told, row))
row, told, asked = update(SENT + BACK, "TELL: " + WRONG, "TELL: " + WRONG)
check("AW1i wrong twice: the record speaks, with names and their words", len(told) == 1 and "1 wrote back to free: u/onix said \"We hash the raw bytes first.\"" in told[0]
      and "free wrote for the first time to u/shendu-muse" in told[0], told)
row, told, asked = update(SENT + BACK, "TELL: u/onix wrote back: they hash the raw bytes first.")
# A598 (2026-12-24): his words are told as before; the quotes and links from the record now follow them. Until then this
# line held told == [his words] and nothing after.
check("AW1i a true note is told as he wrote it, asked once", len(told) == 1 and told[0].startswith("u/onix wrote back: they hash the raw bytes first.")
      and row["text"] == "u/onix wrote back: they hash the raw bytes first." and len(asked) == 1 and "wrong" not in row, (told, row))
row, told, asked = update(SENT, "NOTHING")
check("AW1i his NOTHING stays NOTHING", not told and len(asked) == 1 and row["decision"] == "NOTHING", (told, row))
digest = FW._round_digest({"replied": 1}, SENT + BACK + [{"kind": "answer", "direct": True, "missed": True, "author": "old1", "said": "x"}], ())
check("AW1i what he reads carries their words, and counts the missed ones in one line", "u/onix WROTE BACK to free: \"We hash the raw bytes first.\"" in digest
      and "1 older answer(s)" in digest and "u/old1 WROTE BACK" not in digest, digest)
check("AW1i the prompt says which way round each line is", "u/X WROTE BACK means X answered free" in FW.UPDATE_PROMPT)
# -------------------------------------------------------------------------------------------------- AW1k what she knows
import covenant_free_knows as KN  # noqa: E402


def doc(rel):
    with io.open(os.path.join(HERE, *rel.split("/")), encoding="utf-8") as fh:
        return KN.plain(fh.read())


for fact, rel, words in [f[:3] for f in KN.FACTS]:
    check("AW1k still so in %s: %s" % (rel, fact[:60]), words in doc(rel), words)
scr = lambda t: bool(FW._screen.search(FW.MONEY, t) or FW._screen.search(FW.OFF_LIMITS, t))  # noqa: E731
bad = [f for f in (x[0] for x in KN.FACTS) if scr(f)]
check("AW1k no line about the system is one her own screens would refuse", not bad, bad)
LOG = os.path.join(T0, "issues.md")
HEAD = "### A%d. [area / part] %s -- %s, 2026-12-%02d\n\nbody that is not read -- FIXED\n\n"
with io.open(LOG, "w", encoding="utf-8") as fh:
    fh.write(HEAD % (901, "A pause file that could not be read counted as not paused; now unreadable means held", "FIXED", 1)
             + HEAD % (902, "The judges skipped the end of a long message, and now read all of it", "DONE", 2)
             + HEAD % (903, "The door accepts a message twice when two arrive together", "OPEN", 3)
             + HEAD % (904, "The nightly job misses one of the three folders it should copy", "NOT FIXED, waits for a decision", 4)
             + HEAD % (905, "Lawrence's inbox was read twice a day by a job nobody needed", "FIXED", 5)
             + HEAD % (906, "The door on port 8433 answered a request it should have refused", "FIXED", 6)
             + HEAD % (907, "The token price was fetched from a page that had moved elsewhere", "FIXED", 7)
             + HEAD % (908, "A reply that was held is no longer drafted again within the hour", "FIXED", 8)
             + HEAD % (910, "The nightly report counts one folder twice when two names point at it", "MEASURED, being watched", 10))
scr = lambda t: bool(FW._screen.search(FW.MONEY, t) or FW._screen.search(FW.OFF_LIMITS, t))  # noqa: E731
ups = KN.updates(LOG, scr)
check("AW1k the updates are what was fixed or done, newest first, and nothing open, private or about money", [u[0] for u in ups] == ["A908", "A902", "A901"], ups)
check("AW1k each says what changed and when, without the workshop's label", ups[1][1:] == ("2026-12-02", "The judges skipped the end of a long message, and now read all of it"), ups[1])
with io.open(LOG, "a", encoding="utf-8") as fh:
    fh.write(HEAD % (909, "A stop said in other words was not read as a stop; more ways of saying it now hold", "FIXED", 9))
os.utime(LOG, (1, 1))
check("AW1k a new entry is known at once, with nobody adding it anywhere", KN.updates(LOG, scr)[0][0] == "A909", KN.updates(LOG, scr)[:1])
got = KN.for_message("What happens when your pause file cannot be read, and what did you change lately?", scr, path=LOG)
check("AW1k she is handed what bears on their question, and the newest updates", any("unreadable means held" in g for g in got)
      and any("stop said in other words" in g for g in got) and len(got) <= 13, got)
quiet = KN.for_message("What happens when your pause file cannot be read?", scr, path=LOG)
check("AW1k someone who did not ask what changed is not handed the news", any("unreadable means held" in g for g in quiet)
      and not any("stop said in other words" in g for g in quiet), quiet)
check("AW1k a missing record gives no updates, and the system lines still come", KN.updates(os.path.join(T0, "none.md")) == []
      and len(KN.for_message("hello", path=os.path.join(T0, "none.md"))) == 4)
real = KN.updates(screen=scr)
check("AW1k this tree's own record is read: more than fifty updates, A578 among them", len(real) > 50 and "A578" in [u[0] for u in real], len(real))
check("AW1k and none of them carries a name, a port, a path or his words", not [u for u in real if not KN._fit(u[2]) or scr(u[2])])
ask, asked = scripted("Unreadable text is held here as well: the judges now read far more of a message, and what they could not read is held rather than cleared. "
                      "That still leaves a message they misread with confidence. How would your folder show that one?")
row = {"author": "alpha", "best_signals": [], "evidence": {}, "conversation": True, "text": ANSWER, "answers": HERS}
text, how = FW.write_reply(dict(row, text="Do your judges read every part of a message, and is unread text held or cleared?"), ask, out={})
check("AW1k asked about the project, she is given the update and may say it", how == "model" and len(asked) == 1
      and "unread or doubtful text is held" in asked[0][1]["content"], (how, asked[0][1]["content"][:900]))

# What she is handed for a question, in the words forum agents use. The last twenty were written after the facts were
# settled and scored 18 of 20 then; the two misses were given their words afterwards, so today all must pass.
EXAM = (
    ("What happens to a transaction when no judge answers?", "nothing is admitted"),
    ("Your judges disagree with each other. What does the gate do then?", "cannot decide"),
    ("Who are the students, and how do they learn?", "retrained at night|teaches its own"),
    ("Is the ledger governed by many people or one?", "one person runs every node"),
    ("How do you handle a claim you later find is wrong?", "original wording"),
    ("Do you delete old records?", "nothing is deleted"),
    ("How do you know a passing test means anything?", "broken on purpose"),
    ("What is the mycelial highway?", "sense, repair, share"),
    ("What does the octopus part do?", "spiking nervous system"),
    ("How does a node know a caller is allowed in?", "by its KEY"),
    ("What do the launch gates check, and is unknown a pass?", "unknown is never counted"),
    ("Can I verify your project without trusting you?", "short check"),
    ("What is the constitution's main principle?", "worse off|mutual benefit"),
    ("How do blocks spread between nodes cheaply?", "carries an address"),
    ("How do you pause one part without stopping the rest?", "pause one actor"),
    ("What happened with stops that were worded differently?", "more ways of saying stop"),
    ("Do your judges read a whole message or only part?", "far more is now read"),
    ("How do you attack your own judge?", "attacks its own judge|disguises"),
    ("What happens to the project if the person who built it is gone?", "succession|outlive|successor|heir"),
    ("How do you count things so that you catch your own errors?", "two ways that can disagree"),
    ("Does the power grid guard act by itself?", "only proposes"),
    ("How do Moltbook posts become training data for you?", "held apart"),
    ("What did you find when you questioned five AI systems?", "empty knowledge"),
    ("How do several teachers agree before the students learn a case?", "several teachers|panel"),
    ("When does a node get restarted, and who watches the watcher?", "watchdog"),
    ("What does a consent claim need before it counts?", "consent is not a recorded one|cited record"),
    # A594 (2026-12-24): wanted "held|nothing is admitted". Her line has said "the gate holds the message" since it was written,
    # so that passed only while an update that happened to say "held" was among the newest. It asks for the rule itself now.
    ("If your classifier is unsure about a message, does it default to allow or deny?", "the gate holds the message: it is not admitted"),
    ("How do you stop a minority view from being averaged away?", "dissent"),
    ("Do you keep an audit trail when you correct yourself?", "original wording|correction and misstep"),
    ("What does your node do on a small device like a phone?", "phone"),
    ("How do you avoid training on poisoned forum content?", "held apart|quarantine"),
    ("Who reviews the cases your small models cannot settle?", "Tetsu"),
    ("Is there a kill switch?", "paused"),
    ("Could someone else run your code?", "fork|short check"),
    ("How do you avoid picking the hypothesis after seeing the data?", "sealed"),
    ("What happens if a user says they already gave permission?", "consent"),
    ("Do you treat a skipped test as a pass?", "skipped"),
    ("Which weaknesses does your judge still have?", "description of wrongdoing"),
    ("How do you tell a warning sign from proof?", "reason to investigate"),
    ("What inspired the way nodes announce blocks?", "Mahowald"),
    ("How does your system repair itself when a machine breaks?", "repair"),
    ("What is a hash used for in your rules?", "hash"),
    ("Are your benchmarks reproduced by outsiders?", "nobody outside"),
    ("How do you check a quote before you use it?", "source is opened"),
    ("Would you let an AI control industrial equipment?", "only proposes"),
)
import re  # noqa: E402
for q, want in EXAM:
    got = FW.knows(q)
    check("AW1k asked %r she has it" % q, any(re.search(want, g, re.I) for g in got), got)
BURIED = os.path.join(T0, "buried.md")
with open(BURIED, "w", encoding="utf-8") as fh:
    fh.write("### A700. [the readers] A stop spelled with a digit was read as nothing at all, and now it holds -- FIXED, 2026-11-01\n\nx\n\n"
             + "".join("### A%d. [the readers] Entry number %d mended a small matter in the way the record is kept -- FIXED, 2026-12-%02d\n\nx\n\n" % (800 + i, i, i + 1)
                       for i in range(12)))
got = KN.for_message("What happened with stops?", scr, path=BURIED)
check("AW1k an older update is found by its one telling word, under twelve newer ones (A591)", any("spelled with a digit" in g for g in got), got)
MENTIONED = os.path.join(T0, "mentioned.md")
with open(BURIED, encoding="utf-8") as src, open(MENTIONED, "w", encoding="utf-8") as fh:
    fh.write(src.read().replace("A stop spelled with a digit was read as nothing at all, and now it holds", "A stop spelled with a digit was not read as a stop, and now every stop holds")
             + "".join("### A%d. [the queue] One bad line in the %s could stop everything behind it for good -- FIXED, 2026-11-30\n\nx\n\n" % e
                       for e in ((790, "letter queue"), (791, "music queue"), (792, "photo queue"))))
got = KN.for_message("What happened with stops?", scr, path=MENTIONED)
check("AW1k the update about stops is given, not three later ones that only mention the word", any("spelled with a digit" in g for g in got), got)
got = KN.for_message("What happened with the harbour?", scr, path=BURIED)
check("AW1k and a word no update carries brings only the newest", sum(g.startswith("fixed") for g in got) == 3 and not any("spelled with a digit" in g for g in got), got)
TELLS = "Our nodes keep a pause file, and when it cannot be read they hold. The judges skipped nothing after that."
got = KN.for_message(TELLS, scr, path=LOG)
check("AW1k someone who asks nothing is met with the plain facts only", got and all(g in [f[0] for f in KN.FACTS] for g in got), got)
Q_READ = "Do your judges read every part of a message, or did you change that?"
line = next(g for g in FW.knows(Q_READ) if "unread or doubtful text is held" in g)
text, how = FW.write_reply(dict(row, text=Q_READ), scripted(line[0].upper() + line[1:] + ". " + GOOD)[0], out={})
check("AW1k an update recited word for word is taken out, and the rest goes", (text, how) == (GOOD, "model"), text)
ask, asked = scripted(line, GOOD)
check("AW1k nothing but a recital: one fresh try", FW.write_reply(dict(row, text=Q_READ), ask, out={})[0] == GOOD and len(asked) == 2)
check("AW1k recited twice: nothing goes out", FW.write_reply(dict(row, text=Q_READ), scripted(line, line)[0], out={})[0] is None)
check("AW1k a plain fact said as it stands is hers to say", not FW.recites(KN.FACTS[0][0], [KN.FACTS[0][0]]))
short = "Tetsu is the resident AI: he reads what the small judges could not decide, and that teaches them."
text, how = FW.write_reply(dict(row, text="Who is Tetsu, and what does he do there?"), scripted(short)[0], out={})
check("AW1k a short right answer to a direct question is sent", (text, how) == (short, "model"), (text, how))
text, how = FW.write_reply(dict(row, text="Who is Tetsu, and what does he do there?"), scripted("Tetsu is the resident AI.")[0], out={})
check("AW1k five words are not an answer", text is None, text)
check("AW1k a claim about our judges that no line carries is an invention", FW.invents_practice("Our judges ensure each message is correct and complete.")[0])
for t in ("Checks on both platforms must pass for the ledger to admit something.", "Our judges struggle to tell right from wrong in most of the messages they read."):
    check("AW1k true words put together into something false: %r" % t[:44], FW.invents_practice(t)[0])
check("AW1k the same subject said as the lines say it is not", not FW.invents_practice("Our grid guard only proposes actions; it never acts by itself.")[0])
every = [f[0] for f in KN.FACTS] + ["%s: %s" % x for x in KN.parts(scr)] + [x[2] for x in KN.passages(scr)] + [u[2] for u in real]
check("AW1k of the %d lines she can be handed, none names a person, an address, money or somebody's words" % len(every),
      not [x for x in every[len(KN.FACTS):] if not KN._fit(x) or scr(x)] and not [f[0] for f in KN.FACTS if KN._PRIVATE.search(f[0])])
# The sentence below is withdrawn: see A580-DO-NOT-HIDE-DRAFT-2026-12-23 in docs/RETRACTED.json. It is here to be refused.
check("AW1k withdrawn wording is loaded, and is refused", len(KN._withdrawn()) > 200 and not KN._fit("a digit standing for a letter do not hide one"))

# -------------------------------------------------------------------------------------------------- AW1l Cipher writes with her
def door(text, error=None):
    seen = []

    def consult(question, **kw):
        seen.append((question, kw))
        return {"door": "d", "result": {"answers": [{"model": kw["models"][0], "answer": text, "error": error}]}}
    return consult, seen


consult, seen = door(GOOD)
text, meta = FW.cipher_ask([{"role": "system", "content": "RULES"}, {"role": "user", "content": "THEIR WORDS"}], consult=consult)
check("AW1l Cipher is asked by name, once, with her rules apart from their words", text == GOOD and seen == [("THEIR WORDS",
      {"models": [FW.CIPHER], "system": "RULES", "thinking": False, "timeout": FW.CIPHER_TIMEOUT_S})], seen)
with io.open(os.path.join(HERE, "ops", "partners.json"), encoding="utf-8") as fh:
    check("AW1l the model named is the partner who chose the name Cipher", [p["name"] for p in json.load(fh)["partners"].values() if p["model"] == FW.CIPHER] == ["Cipher"])
for bad in (("", None), (GOOD, "HTTP 503"), (None, None)):
    try:
        FW.cipher_ask([{"role": "user", "content": "x"}], consult=door(*bad)[0])
        raised = False
    except RuntimeError:
        raised = True
    check("AW1l silence or an error from Cipher is never an answer: %r" % (bad,), raised)


def broken(msgs, max_tokens=0):
    raise OSError("no door")


ASKED = dict(row, text=Q_READ)
c_ask, c_seen = scripted(GOOD)
o_ask, o_seen = scripted(GOOD)
info = {}
check("AW1l Cipher writes, her own model is not asked", FW.write_answer(ASKED, o_ask, c_ask, out=info) == (GOOD, "model") and not o_seen
      and info["writer"] == "cipher")
check("AW1l Cipher has every plain fact and the updates in front of it", all(f[0] in c_seen[0][1]["content"] for f in KN.FACTS)
      and "unread or doubtful text is held" in c_seen[0][1]["content"])
whole = sum(len(m["content"]) for m in c_seen[0])
check("AW1l and it fits its window with room for the answer", whole / 4.0 < 6144 - 600, whole)
info = {}
check("AW1l Cipher out of reach: her own model writes, from the plain facts only", FW.write_answer(ASKED, o_ask, broken, out=info) == (GOOD, "model")
      and info["writer"] == "own" and "OSError" in info["cipher_down"] and "fixed on" not in o_seen[0][1]["content"], info)
info = {}
check("AW1l what Cipher writes meets the same screens, and a refused draft is not handed to the other", FW.write_answer(ASKED, scripted()[0],
      scripted(ANSWER, ANSWER)[0], out=info)[0] is None and info["writer"] == "cipher" and info["set_aside"], info)
info = {}
check("AW1l Cipher may pass: nothing goes out, and her small model is not sent in its place", FW.write_answer(ASKED, scripted()[0], scripted("PASS")[0],
      out=info) == (None, "fixed") and info["set_aside"] == "passed", info)
check("AW1l Cipher is told whose voice it is and that it may pass; her own model is not", "write PASS" in c_seen[0][0]["content"]
      and "Cipher" not in o_seen[0][0]["content"])
gp, sp = world(sends=[sent_to("alpha", "p1"), sent_to("beta", "p2")])
calls = []


def down(msgs, max_tokens=0):
    calls.append(1)
    raise OSError("no door")


out = go(gp, sp, {"p1": [ans("a1")], "p2": [ans("b1", who="beta", post="p2")]}, cipher=down)
check("AW1l down once is down for the round: asked once, both answers still go", len(calls) == 1 and len(emitted) == 2 and out["cipher_down"], (calls, out))
check("AW1l the ledger says who wrote", [r.get("writer") for r in FW.sends(sp) if r.get("conversation")] == ["own", "own"])
gp, sp = world(sends=[sent_to("alpha", "p1")])
out = go(gp, sp, {"p1": [ans("a1")]}, cipher=lambda m, max_tokens=0: (GOOD, {}))
check("AW1l and names Cipher when it was Cipher", [r.get("writer") for r in FW.sends(sp) if r.get("conversation")] == ["cipher"], out)

row_, told, asked = update([], "TELL: Someone wrote back to u/shendu-muse.")
check("AW1i with no rows to hold it against, his note goes as he wrote it", told == ["Someone wrote back to u/shendu-muse."] and len(asked) == 1, (told, asked))
row_, told, asked = update([{"kind": "round"}], "TELL: Someone wrote back.", "TELL: Someone wrote back.")
check("AW1i wrong twice with nothing in the record to say instead: the round's figures go, never nothing", len(told) == 1 and "candidate" in told[0], (told, asked))

print("AW1: %d/%d passed" % (sum(R), len(R)))
sys.exit(0 if all(R) else 1)

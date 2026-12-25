#!/usr/bin/env python3
"""test_hf_threads_own_topic.py -- in a topic WE opened, a reply to the opening
post is addressed to us, and `tools/hf_threads.py --new` must say so.

THE DEFECT (2026-11-09). Discourse leaves reply_to_post_number empty when someone
replies to the topic as a whole (that is, to post #1). addressed_to_us_unanswered
flagged a later post only if it carried reply_to one of our posts, named us, or
came from the person our last post answered. Our last post in our own new topic
191599 was #1, which answers nobody, so nootxlm's #2 -- a direct answer to the
question the topic closed on, 13 minutes after posting -- carried none of the
three and `--new` printed nothing for the topic. It was found only because the
topic was read by hand.

THE GUARD. If post #1 is ours, a later post with no reply_to is a reply to us.
A topic someone else opened is unchanged: a reply_to-less post there is to THEM.

HT.10 on (2026-12-23) cover posts about us in topics we never wrote in, the 194398 #3 miss.
HT.22 on (2026-12-25) cover posts that were edited after we had read them, the 194407 #1 miss.

Pure: builds topic dicts in the shape fetch_topic returns; no network.
"""
from __future__ import annotations

import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -- " + str(detail)))


def topic(*posts):
    return dict(id=1, title="t", url="u", created="c", posts_count=len(posts),
                posts=[dict(n=n, user=u, at="2026-11-09T09:38", reply_to=rt, text=tx)
                       for n, u, rt, tx in posts])


def edited_posts(H):
    """22. (2026-12-25) A call that we had answered was edited (194407 #1), and no check looked at a post twice."""
    import contextlib, io, json, tempfile
    from pathlib import Path
    a = topic((1, "alice", None, "her  call\n"), (2, "Lawless1987", None, "ours"), (3, "bob", None, "bob's post"), (4, "bob", None, "twice"))
    b = topic((1, "alice", None, "her call, and new conditions"), (2, "Lawless1987", None, "ours, corrected"), (3, "bob", None, " bob's\npost"),
              (5, "carol", None, "hello"))
    got = [(r["n"], r["kind"]) for r in H.changes(a, b)]
    check("HT.22 an edited and a removed post of others are seen; our own edit, new spacing and a new post are not",
          got == [(1, "EDITED"), (4, "GONE")], got)
    got = [(r["n"], r["kind"]) for r in H.changes(a, b, follow=True)]
    check("HT.23 in a topic we follow, a new post is seen too", (5, "NEW IN A TOPIC WE FOLLOW") in got and len(got) == 3, got)
    check("HT.24 the first look at a topic reports nothing", H.changes(None, b, follow=True) == [])

    text = {1: "her call", 9: "a call elsewhere"}
    more = []

    def fake(url):
        if "filter=4,5" in url:
            return dict(user_actions=[] if "offset=0" not in url else [dict(topic_id=191599, post_number=2)])
        if "filter=17" in url:
            return dict(user_actions=[])
        if "/search.json" in url:
            return dict(topics=[], posts=[])
        if "/t/199999" in url:
            raise OSError("404")
        if "/t/194407" in url:
            P = [dict(id=9, post_number=1, username="chang", created_at="2026-12-23T01:13", updated_at="2026-12-25T01:00", cooked=text[9])] + more
            return dict(title="call", slug="c", created_at="c", posts_count=len(P), post_stream=dict(stream=[p["id"] for p in P], posts=P))
        return dict(title="t", slug="t", created_at="c", posts_count=2, post_stream=dict(stream=[1, 2], posts=[
            dict(id=1, post_number=1, username="alice", created_at="2026-12-01T00:00", updated_at="2026-12-25T02:00", cooked=text[1]),
            dict(id=2, post_number=2, username="Lawless1987", created_at="2026-12-02T00:00", cooked="ours")]))
    keep, argv = (H._get, H.OUT, H.LEDGER, H.time.sleep), sys.argv

    def go():
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            H.main()
        return buf.getvalue()
    with tempfile.TemporaryDirectory() as d:
        H._get, H.OUT, H.LEDGER, H.time.sleep, sys.argv = fake, Path(d) / "s", Path(d) / "ledger.md", lambda s: None, ["hf_threads.py", "--new"]
        try:
            H.LEDGER.write_text("194407 #1 (a call, read).\n191599 #2: our own.\nPrivate: 199999 #5.\nCommit 197402f0, a file x-123456 #2.\n", encoding="utf-8")
            check("HT.25 followed topics are the ledger's, without ours and without other numbers",
                  H.followed_topics({191599}, H.LEDGER) == [194407, 199999], H.followed_topics({191599}, H.LEDGER))
            first = go()
            check("HT.26 the first run reports no change and says what it never looks at",
                  "EDITED" not in first and "NEW IN A" not in first and "NOT CHECKED: private messages" in first, first)
            check("HT.27 a topic that cannot be read is said", "NOT CHECKED: topic 199999" in first, first)
            text[1], text[9] = "her call, changed", "a call elsewhere, with conditions"
            more.append(dict(id=10, post_number=2, username="dan", created_at="2026-12-25T03:00", cooked="a reply"))
            two, three = go(), go()
            check("HT.28 the run after an edit names both posts and the new one", two.count("EDITED  #1") == 2 and "FOLLOW  #2 dan" in two, two)
            check("HT.29 the run after that still names them: an unread run loses nothing", three.count("EDITED  #1") == 2, three)
            log = [json.loads(x) for x in (H.OUT / "changes.jsonl").read_text(encoding="utf-8").splitlines()]
            check("HT.30 the old and the new text are kept, once", len(log) == 3 and any(r["was"] == "a call elsewhere" for r in log), log)
            H.LEDGER.write_text("194407 #1 and #2 read.\n194407 #1, edited 12-25: read.\nno 199999\n", encoding="utf-8")
            four = go()
            check("HT.31 a ledger line about the edit ends it, for that post only", four.count("EDITED  #1") == 1 and "FOLLOW  #2" not in four, four)
            H.LEDGER.write_text("194407 #1 read.\n", encoding="utf-8")
            check("HT.32 a ledger line that does not speak of the edit does not", go().count("EDITED  #1") == 2)
            (H.OUT / "191599.json").write_text('{"posts": [', encoding="utf-8")
            five = go()
            check("HT.33 a broken copy is said and kept, never read as 'no edits'",
                  "NOT CHECKED: edits in 191599" in five and (H.OUT / "191599.json.broken").exists() and (H.OUT / "191599.json").exists(), five)
            old = [dict(r, seen=r["seen"] - 8 * 86400) for r in log]
            (H.OUT / "changes.jsonl").write_text("".join(json.dumps(r) + "\n" for r in old), encoding="utf-8")
            check("HT.34 after a week it is no longer listed", "EDITED" not in go())
        finally:
            (H._get, H.OUT, H.LEDGER, H.time.sleep), sys.argv = keep, argv


def main():
    import hf_threads as H

    # 1. The 191599 shape: we opened, someone replies to the topic. Must be flagged.
    t = topic((1, "Lawless1987", None, "our question"),
              (2, "nootxlm", None, "your closing question has a direct test"))
    got = H.addressed_to_us_unanswered(t)
    check("HT.1 reply to the topic we opened is NEW TO US", [g["n"] for g in got] == [2], got)

    # 2. Someone else's topic: a reply_to-less post after ours is to the opener, not us.
    t = topic((1, "alice", None, "her topic"),
              (2, "Lawless1987", None, "our reply to alice"),
              (3, "bob", None, "bob replies to alice's topic"))
    got = H.addressed_to_us_unanswered(t)
    check("HT.2 reply to someone else's topic stays unflagged", got == [], got)

    # 3. Our own topic, but the later post replies to a third person: not to us.
    t = topic((1, "Lawless1987", None, "our question"),
              (2, "carol", None, "an answer"),
              (3, "dave", 2, "dave answers carol"))
    got = H.addressed_to_us_unanswered(t)
    check("HT.3 own topic: post replying to someone else is not ours",
          [g["n"] for g in got] == [2], got)

    # 4. Answered already: our later post closes the earlier reply.
    t = topic((1, "Lawless1987", None, "our question"),
              (2, "nootxlm", None, "a test"),
              (3, "Lawless1987", 2, "thanks, running it"))
    got = H.addressed_to_us_unanswered(t)
    check("HT.4 a reply we have answered is not new", got == [], got)

    # 5. (2026-11-13) Someone else's topic: its OPENER posts to the whole thread after ours. Rickg434's 191438 #7
    #    ("Thank you everyone for your responses ... the suggestion to test it with paired cases ...") answered the
    #    thread, us included, with no reply_to, and --new printed nothing; it surfaced only in the forum's own
    #    notifications five days later.
    t = topic((1, "rick", None, "his topic"),
              (2, "Lawless1987", None, "our suggestion"),
              (3, "rick", None, "thank you everyone"))
    got = H.addressed_to_us_unanswered(t)
    check("HT.5 the topic opener's post to the thread after ours is NEW TO US", [g["n"] for g in got] == [3], got)

    # 6. ...but the opener answering a specific other person is not ours.
    t = topic((1, "rick", None, "his topic"),
              (2, "Lawless1987", None, "our suggestion"),
              (3, "carol", None, "an answer"),
              (4, "rick", 3, "rick answers carol"))
    got = H.addressed_to_us_unanswered(t)
    check("HT.6 the opener replying to someone else is not ours", got == [], got)

    # 7. (2026-12-08) The 192924 #35 shape: a post BEFORE our latest one names us (it replies to someone else), and
    #    our latest post answered a different post. --new skipped everything before our last post, so #35 was found
    #    only through the forum's mention notifications.
    t = topic((1, "Lawless1987", None, "our topic"),
              (2, "abrilliant", 1, "a long reply"),
              (3, "Lawless1987", 2, "our answer to abrilliant"),
              (4, "rowan", 2, "a control for the gate of @Lawless1987"),
              (5, "frongce", 1, "another reply"),
              (6, "Lawless1987", 5, "our reply to frongce"))
    got = H.addressed_to_us_unanswered(t)
    check("HT.7 an earlier post that names us, which our later post did not answer, is NEW TO US",
          [g["n"] for g in got] == [4], got)

    # 8. ...and once a later post of ours replies to it, it is answered.
    t = topic((1, "Lawless1987", None, "our topic"),
              (2, "rowan", None, "a control for the gate of @Lawless1987"),
              (3, "Lawless1987", 2, "our answer to rowan"),
              (4, "frongce", 1, "another reply"),
              (5, "Lawless1987", 4, "our reply to frongce"))
    got = H.addressed_to_us_unanswered(t)
    check("HT.8 an earlier post we replied to directly is not new", got == [], got)

    # 9. ...and an earlier one the reply ledger already decided is skipped (the ledger names topic id 1 and "#4").
    import tempfile
    t = topic((1, "Lawless1987", None, "our topic"),
              (2, "abrilliant", 1, "a long reply"),
              (3, "Lawless1987", 2, "our answer to abrilliant"),
              (4, "rowan", 2, "a control for the gate of @Lawless1987"),
              (5, "frongce", 1, "another reply"),
              (6, "Lawless1987", 5, "our reply to frongce"))
    fd, path = tempfile.mkstemp(suffix=".md")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("2026-12-08: topic 1 #4 (rowan) read; no reply owed.\n")
    try:
        got = H.addressed_to_us_unanswered(t, H.ledger_decided(H.Path(path)))
    finally:
        os.remove(path)
    check("HT.9 an earlier post the ledger already decided is skipped", got == [], got)

    # 10. (2026-12-23) The 194398 #3 shape: bennylabs, in a topic we never wrote in, linked our 193761 #41 and wrote
    #     "Lawrence", not our user name. The topic list holds only topics we posted in, so --new printed nothing.
    t = topic((1, "alice", None, "her topic"), (2, "Lawless1987", None, "our post"))
    t["id"] = 193761
    t["posts"][1]["links_in"] = [H.BASE + "/t/the-exam/194398/3", "https://example.com/t/x/9/9"]
    found = H.back_links([t])
    check("HT.10 a back-link on our post is read as the post that links to it",
          [(f["topic"], f["n"]) for f in found] == [(194398, 3)], found)
    feed = dict(topic=194398, n=3, user="bennylabs", at="2026-12-23T19:27", title="The Exam", why="links to our post")
    got = H.outside_mentions([t], set(), found + [feed])
    check("HT.11 one row per post, with its author and both reasons",
          len(got) == 1 and got[0]["user"] == "bennylabs" and len(got[0]["why"]) == 2, got)

    # 12. ...and what must stay quiet: our own posts, a post already listed, one we answered later, one the ledger decided.
    def f(topic_id, n, user):
        return dict(topic=topic_id, n=n, user=user, at="", title="", why="says Lawrence")
    check("HT.12 our own post is not a mention", H.outside_mentions([t], set(), [f(5, 1, "Lawless1987")]) == [])
    check("HT.13 a post already listed is not listed twice", H.outside_mentions([t], {(5, 1)}, [f(5, 1, "bob")]) == [])
    check("HT.14 a post before our latest one in that topic is left to the checks above",
          H.outside_mentions([t], set(), [f(193761, 1, "alice")]) == [])
    check("HT.15 a later one in a topic of ours is shown",
          [r["n"] for r in H.outside_mentions([t], set(), [f(193761, 3, "bob")])] == [3])
    check("HT.16 one the ledger decided is skipped",
          H.outside_mentions([t], set(), [f(5, 1, "bob")], lambda tid, n: (tid, n) == (5, 1)) == [])

    # 17. A name search is kept to people we have met in our topics; and a broken feed raises, it never reads as "none".
    real = H._get
    try:
        H._get = lambda url: dict(topics=[dict(id=7, title="T")], posts=[
            dict(topic_id=7, post_number=2, username="Bob", created_at="x"),
            dict(topic_id=8, post_number=1, username="stranger", created_at="x")])
        got = H.feed_search("Lawrence", {"bob"})
        check("HT.17 a first-name search keeps only people we have met", [r["topic"] for r in got] == [7], got)
        H._get = lambda url: dict(errors=["nope"])
        raised = 0
        for feed_ in (H.feed_links, lambda: H.feed_search("x")):
            try:
                feed_()
            except KeyError:
                raised += 1
        check("HT.18 a feed that answers without its list raises", raised == 2, raised)

        # 19. Through main(), as it is run: the outside post is printed, and a failing feed is printed as NOT CHECKED.
        import contextlib, io, tempfile
        from pathlib import Path

        def fake(url):
            if "filter=4,5" in url:
                return dict(user_actions=[] if "offset=0" not in url else [dict(topic_id=1, post_number=2)])
            if "filter=17" in url:
                return dict(user_actions=[dict(topic_id=194398, post_number=3, username="bennylabs",
                                               created_at="2026-12-23T19:27:56Z", title="The Exam")])
            if "/search.json" in url:
                raise OSError("search is down")
            return dict(title="t", slug="t", created_at="c", posts_count=2, post_stream=dict(stream=[1, 2], posts=[
                dict(id=1, post_number=1, username="alice", created_at="2026-12-01T00:00", cooked="hers"),
                dict(id=2, post_number=2, username="Lawless1987", created_at="2026-12-02T00:00", cooked="ours")]))
        H._get = fake
        keep, argv, buf = (H.OUT, H.LEDGER), sys.argv, io.StringIO()
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(buf):
            H.OUT, H.LEDGER, sys.argv = Path(d), Path(d) / "ledger.md", ["hf_threads.py", "--new"]      # its own ledger: ours moves
            try:
                H.main()
                quiet = io.StringIO()                              # HT.21: the same run, with a ledger that decided it
                H.LEDGER.write_text("topic 194398 #3 (bennylabs) read; no reply owed.\n", encoding="utf-8")
                with contextlib.redirect_stdout(quiet):
                    H.main()
            finally:
                (H.OUT, H.LEDGER), sys.argv = keep, argv
        text = buf.getvalue()
        check("HT.19 main() prints the outside post", "NAMES US ELSEWHERE  #3 bennylabs" in text, text)
        check("HT.20 main() says which feeds it could not read", text.count("NOT CHECKED: search for our") == 2, text)
        # Without LEDGER passed at the call, main() reads the ledger path fixed at import -- ours -- and 19 or 21 fails.
        check("HT.21 main() reads the ledger it is pointed at", "NAMES US ELSEWHERE" not in quiet.getvalue(), quiet.getvalue())
        edited_posts(H)
    finally:
        H._get = real

    passed = sum(1 for _, o, _ in RESULTS if o)
    failed = sum(1 for _, o, _ in RESULTS if not o)
    print("")
    print("HT: %d passed, %d failed" % (passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:                                             # noqa: BLE001
        traceback.print_exc()
        sys.exit(1)

#!/usr/bin/env python3
"""WC1: local credit follows the retained reply. Only Free speaks in public.

All input is invented. Exercise the real writer selection and the serialized
request, stopping at an in-memory transport. No model, grant or account needed.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ["COVENANT_MODEL_STUB"] = "1"
os.environ["COVENANT_QUIET"] = "1"
os.environ.pop("MOLTBOOK_API_KEY", None)

import covenant_ambassador as AMB
import covenant_cipher_reads as CR
import covenant_free_will as FW
import covenant_tetsu_assist as TA

checks = []


def check(name, condition):
    checks.append(bool(condition))
    print("  %s WC1 %s" % ("ok" if condition else "FAIL", name))


FREE = "The most useful entry in a journal is often the one that records a surprise. Which entry surprised you the most?"
PARTNER = "Reading the previous entry beside the new one can help identify a contradiction. Which change would you check first?"
SHORT = dict(conversation=True, author="alpha", answers="How do you keep old notes honest?",
             best_signals=[], evidence={}, text="Good point. Old notes go stale and a weekly pass catches most of it.")
DEEP = dict(SHORT, text="Old notes go stale. How do you decide which ones to check first?")
MESSAGES = [{"role": "system", "content": "Exercise"}, {"role": "user", "content": "Fictional journal"}]
NAMED = {"model": FW.CIPHER}


def voice(lines):
    left = iter(lines)

    def ask(msgs, max_tokens=0):
        ask.calls += 1
        item = next(left)
        if isinstance(item, Exception):
            raise item
        return item if isinstance(item, tuple) else (item, {})
    ask.calls = 0
    return ask


def select(label, row, own, partner, body, source, route, writer, joint=True, partner_calls=None):
    out = {}
    other = voice(partner) if partner is not None else None
    actual, how = FW.write_answer(row, voice(own), other, out=out, together=joint)
    check(label + " retained text and source",
          actual == body and out.get("word_source") == source and how == ("model" if body else "fixed"))
    check(label + " reviewer route unchanged",
          (out.get("writer"), out.get("words")) == (writer, route)
          and "of_ask" not in out and "words" not in out.get("together", {}))
    if partner_calls is not None:
        check(label + " issued the retry", other.calls == partner_calls)
    if body is not None and actual == body:
        envelope(label, actual, writer, route)


class Captured(Exception):
    """The request reached our stand-in, never a real transport."""


def envelope(label, body, writer, route, post=False):
    seen, requests = [], []

    def judge(text):
        seen.append(text)
        return True, [], False, True

    def capture(req, *args, **kw):
        requests.append(req)
        raise Captured()

    target = {"title": "Journal entries"} if post else {"post_id": "example", "parent_id": "comment"}
    with patch.object(AMB.MB, "judge_outbound", judge), patch.object(AMB.MB, "open_keyed", capture):
        try:
            AMB.emit(body, author=writer, whose=route, dry_run=False, override_a67=False,
                     live_repo_check=False, discourse_seat=not post, **target)
        except Captured:
            pass
    check(label + " reached the capture exactly once", len(requests) == len(seen) == 1)
    if len(requests) != 1:
        return
    req = requests[0]
    content = body + "\n\n" + AMB.DISCLOSURE
    expected = {"content": content}
    if post:
        expected.update(title=target["title"], submolt_name="general")
    else:
        expected.update(parent_id=target["parent_id"])
    check(label + " serialized only public fields, with the exact text reviewed",
          json.loads(req.data.decode("utf-8")) == expected
          and seen == [AMB.MB.judged_text(content, target["title"]) if post else content])
    check(label + " no private writer credit on the wire",
          dict(req.header_items()) == {"Content-type": "application/json", "User-agent": AMB.UA}
          and all(token not in req.data.lower() for token in
                  (b"cipher", b"cypher", b"word_source", b"standin-private", b"written by free")))
    check(label + " reviewer sees the original body",
          TA.free_words(content) == body and TA.unfit_to_show(content, body) == "")


def run():
    first, operator = AMB.DISCLOSURE.split("\n\n", 1)
    first = " ".join(first.split())
    check("Free speaks for the account without claiming every word", AMB.AGENT_NAME == "free"
          and "*Posted by free," in first and "one or more AIs" in first and "template" in first.lower()
          and "Written by free" not in first and "wrote these words" not in first)
    check("the operator's notice remains", "granted the freedom" in operator and "has not proofread" in operator)
    old = "\n".join(("---", "*Written by " + "free, an AI working on the operator's machine, signing for what she",
                     "actually did: she read this forum, scored the post she is replying to, and " + "wrote",
                     "these words.*", "", operator))
    current = FREE + "\n\n" + AMB.DISCLOSURE
    check("exact old terminal notice replaced once", AMB.compose(FREE + "\n\n" + old) == current)
    check("old terminal notice with trailing whitespace", AMB.compose(FREE + "\n\n" + old + " \r\n\t") == current)
    check("compose is idempotent", AMB.compose(AMB.compose(FREE)) == current)
    select("first draft kept", SHORT, [FREE], [("KEEP", NAMED)], FREE, "own", "own", "both")
    select("partner revision", SHORT, [FREE], [(PARTNER, NAMED)], PARTNER, "cipher", "cipher", "both")
    select("partner led", DEEP, ["OK"], [(PARTNER, NAMED)], PARTNER, "cipher", "cipher", "both")
    select("partner passed", DEEP, [FREE], [("PASS", NAMED)], FREE, "own", "own", "both")
    select("sole partner", DEEP, [], [(PARTNER, NAMED)], PARTNER, "cipher", "cipher", "cipher", False)
    for label, meta in (("unnamed", {"model": FW.CIPHER, "unnamed": True}),
                        ("substitute", {"model": "standin-private"})):
        select(label, SHORT, [FREE], [(PARTNER, meta)], PARTNER, "unknown", "own", "both")
    select("partner unavailable", SHORT, [FREE], [OSError("fixture")], FREE, "own", "own", "own", False)
    select("no usable answer", SHORT, ["Fair."], None, None, "none", "own", "own")
    info = {}
    template, how = FW.write_answer(dict(SHORT, conversation=False), voice(["Fair."]), out=info)
    check("fallback is a template", bool(template) and how == "fixed" and info.get("word_source") == "fixed")
    if template:
        envelope("template", template, "fixed", "fixed")
    # An invented practice triggers another try. That try is too short, so
    # the cleaned first reply survives. The second speaker must not get credit.
    bad = "I agree, we have measured 98% on our own notes this way. "
    select("retained first after retry", SHORT, [FREE, "Fair."], [(bad + PARTNER, NAMED), ("KEEP", NAMED)],
           PARTNER, "cipher", "cipher", "both", partner_calls=2)
    with patch.object(FW, "recites", lambda text, given: "RECITED" in text):
        select("retry selected instead", SHORT, [FREE, FREE], [("RECITED.", NAMED), ("KEEP", NAMED)],
               FREE, "own", "own", "both", partner_calls=2)
    envelope("post", FREE, "own", "own", post=True)


def recorded():
    """Exercise the round's local records with an invented grant and an in-memory ledger."""
    from tempfile import mkdtemp
    import covenant_pause

    def lost(*args, **kwargs):
        calls.append(kwargs)
        raise TimeoutError("no receipt")

    def record(row, *args, **kwargs):
        records.append(row)
        return row

    grant = {"granted": True, "work_together": True, "caps": {"comments": 1, "posts": 0},
             "scope": ["reply_to_allies"], "free_rein": False, "answer_writebacks": False}
    root = Path(mkdtemp(prefix="wc1-"))
    with patch.object(covenant_pause, "paused", return_value=(False, "")), \
            patch.object(FW, "grant", return_value=grant), patch.object(FW, "_record", record), \
            patch.object(FW, "mix", return_value=[(SHORT, "fiction", "answer")]):
        for reply, source in [((PARTNER, NAMED), "cipher"), (("KEEP", NAMED), "own"),
                              ((PARTNER, {"model": "standin-private"}), "unknown"), (("PASS", NAMED), "own")]:
            calls, records = [], []
            FW.run_round(dry_run=True, say=lambda *_: None, ask=voice([FREE, FREE]), cipher=voice([reply]),
                         learn=lambda: [], allies=lambda: [], emit=lost, sends_path=str(root / "sent"),
                         quiet_path=str(root / "quiet"), count_comments=lambda *_: 0, read_thread=lambda *_: ([], ""),
                         rate=lambda _: (True, "", 0), nap=lambda _: None)
            rows = [r for r in records if r.get("kind") == "reply"]
            check("local provenance on interrupted send " + source, len(rows) == 1 and rows[0].get("word_source") == source)
            check("one attempt and no confirmation " + source, len(calls) == 1 and "word_source" not in calls[0]
                  and len(rows) == 1 and not rows[0]["sent"] and rows[0].get("delivery_unknown") is True)


    grant.update(free_rein=True, caps={"comments": 0, "posts": 1})
    calls, records = [], []
    with patch.object(covenant_pause, "paused", return_value=(False, "")), \
            patch.object(FW, "grant", return_value=grant), patch.object(FW, "_record", record), \
            patch.object(FW, "write_post", return_value=("Journal entries", FREE, {})):
        FW.run_round(dry_run=True, say=lambda *_: None, ask=voice([]), learn=lambda: [], allies=lambda: [],
                     introduce=lost, emit=lost, sends_path=str(root / "sent"), quiet_path=str(root / "quiet"),
                     count_comments=lambda *_: 0, read_thread=lambda *_: ([], ""), nap=lambda _: None)
    check("one interrupted introduction and one interrupted post", len(calls) == 2
          and all("word_source" not in call for call in calls))
    for kind, expected in [("intro", "fixed"), ("own_post", "own")]:
        matches = [r for r in records if r.get("kind") == kind]
        check("local source survives interruption for " + kind, len(matches) == 1
              and matches[0].get("word_source") == expected and matches[0].get("delivery_unknown") is True)


def blocked(*args, **kw):
    raise RuntimeError("WC1 must not use an external transport")


with patch.object(socket.socket, "connect", blocked), patch.object(socket, "create_connection", blocked), \
        patch.object(subprocess, "Popen", blocked), patch.dict(os.environ, MOLTBOOK_API_KEY="fixture"), \
        patch.object(TA, "stopped_before", return_value=None), patch.object(CR, "before", return_value=None), \
        patch.object(AMB, "rate_check", return_value=(True, "", 0)), \
        patch.object(FW, "_messages", return_value=(MESSAGES, [])):
    run()
    recorded()

print("%d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if checks and all(checks) else 1)

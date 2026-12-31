#!/usr/bin/env python3
"""NA1 (A647): a post that got no answer is "unknown", never "not sent", and is never written twice blindly.

Real sockets on this machine, no forum, no model. What it cannot see: whether Moltbook kept the post."""
import json
import os
import re
import socket
import sys
import tempfile
import threading
import types

os.environ["COVENANT_NOTIFY_OFF"] = "1"
import covenant_ambassador as AMB
import covenant_free_will as FW
import covenant_moltbook as MB
import covenant_tetsu_forum as TF

R = []


def check(name, ok, detail=""):
    R.append(bool(ok))
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "   -> %r" % (detail,)))


def server(answer):
    """One connection: read the request, then send `answer` (None: say nothing until the caller gives up)."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(4)

    def go():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            c.settimeout(3)
            try:
                got = b""
                while b"\r\n\r\n" not in got:                     # the whole request first: hanging up on an unread body
                    got += c.recv(65536)                          # is a reset of its own, and hid the case under test
                head, body = got.split(b"\r\n\r\n", 1)
                size = int(re.search(rb"content-length: *(\d+)", head, re.I).group(1))
                while len(body) < size:
                    body += c.recv(65536)
                if answer is None:
                    c.recv(65536)
                elif answer:
                    c.sendall(answer)
            except OSError:
                pass
            c.close()
    threading.Thread(target=go, daemon=True).start()
    return s, "http://127.0.0.1:%d" % s.getsockname()[1]


def http(code, body, length=None):
    b = json.dumps(body).encode()
    return b"HTTP/1.1 %d X\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s" % (code, length or len(b), b)


def send(api):
    """emit() itself, with the judge, the rate limit, the key and the notice stood in."""
    keep = MB.API, MB.judge_outbound, AMB.rate_check, AMB.rate_record, os.environ.get("MOLTBOOK_API_KEY"), sys.modules.get("covenant_notify")
    spent = []
    try:
        MB.API, MB.judge_outbound = api, lambda text: (True, ["stand-in"], False, True)
        AMB.rate_check, AMB.rate_record = (lambda kind, **k: (True, "stand-in", 0)), (lambda kind, **k: spent.append(kind))
        os.environ["MOLTBOOK_API_KEY"] = "stand-in"
        sys.modules["covenant_notify"] = types.SimpleNamespace(notify=lambda *a, **k: None)
        try:
            return AMB.emit("Ordinary prose about gates.", post_id="p1", dry_run=False, live_repo_check=False, override_a67=False, timeout=1), spent
        except Exception as e:                                    # noqa: BLE001
            return e, spent
    finally:
        MB.API, MB.judge_outbound, AMB.rate_check, AMB.rate_record = keep[:4]
        os.environ.pop("MOLTBOOK_API_KEY", None) if keep[4] is None else os.environ.__setitem__("MOLTBOOK_API_KEY", keep[4])
        sys.modules.pop("covenant_notify", None) if keep[5] is None else sys.modules.__setitem__("covenant_notify", keep[5])


def main():
    print("NA1a -- the send itself, over real sockets")
    for name, answer in (("nothing comes back until the time is up", None), ("the line is closed without a word", b""),
                         ("the answer is cut short", http(200, {"success": True}, 999)), ("a server in between says 502", http(502, {}))):
        s, api = server(answer)
        r, spent = send(api)
        s.close()
        check("NA1a unknown, not sent and not refused: %s" % name,
              isinstance(r, dict) and r.get("unknown") is True and r["sent"] is False and r["why"].startswith(AMB.NO_ANSWER) and not spent, (r, spent))
    s, api = server(http(403, {"error": "no"}))
    r, _ = send(api)
    s.close()
    check("NA1a a 403 is an answer: raised as before", isinstance(r, Exception) and getattr(r, "code", 0) == 403, r)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    r, _ = send("http://127.0.0.1:%d" % port)
    check("NA1a a refused connection never arrived: raised as before", isinstance(r, Exception), r)
    s, api = server(http(200, {"success": True, "comment": {"id": "c9"}}))
    r, spent = send(api)
    s.close()
    check("NA1a a plain answer is sent, as before", isinstance(r, dict) and r.get("sent") is True and "unknown" not in r and spent == ["comment"], (r, spent))

    print("NA1b -- what free does with it afterwards")
    dark = {"kind": "reply", "at": 1000.0, "author": "a", "post_id": "p1", "comment_id": "c1", "sent": False, "unknown": True, "why": AMB.NO_ANSWER + "x"}
    check("NA1b its label is no_answer", FW._reply_outcome(dark) == "no_answer", FW._reply_outcome(dark))
    check("NA1b it is no refusal, and the covenant's count stays empty", FW.refusal_counts([dark]) == {})
    check("NA1b the post is read again, so an answer to it is seen", FW.thread_posts([dark], {})[0] == ["p1"], FW.thread_posts([dark], {}))
    ask = {"comment_id": "c1", "author": "a", "post_id": "p1", "text": "Is there a question here for you to answer?", "our_turns": 0, "flags": {}}
    soon, late = 1000.0 + 3600, 1000.0 + (FW.ROTATE_HOURS + 1) * 3600
    got = lambda rows, now: [r["comment_id"] for r in FW.open_answers([rows], [dark] * 9, now)]     # noqa: E731
    check("NA1b not tried again within a day", got(ask, soon) == [], got(ask, soon))
    check("NA1b after a day, tried again when the thread shows nothing of ours", got(ask, late) == ["c1"], got(ask, late))
    check("NA1b after a day, left alone when ours stands there", got(dict(ask, answered=True), late) == [])

    print("NA1c -- the mark is kept on disk (what a later round does with it: test_fw1, 'dark')")
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "sends.jsonl")
        FW._record(dict(dark), path)
        check("NA1c the mark survives on disk", FW.sends(path)[-1].get("unknown") is True)

    print("NA1d -- Tetsu is told the truth")
    keep = TF.say
    try:
        TF.say = lambda *a, **k: {"sent": False, "unknown": True, "why": AMB.NO_ANSWER + "x", "judged": "clean"}
        _h, data, rec = TF.act("MOLTBOOK REPLY https://www.moltbook.com/post/aaaaaaaa-0001\nHello there, plain words.")
        check("NA1d the words are 'nobody knows', not 'NOT sent'", "nobody knows" in data and "NOT sent" not in data and rec["sent"] is False, data)
    finally:
        TF.say = keep
    print("\nNA1: %d/%d passed" % (sum(R), len(R)))
    return 0 if all(R) else 1


if __name__ == "__main__":
    sys.exit(main())

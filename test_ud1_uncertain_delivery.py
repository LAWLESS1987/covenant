#!/usr/bin/env python3
"""UD1. A fake publisher accepts a request and loses its acknowledgement.
Use fresh processes and separate temporary ledgers. Never contact a service.
"""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from unittest.mock import patch


def blocked(*args, **kwargs):
    raise AssertionError("UD1 has no network or models")


def offer(folder, turn, parent, outcome):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    os.environ["COVENANT_MODEL_STUB"] = "1"
    os.environ.pop("MOLTBOOK_API_KEY", None)
    import covenant_ambassador as A
    import covenant_free_will as F
    import covenant_pause as pause

    ledger = folder / "messages.jsonl"
    grant = {"granted": True, "free_rein": True, "answer_writebacks": False,
             "caps": {"comments": 2, "posts": 1}, "scope": ["reply_to_allies"]}
    todo = [({"author": "fiction"}, "example", parent)]
    calls = []

    def accepted(text, **kw):
        calls.append("reply" if kw.get("post_id") else "intro" if text == A.INTRODUCTION else "own_post")
        if outcome == "lost":
            raise TimeoutError("fixture accepted the item")
        return {"sent": True}

    with patch.object(F, "grant", return_value=grant), patch.object(F, "mix", return_value=todo), \
            patch.object(F, "write_reply", return_value=("Different answer %d" % turn, "model")), \
            patch.object(F, "write_post", return_value=("A journal", "Entry %d" % turn, {"url": "source"})), \
            patch.object(pause, "paused", return_value=(False, "")), patch.object(F, "tell_stuck"):
        result = F.run_round(dry_run=outcome == "dry", say=lambda *_: None, now=1800000000 + turn * 8 * 86400,
                             sends_path=str(ledger), quiet_path=str(folder / "quiet"), ask=blocked,
                             learn=lambda: [], allies=lambda: [], emit=accepted, count_comments=lambda *_: 0,
                             read_thread=lambda *_: ([], ""), nap=lambda _: None)
    print(json.dumps({"calls": calls, "refused": result["refused"], "replied": result["replied"],
                      "unknown": result.get("delivery_unknown", 0), "review": result.get("review_required", 0)}))


if __name__ == "__main__" and len(sys.argv) == 6 and sys.argv[1] == "--offer":
    with patch.object(socket.socket, "connect", blocked), patch.object(socket, "create_connection", blocked), \
            patch.object(subprocess, "Popen", blocked):
        offer(Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5])
    sys.exit(0)


def restart(folder, turn, parent="question", outcome="lost"):
    proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), "--offer",
                           str(folder), str(turn), parent, outcome], text=True, encoding="utf-8", capture_output=True, timeout=40)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-700:])
    return json.loads(proc.stdout.splitlines()[-1])


checks = []


def check(name, value):
    checks.append(bool(value))
    print(("ok  " if value else "FAIL") + " UD1 " + name)


def rounds():
    folder = Path(tempfile.mkdtemp(prefix="ud1_"))
    first = restart(folder, 0)
    second = restart(folder, 1)
    third = restart(folder, 2)
    another = restart(folder, 3, "later-question", "ok")
    expected = ["reply", "intro", "own_post"]
    print("Synthetic calls", first, second, third, another)
    check("one initial attempt for each kind", first["calls"] == expected)
    check("a lost acknowledgement is a review, not a refusal",
          first["unknown"] == first["review"] == 3 and first["refused"] == first["replied"] == 0)
    for i, result in enumerate([second, third], 1):
        check("restart %d holds every uncertain target, even with a new draft" % i,
              not result["calls"] and result["review"] == 3 and not result["refused"] and not result["replied"])
    check("later turn is independent", another["calls"] == ["reply"] and another["replied"] == 1)
    dry = Path(tempfile.mkdtemp(prefix="ud1_dry_"))
    restart(dry, 0, outcome="dry")
    check("dry run spends no reservation", restart(dry, 1, outcome="ok")["calls"] == expected)
    check("ordinary completion leaves the original repetition policy in force",
          restart(dry, 2, outcome="ok")["calls"] == expected)


def boundaries():
    """Exercise the production call site with no socket, judgment, or account."""
    from contextlib import closing
    import sqlite3
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    os.environ["COVENANT_MODEL_STUB"] = "1"
    import covenant_ambassador as A
    import covenant_free_delivery as D
    import covenant_free_will as F
    import covenant_tetsu_assist as TA

    root = Path(tempfile.mkdtemp(prefix="ud1_boundary_"))
    ledger = root / "sent"
    fields = dict(post_id="invented_thread", parent_id="invented_parent", dry_run=False,
                  override_a67=False, live_repo_check=False)
    message = "The journal recorded a surprise when the two dates changed."
    received = []

    def dropped(req, *args, **kwargs):
        received.append(req.data)
        raise TimeoutError(message)

    def send():
        return D.dispatch(ledger, "reply", A.emit, message, **fields)

    with patch.dict(os.environ, MOLTBOOK_API_KEY="fixture"), \
            patch.object(TA, "stopped_before", return_value=None), \
            patch.object(A, "rate_check", return_value=(True, "", 0)), \
            patch.object(A.MB, "open_keyed", dropped), \
            patch.object(A.MB, "judge_outbound", return_value=(False, ["stop"], False, True)) as judge:
        stopped, preflight = send()
        check("a real refusal never spends a reservation", not stopped["sent"] and not stopped.get("review_required")
              and not Path(preflight.path).exists() and not received)
        judge.return_value = (True, [], False, True)
        lost, attempt = send()
        again, another = send()
        check("accepted bytes then lost connection through emit", len(received) == 1
              and message not in str(lost) and lost.get("delivery_unknown") and again.get("delivery_unknown")
              and lost.get("review_required") and another.ticket is None)
    with closing(sqlite3.connect(attempt.path)) as db:
        pending = db.execute("SELECT target,wire FROM attempt WHERE returned IS NULL").fetchall()
    check("only the exact wire digest is pending", len(pending) == 1 and pending[0][0] == attempt.target
          and pending[0][1] == hashlib.sha256(received[0]).hexdigest()
          and all(word.encode() not in Path(attempt.path).read_bytes()
                  for word in [message, fields["post_id"], fields["parent_id"]]))
    target, wire = pending[0]
    identity = "fixture-publisher"
    item = dict(author_id=identity, visible=True, post_id=fields["post_id"],
                parent_id=fields["parent_id"], content=A.compose(message))

    def matches(lookup):
        return D.review_matches(lookup, identity, "reply", target, wire)

    check("a trusted synthetic independent observation matches", matches(lambda: item))
    for key, value in [("author_id", "other"), ("visible", False), ("content", item["content"] + " "),
                       ("post_id", "another"), ("parent_id", "another")]:
        check("reject wrong " + key, not matches(lambda: dict(item, **{key: value})))

    def unavailable():
        raise TimeoutError()

    check("boolean cannot stand in for numeric identity",
          not D.review_matches(lambda: dict(item, author_id=True), 1, "reply", target, wire))
    check("no evidence, no confirmation", not matches(lambda: None) and not matches(unavailable))
    check("comparison never clears a hold, even on exact match",
          D.Attempt(ledger, "reply", fields).reserve(received[0]).get("delivery_unknown"))
    post = dict(title="A new entry", submolt="fiction", dry_run=False)
    post_data = A.request_data(item["content"], post["title"], post["submolt"], None, None)
    draft = D.Attempt(ledger, "own_post", post, {"url": "origin"})
    check("reserve before sender can crash", draft.reserve(post_data) is None)
    altered = dict(post, title="A revised entry")
    check("same source even with a new title",
          D.Attempt(ledger, "own_post", altered, {"url": "origin"}).reserve(b"new").get("delivery_unknown"))
    check("same body despite renamed source",
          D.Attempt(ledger, "own_post", post, {"url": "elsewhere"}).reserve(post_data).get("delivery_unknown"))
    check("another source is independent",
          D.Attempt(ledger, "own_post", post, {"url": "elsewhere"}).reserve(b"new") is None)
    for case in ["damaged", "empty", "unavailable"]:
        broken = root / case
        path = Path(D.Attempt(broken, "reply", fields).path)
        if case == "unavailable":
            path.mkdir()
        else:
            path.write_bytes(b"incomplete database" if case == "damaged" else b"")
        calls = []
        result, _ = D.dispatch(broken, "reply", lambda *a, **k: calls.append(a), message, **fields)
        check("fail closed when journal is " + case, not calls and not result["sent"]
              and result["review_required"] and not result["delivery_unknown"])
    observed = dict(author_id=identity, visible=True, submolt=post["submolt"], title=post["title"],
                    content=item["content"], source={"url": "origin"})
    for key, value in [(None, None), ("source", {"url": "other"}), ("submolt", "elsewhere"), ("title", "different")]:
        candidate = dict(observed, **{key: value}) if key else observed
        check("independent post observation " + (key or "matches"),
              D.review_matches(lambda: candidate, identity, "own_post", draft.target,
                               hashlib.sha256(post_data).hexdigest()) is (key is None))
    simulated = []

    def replacement(*args, **kwargs):
        simulated.append(True)
        raise TimeoutError()

    with patch.object(A, "emit", replacement):
        for _ in range(2):
            result, _ = D.dispatch(root / "replacement", "reply", A.emit, message, **fields)
        check("replacement sender still has a reservation",
              len(simulated) == 1 and result.get("delivery_unknown") and result.get("review_required"))
    row = dict(lost, kind="reply", post_id=fields["post_id"], comment_id=fields["parent_id"], author="fiction")
    check("review does not retire other turns on the same thread", not F._retired_targets([row], n_cap=1))
    _, letter = F.mail_letter("Fixture", [row])
    check("local letter separates a pending review", "review" in letter and "none of those went out" not in letter)
    check("digest names review distinctly", "review" in F._round_digest({"review_required": 1}, [row]).lower()
          and "held, to" not in F._round_digest({"review_required": 1}, [row]).lower())



def receipts():
    """An unreadable response cannot prove creation. Stop all side effects here."""
    from contextlib import closing
    from types import SimpleNamespace
    import io
    import sqlite3
    import covenant_ambassador as A
    import covenant_free_delivery as D
    import covenant_tetsu_assist as TA

    root = Path(tempfile.mkdtemp(prefix="ud1_receipts_"))
    values = dict(post_id="thread", parent_id="question", dry_run=False, override_a67=False, live_repo_check=False)
    budget, notices, calls = [], [], []
    notify = SimpleNamespace(notify=lambda *a, **kw: notices.append(True))

    def transport(*args, **kwargs):
        calls.append(True)
        response = io.BytesIO(reply)
        response.status = status
        return response

    with patch.dict(sys.modules, covenant_notify=notify), patch.dict(os.environ, MOLTBOOK_API_KEY="fixture"), \
            patch.object(TA, "stopped_before", return_value=None), \
            patch.object(A, "rate_check", return_value=(True, "", 0)), \
            patch.object(A, "rate_record", budget.append), patch.object(A.MB, "open_keyed", transport), \
            patch.object(A.MB, "judge_outbound", return_value=(True, [], False, True)):
        cases = [(201, raw) for raw in [b"", b"{", b"{}", b"null", b'{"success": false}', b'{"post":{"id":"other"}}']]
        for bad in [True, [], [1], {"key": 1}, "   ", "a b", 0, 1.5]:
            cases.append((201, json.dumps(dict(comment=dict(id=bad))).encode()))
        cases += [(201, b'{"comment":{"id":"\xff"}}'),
                  (202, b'{"success":true,"comment":{"id":"queued"}}'),
                  (201, b'{"success":false,"comment":{"id":"failed"}}'),
                  (201, b'{"comment":{"id":"pending","verification_status":"pending"}}')]
        for i, (status, reply) in enumerate(cases):
            ledger = root / str(i)
            result, pending = D.dispatch(ledger, "reply", A.emit, "An entry in the log.", **values)
            pending.close(result)
            again, _ = D.dispatch(ledger, "reply", A.emit, "Another entry.", **values)
            check("incomplete acknowledgement %d remains unknown" % i,
                  not result.get("sent") and result.get("delivery_unknown") and again.get("delivery_unknown")
                  and len(calls) == i + 1 and not budget and not notices)
        status = 201
        reply = b'{"success":true,"comment":{"id":"created"}}'
        ledger = root / "complete"
        result, done = D.dispatch(ledger, "reply", A.emit, "An entry in the log.", **values)
        again, _ = D.dispatch(ledger, "reply", A.emit, "Another entry.", **values)
        check("crash before ledger write leaves hold", again.get("delivery_unknown") and result.get("sent"))
        done.close(result)
        with closing(sqlite3.connect(done.path)) as db:
            count = db.execute("SELECT count(*) FROM attempt WHERE returned IS NOT NULL").fetchone()[0]
        check("recorded normal result releases reservation", count == 1 and budget == ["comment"] and notices == [True])

        status = 200
        reply = b'{"success":true,"comment":{"id":3}}'
        result, _ = D.dispatch(root / "integer", "reply", A.emit, "A different entry.", **values)
        check("ordinary numeric identifier", result.get("sent") and not result.get("delivery_unknown"))
        status = 201
        reply = b'{"success":true,"comment":{"id":"created","verification":{"challenge_text":"?"}}}'
        with patch.object(A, "solve_challenge", return_value=(None, "unread")):
            result, _ = D.dispatch(root / "challenge", "reply", A.emit, "A different entry.", **values)
        check("unanswered challenge remains hidden", not result["sent"] and result.get("created")
              and result["verification"]["abstained"] and not result.get("delivery_unknown"))
        for visibility in ("pending", "verified"):
            reply = json.dumps(dict(success=True, already_existed=True,
                                    comment=dict(id="copy", verification_status=visibility))).encode()
            result, _ = D.dispatch(root / visibility, "reply", A.emit, "A different entry.", **values)
            check("duplicate " + visibility + " keeps visibility and does not spend a new send",
                  result.get("already_existed") and result["sent"] == (visibility == "verified")
                  and len(budget) == len(notices) == 3)
        reply = b'{"success":true,"post":{"id":"a-post"}}'
        for kind in ("intro", "own_post"):
            route = (A.introduce,) if kind == "intro" else (A.emit, "A post")
            title = {} if kind == "intro" else {"title": "An entry"}
            result, _ = D.dispatch(root / kind, kind, *route, dry_run=False, submolt="general", live_repo_check=False,
                                   override_a67=False, **title)
            check("normal post receipt for " + kind, result.get("sent") and result.get("created"))


rounds()
if sys.argv[1:] == ["--restarts-only"]:
    print("%d/%d passed" % (sum(checks), len(checks)))
    sys.exit(0 if checks and all(checks) else 1)
with patch.object(socket.socket, "connect", blocked), patch.object(socket, "create_connection", blocked), \
        patch.object(subprocess, "Popen", blocked):
    boundaries()
    receipts()
print("%d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if checks and all(checks) else 1)

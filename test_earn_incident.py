#!/usr/bin/env python3
"""Offline regression checks for the earning service's contact incidents.

Use the real service entry point, ledger, outbox and check-in reader. Decisions
are fixtures. Listener construction and background work are intercepted.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import covenant_contact as C
import covenant_earn as E

OLD_TEXT = "earn: the gate REFUSED every offer; the server did not start. The verdicts are in the ledger."
REFUSED = "earn: the offers were refused"
CHANGED = "earn: offer refusal changed"
FIRST, SECOND = "a" * 64, "b" * 64


class Decisions:
    def __init__(self, state, reason, ms):
        self.state, self.reason, self.ms = state, reason, ms

    def decide(self, text):
        return {"state": self.state, "message": self.reason, "judge": "fixture", "ms": self.ms}


def ids(rows):
    return [r["id"] for r in rows]


class Incident(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="earn_incident_"))
        self.outbox = self.root / "outbox.jsonl"
        self.state = self.root / "contact.json"
        self.ledger = self.root / "ledger.jsonl"
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        files = dict(OUTBOX=str(self.outbox), STATE=str(self.state),
                     ASK_LOG=str(self.root / "asks.jsonl"), REFUSED_LOG=str(self.root / "refusals.jsonl"))
        self.stack.enter_context(patch.multiple(C, **files))
        self.stack.enter_context(patch.dict(os.environ, {
            "COVENANT_CONTACT_OUTBOX": files["OUTBOX"], "COVENANT_CONTACT_STATE": files["STATE"],
            "COVENANT_CONTACT_REFUSED": files["REFUSED_LOG"], "COVENANT_ASK_LOG": files["ASK_LOG"],
            "COVENANT_MODEL_STUB": "1", "COVENANT_QUIET": "1"}))
        self.stack.enter_context(patch("covenant_quiet.install"))
        self.stack.enter_context(patch("socket.socket.bind", side_effect=AssertionError("unexpected bind")))
        self.stack.enter_context(patch("socket.socket.connect", side_effect=AssertionError("unexpected connection")))

    def start(self, state="violates", reason="first finding", ms=1):
        app = E.App(gate=Decisions(state, reason, ms), ledger=str(self.ledger),
                    grant_path=str(self.root / "no-grant.json"), results_path=str(self.root / "results.jsonl"),
                    trials_dir=str(self.root / "trials"), sanctions_path=str(self.root / "sanctions.json"),
                    funnel_path=str(self.root / "funnel.json"))
        with patch.object(E, "ThreadingHTTPServer") as listener, patch.object(E.threading, "Thread"), \
                contextlib.redirect_stdout(io.StringIO()):
            result = E.serve(app=app, block=False)
            if state == "violates":
                listener.assert_not_called()
                self.assertIsNone(result)
            elif state == "clean":
                listener.assert_called_once()
                self.assertIs(result, listener.return_value)

    def rows(self):
        return [json.loads(line) for line in self.outbox.read_text(encoding="utf-8").splitlines()]

    def tagged(self):
        return [r for r in self.rows() if "earn_incident" in r]

    def test_repeated_start_records_every_verdict_but_alerts_once(self):
        self.start()
        self.start(ms=900)
        self.assertEqual(len(self.rows()), 1)
        ledger = E._rows(str(self.ledger))
        self.assertEqual(len(ledger), 2 * (len(E.OFFERS) + 1))
        self.assertEqual([r["kind"] for r in ledger], (["design"] * len(E.OFFERS) + ["design_all"]) * 2)
        self.assertTrue(all(r["state"] == "violates" for r in ledger))
        self.assertTrue(E.chain_ok(str(self.ledger))[0])
        row, = self.tagged()
        self.assertEqual((row["actor"], row["why"]), ("earn", REFUSED))
        self.assertRegex(row["id"], r"^[a-f0-9]{24}$")
        self.assertEqual(row["id"], row["earn_incident"])

    def test_model_digest_and_scores_alone_do_not_raise_a_new_alert(self):
        self.start(reason="semantic[0123456789ab] issue score=301 evidence item(301)")
        self.start(reason="semantic[abcdefabcdef] issue score=308 evidence item(308)")
        self.assertEqual(len(self.rows()), 1)

    def test_change_uncertainty_end_and_recurrence(self):
        self.start()
        self.start(reason="different finding")
        self.assertEqual(len(self.tagged()), 2)
        self.start(state="unreachable", reason="no result")
        self.start(reason="different finding")
        self.assertEqual(len(self.tagged()), 2)
        self.start(state="clean")
        self.start(state="clean")
        self.start()
        events = self.tagged()
        self.assertEqual([r["why"] for r in events], [REFUSED, CHANGED, CHANGED, REFUSED])
        self.assertEqual(len(set(ids(events))), 4)
        self.assertEqual(ids(C.pending()), ids(self.rows()))

    def test_clean_without_an_incident_is_quiet(self):
        self.start(state="clean")
        self.assertEqual(C.pending(), [])

    def test_retry_after_failed_write(self):
        with patch.object(C, "say", side_effect=OSError("fixture write failure")), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            self.start()
        self.assertTrue(errors.getvalue())
        self.assertEqual(C.pending(), [])
        self.start()
        self.assertEqual(len(self.tagged()), 1)

    def test_retry_after_rejected_enqueue(self):
        with patch.object(C, "say", return_value=None), contextlib.redirect_stderr(io.StringIO()):
            self.start()
        self.assertEqual(C.pending(), [])
        self.start()
        self.assertEqual(len(self.tagged()), 1)

    def test_restart_and_overlap(self):
        simultaneous = threading.Barrier(4, timeout=10)

        def submit():
            simultaneous.wait()
            return C.earn_incident(FIRST)

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(submit) for _ in range(4)]
            replies = [f.result(timeout=20) for f in futures]
        self.assertEqual([r for r in replies if r is not None], self.tagged())
        self.assertEqual(len(self.rows()), 1)
        child = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--restart"],
                               capture_output=True, timeout=30)
        self.assertEqual(child.returncode, 0, child.stderr.decode("utf-8", "replace"))
        self.assertEqual(len(self.rows()), 1)

    def test_legacy_projection_preserves_questions_and_other_notices(self):
        for i in range(4):
            with patch.object(C.time, "time", return_value=100 + i):
                C.say(OLD_TEXT, REFUSED, actor="earn")
        others = [C.say(OLD_TEXT, REFUSED, actor="earn", kind="question"),
                  C.say(OLD_TEXT, REFUSED, actor="watchdog"),
                  C.say(OLD_TEXT + " More detail.", REFUSED, actor="earn"),
                  C.say(OLD_TEXT, "another reason", actor="earn")]
        before = self.outbox.read_bytes()
        self.assertEqual(len(C.pending()), 1 + len(others))
        event = C.earn_incident(FIRST)
        self.assertEqual(ids(C.pending()), ids(others) + [event["id"]])
        self.assertEqual(C.pending()[0]["kind"], "question")
        self.assertTrue(self.outbox.read_bytes().startswith(before))
        self.assertEqual(len(self.rows()), 9)

    def test_legacy_receipt_survives_ordinary_window_expiry(self):
        for i in range(3):
            with patch.object(C.time, "time", return_value=100 + i):
                C.say(OLD_TEXT, REFUSED, actor="earn")
        latest = self.rows()[-1]
        self.assertEqual(ids(C.pending()), [latest["id"]])
        self.assertEqual(C.checkin_fields({"contact_seen": [latest["id"]]}), {})
        for i in range(0, 2200, 200):
            C.checkin_fields({"contact_seen": ["%012x" % n for n in range(i, i + 200)]})
        self.assertNotIn(latest["id"], json.loads(self.state.read_text(encoding="utf-8"))["seen"])
        self.assertEqual(C.pending(), [])
        self.assertEqual(len(self.rows()), 3)

    def test_unreadable_state_is_preserved_and_does_not_drop_questions(self):
        q = C.say("Please confirm", "owner input", kind="question")
        self.state.write_bytes(b'{"seen":')
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            data = C.checkin_fields({"contact_seen": [q["id"]]})
        self.assertIn("not saved", errors.getvalue())
        self.assertEqual(ids(data["messages"]), [q["id"]])
        self.assertEqual(self.state.read_bytes(), b'{"seen":')

    def test_desk_and_phone_project_the_same_incident(self):
        import covenant_desk as desk
        C.say(OLD_TEXT, REFUSED, actor="earn")
        event = C.earn_incident(FIRST)
        after = event["at"] + desk.STUCK_S + 1
        self.assertEqual(ids(desk.stuck(now=after)), ids(C.pending()))
        C.checkin_fields({"earn_seen": [event["id"]]})
        self.assertEqual(desk.stuck(now=after), [])

    def test_read_is_not_ack_and_each_change_has_its_own_receipt(self):
        first = C.earn_incident(FIRST)
        second = C.earn_incident(SECOND)
        for _ in range(2):
            offered = C.checkin_fields({})["messages"]
            self.assertEqual(ids(offered), [first["id"], second["id"]])
            self.assertEqual([r["earn_incident"] for r in offered], ids(offered))
        ack = {"earn_seen": [first["id"]]}
        for _ in range(2):
            self.assertEqual(ids(C.checkin_fields(ack)["messages"]), [second["id"]])
        self.assertEqual(C.checkin_fields({"contact_seen": [second["id"]]}), {})

    def test_ack_validation_and_separate_limits(self):
        notice = C.say("An ordinary notice", "status", actor="earn")
        event = C.earn_incident(FIRST)
        target = event["id"]
        for invalid in (target, [None, False, 123, {}, target + "0", target[:-1], notice["id"]],
                        ["f" * 24] * 200 + [target]):
            self.assertEqual(ids(C.checkin_fields({"earn_seen": invalid})["messages"]), [notice["id"], target])
        body = {"contact_seen": ["unrelated"] * 199 + [notice["id"]], "earn_seen": [target]}
        self.assertEqual(C.checkin_fields(body), {})

    def test_durable_ack_and_uncapped_ordinary_delivery(self):
        first = C.earn_incident(FIRST)
        second = C.earn_incident(SECOND)
        self.assertEqual(C.checkin_fields({"earn_seen": [first["id"]], "contact_seen": [second["id"]]}), {})
        with self.outbox.open("a", encoding="utf-8") as out:
            for i in range(2100):
                out.write(json.dumps({"id": "%012x" % i, "kind": "message", "actor": "watchdog",
                                      "why": "fixture", "text": "one status"}) + "\n")
        self.assertEqual(len(C.pending()), 2100)
        for i in range(0, 2100, 100):
            C.checkin_fields({"contact_seen": ["%012x" % n for n in range(i, i + 100)]})
        remaining = ids(C.pending())
        self.assertNotIn(first["id"], remaining)
        self.assertNotIn(second["id"], remaining)
        self.assertEqual(len(remaining), 100)  # the original 2,000-entry ordinary window still applies


if __name__ == "__main__":
    if sys.argv[1:] == ["--restart"]:
        root = Path(C.OUTBOX).resolve().parent
        if not root.name.startswith("earn_incident_") or not (root / "outbox.jsonl").is_file():
            sys.exit(2)
        sys.exit(0 if C.earn_incident(FIRST, outbox=str(root / "outbox.jsonl")) is None else 1)
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Incident))
    passed = result.testsRun - len(result.errors) - len(result.failures) - len(result.skipped)
    print("%d/%d passed" % (passed, result.testsRun))
    sys.exit(0 if passed == result.testsRun and result.testsRun else 1)

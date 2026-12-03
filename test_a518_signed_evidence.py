#!/usr/bin/env python3
"""A518: John6666's second reply on HF 192925 (#4, 2026-12-02), built test-first before we answer him.

Five things, each a test that FAILS on main 65e20750 and passes after:

  O  The observer stays GET-only: covenant_coordination.get_health is run against a local socket and the bytes it
     sends are read. No route on the node accepts a remote "run a test" request.
  R  Receiver-bound operator signing (COVENANT_OPERATOR_V2). Our own record, A444b, lists as still open "Cross-HOST
     replay (the node is not in the signed bytes)". A V2 request names its receiver (node_id) inside the signed frame
     and in X-Operator-Receiver; a node refuses a V2 request named for another node, and refuses the same signature
     with the receiver header stripped (no downgrade to V1). V1 is unchanged unless COVENANT_REQUIRE_RECEIVER=1,
     because 7 signers (anchor, app, client, daily_plan, trader, watchdog, witness_memory_root) still send V1.
  C  Capability evidence (covenant_capability_evidence.py): a report signed by a DEDICATED monitoring key, verified
     only against a monitoring allowlist. Measurement time and signing time are separate; re-signing old evidence
     does not make it fresh; a changed evaluator or suite makes it HISTORICAL; NOT_RUN / BUSY / STALE / FAILED are
     statuses, never a judge's HOLD.
  K  Key separation: the monitoring key cannot pass the operator gate, the node key cannot sign evidence that
     verifies, and a signature made for one frame never verifies as the other.

What this does NOT test: a real cross-machine run, the phone (it relays V1 headers through the spore), key custody
on the towers, or any producer wired into /health -- the evidence module is not yet called by a running node.
"""
import base64
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from cryptography.hazmat.backends import default_backend          # noqa: E402
from cryptography.hazmat.primitives import serialization          # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa         # noqa: E402

import covenant_unified_v8 as cov                                 # noqa: E402
import covenant_coordination as CO                                # noqa: E402

try:
    import covenant_capability_evidence as CE                      # noqa: E402
except ImportError:                                                # main: the module does not exist yet
    CE = None


def keypair():
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048, backend=default_backend())
    pem = k.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return k, pem


def master(node_id, port):
    tmp = tempfile.mktemp(suffix=".db")
    m = cov.CovenantUnifiedMaster(node_id, host="127.0.0.1", port=port, p2p_port=port + 1, db_path=tmp)
    m.add_genesis_block()
    m.node.rate_limiter.allow = lambda *a, **k: True
    return m


OP_KEY, OP_PEM = keypair()
MON_KEY, MON_PEM = keypair()
PATH = "/crisis/clear"          # a protected operator endpoint with no side effect beyond clearing a flag


class TestO_ObserverGetOnly(unittest.TestCase):
    def test_O1_get_health_sends_only_a_GET(self):
        seen = []
        srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
        port = srv.getsockname()[1]

        def serve():
            c, _ = srv.accept()
            seen.append(c.recv(4096))
            c.sendall(b"HTTP/1.0 200 OK\r\nContent-Type: application/json\r\n\r\n{}")
            c.close()
        t = threading.Thread(target=serve, daemon=True); t.start()
        CO.get_health("127.0.0.1", port, timeout=5)
        t.join(5); srv.close()
        line = seen[0].split(b"\r\n", 1)[0]
        self.assertEqual(line, b"GET /health HTTP/1.0", "the observer sent something other than one GET of /health")
        self.assertNotIn(b"Content-Length", seen[0], "a GET with a body")

    def test_O2_no_route_runs_a_test_on_request(self):
        m = master("a518o", 18910)
        bad = [str(r) for r in m.api.app.url_map.iter_rules()
               if any(w in str(r).lower() for w in ("capability", "selftest", "self_test", "run_test", "evaluate"))
               and (r.methods or set()) & {"POST", "PUT", "PATCH", "DELETE"}]
        self.assertEqual(bad, [], "a remote request can start a test: %s" % bad)


class TestR_ReceiverBound(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = master("a518a", 18920)
        cls.b = master("a518b", 18930)
        for m in (cls.a, cls.b):            # the same operator key allowlisted on both: the case cross-host replay needs
            m.node.operator_pubkeys.add(OP_PEM)
        cls.ca, cls.cb = cls.a.api.app.test_client(), cls.b.api.app.test_client()

    def setUp(self):
        os.environ.pop("COVENANT_REQUIRE_RECEIVER", None)

    def sign(self, receiver=None):
        if receiver is None:
            return cov.sign_operator_request(OP_KEY, OP_PEM, "POST", PATH, b"")
        return cov.sign_operator_request(OP_KEY, OP_PEM, "POST", PATH, b"", receiver=receiver)

    def test_R1_v2_names_its_receiver_in_a_header(self):
        h = self.sign("a518a")
        self.assertEqual(h.get("X-Operator-Receiver"), "a518a")

    def test_R2_v2_accepted_by_its_receiver(self):
        r = self.ca.post(PATH, headers=self.sign("a518a"))
        self.assertNotEqual(r.status_code, 401, r.get_data(as_text=True)[:200])

    def test_R3_v2_replayed_to_another_node_is_refused(self):
        h = self.sign("a518a")
        r = self.cb.post(PATH, headers=h)
        self.assertEqual(r.status_code, 401)
        self.assertIn("receiver", r.get_data(as_text=True).lower())

    def test_R4_stripping_the_receiver_does_not_downgrade_to_v1(self):
        h = dict(self.sign("a518a")); h.pop("X-Operator-Receiver", None)
        r = self.cb.post(PATH, headers=h)
        self.assertEqual(r.status_code, 401, "a V2 signature verified as V1 once its receiver header was removed")

    def test_R5_rewriting_the_receiver_header_breaks_the_signature(self):
        h = dict(self.sign("a518a")); h["X-Operator-Receiver"] = "a518b"
        r = self.cb.post(PATH, headers=h)
        self.assertEqual(r.status_code, 401)

    def test_R6_v1_unchanged_by_default(self):
        r = self.ca.post(PATH, headers=self.sign(None))
        self.assertNotEqual(r.status_code, 401, "V1 broke: 7 signers still send it")

    def test_R7_v1_refused_when_a_receiver_is_required(self):
        os.environ["COVENANT_REQUIRE_RECEIVER"] = "1"
        try:
            r = self.ca.post(PATH, headers=self.sign(None))
            self.assertEqual(r.status_code, 401)
            r2 = self.ca.post(PATH, headers=self.sign("a518a"))
            self.assertNotEqual(r2.status_code, 401)
        finally:
            os.environ.pop("COVENANT_REQUIRE_RECEIVER", None)

    def test_R8_verify_function_binds_receiver(self):
        h = self.sign("a518a")
        args = (OP_PEM, "POST", PATH, b"", h["X-Operator-Nonce"], float(h["X-Operator-Timestamp"]), h["X-Operator-Signature"])
        self.assertTrue(cov.verify_operator_signature(*args, receiver="a518a"))
        self.assertFalse(cov.verify_operator_signature(*args, receiver="a518b"))
        self.assertFalse(cov.verify_operator_signature(*args), "a V2 signature verified as V1")


@unittest.skipIf(False, "")
class TestC_CapabilityEvidence(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(CE, "covenant_capability_evidence.py does not exist")
        self.dir = tempfile.mkdtemp(prefix="a518_")
        self.allow = os.path.join(self.dir, "monitoring_keys.json")
        CE.register_monitoring_key(self.allow, MON_PEM, label="test-monitor")
        self.now = 1_800_000_000.0
        self.current = {"evaluator": "tetsu-3b@sha:abc", "suite": "sha256:suite1"}

    def report(self, measured_at=None, status="OK", **kw):
        return CE.build_report(subject="a518a", evaluator=kw.get("evaluator", "tetsu-3b@sha:abc"),
                               suite_digest=kw.get("suite", "sha256:suite1"), status=status,
                               verdicts={"ALLOW": 8, "HOLD": 2}, measured_at=measured_at or self.now - 60)

    def verify(self, signed, now=None):
        return CE.verify_report(signed, self.allow, now=now or self.now, max_age_s=3600,
                                current_evaluator=self.current["evaluator"], current_suite=self.current["suite"])

    def test_C1_measured_and_signed_times_are_separate(self):
        s = CE.sign_report(self.report(), MON_KEY, MON_PEM, signed_at=self.now)
        self.assertEqual(s["report"]["measured_at"], self.now - 60)
        self.assertEqual(s["signed_at"], self.now)

    def test_C2_monitoring_key_verifies(self):
        s = CE.sign_report(self.report(), MON_KEY, MON_PEM, signed_at=self.now)
        self.assertEqual(self.verify(s), "VALID")

    def test_C3_node_key_not_in_monitoring_allowlist_is_refused(self):
        s = CE.sign_report(self.report(), OP_KEY, OP_PEM, signed_at=self.now)
        self.assertEqual(self.verify(s), "UNTRUSTED_KEY")

    def test_C4_any_altered_field_is_invalid(self):
        s = CE.sign_report(self.report(), MON_KEY, MON_PEM, signed_at=self.now)
        for field, value in (("status", "FAILED"), ("subject", "a518b"), ("suite_digest", "sha256:x"), ("measured_at", self.now)):
            t = json.loads(json.dumps(s)); t["report"][field] = value
            self.assertEqual(self.verify(t), "INVALID", field)
        t = json.loads(json.dumps(s)); t["signed_at"] = self.now + 1
        self.assertEqual(self.verify(t), "INVALID", "signed_at")

    def test_C5_resigning_old_evidence_does_not_make_it_fresh(self):
        old = self.report(measured_at=self.now - 86400)
        s = CE.sign_report(old, MON_KEY, MON_PEM, signed_at=self.now)          # a fresh signature over an old run
        self.assertEqual(self.verify(s), "STALE")

    def test_C6_changed_evaluator_or_suite_is_historical(self):
        s = CE.sign_report(self.report(evaluator="tetsu-3b@sha:OLD"), MON_KEY, MON_PEM, signed_at=self.now)
        self.assertEqual(self.verify(s), "HISTORICAL")
        s = CE.sign_report(self.report(suite="sha256:suite0"), MON_KEY, MON_PEM, signed_at=self.now)
        self.assertEqual(self.verify(s), "HISTORICAL")

    def test_C7_statuses_are_not_verdicts(self):
        for st in ("NOT_RUN", "BUSY", "STALE", "FAILED"):
            r = self.report(status=st)
            self.assertNotIn(st, r["verdicts"])
            self.assertFalse(CE.counts_as_capability(r), st)
        self.assertTrue(CE.counts_as_capability(self.report()))
        with self.assertRaises(ValueError):
            self.report(status="HOLD")                    # HOLD is a judge's verdict, never a run status

    def test_C8_signed_at_in_the_future_is_invalid(self):
        s = CE.sign_report(self.report(), MON_KEY, MON_PEM, signed_at=self.now + 3600)
        self.assertEqual(self.verify(s), "INVALID")


class TestK_KeySeparation(unittest.TestCase):
    def test_K1_monitoring_key_cannot_pass_the_operator_gate(self):
        m = master("a518k", 18940)
        h = cov.sign_operator_request(MON_KEY, MON_PEM, "POST", PATH, b"")
        r = m.api.app.test_client().post(PATH, headers=h)
        self.assertEqual(r.status_code, 401)

    def test_K2_frames_do_not_cross(self):
        self.assertIsNotNone(CE, "covenant_capability_evidence.py does not exist")
        tmp = tempfile.mkdtemp(prefix="a518k_"); allow = os.path.join(tmp, "m.json")
        CE.register_monitoring_key(allow, OP_PEM, label="op-as-monitor")   # even if registered as both
        h = cov.sign_operator_request(OP_KEY, OP_PEM, "POST", PATH, b"")
        forged = {"report": CE.build_report(subject="x", evaluator="e", suite_digest="s", status="OK",
                                            verdicts={}, measured_at=1.0),
                  "signed_at": 2.0, "pubkey": OP_PEM, "signature": h["X-Operator-Signature"]}
        self.assertEqual(CE.verify_report(forged, allow, now=3.0, max_age_s=10, current_evaluator="e",
                                          current_suite="s"), "INVALID")


if __name__ == "__main__":
    res = unittest.main(exit=False, verbosity=1).result
    total = res.testsRun; bad = len(res.failures) + len(res.errors)
    print("A518: %d/%d passed" % (total - bad, total))
    sys.exit(1 if bad else 0)

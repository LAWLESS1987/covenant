"""EA7. Exercise the real Earn dispatcher with synthetic evidence and stub payments."""
from dataclasses import replace
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

sys.path.insert(0, str(Path(__file__).resolve().parent))
import covenant_earn as earn
import test_ea1_earn as lab
from tools import earn_acceptance, earn_evidence as ev, earn_shadow as shadow


def reference(raw):
    def public(k):
        return k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    identity = dict(subject="customer-A", document="doc-A", version="v1",
                    field="quote", unit="USD", event="original")
    record = ev.canonical(dict(current=dict(identity, value="45.00"), parent=None))
    prior = ev.canonical(dict(identity, contract="earn-original-quote-accepted-v1",
                              job="job-A", amount="45.00", record_sha256=ev.digest(record),
                              accepted_at=10, expires=90))
    issuer = Ed25519PrivateKey.generate()
    pin = earn_acceptance.AcceptancePin("job-A", ev.digest(prior), public(issuer), 16, 80)
    job = ev.Job("job-A", **identity, raw_sha256=ev.digest(raw), record_sha256=ev.digest(record))
    roots = {role: Ed25519PrivateKey.generate() for role in ev.ROLES}
    binding = dict(vars(job), issued=12, expires=70, purpose="quote_comparison")
    signatures = {r: k.sign(ev.signing_bytes(r, binding)).hex() for r, k in roots.items()}
    return shadow.Reference(job, record, ev.canonical(dict(binding=binding, signatures=signatures)),
                            tuple(map(public, roots.values())), pin, prior, issuer.sign(prior))


class Shadow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        sign = lab.isolated_signer(tmp.name)
        sign.__enter__()
        self.addCleanup(sign.__exit__, None, None, None)
        self.grant = lab.write_grant(str(root / "grant.json"))
        lab.write_sanctions(str(root / "screen.json"), [])
        self.fac = lab.StubFacilitator()
        self.gate = lab.StubGate()
        self.app = earn.App(gate=self.gate, facilitator=self.fac,
                            ledger=str(root / "ledger.jsonl"), grant_path=str(root / "grant.json"),
                            say=lambda *a: None, trials_dir=str(root / "trials"), paused_=lambda: (False, ""),
                            sanctions_path=str(root / "screen.json"), funnel_path=str(root / "funnel.json"))
        self.raw = ev.canonical(dict(text="Record original quote as 45.00 USD."))
        self.ref = reference(self.raw)
        self.route = "/earn/shape"

    def call(self, ref, raw=None, now=20):
        body = self.raw if raw is None else raw
        args = ("POST", self.route, lab.sig("shape", self.grant), body, "https://example.invalid")
        # A counting boundary preserves the very object returned by Earn.
        seen = []
        def dispatch(*params):
            self.assertEqual(params, args)
            seen.append(self.app.handle(*params))
            return seen[-1]
        boundary = Mock(handle=dispatch)
        with patch.object(shadow, "time") as clock:
            clock.time.return_value = now
            result, note = shadow.handle_once(boundary, *args, reference=ref)
        self.assertEqual(len(seen), 1)
        self.assertIs(result, seen[0])
        self.assertIs(type(note), ev.Evidence)
        with self.assertRaises(TypeError):
            bool(note)
        return result, note

    def test_match_then_redelivery(self):
        result, note = self.call(self.ref)
        self.assertEqual((result[0], note.status), (200, "match"))
        self.assertEqual([c[0] for c in self.fac.calls], ["verify", "settle"])
        calls = self.gate.calls
        again, repeat = self.call(self.ref)
        self.assertTrue(again[2]["redelivered"])
        self.assertEqual(repeat.reason, "no_new_delivery")
        self.assertEqual([c[0] for c in self.fac.calls], ["verify", "settle"])
        self.assertEqual(self.gate.calls, calls)

    def test_amount_is_not_the_fee(self):
        raw = ev.canonical(dict(text="Record original quote as 95.00 USD."))
        result, note = self.call(reference(raw), raw)
        self.assertEqual((result[0], note.status), (200, "review_mismatch"))
        self.assertNotIn("review_mismatch", str(result))
        self.assertEqual([c[0] for c in self.fac.calls], ["verify", "settle"])

    def test_reassigned(self):
        ref = replace(self.ref, pin=replace(self.ref.pin, job="job-B"))
        result, note = self.call(ref)
        self.assertEqual((result[0], note.status), (200, "binding_conflict"))

    def test_original_bytes(self):
        result, note = self.call(self.ref, self.raw + b" ")
        self.assertEqual((result[0], note.reason), (200, "different_bytes"))
        other = shadow.after_response("POST", self.route, b"{}", result, self.ref, 20)
        self.assertEqual(other.reason, "different_service_input")
        self.assertEqual(shadow.after_response("POST", "/earn/receipt", self.raw, result,
                                               self.ref, 20).reason, "out_of_scope")

    def test_no_fallback_to_payment(self):
        result, note = self.call(None)
        self.assertEqual((result[0], note.reason), (200, "no_independent_reference"))
        expired = shadow.after_response("POST", self.route, self.raw, result, self.ref, 90)
        self.assertEqual(expired.status, "undetermined")

    def test_service_closed(self):
        self.app.paused_ = lambda: (True, "test")
        result, note = self.call(self.ref)
        self.assertEqual((result[0], note.status), (503, "undetermined"))
        self.assertEqual((self.fac.calls, self.gate.calls), ([], 0))

    def test_refusal(self):
        self.gate.state = "violates"
        result, note = self.call(self.ref)
        self.assertEqual((result[0], note.status), (503, "undetermined"))
        self.assertFalse(self.fac.calls)

    def test_pending(self):
        self.fac.mode = "pending"
        result, note = self.call(self.ref)
        self.assertNotEqual(result[0], 200)
        self.assertEqual(note.status, "undetermined")
        self.assertEqual([c[0] for c in self.fac.calls], ["verify", "settle"])

    def test_observer_failure(self):
        with patch.object(earn_acceptance, "review_accepted_original", side_effect=RuntimeError("private")):
            result, note = self.call(self.ref)
        self.assertEqual((result[0], note.reason), (200, "observation_error"))
        self.assertNotIn("private", repr(note))
        self.assertEqual([c[0] for c in self.fac.calls], ["verify", "settle"])

    def test_no_retry_on_dispatch_error(self):
        app = Mock()
        error = RuntimeError("synthetic")
        app.handle.side_effect = error
        with self.assertRaises(RuntimeError) as caught:
            shadow.handle_once(app, "POST", self.route, {}, self.raw, "", reference=self.ref)
        self.assertIs(caught.exception, error)
        app.handle.assert_called_once()


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=2).result
    count = result.testsRun
    bad = len(result.failures) + len(result.errors) + len(result.skipped)
    print(f"EA7: {count - bad}/{count} passed")
    sys.exit(int(bool(bad) or not count))

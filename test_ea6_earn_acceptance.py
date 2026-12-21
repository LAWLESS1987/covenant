"""EA6. Synthetic acceptance evidence survives reassignment of later intake alone."""
from dataclasses import replace
from pathlib import Path
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tools import earn_acceptance as ac, earn_assessment as assessment, earn_evidence as ev  # noqa: E402


def main():
    checks = []

    def check(name, ok):
        print("ok  " if ok else "FAIL", name)
        checks.append(bool(ok))

    def public(key):
        return key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)

    issuer = Ed25519PrivateKey.generate()
    signers = {k: Ed25519PrivateKey.generate() for k in ev.ROLES}
    roots = tuple(public(k) for k in signers.values())

    def intake(job="job-A", subject="customer-A", document="quote-A", version="1",
               amount="45.00", claim="45.00", event="original", unit="USD", field="quote"):
        source = dict(subject=subject, document=document, version=version, field=field,
                      unit=unit, event=event)
        record = ev.canonical(dict(current=dict(source, value=amount), parent=None))
        raw = ev.canonical({"text": "Record original quote as " + claim + " USD."})
        expected = ev.Job(job, **source, raw_sha256=ev.digest(raw), record_sha256=ev.digest(record))
        binding = dict(vars(expected), issued=12, expires=80, purpose="quote_comparison")
        signatures = {r: k.sign(ev.signing_bytes(r, binding)).hex() for r, k in signers.items()}
        return (expected, raw, record, ev.canonical(dict(binding=binding, signatures=signatures)), roots)

    def pinned(body, key=issuer, job="job-A"):
        pin = ac.AcceptancePin(job, ev.digest(body), public(key), 15, 40)
        return dict(pin=pin, receipt=body, signature=key.sign(body))

    # Build the fictional register independently of the assigned job and claim.
    original = b'{"current":{"document":"quote-A","event":"original","field":"quote","subject":"customer-A",' \
               b'"unit":"USD","value":"45.00","version":"1"},"parent":null}'
    accepted = dict(contract="earn-original-quote-accepted-v1", job="job-A", subject="customer-A",
                    document="quote-A", version="1", unit="USD", field="quote", event="original",
                    record_sha256=ev.digest(original), amount="45.00", accepted_at=10, expires=30)
    record = ev.canonical(accepted)
    frozen = pinned(record)
    good = intake()
    pin = frozen["pin"]

    def review(inputs=good, now=20, **changes):
        return ac.review_accepted_original(*inputs, now, **dict(frozen, **changes))

    def want(label, result, status, reason=None):
        check(label, result.status == status and (reason is None or result.reason == reason))

    unknown, conflict = "undetermined", "binding_conflict"
    check("independent original fixture", good[2] == original)
    want("original", review(), "match")
    want("altered request", review(intake(claim="95.00")), "review_mismatch")
    wrong = intake(job="job-B", subject="customer-B", document="quote-B", amount="95.00", claim="95.00")
    want("reassigned intake passes the earlier comparison", assessment.review_quote(*wrong, 20), "match")
    want("pinned original catches a consistent reassignment", review(wrong), conflict, "reassigned_job")
    other = dict(accepted, job="job-B", subject="customer-B", document="quote-B",
                 amount="95.00", record_sha256=ev.digest(wrong[2]))
    swapped = pinned(ev.canonical(other), job="job-B")
    want("receipt swap with intact pin", review(receipt=swapped["receipt"], signature=swapped["signature"]),
         conflict, "different_receipt")
    want("job B has a genuine match under its own register", review(wrong, **swapped), "match")
    want("pin swap alone", review(pin=swapped["pin"]), conflict, "reassigned_job")
    for name, value in (("subject", "customer-B"), ("document", "quote-B"), ("version", "2"),
                        ("event", "refund"), ("unit", "EUR"), ("field", "fee"), ("amount", "46.00")):
        want("resigned intake change " + name, review(intake(**{name: value})), conflict,
             "different_accepted_source")
    for name, value in (("job", "job-B"), ("subject", "customer-B"), ("document", "quote-B"),
                        ("version", "2"), ("field", "fee"), ("event", "refund"), ("unit", "EUR"),
                        ("record_sha256", ev.digest(b"another record"))):
        want("isolated register change " + name, review(**pinned(ev.canonical(dict(accepted, **{name: value})))),
             conflict, "different_accepted_source")
    want("signed amount contradicts pinned bytes", review(**pinned(ev.canonical(dict(accepted, amount="46.00")))),
         conflict, "different_accepted_amount")
    for v in ("45", "045.00", "45.000", "45e0", 45, True, None):
        want("noncanonical amount " + repr(v), review(**pinned(ev.canonical(dict(accepted, amount=v)))),
             unknown, "invalid_accepted_amount")
    for key in frozen:
        want("absent " + key, review(**{key: None}), unknown)
    for i, label in enumerate(("intake", "body", "source", "assignment", "roots")):
        args = list(good)
        args[i] = None
        want("missing " + label, review(args), unknown)
    want("wrong body bytes", review((good[0], good[1]+b" ", *good[2:])), conflict, "different_bytes")
    want("wrong source bytes", review((*good[:2], good[2]+b" ", *good[3:])), conflict, "different_bytes")
    want("unverified intake", review((*good[:3], b"{}", roots)), unknown)
    want("receipt signed by intake", review(**pinned(record, signers["intake"])), unknown, "shared_issuer_key")
    want("signature swap", review(signature=swapped["signature"]), unknown, "invalid_acceptance_signature")
    want("untrusted signer", review(pin=replace(pin, issuer_key=public(Ed25519PrivateKey.generate()))),
         unknown, "invalid_acceptance_signature")
    for label, body in (("unrecognized format", b"[]"), ("malformed", b"{"),
                        ("different encoding", record+b" "), ("duplicate", b'{"amount":"45.00",'+record[1:]),
                        ("extra field", ev.canonical(dict(accepted, approved=True))),
                        ("wrong domain", ev.canonical(dict(accepted, contract="payment")))):
        want(label, review(**pinned(body)), unknown, "invalid_acceptance")
    for label, updates in (("not yet observed", dict(checked_at=21)), ("expired snapshot", dict(valid_until=20)),
                           ("boolean time", dict(checked_at=True))):
        want(label, review(pin=replace(pin, **updates)), unknown, "stale_or_invalid_snapshot")
    want("unknown clock", review(now=None), unknown, "stale_or_invalid_snapshot")
    for stamp, expected in ((14, unknown), (15, "match"), (29, "match"), (30, unknown)):
        want("validity boundary " + str(stamp), review(now=stamp), expected)
    for name, value in (("accepted_at", True), ("accepted_at", 16), ("expires", 20)):
        want("invalid receipt time " + name + repr(value),
             review(**pinned(ev.canonical(dict(accepted, **{name: value})))), unknown, "stale_or_invalid_acceptance")
    want("acceptance cannot postdate intake", review(**pinned(ev.canonical(dict(accepted, accepted_at=13)))),
         unknown, "acceptance_after_intake")
    try:
        bool(review())
    except TypeError:
        check("no boolean authorization", True)
    else:
        check("no boolean authorization", False)
    want("restored", review(), "match")
    print("EA6: %d/%d passed" % (sum(checks), len(checks)))
    return int(not all(checks))


if __name__ == "__main__":
    raise SystemExit(main())

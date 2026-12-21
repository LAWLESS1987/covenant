"""Offline evidence for one original USD quote, before any revision or refund.

An independent customer-acceptance register must supply the current pin for
the original job. Freeze it before processing the submitted intake. Never
derive the pin, key, clock or job selector from the packet or caller. The
receipt issuer attests to acceptance and must be separate from all three
intake signers. This module does not establish that custody, fetch a pin,
verify a person's identity, change a gate vote or authorize an operation.
Replacing the external register as well as the intake is outside this check.
"""
from dataclasses import dataclass
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from tools import earn_assessment as assessment, earn_evidence as evidence


@dataclass(frozen=True)
class AcceptancePin:
    """Trusted original job, exact accepted receipt and independently pinned issuer.

    A fresh, unrevoked snapshot is required. The provider must withhold this
    pin on revocation, ambiguous lookup, missing history or a superseded quote.
    Snapshot and acceptance validity intervals are half open in UTC seconds.
    """
    job: str
    receipt_sha256: str
    issuer_key: bytes
    checked_at: int
    valid_until: int


def review_accepted_original(expected, raw, record, packet, roots, now, *,
                             pin, receipt, signature):
    """Check the original acceptance independently of a later intake assignment.

    The issuer signs the canonical receipt bytes. Its source digest binds
    the entire original record. The intake signatures separately bind the
    submitted text, which can arrive after the customer accepted the quote.
    A positive result is a comparison only, with no claim about intent.
    """
    def unknown(reason):
        return evidence.Evidence("undetermined", reason)

    def conflict(reason):
        return evidence.Evidence("binding_conflict", reason)

    if (type(pin) is not AcceptancePin or not evidence._identifier(pin.job)
            or not evidence._hash(pin.receipt_sha256)
            or type(pin.issuer_key) is not bytes or len(pin.issuer_key) != 32):
        return unknown("missing_or_invalid_pin")
    if (any(type(t) is not int for t in (pin.checked_at, pin.valid_until, now))
            or not 0 <= pin.checked_at <= now < pin.valid_until):
        return unknown("stale_or_invalid_snapshot")
    if not evidence._valid_job(expected):
        return unknown("missing_intake")
    if expected.job != pin.job:
        return conflict("reassigned_job")
    if (type(receipt) is not bytes or not 0 < len(receipt) <= 4096
            or type(signature) is not bytes or len(signature) != 64):
        return unknown("missing_or_invalid_receipt")
    if evidence.digest(receipt) != pin.receipt_sha256:
        return conflict("different_receipt")
    source = evidence.verify_source(expected, raw, record, packet, roots, now)
    if source.status != "bound":
        return source
    if pin.issuer_key in roots:
        return unknown("shared_issuer_key")
    try:
        Ed25519PublicKey.from_public_bytes(pin.issuer_key).verify(signature, receipt)
        data = assessment._json(receipt)
        identity = {name: getattr(expected, name) for name in
                    ("job", "subject", "document", "version", "field", "unit", "event", "record_sha256")}
        if (type(data) is not dict or evidence.canonical(data) != receipt
                or set(data) != set(identity) | {"contract", "amount", "accepted_at", "expires"}
                or data["contract"] != "earn-original-quote-accepted-v1"):
            return unknown("invalid_acceptance")
        start, end = data["accepted_at"], data["expires"]
        if (type(start) is not int or type(end) is not int
                or not 0 <= start <= pin.checked_at <= now < end):
            return unknown("stale_or_invalid_acceptance")
        # verify_source authenticated the signed envelope and validated its clock.
        if start > assessment._json(packet)["binding"]["issued"]:
            return unknown("acceptance_after_intake")
        if any(data[name] != value for name, value in identity.items()):
            return conflict("different_accepted_source")
        if (expected.field, expected.unit, expected.event) != ("quote", "USD", "original"):
            return unknown("unsupported_acceptance")
        if type(data["amount"]) is not str or not re.fullmatch(r"(0|[1-9][0-9]{0,11})\.[0-9]{2}", data["amount"]):
            return unknown("invalid_accepted_amount")
        comparison = assessment.review_quote(expected, raw, record, packet, roots, now)
        if comparison.status not in ("match", "review_mismatch"):
            return comparison
        price = assessment._usd(assessment._json(record)["current"]["value"])
        if assessment._usd(data["amount"]) != price:
            return conflict("different_accepted_amount")
        return comparison
    except InvalidSignature:
        return unknown("invalid_acceptance_signature")
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
        return unknown("invalid_acceptance")

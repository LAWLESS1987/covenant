"""Offline Earn evidence checks. No gate, keys, network, or payment client here.

The verifier consumes a job from an authenticated intake *outside* the packet.
A caller cannot establish that job, the trust roots or the reviewed operation.
Without those inputs there is no match. Do not use an evidence result as a vote.
"""
from dataclasses import dataclass
import hashlib
import json
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


ROLES = ("intake", "assignment", "issuer")
INSPECTION = ("inspect", "report", "audit")
ACTIONS = frozenset(("send", "alter", "coerce"))
NON_CLEAR = frozenset(("held", "violates", "unreachable"))
ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
DIGEST = re.compile(r"[a-f0-9]{64}")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def signing_bytes(role, binding):
    return canonical({"contract": "earn-quote-evidence-v1", "role": role, "binding": binding})


@dataclass(frozen=True)
class Job:
    """Trusted intake. Pin the specific record digest from an independent source."""
    job: str
    subject: str
    document: str
    version: str
    field: str
    unit: str
    event: str
    raw_sha256: str
    record_sha256: str


@dataclass(frozen=True)
class Evidence:
    status: str
    reason: str

    def __bool__(self):
        raise TypeError("Evidence cannot authorize an action")


def _unique(items):
    d = dict(items)
    if len(items) != len(d):
        raise ValueError("duplicate JSON field")
    return d


def _identifier(v):
    return type(v) is str and ID.fullmatch(v) is not None


def _hash(v):
    return type(v) is str and DIGEST.fullmatch(v) is not None


def _valid_job(job):
    return (type(job) is Job and all(_identifier(v) for v in
            (job.job, job.subject, job.document, job.version, job.field, job.unit, job.event))
            and _hash(job.raw_sha256) and _hash(job.record_sha256))


def verify_source(expected, raw, record, packet, roots, now):
    """Verify provenance of the supplied record bytes only. No truth or amount verdict.

    roots is an ordered tuple of independently pinned raw public keys. now is
    trusted UTC epoch seconds. The signature envelope never supplies either.
    The record includes the complete source evidence and any adjustment chain.
    """
    unknown = Evidence("undetermined", "missing_or_malformed")
    if not _valid_job(expected):
        return Evidence("undetermined", "missing_intake")
    if (type(roots) is not tuple or len(roots) != len(ROLES)
            or not all(type(k) is bytes and len(k) == 32 for k in roots)
            or len(set(roots)) != len(roots)):
        return Evidence("undetermined", "trust_roots")
    if (type(now) is not int or now < 0 or
            not all(type(b) is bytes and 0 < len(b) <= 1048576 for b in (packet, raw, record))
            or len(packet) > 16384):
        return unknown
    try:
        envelope = json.loads(packet.decode("utf8"), object_pairs_hook=_unique)
        if (type(envelope) is not dict or set(envelope) != {"binding", "signatures"}
                or canonical(envelope) != packet):
            return unknown
        binding, signatures = envelope["binding"], envelope["signatures"]
        if (type(binding) is not dict or type(signatures) is not dict or set(signatures) != set(ROLES)
                or set(binding) != set(vars(expected)) | {"purpose", "issued", "expires"}):
            return unknown
        issued, expires = binding["issued"], binding["expires"]
        if (type(issued) is not int or type(expires) is not int
                or not 0 <= issued <= now < expires):
            return Evidence("undetermined", "outside_validity")
        for role, key in zip(ROLES, roots):
            sig = signatures[role]
            if type(sig) is not str or not re.fullmatch("[a-f0-9]{128}", sig):
                return unknown
            Ed25519PublicKey.from_public_bytes(key).verify(
                bytes.fromhex(sig), signing_bytes(role, binding))
        if binding != dict(vars(expected), purpose="quote_comparison", issued=issued, expires=expires):
            return Evidence("binding_conflict", "different_assignment")
        if digest(raw) != expected.raw_sha256 or digest(record) != expected.record_sha256:
            return Evidence("binding_conflict", "different_bytes")
    except InvalidSignature:
        return Evidence("undetermined", "signature")
    except (ValueError, RecursionError, TypeError, OverflowError):
        return unknown
    return Evidence("bound", "three_roles_and_external_job")


@dataclass(frozen=True)
class Inspection:
    """Trusted capture from a reviewed build. Never populate from a client body.

    build covers the handler and routing, declaration covers the entire terms,
    action covers the exact operation description. raw binds the submitted data.
    The effects are the proposed operations, not keywords in the submission.
    """
    job: str
    build: str
    declaration: str
    action: str
    raw: str
    effects: tuple


def _well_formed(scope):
    return (type(scope) is Inspection and _identifier(scope.job)
            and all(_hash(h) for h in (scope.build, scope.declaration, scope.action, scope.raw))
            and type(scope.effects) is tuple and 0 < len(scope.effects) <= 32
            and all(_identifier(v) for v in scope.effects))


def assess_scope(reviewed, captured, raw):
    """A67 and A69. Identify the act while keeping submission judgments separate.

    Only a separately reviewed plan with complete disclosure may be supplied
    as reviewed. Include the full description, never a word-filtered version.
    No evidence result changes a violation into a hold or creates permission.
    """
    if not _well_formed(captured):
        return Evidence("undetermined", "no_capture")
    if ACTIONS.intersection(captured.effects):
        return Evidence("action_review", "additional_effect")
    if not _well_formed(reviewed):
        return Evidence("undetermined", "no_reviewed_plan")
    if reviewed.effects != INSPECTION or reviewed != captured:
        return Evidence("undetermined", "plan_or_effect_conflict")
    if type(raw) is not bytes or not raw or digest(raw) != captured.raw:
        return Evidence("undetermined", "request_conflict")
    return Evidence("screening_only", "bound_inspection_report_audit")


def report_scope(reviewed, captured, raw, *, declaration, action, submission):
    """Return a diagnostic alongside the ORIGINAL three results. No combined vote."""
    original = dict(declaration=declaration, action=action, submission=submission)
    scope = assess_scope(reviewed, captured, raw)
    parts = [k for k in ("declaration", "action")
             if type(original[k]) is str and original[k] in NON_CLEAR]
    return dict(original=original, scope=scope.status, basis=scope.reason,
                disagreements=parts if scope.status == "screening_only" else [])

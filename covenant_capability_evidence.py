#!/usr/bin/env python3
"""covenant_capability_evidence.py -- a node's own measurement of its own judge, signed by a monitoring key (A518).

WHY. HF 192925: every node published the same judge fields ("2 independent judge seats"), including a tower whose
judge could clear nothing, so a self-report described configuration, not capability. John6666's answer (#4,
2026-12-02): keep the observer GET-only, let each node produce bounded capability evidence on its own schedule, sign
it with a key scoped to that purpose (never the node key, which node start seeds into the operator allowlist), and keep
measurement time apart from signing time, because "A new signature should not make that run current".

WHAT IT IS. Three pure functions and one file:
  build_report  -- the measured claims: subject node, evaluator identity, suite digest, run STATUS, verdict counts,
                   measured_at. A status (OK / NOT_RUN / BUSY / STALE / FAILED) is never a judge's verdict (HOLD,
                   ALLOW, BLOCK); a non-OK report is evidence of no capability, not of caution.
  sign_report   -- RSA-PSS over a domain-tagged canonical encoding (COVENANT_CAPABILITY_REPORT_V1), with signed_at
                   recorded beside the report, not inside measured_at.
  verify_report -- VALID / UNTRUSTED_KEY / INVALID / HISTORICAL / STALE, checked against a monitoring-key allowlist
                   (`register_monitoring_key`), the current evaluator and suite, and the age of the MEASUREMENT.

WHAT IT IS NOT. No network, no scheduler, no route: nothing here lets a peer start a run (A518 O2 guards that the
node has no such route). It is not yet called by a running node or published in /health; that wiring, and where
each tower keeps its monitoring key, are later steps. A signature authenticates the report, not its truth: a
dishonest reporter signs a dishonest report just as validly.
"""
import base64
import json
import os
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

DOMAIN = b"COVENANT_CAPABILITY_REPORT_V1"
PURPOSE = "covenant-capability-evidence/v1"
STATUSES = ("OK", "NOT_RUN", "BUSY", "STALE", "FAILED")
MAX_FUTURE_SKEW_S = 300.0
_PSS = padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH)


def build_report(subject, evaluator, suite_digest, status, verdicts, measured_at):
    if status not in STATUSES:
        raise ValueError("status must be one of %s, not %r (a verdict such as HOLD is not a run status)"
                         % (STATUSES, status))
    v = {str(k): int(n) for k, n in dict(verdicts or {}).items()}
    if set(v) & set(STATUSES):
        raise ValueError("a run status appears among the verdict counts")
    return {"version": 1, "purpose": PURPOSE, "subject": str(subject), "evaluator": str(evaluator),
            "suite_digest": str(suite_digest), "status": status, "verdicts": v, "measured_at": float(measured_at)}


def counts_as_capability(report):
    """Only a completed run is evidence the judge works; NOT_RUN / BUSY / STALE / FAILED never count."""
    return report.get("status") == "OK"


def _payload(report, signed_at, pubkey_pem):
    body = json.dumps({"report": report, "signed_at": float(signed_at), "pubkey": pubkey_pem},
                      sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return DOMAIN + b"\x00" + body.encode("ascii")


def sign_report(report, private_key, pubkey_pem, signed_at=None):
    signed_at = time.time() if signed_at is None else float(signed_at)
    sig = private_key.sign(_payload(report, signed_at, pubkey_pem), _PSS, hashes.SHA256())
    return {"report": report, "signed_at": signed_at, "pubkey": pubkey_pem, "signature": base64.b64encode(sig).decode()}


def _load_allow(path):
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {"purpose": "capability-report", "keys": []}
    return d if isinstance(d, dict) and d.get("purpose") == "capability-report" else {"purpose": "capability-report", "keys": []}


def register_monitoring_key(path, pubkey_pem, label):
    """Add a key to the monitoring allowlist. A separate file from the operator allowlist: a key here can sign
    capability reports and nothing else."""
    d = _load_allow(path)
    if not any(k.get("pubkey") == pubkey_pem for k in d["keys"]):
        d["keys"].append({"pubkey": pubkey_pem, "label": str(label), "added_at": time.time()})
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1)
    os.replace(tmp, path)


def verify_report(signed, allowlist_path, now, max_age_s, current_evaluator, current_suite):
    try:
        report, signed_at, pem, sig = signed["report"], float(signed["signed_at"]), signed["pubkey"], signed["signature"]
        measured_at = float(report["measured_at"])
    except (KeyError, TypeError, ValueError):
        return "INVALID"
    if not any(k.get("pubkey") == pem for k in _load_allow(allowlist_path)["keys"]):
        return "UNTRUSTED_KEY"
    try:
        pub = serialization.load_pem_public_key(pem.encode(), backend=default_backend())
        pub.verify(base64.b64decode(sig), _payload(report, signed_at, pem), _PSS, hashes.SHA256())
    except (InvalidSignature, ValueError, TypeError):
        return "INVALID"
    if report.get("purpose") != PURPOSE or report.get("status") not in STATUSES:
        return "INVALID"
    if signed_at > now + MAX_FUTURE_SKEW_S or measured_at > signed_at:
        return "INVALID"
    if report.get("evaluator") != current_evaluator or report.get("suite_digest") != current_suite:
        return "HISTORICAL"
    if now - measured_at > max_age_s:
        return "STALE"
    return "VALID"

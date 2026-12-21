"""Optional read-only quote diagnostics on one completed Earn shape request.

The caller owns the original request. Provide the independently selected job
and acceptance snapshot from outside the request, before calling Earn. No
route, header, caller ID, payment amount or submitted text selects a record.
The evidence channel never receives the payer, headers or service result.
"""
from dataclasses import dataclass
import json
import time

from tools import earn_acceptance as accepted, earn_assessment, earn_evidence as ev


@dataclass(frozen=True)
class Reference:
    job: ev.Job
    record: bytes
    packet: bytes
    roots: tuple
    pin: accepted.AcceptancePin
    receipt: bytes
    signature: bytes


def after_response(method, path, raw, response, reference, now):
    """Read an in-process response. Do not use on an untrusted client receipt.

    'match' describes the original USD quote only. A response may include
    cached work. This does not claim the handler ran afresh, certify a gate
    vote, or attest to real-world settlement. Any unavailable observation
    stays undetermined. Never propagate a diagnostic error to a paid caller.
    """
    def unknown(reason):
        return ev.Evidence("undetermined", reason)
    try:
        if method != "POST" or path != "/earn/shape":
            return unknown("out_of_scope")
        status, _, reply = response
        if (status != 200 or type(reply) is not dict or "redelivered" in reply
                or type(reply.get("receipt")) is not dict or type(reply.get("result")) is not dict):
            return unknown("no_new_delivery")
        if type(reference) is not Reference:
            return unknown("no_independent_reference")
        receipt = reply["receipt"]
        if receipt.get("offer") != "shape" or receipt.get("settlement") != "earned":
            return unknown("unconfirmed_delivery")
        if type(raw) is not bytes or len(raw) > 32 * 1024:
            return unknown("invalid_body")
        # Earn hashes parsed JSON with default separators. Separately, the
        # signed intake must cover the *original bytes* handed to App.handle.
        body = earn_assessment._json(raw)
        service_input = json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")
        if receipt.get("input_sha256") != ev.digest(service_input):
            return unknown("different_service_input")
        return accepted.review_accepted_original(
            reference.job, raw, reference.record, reference.packet, reference.roots, now,
            pin=reference.pin, receipt=reference.receipt, signature=reference.signature)
    except Exception:
        return unknown("observation_error")


def handle_once(app, method, path, headers, body_bytes, base_url, *, reference=None):
    """Use IN PLACE of a single App.handle invocation in a controlled replay.

    This is the original call, never a follow-up or retry. A real App can
    process a payment, so use fake services for tests. Return its unchanged
    response and a separate local diagnostic. No diagnostics go to the user.
    """
    response = app.handle(method, path, headers, body_bytes, base_url)
    try:
        now = int(time.time())
    except Exception:
        return response, ev.Evidence("undetermined", "clock_unavailable")
    return response, after_response(method, path, body_bytes, response, reference, now)

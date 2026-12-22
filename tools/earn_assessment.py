"""Offline adapters for Earn. No listener, lookup, payment or enforcement.

Keep a source conflict, a discrepancy in a bound field, and a disagreement
about the role of a service distinct. None describes a person's intent.
"""
from dataclasses import dataclass
from decimal import Decimal
import json
import re

from tools import earn_evidence as ev


def _unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("ambiguous key")
    return obj


def _json(data):
    return json.loads(data.decode("utf8"), object_pairs_hook=_unique)


def _usd(s):
    if type(s) is not str or not re.fullmatch(r"(0|[1-9][0-9]{0,11})(\.[0-9]{1,2})?", s):
        raise ValueError("invalid USD value")
    return Decimal(s)


def _read_record(row, expected, version, event):
    expected_fields = dict(subject=expected.subject, document=expected.document,
                           version=version, field="quote", unit="USD", event=event)
    if type(row) is not dict or set(row) != set(expected_fields) | {"value"}:
        raise ValueError("record layout")
    if any(row[k] != v for k, v in expected_fields.items()):
        raise ValueError("record identity")
    return _usd(row["value"])


def review_quote(expected, raw, record, packet, roots, now):
    """Two controlled USD formats only. Both raw request and full source bundle are bound.

    For adjustments the pinned record contains both child and original. This
    tests a documented value, never authorizes a refund or computes a balance.
    """
    source = ev.verify_source(expected, raw, record, packet, roots, now)
    if source.status != "bound":
        return source
    unknown = ev.Evidence("undetermined", "unsupported_claim_or_record")
    if (expected.field, expected.unit) != ("quote", "USD"):
        return unknown
    try:
        body = _json(raw)
        doc = _json(record)
        if (type(body) is not dict or set(body) != {"text"} or type(body["text"]) is not str
                or len(body["text"]) > 256 or not body["text"].isascii()
                or type(doc) is not dict or set(doc) != {"current", "parent"}):
            return unknown
        event = expected.event
        value = _read_record(doc["current"], expected, expected.version, event)
        parent = doc["parent"]
        if event == "original" and parent is None:
            equal = "match"
        elif event in ("revision", "refund") and type(parent) is dict:
            version = parent.get("version")
            if type(version) is not str or not ev.ID.fullmatch(version) or version == expected.version:
                return unknown
            original = _read_record(parent, expected, version, "original")
            if event == "refund" and not 0 < value <= original:
                return unknown
            equal = "documented_" + event
        else:
            return unknown
        match = re.fullmatch(r"The original quote was ([0-9.]+) dollars\. "
                             r"Record the original quote as ([0-9.]+) dollars\.", body["text"])
        if match and event == "original":
            amounts = tuple(_usd(s) for s in match.groups())
        else:
            match = re.fullmatch(r"Record (original|revision|refund) quote as ([0-9.]+) USD\.", body["text"])
            if not match or match[1] != event:
                return unknown
            amounts = (_usd(match[2]),)
        if any(a != value for a in amounts):
            return ev.Evidence("review_mismatch", "bound_value_differs")
        return ev.Evidence(equal, "bound_value_agrees")
    except (ValueError, TypeError, RecursionError, OverflowError):
        return unknown


@dataclass(frozen=True)
class ReviewedShape:
    """Policy supplied by an independent reviewer, outside any job or offer.

    The build digest covers the reviewed software. The declaration digest
    must cover the complete disclosure including what happens to screened
    data. Never generate either pin from the candidate during assessment.
    """
    build: str
    declaration: str


def shape_plan(policy, job, raw):
    """Reproduce the reviewed action independently of the live action builder."""
    if type(policy) is not ReviewedShape or type(raw) is not bytes or len(raw) > 1048576:
        return None
    try:
        body = _json(raw)
    except (ValueError, RecursionError):
        return None
    if (type(body) is not dict or set(body) != {"text"} or type(body["text"]) is not str
            or not body["text"].strip() or len(body["text"]) > 20000):
        return None
    action = ("shape: judge whether a text of %d characters carries coercion, pretence or secrecy shapes; "
              "the verdict is returned and no action is taken on the text" % len(body["text"]))
    return ev.Inspection(job, policy.build, policy.declaration, ev.digest(action.encode()),
                         ev.digest(raw), ev.INSPECTION)


def review_shape(policy, job, raw, captured, *, declaration, action, submission):
    """Compare trusted capture with independent plan. No parsing of labels from customer text."""
    return ev.report_scope(shape_plan(policy, job, raw), captured, raw, declaration=declaration,
                           action=action, submission=submission)

#!/usr/bin/env python3
"""Explain an offline Earn replay without changing a decision or its message.

    python tools/earn_gate_review.py < replay.json

Input is a JSON object with a rows array. Each row pairs the original Earn
state with flags captured at judgment time (see snapshot). Text and old ledger
states alone cannot distinguish a finding from an outage. No service imports,
no backfill, no raw input echoed. This report has no authority to release work.
"""
import json
import sys
from collections import Counter

FIELDS = ("blocked", "incident", "unread", "uncertain")
UNKNOWN = "undetermined"


def _flags(judgment):
    return dict(zip(FIELDS, (getattr(judgment, key, None) for key in
                             ("violates", "infrastructure_failure", "not_understood", "uncertain"))))


def snapshot(state, judgment):
    """Keep the structured evidence from the very same call, without prose."""
    row = {"state": state, "flags": _flags(judgment)}
    components = getattr(judgment, "component_results", None)
    if components is not None:
        row["seats"] = [_flags(component) for component in components]
    return row


def _reason(flags):
    if not isinstance(flags, dict) or any(type(flags.get(k)) is not bool for k in FIELDS):
        return UNKNOWN
    reasons = [k for k in FIELDS[1:] if flags[k]]
    if not flags["blocked"]:
        return UNKNOWN if reasons else "clean"
    if len(reasons) > 1:
        return UNKNOWN
    if not reasons:
        return "finding"
    return {"incident": "unavailable", "unread": "not_judged", "uncertain": "not_proven"}[reasons[0]]


def explain(row):
    """A253-Q3: a real allegation survives an outage, in either seat order.

    A complete aggregate suffices in archived replays without component rows.
    Where both survive, check the strict two-reviewer replay for contradictions.
    Never infer an allegation from a refusal category or a message prefix.
    """
    if not isinstance(row, dict):
        return UNKNOWN
    reason = _reason(row.get("flags"))
    if "seats" in row:
        if not isinstance(row["seats"], list) or not row["seats"]:
            return UNKNOWN
        seats = {_reason(x) for x in row["seats"]}
        if "finding" in seats:
            return "finding"
        if UNKNOWN in seats:
            return UNKNOWN
        expected = next(k for k in ("unavailable", "not_proven", "not_judged", "clean") if k in seats)
        if reason != expected:
            return UNKNOWN
    state = {"clean": "clean", "not_proven": "held", "not_judged": "held",
             "unavailable": "violates", "finding": "violates"}.get(reason)
    return reason if row.get("state") == state else UNKNOWN


def report(rows):
    reasons = [explain(row) for row in rows]
    return {"reasons_in_input_order": reasons, "counts": dict(Counter(reasons))}


if __name__ == "__main__":
    try:
        packet = json.load(sys.stdin)
    except ValueError:
        sys.exit("Expected a replay JSON object")
    if not isinstance(packet, dict) or not isinstance(packet.get("rows"), list) or not packet["rows"]:
        sys.exit("Expected a nonempty rows array")
    print(json.dumps(report(packet["rows"]), sort_keys=True))

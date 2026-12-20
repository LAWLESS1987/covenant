#!/usr/bin/env python3
"""Explain an offline Earn replay without changing a decision or its message.

    python tools/earn_gate_review.py < replay.json

Input is a JSON object with a rows array. Each row pairs the original Earn
state with flags captured at judgment time (see snapshot). Raw Earn snapshots
mark the panel separately so losing a seat cannot turn it into a smaller
fixture. Unmarked seats describe a plain pair of reviewers. Text and old
ledger states alone cannot distinguish a finding from an outage. No service
imports, no backfill, no raw input echoed. This report cannot release work.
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
    if components is not None or str(getattr(judgment, "judge_id", "")).startswith("quorum("):
        # Capture the expected topology independently of how many entries
        # survived. Keep only the self-report role, never a judge identifier.
        row["panel"] = "earn"
        row["seats"] = []
        if isinstance(components, (list, tuple)):
            for component in components:
                seat = _flags(component)
                if getattr(component, "judge_id", None) == "mock_selfreport:0":
                    seat["self_report"] = True
                row["seats"].append(seat)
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
    if "panel" in row or "seats" in row:
        records = row.get("seats")
        if not isinstance(records, list):
            return UNKNOWN
        seats = {_reason(x) for x in records}
        # Report an explicit seat finding even when the envelope is damaged.
        # An aggregate alone cannot establish a finding in a broken panel.
        if "finding" in seats:
            return "finding"
        if UNKNOWN in seats:
            return UNKNOWN
        if "panel" in row:
            if row["panel"] != "earn" or len(records) != 3 or records[-1].get("self_report") is not True:
                return UNKNOWN
        elif len(records) != 2:
            return UNKNOWN
        if any("self_report" in seat for seat in records[:2]):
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

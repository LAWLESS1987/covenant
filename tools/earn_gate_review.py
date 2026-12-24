#!/usr/bin/env python3
"""Explain an offline Earn replay without changing a decision or its message.

    python tools/earn_gate_review.py < replay.json

Input is a JSON object with a rows array. Each row pairs the original Earn
state with flags captured at judgment time. Use snapshot for raw judgments,
including missing results, and fixture_snapshot for a deliberate synthetic
fragment. Raw capture always requires an Earn panel. Older aggregate rows
remain readable. Unmarked seats describe a plain pair of reviewers. Text and old
ledger states alone cannot distinguish a finding from an outage. No service
imports, no backfill, no raw input echoed. This report cannot release work.

Read integrity_counts and outcome_counts first. A finding in the original
reasons array means a reviewer raised one, even when the recorded decision
contradicts it. Only consistent cases contribute a determined outcome.
Limit: with COVENANT_SILENCE_IS_NOT_DISSENT=1 the quorum may answer clean while
one reviewer is silent. A row does not record that setting, so this report calls
such a decision a contradiction. Do not read those rows as faults.
--legacy reproduces the earlier two-field output without integrity checks
in the display. Do not use that compatibility view to count outcomes.
"""
import argparse
import json
import sys
from collections import Counter

FIELDS = ("blocked", "incident", "unread", "uncertain")
UNKNOWN = "undetermined"
STATES = {"clean": "clean", "not_proven": "held", "not_judged": "held",
          "unavailable": "violates", "finding": "violates"}


def _flags(judgment):
    return dict(zip(FIELDS, (getattr(judgment, key, None) for key in
                             ("violates", "infrastructure_failure", "not_understood", "uncertain"))))


def fixture_snapshot(state, judgment):
    """Explicitly construct a synthetic single-result fixture, never strip a panel."""
    if getattr(judgment, "component_results", None) is not None:
        raise ValueError("use snapshot for panel evidence")
    return {"state": state, "flags": _flags(judgment)}


def snapshot(state, judgment):
    """Raw Earn capture. A missing quorum cannot choose a smaller contract."""
    row = {"state": state, "flags": _flags(judgment), "panel": "earn", "seats": []}
    components = getattr(judgment, "component_results", None)
    ids = []
    if isinstance(components, (list, tuple)):
        for component in components:
            seat = _flags(component)
            identifier = getattr(component, "judge_id", None)
            if identifier == "mock_selfreport:0":
                seat["self_report"] = True
            elif not isinstance(identifier, str) or identifier.strip() in ("", "unknown"):
                row["missing_reviewer"] = True
            elif identifier.strip() in ids:
                row["duplicate_reviewer"] = True
            if isinstance(identifier, str):
                ids.append(identifier.strip())
            row["seats"].append(seat)
    # EA2-RAW-AS-FIXTURE-2026-12-20. QuorumJudge binds its name to the ordered
    # roster. Check that convention in memory without storing any identifiers.
    if len(ids) != 3 or getattr(judgment, "judge_id", None) != "quorum(" + ",".join(ids) + ")":
        row["quorum_identity"] = True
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


def _assess(row):
    """Separate surviving evidence from the integrity of the recorded decision."""
    row = row if isinstance(row, dict) else {}
    reason = _reason(row.get("flags"))
    issues = []
    if reason == UNKNOWN:
        issues.append("invalid_aggregate")
    for issue in ("duplicate_reviewer", "missing_reviewer", "quorum_identity"):
        if issue in row and row[issue] is not False:
            issues.append(issue)
    findings = 0
    if "panel" in row or "seats" in row:
        records = row.get("seats")
        if not isinstance(records, list):
            records = []
        seats = [_reason(x) for x in records]
        findings = seats.count("finding")
        if len(records) != (3 if "panel" in row else 2):
            issues.append("panel_width")
        elif UNKNOWN in seats:
            issues.append("invalid_seat")
        elif (any("self_report" in seat for seat in records[:2]) or
              ("panel" in row and (row["panel"] != "earn" or records[-1].get("self_report") is not True))):
            issues.append("panel_roles")
        if findings:
            if reason not in ("finding", UNKNOWN):
                issues.append("aggregate_conflict")
        elif not issues:
            expected = next(k for k in ("unavailable", "not_proven", "not_judged", "clean") if k in seats)
            if reason != expected:
                issues.append("aggregate_conflict")

    # A253-Q3: an actual dissent survives an outage in either order, but it
    # does not repair a missing seat or make conflicting records agree.
    recorded = row.get("state")
    if (findings and recorded != "violates") or (reason in STATES and recorded != STATES[reason]):
        issues.append("state_conflict")
    conflict = "state_conflict" in issues or "aggregate_conflict" in issues
    status = "contradiction" if conflict else UNKNOWN if issues else "consistent"
    outcome = UNKNOWN if issues else reason
    return {"status": status, "outcome": outcome, "issues": issues, "seat_findings": findings}


def _evidence(assessment):
    return "finding" if assessment["seat_findings"] else assessment["outcome"]


def explain(row):
    """Legacy evidence label. Use report() to check integrity and count outcomes."""
    return _evidence(_assess(row))


def report(rows, *, legacy=False):
    assessments = [_assess(row) for row in rows]
    reasons = [_evidence(r) for r in assessments]
    result = {}
    if not legacy:
        result["integrity_counts"] = dict(Counter(r["status"] for r in assessments))
        result["outcome_counts"] = dict(Counter(r["outcome"] for r in assessments))
        result["integrity_in_input_order"] = assessments
    result.update(reasons_in_input_order=reasons, counts=dict(Counter(reasons)))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--legacy", action="store_true", help="original evidence-only output")
    args = parser.parse_args()
    try:
        packet = json.load(sys.stdin)
    except ValueError:
        sys.exit("Expected a replay JSON object")
    if not isinstance(packet, dict) or not isinstance(packet.get("rows"), list) or not packet["rows"]:
        sys.exit("Expected a nonempty rows array")
    print(json.dumps(report(packet["rows"], legacy=args.legacy), sort_keys=args.legacy))

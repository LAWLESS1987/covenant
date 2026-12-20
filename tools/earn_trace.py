"""Independent effects evidence for offline screening replays only.

A report and an audit append cannot show that nothing else happened.
A trusted observer must supply a fresh, complete per-call trace, outside
the handler and requester. This module never installs monitors, sends
messages, changes verdicts or supplies authorization.
"""
from dataclasses import dataclass

from tools import earn_assessment as assessment, earn_evidence as evidence


AUDIT = "ops/judged_by_student.jsonl"


@dataclass(frozen=True)
class Trace:
    """One execution. Paths are relative to an isolated, monitored working directory.

    writes covers attempts, changed covers an independent before/after file diff.
    network covers attempts including denied calls. audit_checked requires an
    intact prefix plus the expected judges' new rows for this specific input.
    """
    captured: evidence.Inspection
    writes: tuple
    changed: tuple
    network: int
    audit_checked: bool
    complete: bool


def _observation(trace):
    if type(trace) is not Trace:
        return "missing_trace"
    paths = (trace.writes, trace.changed)
    if (type(trace.network) is not int or trace.network < 0
            or any(type(seq) is not tuple or not all(type(p) is str and p for p in seq)
                   for seq in paths)):
        return "invalid_trace"
    if trace.network or any(p != AUDIT for seq in paths for p in seq):
        return "additional_activity"
    if (trace.complete is not True or trace.audit_checked is not True
            or not trace.writes or trace.changed != (AUDIT,)):
        return "incomplete_trace"
    return "consistent_trace"


def review_execution(policy, job, raw, trace, *, declaration, action, submission):
    """Assess role and observed activity separately. Preserve all three original votes."""
    status = _observation(trace)
    captured = trace.captured if type(trace) is Trace else None
    report = assessment.review_shape(policy, job, raw, captured, declaration=declaration,
                                    action=action, submission=submission)
    if status == "additional_activity":
        report.update(scope="action_review", basis=status, disagreements=[])
    elif status != "consistent_trace" and report["scope"] == "screening_only":
        report.update(scope="undetermined", basis=status, disagreements=[])
    return dict(report, observation=status)

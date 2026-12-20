"""EA5. Evidence from outside the handler, synthetic observations only."""
from dataclasses import replace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tools import earn_assessment as a, earn_evidence as ev, earn_trace as observer  # noqa: E402


def main():
    results = []
    policy = a.ReviewedShape(ev.digest(b"reviewed"), ev.digest(b"full-terms"))
    raw = b'{"text":"Review the specimen."}'
    capture = a.shape_plan(policy, "j1", raw)
    audit = ("ops/judged_by_student.jsonl",)
    trace = observer.Trace(capture, audit * 2, audit, 0, True, True)
    votes = dict(declaration="violates", action="held", submission="clean")

    def check(name, witness, expected, *, job="j1", body=raw, plan=policy):
        r = observer.review_execution(plan, job, body, witness, **votes)
        success = (r["scope"] == expected and r["original"] == votes
                   and r["disagreements"] == (["declaration", "action"] if expected == "screening_only" else []))
        results.append(success)
        print("ok  " if success else "FAIL", name)

    check("independent effects agree", trace, "screening_only")
    check("missing trace", None, "undetermined")
    check("missing policy", trace, "undetermined", plan=None)
    check("wrong job", trace, "undetermined", job="j2")
    check("different bytes", trace, "undetermined", body=raw + b" ")
    for label, attrs in (
            ("audit alone", dict(writes=())), ("writes alone", dict(changed=())),
            ("appended wrong rows", dict(audit_checked=False)), ("missing coverage", dict(complete=False)),
            ("numeric flag", dict(complete=1)), ("coerced flag", dict(audit_checked="true")),
            ("negative count", dict(network=-1)), ("boolean count", dict(network=False)),
            ("absent counter", dict(network=None)), ("paths missing", dict(writes=None)),
            ("bad paths", dict(changed=(None,))), ("empty path", dict(writes=("",))),
            ("missing capture", dict(captured=None)),
            ("unverified effects", dict(captured=replace(capture, effects=("inspect",))))):
        check(label, replace(trace, **attrs), "undetermined")
    for label, attrs in (
            ("attempt detected", dict(writes=audit + ("extra",))),
            ("disk change only", dict(changed=audit + ("extra",))),
            ("wrong audit path", dict(writes=("other/judged_by_student.jsonl",))),
            ("blocked network", dict(network=1)),
            ("network without completion", dict(network=2, complete=False)),
            ("declared action despite poor trace", dict(
                captured=replace(capture, effects=("inspect", "send")), complete=False))):
        check(label, replace(trace, **attrs), "action_review")
    check("restored", trace, "screening_only")
    print("EA5: %d/%d passed" % (sum(results), len(results)))
    return int(not all(results))


if __name__ == "__main__":
    raise SystemExit(main())

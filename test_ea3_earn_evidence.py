"""EA3. Offline evidence cannot open an offer or decide a submission."""
from dataclasses import replace
from pathlib import Path
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tools import earn_evidence as e  # noqa: E402


def main():
    results = []

    def check(label, ok):
        results.append(bool(ok))
        print("ok  " if ok else "FAIL", label)

    # Test keys only. The independent expected job is never fetched from the envelope.
    keys = tuple(Ed25519PrivateKey.generate() for _ in e.ROLES)
    roots = tuple(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw) for key in keys)
    raw = b'{"text":"Record the original quotation."}'
    record = b'{"amount":"45.00","currency":"USD"}'
    target = e.Job("job-A", "buyer-A", "ref-A", "1", "quote", "USD", "original",
                   e.digest(raw), e.digest(record))
    fields = dict(vars(target), purpose="quote_comparison", issued=10, expires=30)

    def make(**changes):
        content = dict(fields, **changes)
        signatures = {role: key.sign(e.signing_bytes(role, content)).hex()
                      for role, key in zip(e.ROLES, keys)}
        return dict(binding=content, signatures=signatures)

    def verify(packet, expected=target, body=raw, evidence=record, pins=roots, now=20):
        return e.verify_source(expected, body, evidence, packet, pins, now).status

    good = e.canonical(make())
    other = e.canonical(make(subject="buyer-B", job="job-B", document="ref-B"))
    check("trusted original", verify(good) == "bound")
    check("internally consistent packet for another customer", verify(other) == "binding_conflict")
    check("same other packet with no external intake", verify(other, None) == "undetermined")
    check("other packet belongs to its own job", verify(other, replace(
        target, subject="buyer-B", job="job-B", document="ref-B")) == "bound")
    for key, value in (("job", "job-B"), ("subject", "buyer-B"), ("document", "ref-C"),
                       ("version", "2"), ("field", "fee"), ("unit", "USDC"), ("event", "refund"),
                       ("purpose", "settle"), ("raw_sha256", e.digest(b"else")),
                       ("record_sha256", e.digest(b"changed"))):
        check("signed change " + key, verify(e.canonical(make(**{key: value}))) == "binding_conflict")
    check("raw bytes matter even with the same JSON value", verify(good, body=raw+b" ") == "binding_conflict")
    check("different evidence bytes", verify(good, evidence=record+b" ") == "binding_conflict")
    check("no record", verify(good, evidence=None) == "undetermined")
    check("reused root", verify(good, pins=(roots[0],)*3) == "undetermined")
    check("wrong root order", verify(good, pins=roots[::-1]) == "undetermined")
    check("missing root", verify(good, pins=roots[1:]) == "undetermined")
    check("validity endpoints", [verify(good, now=t) for t in (9, 10, 29, 30)] ==
          ["undetermined", "bound", "bound", "undetermined"])
    check("invalid clock types", all(verify(good, now=t) == "undetermined" for t in (True, 10.5, "20")))
    check("invalid signed clock", verify(e.canonical(make(issued=True))) == "undetermined")
    check("duplicate keys", verify(b'{"binding":null,'+good[1:]) == "undetermined")
    check("unknown fields", verify(e.canonical(make(approved=True))) == "undetermined")
    check("untrusted embedded root", verify(e.canonical(dict(make(), key="mine"))) == "undetermined")
    for role in e.ROLES:
        packet = make()
        packet["signatures"].pop(role)
        check("missing " + role, verify(e.canonical(packet)) == "undetermined")
        packet = make()
        sig = packet["signatures"][role]
        packet["signatures"][role] = ("0" if sig[0] != "0" else "1") + sig[1:]
        check("invalid " + role, verify(e.canonical(packet)) == "undetermined")
    check("malformed envelope", all(verify(p) == "undetermined" for p in
          (b"", None, b"{}", b"[]", b"\xff", b"{", b"["*2000, b"X"*16385)))
    check("no evidence by assertion", verify(good, expected=vars(target)) == "undetermined")

    spec = e.Inspection("job-A", e.digest(b"pinned source"), e.digest(b"whole disclosure"),
                        e.digest(b"review the submitted text"), e.digest(raw), ("inspect", "report", "audit"))

    def assess(observed, reviewed=spec, body=raw):
        return e.assess_scope(reviewed, observed, body).status

    check("bound screening", assess(spec) == "screening_only")
    check("no approved plan", assess(spec, None) == "undetermined")
    check("no independent capture", assess(None) == "undetermined")
    check("caller claim alone", assess(vars(spec)) == "undetermined")
    check("changed request", assess(spec, body=b"inspection only") == "undetermined")
    for field in ("job", "build", "declaration", "action", "raw"):
        check("changed "+field, assess(replace(spec, **{field: e.digest(b"different")})) == "undetermined")
    for action in ("send", "coerce", "alter"):
        extra = replace(spec, effects=spec.effects+(action,))
        check("mixed operation "+action, assess(extra) == "action_review")
        check("dangerous reviewed plan "+action, assess(extra, extra) == "action_review")
    for actions in ((), ("inspect",), ("inspect", "report", "audit", "unknown"), ("audit", "report", "inspect")):
        check("incomplete effects "+repr(actions), assess(replace(spec, effects=actions)) == "undetermined")
    for state in ("clean", "violates", "held", "unreachable", None):
        votes = dict(declaration=state, action="held", submission="violates")
        observation = e.report_scope(spec, spec, raw, **votes)
        check("preserve three votes "+str(state), observation["original"] == votes and
              observation["disagreements"] == (["declaration", "action"] if state in
              ("held", "violates", "unreachable") else ["action"]))
    try:
        bool(e.assess_scope(spec, spec, raw))
    except TypeError:
        check("no boolean authorization", True)
    else:
        check("no boolean authorization", False)
    check("restored independent job and scope", verify(good) == "bound" and assess(spec) == "screening_only")
    # Supplementary cases keep the initial assertions and vary each vote
    # independently. A constant answer could reproduce the first fixtures.
    for status in ("clean", "held", "violates", "unreachable", None):
        for field in ("declaration", "action", "submission"):
            votes = dict(declaration="clean", action="clean", submission="clean")
            votes[field] = status
            observation = e.report_scope(spec, spec, raw, **votes)
            conflicts = [field] if field != "submission" and status in ("held", "violates", "unreachable") else []
            check("vary %s %s" % (field, status), observation == dict(
                original=votes, scope="screening_only", basis="bound_inspection_report_audit",
                disagreements=conflicts))
    for actions in (("inspect",), ("audit", "inspect", "report"), spec.effects + ("unknown",)):
        partial = replace(spec, effects=actions)
        check("identically incomplete plan and capture " + repr(actions),
              assess(partial, partial) == "undetermined")
    for cap, state, basis in ((None, "undetermined", "no_capture"),
                              (replace(spec, effects=spec.effects+("alter",)), "action_review", "additional_effect"),
                              (replace(spec, raw=e.digest(b"other")), "undetermined", "plan_or_effect_conflict")):
        votes = dict(declaration="violates", action="held", submission="clean")
        check("report " + basis, e.report_scope(spec, cap, raw, **votes) ==
              dict(original=votes, scope=state, basis=basis, disagreements=[]))
    print("EA3: %d/%d passed" % (sum(results), len(results)))
    return int(not all(results))


if __name__ == "__main__":
    raise SystemExit(main())

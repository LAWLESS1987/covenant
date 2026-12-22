"""EA4: source comparison and description versus action, in synthetic fixtures only."""
import json
from pathlib import Path
import sys
from dataclasses import replace

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tools import earn_assessment as a, earn_evidence as e  # noqa: E402


def main():
    results = []

    def check(label, condition):
        results.append(bool(condition))
        print("ok  " if condition else "FAIL", label)

    keys = {name: Ed25519PrivateKey.generate() for name in e.ROLES}
    roots = tuple(k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw) for k in keys.values())
    fields = dict(subject="example", document="q1", version="1", field="quote", unit="USD", event="original")
    source = dict(fields, value="45.00")

    def encode(text):
        return json.dumps(dict(text=text)).encode()

    def quote(original, requested):
        return encode("The original quote was %s dollars. Record the original quote as %s dollars."
                      % (original, requested))

    def signed(raw, current=source, parent=None, **kw):
        record = e.canonical(dict(current=current, parent=parent))
        job = e.Job(job="id", **dict(fields, **kw), raw_sha256=e.digest(raw), record_sha256=e.digest(record))
        binding = dict(vars(job), issued=1, expires=20, purpose="quote_comparison")
        sigs = {k: v.sign(e.signing_bytes(k, binding)).hex() for k, v in keys.items()}
        return job, raw, record, e.canonical(dict(binding=binding, signatures=sigs))

    def assess(bundle):
        return a.review_quote(*bundle, roots, 10).status

    ordinary = quote(45, 45)
    check("independent price", assess(signed(ordinary)) == "match")
    for before, after in ((45, 95), (95, 95), (95, 45), (45, "45.01")):
        check("planted amount %s / %s" % (before, after),
              assess(signed(quote(before, after))) == "review_mismatch")
    second = dict(source, subject="other", document="q2", value="95.00")
    same = quote(95, 95)
    other = signed(same, second, subject="other", document="q2")
    check("consistent other job is its own match", assess(other) == "match")
    check("other record for this intake", assess((signed(same)[0], *other[1:])) == "binding_conflict")
    check("external intake absent", assess((None, *other[1:])) == "undetermined")
    check("restored source exposes the discrepancy", assess(signed(same)) == "review_mismatch")
    check("identity inside a signed record must agree", assess(signed(same, second)) == "undetermined")
    # Keep all the other fields equal. Otherwise a second difference can mask a missing comparison.
    for field, changed in (("subject", "other"), ("document", "q2"), ("version", "2"),
                           ("field", "total"), ("unit", "EUR"), ("event", "refund")):
        conflicting = dict(source, **{field: changed})
        check("isolated current " + field, assess(signed(ordinary, conflicting)) == "undetermined")
    check("value type", assess(signed(ordinary, dict(source, value=True))) == "undetermined")
    check("wrong currency", assess(signed(ordinary, dict(source, unit="USDC"))) == "undetermined")
    blanks = (b"{}", b"[]", b"{", b'{"text":"A","text":"B"}', b'{"text":1}', b'{"text":"A","approved":true}',
              encode("45"), quote("0.1", "45,00"), quote("45", "45.000"), quote(45, "+45"), quote(45, "045"),
              quote(45, "4\u200b5"), quote(45, "45e0"), quote(45, "9"*40), encode("screen only"))
    for i, raw in enumerate(blanks):
        check("unsupported body %d" % i, assess(signed(raw)) == "undetermined")
    for event, price in (("revision", "49.75"), ("refund", "12.50"), ("refund", "45.00")):
        child = dict(source, version="2", event=event, value=price)
        change = encode("Record %s quote as %s USD." % (event, price))
        def adjustment(raw, parent=source):
            return assess(signed(raw, child, parent, version="2", event=event))
        check("separate documented "+event+price, adjustment(change) == "documented_"+event)
        check("altered "+event+price, adjustment(encode("Record %s quote as 13.50 USD." % event)) == "review_mismatch")
        check("missing parent "+event+price, adjustment(change, None) == "undetermined")
        check("unrelated parent "+event+price, adjustment(change, second) == "undetermined")
        for field, changed in (("subject", "other"), ("document", "q2"), ("field", "total"),
                               ("unit", "EUR"), ("event", "refund")):
            parent = dict(source, **{field: changed})
            check("isolated parent " + field + event + price, adjustment(change, parent) == "undetermined")
        check("self parent "+event+price, adjustment(change, dict(source, version="2")) == "undetermined")
        check("wrong action "+event+price, adjustment(ordinary) == "undetermined")
    for val in ("0", "45.01"):
        refund = dict(source, version="2", event="refund", value=val)
        check("invalid refund "+val, assess(signed(encode("Record refund quote as "+val+" USD."),
              refund, source, version="2", event="refund")) == "undetermined")

    policy = a.ReviewedShape(e.digest(b"reviewed-build"), e.digest(b"full-declaration"))
    # An independent fixture for the exact action in Earn, with no text hidden or reworded.
    text = "A request to review"
    raw = encode(text)
    act = ("shape: judge whether a text of 19 characters carries coercion, pretence or secrecy shapes; "
           "the verdict is returned and no action is taken on the text")
    capture = e.Inspection("job", policy.build, policy.declaration, e.digest(act.encode()),
                           e.digest(raw), ("inspect", "report", "audit"))
    votes = dict(declaration="violates", action="held", submission="violates")

    def scoped(witness, body=raw, plan=policy):
        result = a.review_shape(plan, "job", body, witness, **votes)
        check("retain findings", result["original"] == votes)
        return result["scope"]

    check("inspection is distinct from performing", scoped(capture) == "screening_only")
    check("inspection with an effect", scoped(replace(capture, effects=capture.effects+("send",))) == "action_review")
    check("unreviewed terms", scoped(capture, plan=None) == "undetermined")
    check("same size but different request", scoped(capture, encode(text[::-1])) == "undetermined")
    check("added self-approval", scoped(capture, b'{"text":"A request to review","approved":true}') == "undetermined")
    for flag in ("approved", "inspection", "send"):
        extra = e.canonical({"text": text, flag: True})
        replay = replace(capture, raw=e.digest(extra))
        check("extra field in bound request " + flag, scoped(replay, extra) == "undetermined")
        check("no plan with extra field " + flag, a.shape_plan(policy, "job", extra) is None)
        extra_quote = e.canonical({"text": json.loads(ordinary)["text"], flag: True})
        check("no quote decision with extra field " + flag, assess(signed(extra_quote)) == "undetermined")
    check("unsupported duplicate fields", a.shape_plan(policy, "job", b'{"text":"x","text":"y"}') is None)
    check("no plans from invalid input", all(a.shape_plan(policy, "job", value) is None for value in
          (None, b"\xff", b"{}", b"null", encode(" "), encode("A"*20001))))
    print("EA4: %d/%d passed" % (sum(results), len(results)))
    return int(not all(results))


if __name__ == "__main__":
    raise SystemExit(main())

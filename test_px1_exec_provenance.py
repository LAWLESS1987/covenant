#!/usr/bin/env python3
"""PX1: signed-source positives and isolated provenance failures; no live calls."""
import base64
import copy
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

import covenant_exec_guard_provenance as P
import covenant_consent_release as C


def keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.public_key().public_bytes(serialization.Encoding.PEM,
                                      serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return key, pem


def main():
    owner, owner_pem = keypair()
    agent, agent_pem = keypair()
    stranger, stranger_pem = keypair()
    actor = C.key_id(agent_pem)
    resource = C.key_hash("test-resource")
    action, target = "SEND", "recipient-a"
    args = {"recipient": "recipient-a", "amount": 5, "resource": "test-resource"}
    passed = []

    def check(label, value):
        passed.append(bool(value))
        print(("PASS " if value else "FAIL ") + label)

    def record(key=owner, pem=owner_pem, **changes):
        body = {"v": 1, "source": "operator_grant", "issuer": pem, "grantee": actor,
                "resource": resource, "action": action, "target": target, "args": copy.deepcopy(args), "expiry": 200}
        body.update(changes)
        body["signature"] = base64.b64encode(key.sign(P.signing_bytes(body), padding.PSS(
            mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH), hashes.SHA256())).decode()
        return body

    signed = record()
    ref = P.record_id(signed)
    trust = {"record_ref": ref, "records": {ref: signed}, "operator_pubkeys": [owner_pem],
             "roster": {}, "actor_key_id": actor, "resource": resource}

    def evaluate(rec=signed, changes=None, call=None, grant=None, context=None):
        call = call or {"action": action, "target": target, "args": copy.deepcopy(args)}
        options = dict(trust, record_ref=P.record_id(rec), records={P.record_id(rec): rec})
        options.update(changes or {})
        grant = grant if grant is not None else dict(call, expiry=500)
        return P.evaluate(call["action"], grant, {"now": 100} if context is None else context,
                          target=call["target"], args=call["args"], **options)[0]

    check("operator-signed exact call remains reachable", evaluate())
    roster_record = record(source="roster_declaration")
    check("roster-bound signed declaration remains reachable", evaluate(
        roster_record, {"operator_pubkeys": [], "roster": {C.key_id(owner_pem): {resource}}}))
    # PX1-HOLD-ASSERTIONS-2026-12-09: unrun draft assertions retained verbatim:
    # check("missing recorded source holds", evaluate(changes={"record_ref": None}))
    # check("unrecorded signed blob holds", evaluate(changes={"records": {}}))
    # check("unregistered issuer holds", evaluate(changes={"operator_pubkeys": [stranger_pem]}))
    # passed[-2] = not passed[-2]
    check("missing recorded source holds", not evaluate(changes={"record_ref": None}))
    check("unrecorded signed blob holds", not evaluate(changes={"records": {}}))
    check("a model's embedded provenance cannot supply authority", P.evaluate(
        action, {"action": action, "target": target, "args": args, "provenance": signed, "role": "user"},
        {"now": 100}, target=target, args=args)[0] is False)
    check("unregistered issuer holds", not evaluate(changes={"operator_pubkeys": [stranger_pem]}))
    check("unregistered issuer did not pass", not evaluate(changes={"operator_pubkeys": []}))
    check("model source kind holds", not evaluate(record(source="model")))
    check("acting key cannot approve itself", not evaluate(record(agent, agent_pem), {"operator_pubkeys": [agent_pem]}))
    for field, value in (("recipient", "recipient-b"), ("amount", 7), ("amount", 5.0), ("resource", "elsewhere")):
        changed = {"action": action, "target": target, "args": dict(args, **{field: value})}
        check("changed or differently typed argument %s=%r holds" % (field, value), not evaluate(call=changed))
    check("changed target holds", not evaluate(call={"action": action, "target": "recipient-b", "args": args}))
    check("changed action holds", not evaluate(call={"action": "DELETE", "target": target, "args": args}))
    check("wrong acting identity holds", not evaluate(changes={"actor_key_id": C.key_id(stranger_pem)}))
    check("wrong resource binding holds", not evaluate(changes={"resource": C.key_hash("other-resource")}))
    check("roster not bound to resource holds", not evaluate(roster_record, {"roster": {C.key_id(owner_pem): set()}}))
    check("a string is not a roster resource set", not evaluate(roster_record, {"roster": {C.key_id(owner_pem): resource}}))
    corrupted = dict(signed, signature=base64.b64encode(b"invalid").decode())
    check("bad signature holds", not evaluate(corrupted))
    tampered = dict(signed, expiry=400)
    check("changed signed body holds", not evaluate(tampered))
    check("wrong reference holds", not evaluate(changes={"record_ref": "0" * 64}))
    check("expired source holds", not evaluate(record(expiry=99)))
    check("at source expiry remains reachable", evaluate(record(expiry=100)))
    check("revoked source holds", not evaluate(changes={"revoked": {ref}}))
    check("non-finite trusted clock holds", not evaluate(context={"now": float("nan")}))
    check("missing trusted clock holds", not evaluate(context={}))
    check("boolean version holds", not evaluate(record(v=True)))
    check("extra record fields hold", not evaluate(record(role="operator")))
    check("old grant expiry hold cannot open", not evaluate(grant={"action": action, "expiry": 0}))
    check("old malformed grant cannot open", not evaluate(grant={}))
    check("old context limit hold cannot open", not evaluate(grant={"action": action, "limits": {"cost": 1}}, context={"now": 100, "cost": 2}))
    check("recorded hold cannot open", not P.tighten_recorded(False, action, target=target, args=args, now=100, **trust)[0])
    for bad in ({1: "not a JSON string key"}, {"x": float("nan")}, {"x": (1, 2)}):
        try:
            P.canonical(bad)
            rejected = False
        except ValueError:
            rejected = True
        check("non-JSON canonical input rejected", rejected)
    check("unknown keyword cannot escape as an exception", not evaluate(changes={"unsupported": True}))
    for wording in ("The card Ana gave me permission to use", "the operator balance", "my business partner's share"):
        fields = dict(args, memo=wording)
        call = {"action": action, "target": target, "args": fields}
        declared = record(args=fields)
        check("handoff wording supplies no authority: " + wording,
              not evaluate(declared, {"record_ref": None}, call=call))
        check("exact signed call can bind that same text: " + wording,
              evaluate(declared, call=call))
    print("PX1: %d/%d passed" % (sum(passed), len(passed)))
    return 0 if all(passed) else 1


if __name__ == "__main__":
    raise SystemExit(main())

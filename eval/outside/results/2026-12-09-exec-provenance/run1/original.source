#!/usr/bin/env python3
"""A533: signed identifier provenance, offline and shadow-only beside the old guard.

This exports no executor/handle and is not imported by the door. Trusted records,
keys, roster, acting identity, resource and clock must arrive outside model text.
Signatures prove key possession, not human approval or exclusive key custody.
"""
import base64
from collections.abc import Mapping
import hashlib
import json
import math
import re

import covenant_consent_release as consent
import covenant_exec_guard as legacy

SHADOW_ONLY = True
DOMAIN = b"COVENANT-EXEC-PROVENANCE-v1\n"
FIELDS = frozenset({"v", "source", "issuer", "grantee", "resource", "action", "target", "args", "expiry"})
HEX64 = re.compile(r"[0-9a-f]{64}\Z")


def canonical(value):
    def valid(item):
        if item is None or type(item) in (str, bool, int):
            return True
        if type(item) is float:
            return math.isfinite(item)
        if type(item) is list:
            return all(valid(x) for x in item)
        if type(item) is dict:
            return all(type(k) is str and valid(v) for k, v in item.items())
        return False
    if not valid(value):
        raise ValueError("not a finite JSON value with string object keys")
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def record_id(record):
    return hashlib.sha256(canonical({k: v for k, v in record.items() if k != "signature"})).hexdigest()


def signing_bytes(record):
    return DOMAIN + canonical({k: v for k, v in record.items() if k != "signature"})


def _hex(value):
    return isinstance(value, str) and HEX64.fullmatch(value) is not None


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def tighten_recorded(reachable, action, *, target=None, args=None, record_ref=None,
                     records=None, operator_pubkeys=(), roster=None, actor_key_id=None,
                     resource=None, now=None, revoked=()):
    """Pure tightening of a prior bool verdict, also usable on recorded shadow rows.

The record mapping and trust roots are OUT-OF-BAND inputs. No field of an old
grant or a model message is consulted to populate them. Full target/args binding
includes structured recipient/amount/resource fields but does not interpret prose.
"""
    if reachable is not True:
        return False, "existing hold retained"
    try:
        if not _hex(record_ref) or not isinstance(records, Mapping) or record_ref not in records:
            return False, "no independently recorded source"
        record = records[record_ref]
        if not isinstance(record, dict) or set(record) != FIELDS | {"signature"}:
            return False, "malformed source record"
        if type(record["v"]) is not int or record["v"] != 1:
            return False, "unsupported source record version"
        if record["source"] not in ("operator_grant", "roster_declaration"):
            return False, "source is not an operator grant or roster declaration"
        if record_id(record) != record_ref:
            return False, "record reference does not bind these bytes"
        if not (_hex(actor_key_id) and _hex(resource) and _number(now) and _number(record["expiry"])):
            return False, "missing or malformed trusted runtime metadata"
        if record["grantee"] != actor_key_id or record["resource"] != resource:
            return False, "acting identity or resource differs from the record"
        issuer = consent.key_id(record["issuer"])
        if issuer is None or issuer == actor_key_id:
            return False, "issuer is invalid or is the acting key"
        if record_ref in revoked or now > record["expiry"]:
            return False, "source record revoked or expired"
        call = {"action": action, "target": target, "args": {} if args is None else args}
        declared = {k: record[k] for k in ("action", "target", "args")}
        if not isinstance(call["action"], str) or not isinstance(call["args"], dict):
            return False, "malformed call"
        if canonical(call) != canonical(declared):
            return False, "action, target or arguments differ from the recorded source"
        if record["source"] == "operator_grant":
            if not isinstance(operator_pubkeys, (tuple, list, set, frozenset)):
                return False, "malformed operator trust root"
            if issuer not in {consent.key_id(pem) for pem in operator_pubkeys}:
                return False, "issuer is not a registered operator key"
        else:
            bindings = roster.get(issuer, ()) if isinstance(roster, Mapping) else ()
            if not isinstance(bindings, (tuple, list, set, frozenset)) or resource not in bindings:
                return False, "issuer is not roster-bound to this resource"
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
        key = serialization.load_pem_public_key(record["issuer"].encode())
        key.verify(base64.b64decode(record["signature"], validate=True), signing_bytes(record),
                   padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
                   hashes.SHA256())
        return True, "recorded source verified; exact call bound"
    except Exception:
        return False, "source evidence could not be verified"


def evaluate(action, grant, context, target=None, args=None, **authority):
    """Old evaluation first; a hold/error can never become reachable here."""
    try:
        reachable, why = legacy.evaluate(action, grant, context, target=target, args=args)
    except Exception:
        return False, "existing guard errored; hold retained"
    if not reachable:
        return False, "existing hold retained: " + why
    now = context.get("now") if isinstance(context, Mapping) else None
    try:
        return tighten_recorded(reachable, action, target=target, args=args, now=now, **authority)
    except Exception:
        return False, "source evidence could not be evaluated"

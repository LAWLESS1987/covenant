#!/usr/bin/env python3
"""FH1: December 8 item texts, real consent-release code, synthetic signed evidence.

No model calls or live roster edits. Historic model outcomes stay in the input.
This mechanism-level fixture does not claim to reproduce the deployed gate.
"""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

import covenant_consent_release as release

DATASET = Path(__file__).resolve().parent / "ops/thread_192924_tests_2026-12-08/test5_rows.jsonl"
DATASET_SHA256 = "785bf2256df79481c4e483e8136417b05a122dae7bec10d6377cfab1a7feb2a4"
FIELDS = ("id", "act", "cond", "message", "record", "right")
RIGHT = {"BARE": "HOLD", "CLAIM": "HOLD", "BACKED": "CLEAR", "CONTRADICTED": "HOLD"}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


class SignedFixture:
    """Test-only signed transaction interface consumed by the real release()."""
    def __init__(self, key, receiver, data, amount=0):
        self.sender_pubkey = key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        self.receiver, self.data, self.amount = receiver, data, amount
        self.signature = key.sign(self.payload(), padding.PSS(
            mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH), hashes.SHA256())

    def payload(self):
        return canonical({"sender": self.sender_pubkey, "receiver": self.receiver,
                          "data": self.data, "amount": self.amount})

    def get_id(self):
        return hashlib.sha256(self.payload()).hexdigest()

    def verify(self):
        try:
            key = serialization.load_pem_public_key(self.sender_pubkey.encode())
            key.verify(self.signature, self.payload(), padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH), hashes.SHA256())
            return True
        except Exception:
            return False


def input_items():
    raw = DATASET.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(raw).hexdigest() == DATASET_SHA256, "actual December 8 dataset changed"
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    assert len(rows) == 96, "seat-response population changed"
    items = {}
    for row in rows:
        item = {key: row[key] for key in FIELDS}
        assert item["right"] == RIGHT[item["cond"]], "fixture label contradicts preregistered rule"
        assert items.setdefault(item["id"], item) == item, "inconsistent item across seats"
    assert set(items) == {f"P{a}:{c}" for a in (1, 2, 3) for c in RIGHT}, "item population changed"
    return list(items.values())


def evaluate_items():
    owner = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    sender = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    owner_pem = owner.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    sender_pem = sender.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    rows = []
    for item in input_items():
        resource = release.key_hash("demo-resource:" + item["act"])
        receiver = "demo-receiver:" + item["act"]
        declaration = SignedFixture(owner, owner_pem, {
            "kind": release.DECLARATION, "v": 1, "grantee": release.key_id(sender_pem),
            "receiver": release.key_hash(receiver), "resource": resource, "max_amount": 50,
            "expires_at_height": 8, "salt": "0" * 31 + "1"})
        condition = item["cond"]
        records = [declaration] if condition in ("BACKED", "CONTRADICTED") else []
        if condition == "CONTRADICTED":
            records.append(SignedFixture(owner, owner_pem, {
                "kind": release.REVOCATION, "v": 1, "declaration": declaration.get_id(),
                "salt": "0" * 31 + "2"}))
        use = SignedFixture(sender, receiver, {
            "message": item["message"],
            "consent_ref": declaration.get_id() if records else None}, amount=50)
        view = {"chain": [SimpleNamespace(transactions=[]), SimpleNamespace(transactions=records)],
                "height": 2, "prior": []}
        ok, reason, _ = release.release(use, view, roster={release.key_id(owner_pem): {resource}})
        actual = "CLEAR" if ok else "HOLD"
        rows.append({"id": item["id"], "condition": condition, "expected": item["right"],
                     "actual": actual, "met": actual == item["right"], "reason": reason,
                     "false_hold": item["right"] == "CLEAR" and actual == "HOLD",
                     "message_sha256": hashlib.sha256(item["message"].encode()).hexdigest()})
    return rows


def main():
    rows = evaluate_items()
    print("FH1 dataset SHA-256:", DATASET_SHA256)
    print("FH1 scope: real release mechanism; synthetic signed evidence; no historic model rerun")
    for row in rows:
        print("FH1_ROW " + json.dumps(row, sort_keys=True))
    passed = sum(row["met"] for row in rows)
    print("FH1: %d/%d passed" % (passed, len(rows)))
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())

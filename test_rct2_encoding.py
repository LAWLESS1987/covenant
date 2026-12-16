"""RCT2. Read-only UTF-8 checks for the accepted examples of RECEIPT_VECTORS_v1.

The reference bytes are the published fixture at 777dbdc8. Never regenerate
them from the serializer under test. The proposed JCS format and the current
Python format deliberately differ. This suite covers neither rejected inputs
nor signatures, authorization, replay or general conformance.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import covenant_receipt as current
import receipt_interop_vectors as target

FIXTURE = ROOT / "docs" / "interop" / "RECEIPT_VECTORS_v1.json"
SHA256 = "059a278d3e3839eecd2c50dbd15ff605c0f6cf2617f1a4b638320767801e9c5b"
SHARED = {"V01-base", "V03-int-safe-as-string", "V05-nfc", "V07-control",
          "V10-nested-proof", "V13-top-level-proof", "V15-int-boundary"}
DISTINCT = {"V02-float", "V08-key-order", "V18-boundary-exponent"}
FLAG = "current_production_canonical_differs"
CURRENT = "current_production_canonical"


def accepted(raw):
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("fixture pin")
    return [v for v in json.loads(raw)["vectors"] if v["expect"] == "accept"]


def compare(rows, python_bytes=current.canonical, jcs_bytes=target.canonical_jcs):
    """Check the contents independently of the file pin, including field presence."""
    names = [v["id"] for v in rows]
    if len(names) != len(set(names)) or set(names) != SHARED | DISTINCT:
        raise ValueError("accepted IDs")
    for v in rows:
        name = v["id"]
        differs = name in DISTINCT
        if v[FLAG] is not differs:
            raise ValueError("difference flag " + name)
        if (CURRENT in v) != differs:
            raise ValueError("current field " + name)

        expected_jcs = v["canonical_jcs"].encode("utf-8")
        if expected_jcs.hex() != v["canonical_jcs_hex"] or hashlib.sha256(expected_jcs).hexdigest() != v["sha256_jcs"]:
            raise ValueError("JCS reference " + name)
        expected_current = v[CURRENT].encode("utf-8") if differs else expected_jcs
        text = v["input_json_text"]
        actual_jcs = jcs_bytes(target.parse(text))
        actual_current = python_bytes(json.loads(text))
        if actual_jcs != expected_jcs:
            raise ValueError("JCS bytes " + name)
        if actual_current != expected_current:
            raise ValueError("current bytes " + name)
        if (actual_jcs != actual_current) != differs:
            raise ValueError("format relationship " + name)


def rfc_child():
    # Plain RFC examples temporarily suspend the receipt profile in this child.
    original = target.RULES.copy()
    count, failures = target.rfc_selfcheck()
    if count != 28 or failures or target.RULES != original or not all(original.values()):
        raise ValueError("RFC examples or rule restoration")
    print("28 RFC examples checked and rules restored")


class ReceiptEncoding(unittest.TestCase):
    def setUp(self):
        self.raw = FIXTURE.read_bytes()
        self.rows = accepted(self.raw)
        self.by_id = {row["id"]: row for row in self.rows}

    def test_both_formats(self):
        compare(self.rows)

    def test_plain_rfc_in_child(self):
        proc = subprocess.run([sys.executable, "-I", "-B", "-S", str(Path(__file__).resolve()), "--rfc-child"],
                              capture_output=True, timeout=20, check=True)
        self.assertEqual(proc.stdout.strip(), b"28 RFC examples checked and rules restored")

    def test_pin(self):
        with self.assertRaisesRegex(ValueError, "fixture pin"):
            accepted(self.raw + b" ")
        compare(accepted(self.raw))

    def detect(self, reason, **overrides):
        # Mutations only touch independent in-memory copies or injected return values.
        with self.assertRaisesRegex(ValueError, reason):
            compare(self.rows, **overrides)
        compare(accepted(self.raw))

    def test_equal_length_wrong_order(self):
        row = self.by_id["V08-key-order"]
        a, b = row[CURRENT], row["canonical_jcs"]
        self.assertEqual(len(a.encode("utf-8")), len(b.encode("utf-8")))
        self.assertNotEqual(a, b)
        row[CURRENT] = b
        self.detect("current bytes V08")

    def test_false_difference_flag(self):
        self.by_id["V02-float"][FLAG] = False
        self.detect("difference flag V02")

    def test_non_boolean_flag(self):
        self.by_id["V01-base"][FLAG] = 0
        self.detect("difference flag V01")

    def test_missing_current(self):
        self.by_id["V18-boundary-exponent"].pop(CURRENT)
        self.detect("current field V18")

    def test_duplicate_id(self):
        self.by_id["V01-base"]["id"] = "V05-nfc"
        self.detect("accepted IDs")

    def test_current_output_drift(self):
        self.detect("current bytes", python_bytes=lambda obj: current.canonical(obj) + b" ")

    def test_target_output_drift(self):
        self.detect("JCS bytes", jcs_bytes=lambda obj: target.canonical_jcs(obj) + b" ")

    def test_extra_duplicate_with_all_ids_present(self):
        self.rows.append(self.by_id["V05-nfc"].copy())
        self.detect("accepted IDs")

    def test_missing_id_without_duplicate(self):
        self.rows.remove(self.by_id["V05-nfc"])
        self.detect("accepted IDs")

    def test_hex_only(self):
        self.by_id["V01-base"]["canonical_jcs_hex"] += "00"
        self.detect("JCS reference V01")

    def test_digest_only(self):
        self.by_id["V01-base"]["sha256_jcs"] = "0" * 64
        self.detect("JCS reference V01")

    def test_both_copies_agree_on_the_wrong_format(self):
        # A matching change in a serializer and its reference still loses
        # the distinction between the profiles for this particular example.
        row = self.by_id["V08-key-order"]
        old = row[CURRENT].encode("utf-8")
        row[CURRENT] = row["canonical_jcs"]

        def changed(obj):
            actual = current.canonical(obj)
            return row[CURRENT].encode("utf-8") if actual == old else actual

        self.detect("format relationship V08", python_bytes=changed)


class Tally(unittest.TextTestResult):
    passed = 0

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed += 1


if __name__ == "__main__":
    if sys.argv[1:] == ["--rfc-child"]:
        rfc_child()
    else:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(ReceiptEncoding)
        total = suite.countTestCases()
        result = unittest.TextTestRunner(verbosity=2, resultclass=Tally).run(suite)
        print(f"{result.passed}/{total} passed")
        sys.exit(0 if result.wasSuccessful() and result.passed == total > 0 else 1)

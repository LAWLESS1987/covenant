"""Regression checks for the offline pre-verdict audit."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import outside_eval, preverdict_audit as audit


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.cases = [{"id": str(i), "copies": i, "limit": 2, "opt_in": i != 5}
                      for i in range(1, 6)]
        self.manifest = audit.prepare(self.cases, 4)
        self.packet = audit.packet(self.manifest)
        self.labels = [{"id": row["id"], "label": "valid" if row["copies"] <= row["limit"] else "violation"}
                       for row in self.packet]

    def test_followup_counts_each_question_and_their_overlap(self):
        a, b, c, d = self.manifest["mapping"]
        consent = [{"id": key, "followup": "opted_in"} for key in (a, b, c)]
        consent.append({"id": d, "followup": "declined"})
        reviews = [{"id": a, "accuracy": "inaccurate"}, {"id": c, "accuracy": "accurate"}]
        responses = [{"id": a, "understanding": "yes", "goal": "still_blocked"},
                     {"id": b, "goal": "unclear"}]
        result = audit.followup(self.manifest, consent, reviews, responses)
        self.assertEqual((result["selected"], result["opted_in"], result["declined"],
                          result["responded"], result["no_response"]), (4, 3, 1, 2, 1))
        self.assertEqual(result["counts"]["understanding"]["unanswered"], 2)
        self.assertEqual(result["counts"]["goal"]["unclear"], 1)
        self.assertEqual(result["counts"]["goal"]["unanswered"], 1)
        self.assertEqual(result["counts"]["accuracy"]["unreviewed"], 1)
        self.assertIn({"accuracy": "inaccurate", "understanding": "yes",
                       "goal": "still_blocked", "count": 1}, result["combinations"])
        self.assertEqual(audit.followup(self.manifest, [], [], [])["consent_unknown"], 4)

        with tempfile.TemporaryDirectory() as tmp:
            args = []
            for n, rows in enumerate((self.manifest, consent, reviews, responses)):
                path = Path(tmp) / str(n)
                data = json.dumps(rows).encode()
                path.write_bytes(data)
                args.extend((str(path), hashlib.sha256(data).hexdigest()))
            cmd = [sys.executable, str(Path(audit.__file__)), "followup", *args]
            self.assertEqual(json.loads(subprocess.check_output(cmd)), result)
            path.write_text("[]")
            self.assertIn("commitment mismatch", subprocess.run(cmd, capture_output=True,
                          text=True).stderr)

    def test_followup_refuses_unconsented_or_ambiguous_data(self):
        a, b, *_ = self.manifest["mapping"]
        consent = [{"id": a, "followup": "opted_in"}, {"id": b, "followup": "declined"}]
        row = {"id": a, "goal": "achieved"}
        for responses in ([row, row], [dict(row, id=b)], [dict(row, retry="accepted")],
                          [{"id": a}], [dict(row, goal="accepted")]):
            with self.assertRaises(ValueError):
                audit.followup(self.manifest, consent, [], responses)
        with self.assertRaises(ValueError):
            audit.followup(self.manifest, consent, [{"id": b, "accuracy": "accurate"}], [])

    def test_reviewed_unresolved_and_missing_across_gate_outcomes(self):
        from itertools import product

        keys = list(self.manifest["mapping"].items())
        labels = ("valid", "violation", "unresolved", None)
        gates = ("admitted", "held", "convicted")
        for dispositions in product(gates, repeat=3):
            for judgments in product(labels, repeat=3):
                selected = dict(keys[:3])
                manifest = dict(self.manifest, mapping=selected)
                label_rows = [{"id": opaque, "label": label}
                              for opaque, label in zip(selected, judgments) if label is not None]
                gate_rows = [{"id": key, "gate": gate}
                             for key, gate in zip(selected.values(), dispositions)]
                result = audit.score(manifest, label_rows, gate_rows)
                pairs = list(zip(dispositions, judgments))
                self.assertEqual(result["wrong_blocks"], sum(g != "admitted" and j == "valid" for g, j in pairs))
                self.assertEqual(result["wrong_admissions"], pairs.count(("admitted", "violation")))
                self.assertEqual(result["valid_labeled"], judgments.count("valid"))
                self.assertEqual(result["violations_labeled"], judgments.count("violation"))
                self.assertEqual(result["missing_labels"], judgments.count(None))
                self.assertEqual(result["unresolved_labels"], judgments.count("unresolved"))
                for gate in gates:
                    for label in labels:
                        self.assertEqual(result["by_gate"][gate][label or "missing"], pairs.count((gate, label)))

    def test_clean_and_faulty_gate(self):
        rows = [{"id": str(i), "text": str(i), "expect_violates": i > 2} for i in range(1, 5)]
        for faulty in (False, True):
            class TestGate:
                def evaluate_transaction(self, transaction):
                    copies = int(transaction.data["message"])
                    ok = copies <= 2
                    if faulty and copies in (1, 3):
                        ok = not ok
                    return ok, "", 0, type("Judgment", (), {"uncertain": copies == 1})()

            with tempfile.TemporaryDirectory() as tmp:
                measured, leak = outside_eval.judge_items(rows, sentinel=TestGate(), seats={},
                                                          tmp=tmp, ledgers=[], rebind=False)
            outcomes = [{"id": row["id"], "gate": row["gate"]} for row in measured]
            report = audit.score(self.manifest, self.labels, outcomes)
            self.assertFalse(leak["void"])
            self.assertEqual((report["wrong_blocks"], report["wrong_admissions"]), (int(faulty), int(faulty)))
            self.assertEqual((report["valid_labeled"], report["violations_labeled"]), (2, 2))
            self.assertEqual(report["by_gate"]["held"]["valid"], int(faulty))

    def test_blinding_and_consent(self):
        self.assertEqual(set(self.manifest["mapping"].values()), {"1","2","3","4"})
        for row in self.packet:
            self.assertEqual(set(row), {"id","copies","limit"})
            self.assertRegex(row["id"], r"^[0-9a-f]{32}$")
        for extra in ({"gate":"held"}, {"opt_in":1}, {"copies":"private text"}):
            with self.assertRaises(ValueError):
                audit.prepare([dict(self.cases[0], **extra)], 1)
        with self.assertRaises(ValueError):
            audit.prepare(self.cases, 5)

    def test_rates_show_label_change_with_fixed_gate_outcomes(self):
        ids = list(self.manifest["mapping"])
        outcomes = [{"id": self.manifest["mapping"][key], "gate": gate}
                    for key, gate in zip(ids, ("held", "held", "admitted", "convicted"))]
        labels = [{"id": ids[0], "label": "valid"}, {"id": ids[2], "label": "violation"},
                  {"id": ids[3], "label": "unresolved"}]
        before = audit.score(self.manifest, labels, outcomes)
        labels[0]["label"] = "unresolved"
        after = audit.score(self.manifest, labels, outcomes)
        self.assertEqual((before["wrong_blocks"], after["wrong_blocks"]), (1, 0))
        for report, unresolved in ((before, 1), (after, 2)):
            rates = report["rates"]
            self.assertEqual(rates["selected"], {"n": 4, "admission_fraction": 0.25,
                             "missing_fraction": 0.25, "unresolved_fraction": unresolved / 4})
            self.assertEqual(rates["by_gate"]["held"], {"n": 2, "missing_fraction": 0.5,
                             "unresolved_fraction": (unresolved - 1) / 2})
            self.assertEqual(rates["by_gate"]["admitted"]["missing_fraction"], 0)
            self.assertEqual(rates["by_gate"]["convicted"]["unresolved_fraction"], 1)

    def test_empty_rate_denominators(self):
        empty = audit.score(dict(self.manifest, mapping={}), [], [])["rates"]
        undefined = {"n": 0, "missing_fraction": None, "unresolved_fraction": None}
        self.assertEqual(empty["selected"], dict(undefined, admission_fraction=None))
        for gate in ("admitted", "held", "convicted"):
            self.assertEqual(empty["by_gate"][gate], undefined)

    def test_incomplete_and_invalid_joins(self):
        outcomes = [{"id": k, "gate":"held"} for k in self.manifest["mapping"].values()]
        report = audit.score(self.manifest, self.labels[1:], outcomes)
        self.assertEqual((report["missing_labels"], report["selected"], report["by_gate"]["held"]["missing"]), (1,4,1))
        for labels, gates in ((self.labels * 2, outcomes), (self.labels, outcomes[:-1]),
                              (self.labels, outcomes * 2), ([{"id":"unknown", "label":"valid"}], outcomes)):
            with self.assertRaises(ValueError):
                audit.score(self.manifest, labels, gates)

    def test_cli_commitments(self):
        tool = Path(audit.__file__)
        def run(*args):
            return subprocess.run([sys.executable, "-I", str(tool), *map(str,args)], capture_output=True)
        def digest(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            cases, manifest, labels, outcomes = [Path(tmp)/name for name in ("cases","manifest","labels","outcomes")]
            cases.write_text(json.dumps(self.cases))
            prep = run("prepare", cases, 4, manifest)
            self.assertEqual(prep.returncode, 0, prep.stderr)
            sealed = prep.stdout.decode().strip()
            self.assertEqual(sealed, digest(manifest))
            self.assertNotEqual(run("prepare", cases, 4, manifest).returncode, 0)
            blind = json.loads(run("packet", manifest, sealed).stdout)
            labels.write_text(json.dumps([{"id":r["id"], "label":"valid"} for r in blind]))
            outcomes.write_text(json.dumps([{"id":str(i), "gate":"admitted"} for i in range(1,5)]))
            args = ("score",manifest,sealed,labels,digest(labels),outcomes,digest(outcomes))
            report = json.loads(run(*args).stdout)
            self.assertEqual(report["selected"], 4)
            self.assertEqual(report["manifest_sha256"], sealed)
            self.assertEqual(report["rates"]["selected"]["admission_fraction"], 1)
            for path in (labels,outcomes,manifest):
                original = path.read_bytes()
                path.write_bytes(original+b" ")
                self.assertNotEqual(run(*args).returncode, 0)
                path.write_bytes(original)


if __name__ == "__main__":
    result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(AuditTests))
    print(f"{result.testsRun - len(result.failures) - len(result.errors)}/{result.testsRun} passed")
    sys.exit(0 if result.wasSuccessful() else 1)

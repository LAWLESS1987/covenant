"""A660 -- a security-sensitive update installs without a person only when it is reviewed AND tested, by exact content.

Driven both ways on throwaway repositories (the origin / sender / node trio of CA1 and CA2). No network: GitHub's answer is
a function of the test. Each way round the rule is tried, and the same update without the trick is GO, so a hold is seen to
come from the trick. The keys are made for the test and never saved."""
import base64
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))
import covenant_adopt as A  # noqa: E402
import review_gate as RG  # noqa: E402
import test_ca2_held_update as CA2  # noqa: E402
from test_ca1_covenant_adopt import EVIL, GATE_FILE, _g  # noqa: E402

SENS = "covenant_act_gate.py"
MERGE = {s: "MERGE" for s in RG.SEATS}
KEY, OTHER = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))
TRUST = RG.fingerprint(KEY.public_key())


def green(commit, **change):
    runs = [dict({"name": n, "status": "completed", "conclusion": "success", "head_sha": commit,
                  "app": {"slug": "github-actions"}}) for n in RG.CHECKS]
    runs[0].update(change)
    return {"total_count": len(runs), "check_runs": runs}


class Reviewed(CA2.Trio):
    def setUp(self):
        super().setUp()
        self.asked = []
        self.answer = green
        for obj, name, new in ((RG, "ask_checks", lambda c: (self.asked.append(c), self.answer(c))[1]),):
            self.addCleanup(setattr, obj, name, getattr(obj, name))
            setattr(obj, name, new)
        old = os.environ.get("COVENANT_ADOPT_REVIEWED")
        self.addCleanup(lambda: os.environ.pop("COVENANT_ADOPT_REVIEWED", None) if old is None
                        else os.environ.__setitem__("COVENANT_ADOPT_REVIEWED", old))
        os.environ["COVENANT_ADOPT_REVIEWED"] = TRUST

    def send(self, files, votes=MERGE, record="A1", after=None, sign=lambda r: RG.sign(r, KEY)):
        """Push `files`, then a record of them as a reviewer's helper writes it, then `after` unreviewed."""
        tip = self.push(files)
        if votes is not None:
            rec = RG.write(self.sender, self.base, tip, record, dict(votes), A.SENSITIVE.search)
            tip = self.push({"docs/reviews/%s.json" % record: json.dumps(sign(rec))}, "its record")
        return self.push(after, "one more") if after else tip

    def go(self):
        r, code = self.run_gate()
        self.assertEqual((r["decision"], code, r["sensitivity"]), ("GO", 0, "HIGH"), r["reasons"])
        self.assertEqual(r["review"]["state"], "released")
        return r

    def held(self, *words):
        r, code = self.run_gate()
        self.assertEqual((r["decision"], code, r["applied"]), ("NO-GO", 1, False), r)
        self.assertEqual(self.ran(), [], "a program of a held update ran")
        for w in words:
            self.assertIn(w, " ".join(r["reasons"]))
        return r

    def change(self, text="x = 1\n"):
        return dict(self.programs_quiet(), **{SENS: GATE_FILE + text})

    def programs_quiet(self):
        return {}


class BothConditions(Reviewed):
    def test_reviewed_and_green_goes_and_github_is_asked_about_exactly_that_commit(self):
        tip = self.send(self.change())
        r = self.go()
        self.assertEqual(self.asked, [tip])
        self.assertEqual((r["review"]["files"], r["incoming"]), ([SENS], tip))

    def test_switched_off_it_holds_as_before_and_asks_nobody(self):
        self.send(self.change())
        for v in ("0", "1", "", "true", TRUST[:-1], TRUST + "0", TRUST.upper(), TRUST + "\n"):
            os.environ["COVENANT_ADOPT_REVIEWED"] = v
            self.assertEqual(self.held("holds for review")["review"]["state"], "off", v)
        del os.environ["COVENANT_ADOPT_REVIEWED"]
        self.assertEqual(self.held("holds for review")["review"]["state"], "off")
        self.assertEqual(self.asked, [])

    def test_no_record_holds(self):
        self.send(self.change(), votes=None)
        self.held("no review record names this version of " + SENS)
        self.assertEqual(self.asked, [], "GitHub is not asked when the review is missing")

    def test_reviewed_then_changed_by_one_byte_holds(self):
        self.send(self.change(), after={SENS: GATE_FILE + "x = 2\n"})
        self.held("no review record names this version of " + SENS)

    def test_a_second_sensitive_file_outside_the_record_holds(self):
        self.send(self.change(), after={"tools/other_gate.py": "y = 1\n"})
        self.held("tools/other_gate.py")

    def test_a_deleted_sensitive_file_must_be_named_as_gone(self):
        self.send(self.change())
        self.go()
        _g(self.node, "pull", "-q", "origin", "main")
        self.base = _g(self.node, "rev-parse", "HEAD")
        _g(self.sender, "rm", "-q", SENS)
        tip = self.push({"note.txt": "n\n"}, "it goes")
        self.held("no review record names this version of " + SENS)
        rec = RG.write(self.sender, self.base, tip, "A2", MERGE, A.SENSITIVE.search)
        self.assertEqual(rec["files"], {SENS: "gone"})
        self.push({"docs/reviews/A2.json": json.dumps(RG.sign(rec, KEY))})
        self.go()

    def test_what_decides_the_online_tests_must_be_reviewed_too(self):
        for name in (".github/workflows/covenant.yml", "covenant_one.py", "verify_bundle.py"):
            self.assertIn(name, RG.needed([name], []))
        self.send(self.change(), after={".github/workflows/covenant.yml": "on: push\n"})
        self.held(".github/workflows/covenant.yml")


class Votes(Reviewed):
    def test_every_seat_must_say_merge(self):
        for seat in RG.SEATS:
            for bad in ({k: v for k, v in MERGE.items() if k != seat}, dict(MERGE, **{seat: "REWORK"}),
                        dict(MERGE, **{seat: "merge"}), dict(MERGE, **{seat: None}), dict(MERGE, another="HOLD")):
                with self.subTest(seat=seat, votes=bad):
                    self.assertFalse(RG.read_record(json.dumps({"files": {"a": "gone"}, "votes": bad}).encode())[1])
        self.assertTrue(RG.read_record(json.dumps({"files": {"a": "gone"}, "votes": dict(MERGE, another="MERGE")}).encode())[1])

    def test_a_missing_seat_holds(self):
        self.send(self.change(), votes={k: "MERGE" for k in RG.SEATS[:2]})
        self.held("a reviewer did not say MERGE")

    def test_a_no_to_the_same_content_in_another_record_wins(self):
        self.send(self.change())
        self.go()
        with open(os.path.join(self.sender, "docs", "reviews", "A1.json"), encoding="utf-8") as fh:
            rec = json.load(fh)
        rec["votes"]["grok-4.5"] = "HOLD"
        self.push({"docs/reviews/A0.json": json.dumps(RG.sign(rec, KEY))})
        self.held("a reviewer did not say MERGE")

    def test_a_record_that_cannot_be_read_holds(self):
        self.send(self.change())
        for text in ("{", "[]", "{}", '{"files": {}, "votes": {}}', '{"files": {"a": "100644:abc"}, "votes": {"b": "MERGE"}}',
                     '{"files": {"a": "120000:%s"}, "votes": {"b": "MERGE"}}' % ("0" * 40), "[" * 100000,
                     '{"files": {"a": "gone"}, "votes": {"b": "HOLD", "b": "MERGE"}}', "x" * (RG.MOST_BYTES + 1)):
            with self.subTest(text[:40]):
                self.push({"docs/reviews/ZZ.json": text})
                self.held("the review record docs/reviews/ZZ.json cannot be read")


class OnlyTheTrustedKey(Reviewed):
    """Writing to main is not enough: the repair after two outside reviewers refused the first version."""

    def test_a_record_that_anybody_could_have_written_holds(self):
        def borrowed(r):                                        # a real signature of the key, made for another record
            return dict(r, **{k: v for k, v in RG.sign(dict(r, change="other"), KEY).items() if k in ("by", "signature")})
        ways = {"unsigned": lambda r: r,
                "signed by another key": lambda r: RG.sign(r, OTHER),
                "another key's signature under the trusted name":
                    lambda r: dict(RG.sign(r, OTHER), by=RG.sign(r, KEY)["by"]),
                "a signature for another record": borrowed}
        for i, (name, sign) in enumerate(ways.items()):
            with self.subTest(name):
                self.send({SENS: GATE_FILE + "x = %d\n" % i}, sign=sign)
                self.held("is not signed by the key this machine trusts")
        self.assertEqual(self.asked, [], "GitHub is not asked when nobody vouches")
        self.send({SENS: GATE_FILE + "x = 99\n"}, record="A3")
        self.go()

    def test_nothing_in_a_signed_record_can_be_changed(self):
        rec = RG.sign({"change": "A1", "files": {SENS: "gone"}, "votes": dict(MERGE)}, KEY)
        self.assertTrue(RG.vouched(rec, TRUST))
        for change in ({"files": {"b.py": "gone"}}, {"votes": dict(MERGE, x="MERGE")}, {"change": "A2"}, {"more": 1},
                       {"signature": ""}, {"signature": None}, {"by": ""}, {"by": 5}):
            self.assertFalse(RG.vouched(dict(rec, **change), TRUST), change)
        self.assertFalse(RG.vouched(rec, ""))
        self.assertFalse(RG.vouched(rec, RG.fingerprint(OTHER.public_key())))

    def test_a_signature_of_the_same_key_for_something_else_does_not_count(self):
        rec = dict({"change": "A1", "files": {SENS: "gone"}, "votes": dict(MERGE)},
                   by=base64.b64encode(RG._public(KEY.public_key())).decode())
        # The bytes are put together here, not with _said(): cut out of _said(), they would follow any change to it.
        bare = json.dumps(rec, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
        for said, good in ((bare, False), (b"COVENANT_REVIEW_RECORD_V1\n" + bare, True)):
            signed = dict(rec, signature=base64.b64encode(KEY.sign(said, *RG._how())).decode())
            self.assertIs(RG.vouched(signed, TRUST), good)

    def test_an_unsigned_no_still_holds(self):
        self.send(self.change())
        with open(os.path.join(self.sender, "docs", "reviews", "A1.json"), encoding="utf-8") as fh:
            rec = json.load(fh)
        self.push({"docs/reviews/A0.json": json.dumps({"files": rec["files"], "votes": {"anyone": "HOLD"}})})
        self.held("a reviewer did not say MERGE")

    def test_the_command_writes_a_record_that_releases_and_never_writes_over_one(self):
        tip = self.push(self.change())
        with tempfile.TemporaryDirectory() as d:
            key = os.path.join(d, "k.pem")
            with open(key, "wb") as fh:
                fh.write(KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
            args = ["record", "--key", key, "--base", self.base, "--head", tip, "--change", "A9"] + [
                "%s=MERGE" % seat for seat in RG.SEATS]
            with mock.patch.object(RG, "__file__", os.path.join(self.sender, "tools", "review_gate.py")):
                self.assertEqual(RG.main(args), 0)
                self.assertRaises(FileExistsError, RG.main, args)
        with open(os.path.join(self.sender, "docs", "reviews", "A9.json"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertNotIn("PRIVATE", text)
        self.push({"docs/reviews/A9.json": text})
        self.go()


class OnlineTests(Reviewed):
    def test_each_way_of_not_being_green_holds(self):
        tip = self.send(self.change())
        ways = {
            "running": lambda c: green(c, status="in_progress", conclusion=None),
            "failed": lambda c: green(c, conclusion="failure"),
            "cancelled": lambda c: green(c, conclusion="cancelled"),
            "another name": lambda c: green(c, name="sweep"),
            "another app": lambda c: green(c, app={"slug": "someone-else"}),
            "another commit": lambda c: green(c, head_sha="0" * 40),
            "none": lambda c: {"total_count": 0, "check_runs": []},
            "not all listed": lambda c: dict(green(c), total_count=4),
            "no answer": lambda c: {"message": "API rate limit exceeded"},
            "unreachable": lambda c: (_ for _ in ()).throw(OSError("no network"))}
        for name, answer in ways.items():
            with self.subTest(name):
                self.answer = answer
                self.assertTrue(RG.tested(tip, answer))
        self.answer = ways["failed"]
        self.held("an online test is open or failed")
        self.answer = green
        self.go()

    def test_one_more_failed_run_of_the_same_app_holds(self):
        def answer(c):
            d = green(c)
            d["check_runs"].append(dict(d["check_runs"][1], name="extra", conclusion="failure"))
            return dict(d, total_count=4)
        self.assertIn("extra", RG.tested("a" * 40, answer))


class NothingElseIsReleased(Reviewed):
    def test_the_scan_still_holds(self):
        self.send({SENS: GATE_FILE + EVIL})
        r = self.held("backdoor scan: hits")
        self.assertEqual(r["review"]["state"], "released")
        self.assertNotIn("holds for review", " ".join(r["reasons"]))

    def test_the_other_reasons_still_hold(self):
        ok, clean = {"state": "released", "why": "w"}, {"state": "clean"}
        self.assertEqual(A.reasons_to_hold("HIGH", [SENS], clean, True, review=ok), [])
        for args in (dict(merge_ok=False), dict(shadowed="a tag"), dict(consulted={"state": "for a person", "why": "w"}),
                     dict(consulted={"state": "not read", "why": "w"}), dict(scan_info={"state": "error"})):
            kw = dict(dict(scan_info=clean, merge_ok=True), **args)
            self.assertEqual(len(A.reasons_to_hold("HIGH", [SENS], review=ok, **kw)), 1, args)
        self.assertEqual(A.decide("HIGH", [SENS], clean, {"ok": False, "new_failures": ["G1"]}, True, review=ok)[0], "NO-GO")
        self.assertEqual(A.decide("HIGH", [SENS], clean, A.not_run("x"), True, review=ok)[0], "NO-GO")

    def test_nothing_of_the_update_runs_before_it_is_released(self):
        files = dict(self.programs(), **{SENS: GATE_FILE + "x = 1\n"})
        self.send(files, votes=None)
        self.held("holds for review")

    def test_this_module_and_the_check_are_sensitive_themselves(self):
        self.assertEqual(A.classify(["tools/review_gate.py"])[0], "HIGH")
        self.assertIs(A.RG, RG)


def main(names):
    """One line that covenant_one.py can count."""
    load = unittest.defaultTestLoader
    me = sys.modules[__name__]
    suite = load.loadTestsFromNames(names, me) if names else load.loadTestsFromModule(me)
    r = unittest.TextTestRunner(verbosity=1).run(suite)
    bad = len({str(t[0]).split(" [")[0] for t in r.failures + r.errors + r.unexpectedSuccesses if isinstance(t, tuple)})
    print("A660: %d/%d passed" % (r.testsRun - bad, r.testsRun))
    return 0 if r.wasSuccessful() and r.testsRun else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

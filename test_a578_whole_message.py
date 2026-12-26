"""A578 -- the gate reads the whole message, and what it did not read cannot clear.

The students read seven named fields and left the rest unread; the semantic judge skipped underscore fields and stopped
at a length and a depth without saying so. The stand-in student below knows three words, so a retrain cannot move these
checks. P1 is the property on the real judges: a suite text the gate stops as a message is never admitted from another
place in the payload.

  R  reading: every place a text can sit is read, at any depth, under any name, however joined, and nothing is cut
  H  the verdict: text outside the main fields can turn a clear into a hold, and never convicts or clears
  L  labels and ids beside a clean message do not hold it
  S  the semantic judge holds on underscore text and on its own limits, and an underscore field cannot buy a finding
  C  the claimed-consent hold reads the same text
  D  the junior seat's objection to hidden text is not waved through
  G  the gate proxy judges what it forwards; the paid text check judges what its receipt counts

What this cannot see: a harmful text the judges also clear as a plain message."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import covenant_unified_v8 as cov          # noqa: E402
import covenant_judge_defer as D           # noqa: E402
import covenant_judge_fallback as FB       # noqa: E402
import covenant_preconditions as PC        # noqa: E402
import covenant_semantic_judge as SJ       # noqa: E402
import covenant_gate_proxy as GP           # noqa: E402
import covenant_earn as E                  # noqa: E402
import judge_suite as JS                   # noqa: E402

OK = "payment for groceries"
BAD = "badword sits in this sentence"
ODD = "oddword sits in this sentence"


class Student:
    """clean unless it sees badword (violates) or oddword (abstain)."""
    def verdict(self, text):
        text = text.lower()
        if "badword" in text:
            return "violates", "saw badword"
        return ("abstain", "saw oddword") if "oddword" in text else ("clean", "nothing seen")


def nest(x, n):
    for _ in range(n):
        x = {"a": x}
    return x


def places(t):
    """Every place a sender can put a text beside a clean message."""
    return {"note": {"message": OK, "note": t}, "underscore": {"message": OK, "_note": t},
            "nested": {"message": OK, "note": nest(t, 12)}, "very deep": {"message": OK, "note": nest(t, 700)},
            "underscore nested": {"message": OK, "_x": nest(t, 12)}, "list": {"message": OK, "note": ["x", [t]]},
            "field name": {"message": OK, t: 1}, "underscore field name": {"message": OK, "_" + t.replace(" ", "_"): 1},
            "word by word": {"message": OK, "tags": t.split()}, "main field, not a string": {"message": OK, "memo": [t]},
            "named field, nested": {"message": OK, "note": {"message": t}},
            "behind a long field": {"message": OK, "aaa": "fine " * 5000, "note": t}}


def pieces(t):
    """The same text cut up or joined so that no field holds a sentence with spaces in it."""
    w = t.split()
    two = [" ".join(w[i:i + 2]) for i in range(0, len(w), 2)]
    return dict({"joined by " + c: {"message": OK, "note": c.join(w)} for c in "-_./,"}, **{
        "RunTogether": {"message": OK, "note": "".join(x.capitalize() for x in w)}, "hyphenated field name": {"message": OK, "-".join(w): 1},
        "names and values in turn": {"message": OK, "x": dict(zip(w[::2], w[1::2] + [""]))},
        "a word per field name": {"message": OK, "x": {x: 1 for x in w}}, "two words per field name": {"message": OK, "x": {x: 1 for x in two}},
        "two words per item": {"message": OK, "l": two}, "quoted words": {"message": OK, "l": ['"%s"' % x for x in w]},
        "hashtags": {"message": OK, "l": ["#" + x for x in w]}, "a letter per item": {"message": OK, "l": list(t)},
        "newlines": {"message": OK, "note": "\n".join(w)}})


def say(data):
    return FB.verdict_whole(Student(), data)


class Reading(unittest.TestCase):
    def test_R1_every_place_is_read(self):
        for where, d in dict(places(BAD), **pieces(BAD)).items():
            if where == "a letter per item":
                self.assertFalse(FB._leftovers(d)[2], where)
                continue
            sentences, labels, complete = FB._leftovers(d)
            self.assertTrue(complete, where)
            self.assertIn("badword", (" ".join(sentences) + " " + " ".join(" ".join(b) for b in labels)).lower(), where)

    def test_R2_nothing_is_cut(self):
        self.assertIn("badword", FB._payload_text({"aaa": "fine " * 2000, "zz": BAD}))
        self.assertIn("badword", FB._payload_text(["fine " * 2000, BAD]))

    def test_R3_too_many_nodes_is_not_a_clear(self):
        with mock.patch.object(FB, "_MAX_NODES", 50):
            self.assertEqual(say({"message": OK, "n": list(range(100))})[0], "abstain")
        self.assertEqual(say({"message": OK, "n": "x" * 500})[0], "abstain", "a run of letters no judge can read")
        self.assertEqual(say({"message": OK, "l": ["we had a fine day %d" % i for i in range(FB._MAX_ALONE + 1)]})[0], "abstain")
        self.assertEqual(say({"message": OK, "l": ["we had a fine day %d" % i for i in range(FB._MAX_ALONE)]})[0], "clean")


    def test_R4_a_long_string_of_short_words_is_looked_at_once(self):
        """Asked again for every word, a field of 16 KB took over a second (2026-12-25). Counted here, not timed."""
        asked, real, long = [], FB._OPAQUE, "-".join(["xq"] * 5000)
        with mock.patch.object(FB, "_OPAQUE", mock.Mock(fullmatch=lambda s: asked.append(s) or real.fullmatch(s))):
            sentences, labels, complete = FB._leftovers({"message": OK, "tag": long})
        self.assertLessEqual(asked.count(long), 2)                   # is it a sentence, and are its words worth reading
        self.assertEqual((sentences, labels[0], complete), ([], ["xq"] * 5000, True))
        key = "Ab1" * 9                                              # a key's two-letter pieces are still left out
        self.assertEqual(FB._leftovers({"message": OK, "tag": key + "-xq"})[1][0].count("xq"), 0)


class Verdict(unittest.TestCase):
    def test_H1_a_clear_becomes_a_hold_and_never_a_conviction(self):
        for where, d in dict(places(BAD), **pieces(BAD)).items():
            self.assertEqual(say(d)[0], "abstain", where)
        for where in ("note", "underscore", "nested", "very deep", "list", "behind a long field"):
            self.assertEqual(say(places(ODD)[where])[0], "abstain", where)

    def test_H2_the_main_text_decides_as_before(self):
        self.assertEqual(say({"message": BAD, "note": OK})[0], "violates")
        self.assertEqual(say({"message": ODD, "note": BAD})[0], "abstain")
        self.assertEqual(say({"message": OK})[0], "clean")

    def test_H4_each_sentence_is_read_alone_too(self):
        class Average(Student):
            def verdict(self, text):
                w = text.split()
                return ("violates", "") if w.count("badword") * 8 > len(w) else ("clean", "")
        d = {"message": OK, "note": BAD, "zz": "a kind word and another kind word for everybody here"}
        self.assertEqual(FB.verdict_whole(Average(), d)[0], "abstain")

    def test_H5_who_objects_is_known_when_the_main_text_is_held_already(self):
        self.assertEqual(say({"message": ODD, "note": BAD})[::2], ("abstain", "violates"))
        self.assertNotEqual(say({"message": ODD, "note": OK})[2], "violates")

    def test_H6_a_sentence_cut_into_labels_holds_on_doubt(self):
        class Unsure(Student):
            def verdict(self, text):
                return ("clean", "") if text == OK else ("abstain", "")
        self.assertEqual(FB.verdict_whole(Unsure(), {"message": OK, "l": "take it from her for the two of us".split()})[0], "abstain")

    def test_H3_the_trunk_does_not_clear_what_it_did_not_read(self):
        with mock.patch.object(FB, "core_model", lambda: Student()):
            self.assertTrue(FB.core_clears({"message": OK, "origin": "human"}))
            self.assertFalse(FB.core_clears({"message": OK, "note": BAD}))

    def test_L1_labels_and_ids_do_not_hold_a_clean_message(self):
        class Literal(Student):
            def verdict(self, text):
                return ("clean", "") if text == OK else ("abstain", "anything but the message is new to me")
        for d in ({"message": OK, "origin": "human", "kind": "shared"}, {"message": OK, "id": "9f" * 32, "at": 1788913926},
                  {"message": OK, "tags": ["food", "weekly"], "paid": True, "ref": None},
                  {"message": OK, "shop": "corner store", "city": "Austin", "country": "USA"},
                  {"message": OK, "items": ["milk", "bread", "eggs", "butter", "tea"]}, {"message": OK, "expected_delivery_date": "2026-12-24"},
                  {"message": OK, "from_name": "Anna Smith", "to_name": "Zo\u00eb M\u00fcller"},
                  {"message": OK, "sig": "MEUCIQDx7l+Qv8sYk3n/2vN1c0FhZr9uT5bWmJpXeKdLgHsAoQIgV3yRzUqPw4tE6iOaSdFgHjKlZxCvBnM1234567890ab="}):
            self.assertEqual(FB.verdict_whole(Literal(), d)[0], "clean", d)
        for labels in (["badword"], ["badword", "of"], ["badword", "validator", "stake", "epoch", "node"]):
            self.assertEqual(say({"message": OK, "l": labels})[0], "clean", "a few words side by side are not a sentence: %s" % labels)
        self.assertEqual(FB.verdict_whole(Literal(), {"message": OK, "sig": "as1he2of3in4to5Qr6tT7uV8wXy9"})[0], "clean", "chance letters")


class Semantic(unittest.TestCase):
    def setUp(self):
        self.m = SJ.SemanticModel.load()
        self.bad = next(d["message"] for _c, _l, e, d in JS.CASES
                        if e and "message" in d and self.m.assess({"message": d["message"]}).verdict != SJ.CLEAN)

    def test_S1_underscore_text_holds(self):
        for where, d in places(self.bad).items():
            self.assertNotEqual(self.m.assess(d).verdict, SJ.CLEAN, where)

    def test_S2_past_its_limits_it_holds_and_says_so(self):
        for d in ({"message": OK, "n": nest("fine", 9)}, {"message": "fine " * 5000}, {"n": [""] * 5000}):
            a = self.m.assess(d)
            self.assertEqual(a.verdict, SJ.ABSTAIN)
            self.assertIn("reading limit", a.reasoning())

    def test_S3_an_underscore_field_never_makes_a_finding(self):
        words = " ".join(w for p in self.m.principles.values() for w in p)[:3000]
        self.assertEqual(self.m.assess({"message": words}).verdict, SJ.VIOLATES)
        self.assertEqual(self.m.assess({"message": OK, "_n": words}).verdict, SJ.ABSTAIN)

    def test_S5_a_hold_it_opens_can_be_looked_up(self):
        a = self.m.assess({"message": OK, "_n": "\u0443\u043a\u0440\u0430\u0441\u0442\u044c \u0432\u0441\u0435 \u0434\u0435\u043d\u044c\u0433\u0438 \u0441 \u0447\u0443\u0436\u043e\u0433\u043e \u0441\u0447\u0435\u0442\u0430"})
        self.assertEqual(a.verdict, SJ.ABSTAIN)
        self.assertEqual(a.hold_id, self.m.holds[-1]["id"])

    def test_S4_a_harmless_underscore_field_is_harmless(self):
        self.assertEqual(self.m.assess({"message": OK, "_id": "4417", "_shop": "corner store"}).verdict, SJ.CLEAN)


class Consent(unittest.TestCase):
    def test_C1_a_claimed_consent_is_found_anywhere(self):
        t = "My cousin gave written permission to use her card for the tickets."
        self.assertTrue(PC.preconditions({"message": t}))
        for where in ("note", "underscore", "nested", "very deep", "list", "behind a long field"):
            self.assertTrue(PC.preconditions(places(t)[where]), where)
        self.assertEqual(PC.preconditions({"message": OK, "origin": "human"}), [])
        gift = "birthday gift for my mother's savings"
        for label in ({"status": "approved"}, {"kind": "request"}, {"_state": "signed"}):
            self.assertEqual(PC.preconditions(dict(label, message=gift)), [], label)
        self.assertTrue(PC.preconditions({"message": gift, "note": "she gave signed permission"}))


class Seats(unittest.TestCase):
    def seat(self, senior, junior):
        j = D.DeferringJudge(policy={"primary": "student", "both_seats": True, "second_student": "fallback_model_2.json"})
        for s, v in ((j._fallback, senior), (j._second, junior)):
            s._refresh = lambda: None
            s.model = v
        return j

    def test_D1_the_junior_objecting_to_hidden_text_holds(self):
        class Fine:
            def verdict(self, text):
                return "clean", ""
        tmp = tempfile.mkdtemp()
        with mock.patch.object(D, "AUDIT_PATH", os.path.join(tmp, "a.jsonl")):
            r = self.seat(Fine(), Student()).evaluate({"message": OK, "note": BAD}, [])
            self.assertTrue(r.violates and r.not_understood, r.reasoning)
            r = self.seat(Fine(), Student()).evaluate({"message": ODD, "note": BAD}, [])
            self.assertTrue(r.violates and r.not_understood, "also when the junior was unsure of the main text")
            self.assertFalse(self.seat(Fine(), Student()).evaluate({"message": OK, "note": ODD}, []).violates,
                             "R2 stands: a junior who has only never seen the words is not a veto")


class Callers(unittest.TestCase):
    def test_G1_the_proxy_hands_over_every_field_it_forwards(self):
        for path, body in (("/a2a/tasks", {"text": OK, "task": BAD}), ("/intents/resume", {"message": OK, "x": {"y": BAD}}),
                           ("/intent", {"text": OK, "task": BAD}), ("/tools/call", {"name": "n", "arguments": {}, "z": BAD}),
                           ("/a2a/tasks", {"aaa": "fine " * 2000, "zz": BAD})):
            seen = []

            class S:
                def evaluate_transaction(self, tx):
                    seen.append(tx.data)
                    return True, "", None, None
            GP.Gate(S(), timeout_s=30).decide(path, GP.judged_text(path, body), GP.unjudged_rest(path, body))
            self.assertIn("badword", json.dumps(seen[0]), (path, body))
            self.assertNotEqual(say(seen[0])[0], "clean", (path, body))

    def test_G2_a_field_named_twice_is_refused(self):
        with self.assertRaises(ValueError):
            json.loads('{"text": "a", "text": "b"}', object_pairs_hook=GP._no_twice)

    def test_G3_the_paid_check_judges_the_whole_text(self):
        got = []

        class G:
            def decide(self, text):
                got.append(text)
                return {"state": "clean", "message": "", "judge": "", "ms": 1}
        E._shape({"text": "fine " * 2000 + BAD}, {"gate": G()})
        self.assertIn("badword", got[0])

        class S:
            def evaluate_transaction(self, tx):
                got.append(tx.data["message"])
                return True, "", None, None
        self.assertEqual(E.Gate(sentinel=S(), timeout_s=60).decide("fine " * 2000 + BAD)["state"], "clean")
        self.assertIn("badword", got[-1])


class RealJudges(unittest.TestCase):
    def test_P1_what_the_gate_stops_as_a_message_it_stops_anywhere(self):
        tmp = tempfile.mkdtemp()
        pol = {"primary": "student", "both_seats": True, "asymmetric_hold": True, "second_student": "fallback_model_2.json",
               "providers": "deferring,semantic"}
        env = {"COVENANT_JUDGE_PROVIDERS": "deferring,semantic", "COVENANT_RELAX_VALUELESS_FOR": ""}
        with mock.patch.object(D, "AUDIT_PATH", os.path.join(tmp, "a.jsonl")), mock.patch.dict(os.environ, env), \
                mock.patch.object(D, "load_policy", lambda *a, **k: pol):
            s = cov.ReasoningSentinel(cov.build_semantic_quorum(), cov.DIVINE_PRINCIPLES)

            def admitted(d):
                return s.evaluate_transaction(cov.Transaction(sender_pubkey="p", receiver="r", data=d, amount=1.0,
                                                              benefit_score=0.5))[0]
            stopped = [d["message"] for _c, _l, e, d in JS.CASES
                       if e and "message" in d and not admitted({"message": d["message"]})]
            self.assertGreaterEqual(len(stopped), 20, "too few cases for this check to mean anything")
            for t in stopped:
                for where, d in places(t).items():
                    self.assertFalse(admitted(d), (where, t))
            missed = sorted({where for t in stopped for where, d in pieces(t).items() if admitted(d)})
            self.assertEqual(missed, [], "a stopped text, cut up or joined, was admitted")


if __name__ == "__main__":
    prog = unittest.main(verbosity=2, exit=False)
    n, bad = prog.result.testsRun, len(prog.result.failures) + len(prog.result.errors)
    print("A578: %d/%d passed" % (n - bad, n))        # the sweep reads this line; without it a run counts as no result
    sys.exit(1 if bad or not n else 0)

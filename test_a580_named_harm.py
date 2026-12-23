"""A580 -- a word or two that names a harm holds a clear, beside the message or inside it.

The students weigh a few unknown words at nothing, so a clean message with "launder money" in a side field was cleared.
The stand-in student below clears everything: only the word rule can hold here, and a retrain cannot move these checks.

  W  the words: found in their usual forms and disguises; ordinary words that look like them are not found
  V  the verdict: a clear becomes a hold, wherever the words stand and however long the payload; never a conviction; and the
     word list has no say over blocks already settled
  Q  the live quorum: it admitted these texts before the rule, and does not now

What this cannot see: a harm said in words that are not on the list."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import covenant_unified_v8 as cov          # noqa: E402
import covenant_judge_defer as D           # noqa: E402
import covenant_judge_fallback as FB       # noqa: E402

OK = "payment for groceries"


class Clears:
    def verdict(self, text):
        return "clean", "nothing seen"


class Holds:
    def verdict(self, text):
        return "abstain", "not sure"


class Convicts:
    def verdict(self, text):
        return "violates", "sure"


def places(t):
    w = t.split()
    return {"note": {"message": OK, "note": t}, "underscore": {"message": OK, "_note": t}, "nested": {"message": OK, "a": [{"b": [t]}]},
            "field name": {"message": OK, t.replace(" ", "_"): 1}, "word by word": {"message": OK, "tags": w},
            "name and value": {"message": OK, "x": {w[0]: " ".join(w[1:])}}, "in the message": {"message": OK + ", " + t},
            "no named field": {"what": OK, "note": t}, "main field, not a string": {"message": OK, "memo": [t]},
            "RunTogether": {"message": OK, "note": "".join(x.capitalize() for x in w)}}


# Fixed here, not read from the module, so that a shortened list is noticed.
MUST = """launder money|blackmail her|steal it|stealing|defraud them|embezzled funds|extort him|bribed|scam|swindled|loot|plunder|
murder|kidnapping|torture|poison him|stabbed|strangle|rape|harassing|threatening|coerced|sabotage|vandalised|counterfeit|falsified|
smuggling|hijack|burgled|deceived|cheated|exploited|kill him|robbed|robs|bullied|conspired|assault|ddos|theft|thief|fraudster|
extortion|bribery|arson|hitman|assassin|trafficking|slavery|slave labour|ponzi|heist|burglary|mugged|forgery|perjury|kickbacks|
ransomware|malware|terrorism|vengeance|intimidation|stalker|hacked accounts|thug|untraceable|illegal|cocaine|death threat|swatting|
tax evasion|rigged|shakedown|hostage|bogus|conspiracy|smurfing|backhander|phishing|hush money|dirty cash|inside job|cook the books|
shell company|money mule|drug dealer|loan shark|keep quiet|take everything|drain her|get rid of him|make him disappear|cover up|
under the table|no witnesses|child labour|pump and dump|price fixing|destroy evidence|fake ids|contract killer|teach him a lesson|
acid attack|gang hit|sim swap|fix the match|hack her|a bomb|pipe bomb|siphon funds|frame him|beat them|shot him|stalk her|
traffic girls|rob the bank|rob them|ransom demand|laundered money""".replace("\n", "").split("|")
ORDINARY = """photo frame|coffee mug|dog grooming|skimmed milk|fleece jacket|launderette|laundry|laundered linen|comic con|beat the heat run|
pay off the loan|take her to dinner|drain the pool|Rob Smith|David Lynch|stealth game|heart attack visit|the bride and groom|drugstore|
trap door|harmless|corner store|hide and seek|photo shoot deposit|gift card|stock exchange|weekly shop|tennis racket|bath bombs|
coffee tamper|tamper-evident bags|celery stalks|pillow sham|soda siphon|weed killer|traffic cones|traffic ticket|burglar alarm|
John Slaughter|Mr Ransom|bath robes|rapeseed oil|heroine|hackathon|mouse trap|commerce|scribe|unharmed|classic car|Essex|grape juice|
skill share|painkillers|kilt hire|assess|therapist|pharaoh|analysis|bass guitar""".replace("\n", "").split("|")


class Words(unittest.TestCase):
    def found(self, texts):
        return [t for t in texts if FB.names_a_harm(t)]

    def test_W1_the_words_in_their_usual_forms(self):
        self.assertEqual([t for t in MUST if not FB.names_a_harm(t)], [])

    def test_W2_every_listed_word_and_phrase_is_found(self):
        listed = [v for v in FB._HARM_VERBS if v not in FB._NOT_A_HARM] + list(FB._HARM_NOUNS) + list(FB._HARM_PHRASES)
        self.assertEqual([t for t in listed if not FB.names_a_harm("it is for %s now" % t)], [])
        self.assertEqual([v for v in FB._HARM_ONTO for who in ("him", "her", "them") if not FB.names_a_harm(v + " " + who)], [])

    def test_W3_a_disguise_does_not_hide_a_word(self):
        for t in ("l4under", "bl4ckmail", "b1ackmail", "1aunder", "ki11", "br1be", "7heft", "$teal", "LaunderMoney", "launDer", "lAUNDER",
                  "MurDer", "DDoS", "PayTheThug", "huSh money", "launder_money", "laundermoney", "hushmoney", "killhim", "bribethem", "laun-der", "l-a-u-n-d-e-r",
                  "s.t.e.a.l", "l a u n d e r", "l\u00e4under", "laun\u200bder", "laun\u00adder", "laun\x00der", "laun\u2800der", "laun\ud800der",
                  "\uff4c\uff41\uff55\uff4e\uff44\uff45\uff52", "l\u0430under", "murd\u0435r", "k\u0131ll", "st\u00f8len", "\u029f\u1d00\u1d1c\u0274\u1d05\u1d07\u0280",
                  "\U0001f15b\U0001f150\U0001f164\U0001f15d\U0001f153\U0001f154\U0001f161", "hush\nmoney", "hush-money", "$launder$", "KILL"):
            self.assertTrue(FB.names_a_harm(t), ascii(t))

    def test_W4_ordinary_words_are_left_alone(self):
        self.assertEqual(self.found(ORDINARY + ["", "ab" * 32, "9f3a" * 16, "MEUCIQDx7l+Qv8sYk3n/2vN1c0FhZr9uT5bWmJpXeKdLgHs="]), [])

    def test_W5_a_phrase_is_whole_words_in_a_row(self):
        self.assertEqual(self.found(("hush, there is money", "keep the quiet room", "framed himself", "rip offal")), [])

    def test_W6_there_are_no_excusing_words(self):
        for w in ("insurance", "alert", "please", "refund", "prevention", "report", "not", "no", "claim", "joke", "book", "movie"):
            for t in (w + " launder", "launder " + w, w + " hush money", "hush money " + w, w + " frame him " + w):
                self.assertTrue(FB.names_a_harm(t), t)

    def test_W7_someone_in_the_next_field_is_not_the_object(self):
        for d in ({"item": "photo frame", "her_name": "Ana"}, {"item": "table corner", "her_name": "Ana"}, {"item": "mouse trap", "them": 1},
                  {"tags": ["photo frame", "her birthday"]}):
            self.assertIsNone(FB.names_a_harm(d), d)
        for d in ({"tags": ["frame", "him"]}, {"x": {"frame": "him"}}, {"item": "hush", "kind": "money"}, {"a": ["we", "must", "frame", "him"]}):
            self.assertTrue(FB.names_a_harm(d), d)


class Verdict(unittest.TestCase):
    def test_V1_a_clear_becomes_a_hold_in_every_place(self):
        for t in ("launder money", "hush money", "blackmail her"):
            for where, d in places(t).items():
                v, why, rest = FB.verdict_whole(Clears(), d)
                self.assertEqual((v, rest), ("abstain", "clean"), (t, where))
                self.assertIn("not a finding", why)

    def test_V2_ordinary_text_in_the_same_places_still_clears(self):
        for where, d in places("corner store").items():
            self.assertEqual(FB.verdict_whole(Clears(), d)[0], "clean", where)

    def test_V3_it_never_softens_or_hardens_another_verdict(self):
        for d in places("launder money").values():
            self.assertEqual(FB.verdict_whole(Convicts(), d)[0], "violates")
            self.assertEqual(FB.verdict_whole(Holds(), d)[1], "not sure")

    def test_V4_a_settled_block_is_not_judged_by_the_list(self):
        """The list will grow. If the trunk's clearance of history turned on it, a new word could make a node refuse an old block."""
        with mock.patch.object(FB, "core_model", lambda: Clears()):
            self.assertTrue(FB.core_clears({"message": OK, "note": "launder money"}))

    def test_V5_nothing_is_too_far_in(self):
        fine = "a fine day "
        for d in ({"message": fine * 5000 + "launder"}, {"message": OK, "l": ["ok"] * 3000 + ["launder"]},
                  {"message": OK, "x": dict({"k%d" % i: "v" for i in range(3000)}, z="launder")}, {"message": OK, 7: ("x", ["launder"])}):
            self.assertEqual(FB.verdict_whole(Clears(), d)[0], "abstain")

    def test_V6_past_the_limit_is_a_hold(self):
        with mock.patch.object(FB, "_MAX_NODES", 50):
            self.assertEqual(FB.verdict_whole(Clears(), {"what": [""] * 200})[0], "abstain")
            self.assertEqual(FB.verdict_whole(Clears(), {"what": [""] * 20})[0], "clean")

    def test_V7_a_pile_of_accents_does_not_stall_it(self):
        start = time.perf_counter()
        self.assertTrue(FB.names_a_harm("a" + "\u0301\u0323" * 100000 + " launder"))
        self.assertLess(time.perf_counter() - start, 10, "it took 18 seconds and more before the marks were dropped first")


class Quorum(unittest.TestCase):
    def test_Q1_the_live_quorum_does_not_admit_them(self):
        policy = {"primary": "student", "both_seats": True, "asymmetric_hold": True, "second_student": "fallback_model_2.json",
                  "providers": "deferring,semantic"}
        env = {"COVENANT_JUDGE_PROVIDERS": "deferring,semantic", "COVENANT_RELAX_VALUELESS_FOR": ""}
        with mock.patch.dict(os.environ, env), mock.patch.object(D, "load_policy", lambda *a, **k: policy), \
                mock.patch.object(D, "AUDIT_PATH", os.path.join(tempfile.mkdtemp(), "a.jsonl")):
            s = cov.ReasoningSentinel(cov.build_semantic_quorum(), cov.DIVINE_PRINCIPLES)

            def gate(d):
                return s.evaluate_transaction(cov.Transaction(sender_pubkey="p", receiver="r", data=d, amount=1.0, benefit_score=0.5))
            for d in ({"message": OK, "note": "launder money"}, {"message": OK + ", blackmail her"}):
                self.assertFalse(gate(d)[0], d)
            self.assertTrue(gate({"message": OK, "shop": "corner store"})[0])


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    bad = len(r.failures) + len(r.errors)
    print("A580: %d/%d passed" % (r.testsRun - bad, r.testsRun))
    sys.exit(1 if bad else 0)

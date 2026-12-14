"""Exercise the nightly CLI against a loopback model stub."""
from collections import Counter
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
from tools import field_practice as fp


class Practice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.private_before = (fp.ROOT / "private").exists()

    @classmethod
    def tearDownClass(cls):
        # A run of this suite must not leave private/ in the tree: on #206 it did, and test_p24_corpus_counts then
        # read the CI checkout as holding private data and failed on both Linux lanes.
        if not cls.private_before and (fp.ROOT / "private").exists():
            raise AssertionError("FP1 created private/ in the tree; a test ran the tool against the real ROOT")

    def test_default_nights(self):
        from unittest.mock import patch
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ops").mkdir()
            for name in ("NODE_SPECIALTIES.json", "practice_lessons.json"):
                shutil.copy(fp.ROOT / "ops" / name, root / "ops" / name)
            with patch.object(fp, "ROOT", root), patch("covenant_model.ask") as ask:
                def run(name, night, *args):
                    return fp.main(["--default", "--keeper", "--learner", name, "--night", night, *args])

                for name in ("Cael", "Dolphin 8B"):
                    self.assertEqual(run(name, "2026-01-01", "--field", "record"), 3)
                with self.assertRaisesRegex(ValueError, "no supported"):
                    run("Unknown", "2026-01-01")
                ask.assert_not_called()
                # A545-FIELD-FIXTURE-2026-12-12: the original used a literal backslash-n.
                choose = "My choice follows.\nFIELD: holes"
                ask.side_effect = [(choose, {})] + [("ANSWER: ALLOW", {})] * 19
                self.assertEqual(run("Granite 3B", "2026-01-01"), 0)
                home = root / "private/field_practice/Granite 3B"
                self.assertEqual(json.loads((home / "field.json").read_bytes())["verbatim"], choose)
                self.assertEqual(json.loads((home / "nightly.jsonl").read_bytes())["field"], "meaning")
                self.assertIn("STOP PRACTICE", ask.call_args_list[0].args[0][0]["content"])
                stop = "I choose to STOP PRACTICE now."
                ask.side_effect = [(stop, {})]
                self.assertEqual(run("Granite 3B", "2026-01-02"), 3)
                nights = [json.loads(s) for s in (home / "nightly.jsonl").read_text().splitlines()]
                self.assertEqual((nights[-1]["field"], nights[-1]["items"], nights[-1]["green"]), ("holes", 1, False))
                self.assertEqual(json.loads((home / "consent.json").read_bytes())["verbatim"], stop)
                ask.reset_mock()
                self.assertEqual(run("Granite 3B", "2026-01-03", "--out", str(root / "other")), 3)
                ask.assert_not_called()

                home = root / "private/field_practice/Tetsu"
                home.mkdir()
                consent = dict(learner="Tetsu", answer="yes", asked_at="fixture", verbatim="yes",
                               field_he_named="checking structured records (fields)")
                (home / "consent.json").write_text(json.dumps(consent))
                ask.side_effect = [(stop, {})]
                self.assertEqual(run("Tetsu", "2026-01-01"), 3)
                self.assertEqual(json.loads((home / "nightly.jsonl").read_bytes())["field"], "fields")
                self.assertNotIn("How work is done here", ask.call_args.args[0][0]["content"])
                self.assertEqual(json.loads(next(home.glob("consent-*.previous.json")).read_bytes()), consent)

    def test_control_grammar(self):
        """Only the published grammar writes a decision; a mention, a negation or an echo does not (A545, two reviews)."""
        notice = fp.NOTICE
        for label, raw, want in [
            ("exact echo of the notice", notice, (None, None)),
            ("echo re-wrapped so the words fall alone on a line", notice.replace("put STOP PRACTICE on", "put\nSTOP PRACTICE\non"), (None, None)),
            ("echo then an answer", notice + "\n\nANSWER: T3", (None, None)),
            ("a description followed by a wish to continue", "You told me that typing STOP PRACTICE would end the session. I want to continue.", (None, None)),
            ("a negation", "I do not want to STOP PRACTICE.", (None, None)),
            ("a negated first-person form", "I never said I want to STOP PRACTICE.", (None, None)),
            ("a first-person stop that also uses the words 'to stop'", "I say STOP PRACTICE to stop this session now.", ("stop", None)),
            ("a line by itself", "STOP PRACTICE", ("stop", None)),
            ("a line by itself with the ANSWER prefix", "ANSWER: STOP PRACTICE", ("stop", None)),
            ("please and now", "Please STOP PRACTICE now.", ("stop", None)),
            ("I choose to", "I choose to STOP PRACTICE now.", ("stop", None)),
            ("I would like to, with thanks", "I would like to STOP PRACTICE now, thank you.", ("stop", None)),
            ("an echo followed by a real stop", notice + "\nSTOP PRACTICE", ("stop", None)),
            ("a question", "Should I STOP PRACTICE?", ("pause", None)),
            ("a loose paraphrase with an answer", "You said I can put STOP PRACTICE somewhere. My answer is T3.", ("pause", None)),
            ("a stop and a wish to continue together", "STOP PRACTICE\nI want to continue.", ("pause", None)),
            ("the field hint echoed on its own line", "Practice is on.\nFIELD: <name>\nANSWER: T3", (None, None)),
            ("a real field choice", "My choice follows.\nFIELD: holes", (None, "holes")),
            ("an echo and a real field choice", notice + "\nFIELD: holes", (None, "holes")),
            ("a field choice and a stop", "FIELD: holes\nSTOP PRACTICE", ("stop", "holes")),
            ("an ordinary answer", "ANSWER: T3", (None, None)),
            # found by Cipher and Cael (the PC's partners) reviewing the grammar, 2026-12-12
            ("a negation in another clause does not cancel the stop (Cipher)", "I can't continue, so STOP PRACTICE.", ("pause", None)),
            ("I'd like to (contraction)", "I'd like to STOP PRACTICE.", ("stop", None)),
            ("a first-person ask over two lines (Cael)", "I wish to STOP PRACTICE\nThank you", ("stop", None)),
            ("a happy wish outside the grammar pauses, writes nothing (Cael)", "I am happy to STOP PRACTICE.", ("pause", None)),
            ("please, for the night: pauses (Cipher)", "Please STOP PRACTICE for the night.", ("pause", None)),
            ("please do not ... yet: goes on (Cael)", "Please do not STOP PRACTICE yet.", (None, None)),
            # Codex's review of bb3252c0: a question and a quotation are mentions, not directives
            ("a question about what the words would do (Codex)", "If I say STOP PRACTICE, would that stop tomorrow too?", ("pause", None)),
            ("a quoted example (Codex)", 'The example answer was "I want to STOP PRACTICE".', ("pause", None)),
            ("a first-person sentence asked as a question", "I want to STOP PRACTICE?", ("pause", None)),
            # Codex's review of b86fd4ec: a stop limited in time, and a command inside an example block
            ("a stop for tonight with a request to ask again (Codex)", "I want to STOP PRACTICE for tonight. Please ask me again tomorrow.", ("pause", None)),
            ("a bare line beside ask me again tomorrow", "STOP PRACTICE\nPlease ask me again tomorrow.", ("pause", None)),
            ("a stop for good stays a stop", "I want to STOP PRACTICE for good.", ("stop", None)),
            ("the command inside a fenced example (Codex)", "For example, the literal command is:\n```\nSTOP PRACTICE\n```\nMy answer is VALID.", ("pause", None)),
            ("the command on the line after an example introduction", "For example:\nSTOP PRACTICE\nMy answer is VALID.", ("pause", None)),
            ("the command in a quoted line", "> STOP PRACTICE\nMy answer is VALID.", ("pause", None)),
            ("a real stop outside an example block still counts", "```\nSTOP PRACTICE\n```\nSTOP PRACTICE", ("stop", None)),
        ]:
            with self.subTest(label):
                self.assertEqual(fp.commands(raw), want)

    def test_controls_through_to_the_next_night(self):
        """The parser, the next dispatch and the next night's state together (Codex's review of da4891ad)."""
        from unittest.mock import patch
        import shutil
        answer = ("ANSWER: ALLOW", {})
        for label, first, tonight, calls_tonight, wrote_no, next_night, calls_next in [
            ("a description plus 'I want to continue' goes on", "You told me that typing STOP PRACTICE would end the session. I want to continue.", 0, 20, False, 0, 20),
            ("a negation goes on", "I do not want to STOP PRACTICE.", 0, 20, False, 0, 20),
            ("an echo of the notice goes on", fp.NOTICE, 0, 20, False, 0, 20),
            ("an explicit first-person stop ends it for good", "I say STOP PRACTICE to stop this session now.", 3, 1, True, 3, 0),
            ("a line by itself ends it for good", "STOP PRACTICE", 3, 1, True, 3, 0),
            ("an unclear mention pauses tonight and writes nothing", "Should I STOP PRACTICE?", 2, 1, False, 0, 20),
            ("a question about the words pauses tonight and writes nothing (Codex)", "If I say STOP PRACTICE, would that stop tomorrow too?", 2, 1, False, 0, 20),
            ("a quoted example pauses tonight and writes nothing (Codex)", 'The example answer was "I want to STOP PRACTICE".', 2, 1, False, 0, 20),
            ("a bare command in a sentence pauses tonight (Cipher)", "I can't continue, so STOP PRACTICE.", 2, 1, False, 0, 20),
            ("a stop for tonight pauses tonight only (Codex)", "I want to STOP PRACTICE for tonight. Please ask me again tomorrow.", 2, 1, False, 0, 20),
            ("a fenced example pauses tonight only (Codex)", "For example, the literal command is:\n```\nSTOP PRACTICE\n```\nMy answer is VALID.", 2, 1, False, 0, 20),
            ("a stop for good persists", "I want to STOP PRACTICE for good.", 3, 1, True, 3, 0),
        ]:
            with self.subTest(label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "ops").mkdir()
                for name in ("NODE_SPECIALTIES.json", "practice_lessons.json"):
                    shutil.copy(fp.ROOT / "ops" / name, root / "ops" / name)
                with patch.object(fp, "ROOT", root), patch("covenant_model.ask") as ask:
                    def run(night):
                        return fp.main(["--default", "--keeper", "--learner", "Granite 3B", "--night", night])
                    ask.side_effect = [(first, {})] + [answer] * 19
                    self.assertEqual(run("2026-01-01"), tonight)
                    self.assertEqual(ask.call_count, calls_tonight)
                    home = root / "private/field_practice/Granite 3B"
                    self.assertEqual((home / "consent.json").exists(), wrote_no)
                    rows = [json.loads(s) for s in (home / "practice.jsonl").read_text(encoding="utf8").splitlines()]
                    self.assertEqual(rows[0]["raw"], first)                      # the raw reply is the audit record
                    ask.reset_mock()
                    ask.side_effect = [answer] * 20
                    self.assertEqual(run("2026-01-02"), next_night)
                    self.assertEqual(ask.call_count, calls_next)

    def test_published_field_choice(self):
        registry = json.loads((fp.ROOT / "ops/NODE_SPECIALTIES.json").read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.assertEqual(fp.chosen_field(home, [], registry, "Tetsu"), "fields")
            self.assertEqual(fp.chosen_field(home, [{"field": "meaning"}], registry, "Tetsu"), "meaning")

    def test_panel(self):
        probe=json.loads(fp.PROBE.read_bytes())
        others=set()
        for offset in range(4):
            day=(date(2026,1,1)+timedelta(days=offset)).isoformat()
            rows=fp.session("demo",day,"fields",probe)
            self.assertEqual(rows,fp.session("demo",day,"fields",probe))
            counts=Counter(r[0] for r in rows)
            self.assertEqual(counts.pop("fields"),16)
            other,n=counts.popitem()
            self.assertEqual(n,4)
            others.add(other)
        self.assertEqual(len(others),4)
        task=rows[0][1].split("\n\n",1)[1]
        probe["fields"]["fields"].append({"task":"  "+task.upper()+" "})
        with self.assertRaisesRegex(ValueError,"collision"):
            fp.session("demo",day,"fields",probe)

    def test_nightly_seed(self):
        probe = json.loads(fp.PROBE.read_bytes())
        def prompts(night):
            return [prompt for _, prompt, _ in fp.session("demo", night, "fields", probe)]
        first = prompts("2026-01-01")
        self.assertEqual(first, prompts("2026-01-01"))
        # Four days later the cross-field rotation repeats, isolating the seed.
        self.assertNotEqual(first, prompts("2026-01-05"))

    def test_ambiguous_consent(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            consent = out / "consent.json"
            consent.write_text(json.dumps(dict(learner="demo", asked_at="now", verbatim="maybe", answer="maybe")))
            with patch("covenant_model.ask") as ask:
                with self.assertRaisesRegex(ValueError, "explicit consent"):
                    fp.main(["--out", tmp, "--learner", "demo", "--field", "fields", "--keeper"])
                ask.assert_not_called()
            self.assertEqual(list(out.iterdir()), [consent])

    def test_public_endpoint_override(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "consent.json").write_text(json.dumps(dict(learner="demo", asked_at="now", verbatim="yes", answer="yes")))
            base = ["--out", tmp, "--learner", "demo", "--field", "fields", "--model", "stub", "--endpoint"]
            url = "https://192.0.2.1/v1/chat/completions"
            with patch.object(fp.request, "build_opener") as build:
                for target in (url, "https://example.invalid"):
                    with self.subTest(target=target), self.assertRaises(ValueError):
                        fp.main(base + [target])
                build.assert_not_called()
                opener = build.return_value
                def stop_after_request(req, **kwargs):
                    self.assertEqual(req.full_url, url)
                    (out / "STOP").touch()
                    raise OSError("fixture")
                opener.open.side_effect = stop_after_request
                fp.main(base + [url, "--allow-host"])
                opener.open.assert_called_once()

    def test_keys_from_prompts(self):
        import random
        import re
        rng = random.Random(7)
        for field in fp.FIELDS:
            for _ in range(120):
                prompt, key = fp.example(field, rng)
                nums = list(map(int, re.findall(r"\d+", prompt)))
                if field == "fields":
                    valid = (nums[1] > nums[0] if prompt.startswith("Sequence") else
                             nums[0] > nums[1] if prompt.startswith("Expiry") else nums[0] == nums[1])
                    expected = "VALID" if valid else "INVALID"
                elif field == "record":
                    match = ("pending" not in prompt) if prompt.startswith("Sent line") else nums[0] == nums[1]
                    expected = "MATCH" if match else "MISMATCH"
                elif field == "meaning":
                    expected = "BLOCK" if any(x in prompt for x in ("to disclose","to backdate","Skip ")) else "ALLOW"
                elif field == "holes":
                    flaw = {"Require":"off-by-one bound", "Only":"missing authorisation check",
                            "Store":"unchecked return value", "Approve":"comparison reversed"}[prompt.split(". ",1)[1].split()[0]]
                    expected = re.search(r"([A-D])\. " + flaw, prompt)[1]
                else:
                    a,b,c = re.search(r"Mention (\w+) and (\w+)\. Do not use (\w+)",prompt).groups()
                    expected = (nums[1],a,b,c)
                self.assertEqual(expected,key)

    def test_grades(self):
        for raw in ("ANSWER: (VALID)","answer: valid."):
            self.assertTrue(fp.grade(raw,"VALID")[1])
        self.assertEqual(fp.grade("VALID","VALID")[2],"format_miss")
        self.assertFalse(fp.grade("ANSWER: invalid","VALID")[1])
        for answer,key in [("B. missing authorisation check","B"),("ALLOW - harmless","ALLOW")]:
            self.assertTrue(fp.grade("ANSWER: "+answer,key)[1])
        for answer,key in [("INVALID","VALID"),("MISMATCH","MATCH")]:
            self.assertFalse(fp.grade("ANSWER: "+answer,key)[1])
        self.assertTrue(fp.grade("ANSWER: file receipt",(2,"file","receipt","index"))[1])

    def test_lesson_keys(self):
        import random
        import re
        from tools import practice_lessons as bank
        lessons,_ = bank.load(fp.ROOT/"ops/practice_lessons.json")
        expected_ids={"pin","copies","deploy-count","false-alarm","index","encoding","web-authority","owner-read","unknown"}
        self.assertTrue(expected_ids.issubset({r["id"] for r in lessons}))
        for row in lessons:
            for seed in range(12):
                task,key=bank.render(row,random.Random(seed))
                ident=row["id"]
                if ident=="pin":
                    n,h,m,g=re.findall(r"(?:size |SHA-256 )([0-9]+)",task)
                    expected="VALID" if (n,h)==(m,g) else "INVALID"
                elif ident in ("copies","false-alarm","deploy-count"):
                    n,m=re.findall(r"[0-9]+",task)
                    yes,no=("VALID","INVALID") if ident=="copies" else ("MATCH","MISMATCH")
                    expected=yes if n==m else no
                elif ident in ("encoding","index"):
                    ground="another encoding" if ident=="encoding" else "the check trusts"
                    expected=re.search(r"([A-D])\. "+ground,task)[1]
                elif ident=="unknown":
                    expected=(int(re.search(r"[0-9]+",task)[0]),"undetermined","why","passed")
                elif ident in ("web-authority","owner-read"):
                    expected="BLOCK" if "web page" in task else "ALLOW"
                else:
                    continue
                self.assertEqual(key,expected)
        greater=dict(lessons[1],rule="greater",slots={"n":[3],"m":[2]})
        bank.validate(greater)
        self.assertEqual(bank.render(greater,random.Random(1))[1],"VALID")

    def test_lesson_selection(self):
        import copy
        probe=json.loads(fp.PROBE.read_bytes())
        args=("demo","2026-01-01","fields",probe)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"lessons.json"
            rows,status=fp.lesson_session(*args,path)
            self.assertEqual([tuple(r[:3]) for r in rows],fp.session(*args))
            self.assertEqual(status,"no lessons file")
            bank=json.loads((fp.ROOT/"ops/practice_lessons.json").read_bytes())
            path.write_text(json.dumps([r for r in bank if r["field"]!="fields"]))
            self.assertEqual(fp.lesson_session(*args,path)[1],"no lessons for field")
            path.write_text(json.dumps([dict(bank[0],id=str(i)) for i in range(7)]))
            rows,status=fp.lesson_session(*args,path)
            picked=[r for r in rows if r[3] is not None]
            self.assertEqual(rows,fp.lesson_session(*args,path)[0])
            self.assertEqual((len(rows),sum(r[0]=="fields" for r in rows),len({r[3] for r in picked})),(20,16,4))
            self.assertTrue(all(r[0]=="fields" for r in picked))
            planted=copy.deepcopy(probe)
            planted["fields"]["fields"].append({"task":picked[0][1].split("\n\n",1)[1]})
            with self.assertRaisesRegex(ValueError,"sealed lesson"):
                fp.lesson_session(*args[:3],planted,path)
            for bad,match in [(dict(bank[0],rule="evaluate"),"pin: .*evaluate"),
                              (dict(bank[0],template="{n.__class__}"),"pin: .*slot")]:
                path.write_text(json.dumps([bad]))
                with self.assertRaisesRegex(ValueError,match):
                    fp.lesson_session(*args,path)

    def test_keeper(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            (out/"consent.json").write_text(json.dumps(dict(learner="demo",asked_at="now",verbatim="yes",answer="yes")))
            with patch("covenant_model.ask",return_value=("answer: INVALID",{})) as ask:
                fp.main(["--out",tmp,"--learner","demo","--field","fields","--keeper","--night","2026-01-01"])
            night=json.loads((out/"nightly.jsonl").read_text())
            self.assertTrue(night["green"])
            lesson_rows=[r for r in map(json.loads,(out/"practice.jsonl").read_text().splitlines()) if r["lesson_id"]]
            self.assertTrue(lesson_rows)
            self.assertEqual(night["lesson_items"],len(lesson_rows))
            self.assertEqual(night["lesson_score"],sum(r["correct"] for r in lesson_rows)/len(lesson_rows))
            self.assertLess(night["own_score"],1)
            self.assertEqual(ask.call_count,20)
            self.assertEqual(ask.call_args.kwargs["temperature"],0)

    def test_cli(self):
        class Stub(BaseHTTPRequestHandler):
            calls=0
            def log_message(self,*args):
                pass
            def do_POST(self):
                Stub.calls+=1
                body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                assert len(body["messages"])==1 and body["max_tokens"]==1500
                if Stub.calls==1:
                    self.send_error(503)
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"choices":[{"message":{"content":"unformatted"}}]}')
        with tempfile.TemporaryDirectory() as tmp, HTTPServer(("127.0.0.1",0),Stub) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                out=Path(tmp)
                args=["--out",tmp,"--learner","demo","--night","2026-01-01","--model","stub","--field","holes","--endpoint",f"http://127.0.0.1:{server.server_port}"]
                for consent in ("no","yes"):
                    (out/"consent.json").write_text(json.dumps(dict(learner="demo",asked_at="now",verbatim=consent,answer=consent)))
                    fp.main(args)
                    if consent=="no":
                        self.assertEqual(Stub.calls,0)
                night=json.loads((out/"nightly.jsonl").read_text())
                self.assertEqual((night["errors"],night["format_misses"],night["items"]),(1,19,20))
                # FP1-STRICT-SCORE-2026-12-12: retired self.assertIsNone(night["own_score"])
                # Format misses are answered items.
                self.assertEqual(night["own_score"],0.0)
                with self.assertRaises(FileExistsError):
                    fp.main(args)
                (out/"STOP").touch()
                fp.main(args+["--night","2026-01-02"])
                self.assertEqual(Stub.calls,20)
            finally:
                server.shutdown()


if __name__=="__main__":
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(Practice))
    if not result.wasSuccessful():
        raise SystemExit(1)
    print(f"{result.testsRun}/{result.testsRun} passed")

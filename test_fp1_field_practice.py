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

    def test_keeper(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            (out/"consent.json").write_text(json.dumps(dict(learner="demo",asked_at="now",verbatim="yes",answer="yes")))
            with patch("covenant_model.ask",return_value=("answer: INVALID",{})) as ask:
                fp.main(["--out",tmp,"--learner","demo","--field","fields","--keeper","--night","2026-01-01"])
            night=json.loads((out/"nightly.jsonl").read_text())
            self.assertTrue(night["green"])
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

"""A600 -- a record or a check that could not be read is not a clean one.

  V  a flagged file is settled only on its bytes, or when it is gone from its archive's own folder; every file named counts
  I  the defence: a history that could not be read is not "nothing new" and not healthy
  C  the consent chain: nothing to read is undetermined; a first row still works; a wiped pair is not a new record
  H  the HEAD verifier: exit 2 means undetermined, and a kept commitment shows rows cut off the end
  J  an answer with no verdict in it is a hold; the deferring judge's own selftest runs, whole and offline

What this cannot see: a swapped file under the right name in the archive's own folder that Defender removed before anybody
read it, and a ledger whose end was cut when nobody kept a commitment."""
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import covenant_consent_chain as CC       # noqa: E402
import covenant_grid_guard as GG          # noqa: E402
import covenant_head_commit as HC         # noqa: E402
import covenant_highway as HW             # noqa: E402
import covenant_immune as IM              # noqa: E402
import covenant_provenance as PV          # noqa: E402
import judge_resolve as JR                # noqa: E402
import verify_head_commitment as VH       # noqa: E402

ML = "Trojan:Win32/Wacatac.B!ml"
GOOD = b"the bytes the project published"


class Tmp(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="a600_"))
        self.addCleanup(shutil.rmtree, self.d, True)

    def f(self, name, body=None):
        p = os.path.join(self.d, *name.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if body is not None:
            with open(p, "wb") as fh:
                fh.write(body if isinstance(body, bytes) else body.encode("utf-8"))
        return p


class Provenance(Tmp):
    def setUp(self):
        super().setUp()
        arc = self.f("tree/bin/release.zip", b"")
        with zipfile.ZipFile(arc, "w") as z:
            z.writestr("tool.exe", GOOD)
            z.writestr("other.exe", GOOD + b"2")
        self.root = self.f("tree")
        with open(arc, "rb") as fh:
            sha = hashlib.sha256(fh.read()).hexdigest()
        self.reg = self.f("tree/known.json", json.dumps({"artifacts": [
            {"archive": "bin/release.zip", "sha256": sha, "source": "example.test"}]}))
        self.ours, self.ours2 = self.f("tree/bin/tool.exe"), self.f("tree/bin/other.exe")
        self.foreign = self.f("downloads/tool.exe")
        self.evil = self.f("downloads/evil.dll")

    def judge(self, resources, threat=ML):
        return PV.judge_detection({"threat": threat, "resources": resources}, self.reg, self.root)

    def test_V1_a_missing_file_is_ours_only_in_its_archives_folder(self):
        j = self.judge("file:_" + self.ours)
        self.assertTrue(j["settled"], j)
        self.assertIn("NOT checked", j["says"])
        for p in (self.foreign, self.f("tree/ops/tool.exe"), self.f("tree/bin/sub/tool.exe")):
            j = self.judge("file:_" + p)
            self.assertFalse(j["settled"], j)
            self.assertIn("NEEDS YOU", j["says"])
            self.assertIn("not in the folder", j["says"])
        self.assertEqual(self.judge("file:_" + self.foreign)["provenance"]["verdict"], "foreign")

    def test_V2_a_file_that_can_be_read_is_judged_by_its_bytes_wherever_it_is(self):
        for p in (self.ours, self.foreign):
            self.f(os.path.relpath(p, self.d).replace(os.sep, "/"), GOOD)
            self.assertTrue(self.judge("file:_" + p)["settled"])
            self.f(os.path.relpath(p, self.d).replace(os.sep, "/"), b"swapped")
            self.assertFalse(self.judge("file:_" + p)["settled"])

    def test_V3_there_but_unreadable_is_not_gone(self):
        self.f("tree/bin/tool.exe", b"swapped")
        real = PV._sha256
        with mock.patch.object(PV, "_sha256", lambda p, *a: None if p == self.ours else real(p, *a)):
            j = self.judge("file:_" + self.ours)
        self.assertFalse(j["settled"], j)
        self.assertIn("still there", j["says"])

    def test_V4_every_file_a_detection_names_is_judged(self):
        ours, evil = "file:_" + self.ours, "file:_" + self.evil
        for res in (evil + " | " + ours, ours + " | " + evil, evil + ";" + ours, ours + ";" + evil):
            j = self.judge(res)
            self.assertFalse(j["settled"], res)
            self.assertEqual(j["path"], self.evil, "he is shown the one that is not accounted for")
        self.assertFalse(self.judge("process:_pid:7,ProcessStart:1 | " + ours)["settled"], "what is not a file is not ours")
        self.assertTrue(self.judge(ours + " | file:_" + self.ours2)["settled"])
        self.assertFalse(self.judge(ours + " | file:_" + self.ours2, "Trojan:Win32/Emotet.A")["settled"])
        self.assertFalse(self.judge("")["settled"])

    def test_V6_a_second_archive_can_still_account_for_it(self):
        with open(self.reg, encoding="utf-8") as fh:
            d = json.load(fh)
        shutil.copy(self.f("tree/bin/release.zip"), self.f("tree/new/release.zip"))
        d["artifacts"].append(dict(d["artifacts"][0], archive="new/release.zip"))
        self.f("tree/known.json", json.dumps(d))
        self.assertTrue(self.judge("file:_" + self.f("tree/new/tool.exe"))["settled"])

    def detect(self, rows, io_=None):
        with mock.patch.object(HW, "_defender_detections", lambda hours=24: rows), \
                mock.patch.object(HW, "THREATS", self.f("threats.jsonl")), \
                mock.patch.object(PV, "REGISTRY", self.reg), mock.patch.object(PV, "HERE", self.root), \
                mock.patch.object(HW, "io", io_ or io):
            return HW.detect_defender_threat()

    def test_V5_the_detector_judges_every_row_and_the_whole_list(self):
        ours = {"t": "1", "id": "1", "ok": True, "process": "x", "threat": ML, "resources": "file:_" + self.ours}
        evil = dict(ours, t="2", resources="file:_" + self.evil)
        self.assertEqual(self.detect([ours])["state"], HW.ABSENT)
        many = " | ".join(["file:_" + self.ours] * (400 // len(self.ours) + 1))
        d = self.detect([dict(ours, resources=many)])
        self.assertEqual(d["state"], HW.ABSENT, d)
        d = self.detect([dict(ours, resources=many + " | file:_" + self.evil + " | file:_" + self.ours)])
        self.assertEqual(d["state"], HW.PRESENT, "a file past the 400 characters the ledger keeps")
        self.assertLessEqual(len(d["measured"]["newest"]["resources"]), 400)

        class Full:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def write(self, _s):
                raise OSError(28, "no space left")
        full = types.SimpleNamespace(open=lambda p, mode="r", **k: Full() if mode == "a" else open(p, mode, **k))
        d = self.detect([ours, evil], full)
        self.assertEqual((d["state"], d["measured"].get("needs_you")), (HW.PRESENT, 1), "the ledger could not be written")


class Immune(Tmp):
    def vet(self, before, after):
        said = iter([before, after])
        with mock.patch.object(IM, "findings", lambda hours=24: next(said)), \
                mock.patch.object(IM, "scan", lambda p, **k: (True, "scanned on demand")):
            return IM.vet(self.f("thing.bin", b"x"), ledger_path=self.f("immune.jsonl"))

    def test_I1_an_unread_history_is_not_nothing_new(self):
        ok, bad = {"ok": True, "needs_you": []}, {"ok": False, "says": "could not be read"}
        for pair in ((bad, bad), (ok, bad), (bad, ok)):
            r = self.vet(*pair)
            self.assertFalse(r["trust"], pair)
            self.assertIn("could not be read", r["why"])
        self.assertTrue(self.vet(ok, ok)["trust"])
        self.assertFalse(self.vet(ok, {"ok": True, "needs_you": [{"path": "x"}]})["trust"])

    def test_I2_state_is_not_healthy_over_an_unread_history(self):
        def state(f):
            with mock.patch.object(IM, "posture", lambda *a: {"ok": True, "realtime": True, "says": "on"}), \
                    mock.patch.object(IM, "findings", lambda hours=24: f), \
                    mock.patch.object(IM, "tree_integrity", lambda: {"ok": True, "clean": True, "says": "clean"}):
                return IM.state()
        s = state({"ok": False, "says": "the detection history could not be read"})
        self.assertFalse(s["healthy"])
        self.assertIn("could not be read", s["says"])
        self.assertTrue(state({"ok": True, "total": 0, "settled": [], "needs_you": []})["healthy"])


class Chain(Tmp):
    ROW = {"by": "tetsu", "kind": "k", "answer": "No, I don't want this"}

    def setUp(self):
        super().setUp()
        self.led, self.chn = self.f("c.jsonl"), self.f("c.chain.jsonl")

    def test_C1_nothing_to_read_is_undetermined(self):
        for body in (None, b"", b"\n"):
            if body is not None:
                self.f("c.jsonl", body), self.f("c.chain.jsonl", body)
            ok, found = CC.verify(self.led, self.chn)
            self.assertFalse(ok)
            self.assertTrue(len(found) == 1 and found[0].startswith("UNDETERMINED"), found)

    def test_C2_the_exit_codes(self):
        shutil.copy(os.path.join(HERE, "covenant_consent_chain.py"), self.d)

        def run():
            p = subprocess.run([sys.executable, "-B", self.f("covenant_consent_chain.py"), "verify"],
                               capture_output=True, text=True, encoding="utf-8", timeout=60)
            return p.returncode, p.stdout
        code, said = run()
        self.assertEqual(code, 2, said)
        self.assertNotIn("PASS", said)
        CC.append_consent(self.ROW, self.f("ops/tetsu_consent.jsonl"), self.f("ops/tetsu_consent.chain.jsonl"))
        self.assertEqual(run()[0], 0)
        os.remove(self.f("ops/tetsu_consent.chain.jsonl"))
        self.assertEqual(run()[0], 1, "one missing file is a finding, as it was")

    def test_C3_a_first_row_works_and_a_damaged_pair_is_not_a_new_one(self):
        CC.append_consent(self.ROW, self.led, self.chn)
        CC.append_consent(self.ROW, self.led, self.chn)
        self.assertEqual(CC.verify(self.led, self.chn), (True, []))
        self.assertEqual(len(CC.read_ledger_lines(self.led)), 2)
        self.f("c.jsonl", b"\n\n"), self.f("c.chain.jsonl", b"\n")
        with self.assertRaises(RuntimeError):
            CC.append_consent(self.ROW, self.led, self.chn)

    def test_C4_the_detector_says_unknown_for_an_emptied_pair(self):
        self.f("c.jsonl", b""), self.f("c.chain.jsonl", b"")
        d = HW.detect_consent_chain_broken(ledger=self.led, chain=self.chn)
        self.assertEqual(d["state"], HW.UNKNOWN, d)
        CC.append_consent(self.ROW, self.led, self.chn)
        self.assertEqual(HW.detect_consent_chain_broken(ledger=self.led, chain=self.chn)["state"], HW.ABSENT)
        self.f("c.jsonl", b"")
        self.assertEqual(HW.detect_consent_chain_broken(ledger=self.led, chain=self.chn)["state"], HW.PRESENT)

    def test_C5_the_grid_guards_own_verify(self):
        def go(cmd):
            out = io.StringIO()
            with mock.patch.object(GG, "LEDGER", self.led), mock.patch.object(GG, "CHAIN", self.chn), \
                    contextlib.redirect_stdout(out):
                return GG.main([cmd]), out.getvalue()
        code, said = go("verify")
        self.assertEqual((code, said.split()[0]), (2, "UNDETERMINED"))
        self.assertIn("nothing recorded yet", go("status")[1])
        CC.append_consent(self.ROW, self.led, self.chn)
        self.assertEqual(go("verify")[0], 0)
        self.assertIn("chain intact: True", go("status")[1])


class Head(Tmp):
    def setUp(self):
        super().setUp()
        self.key, self.pub, self.led = self.f("k/k.key"), self.f("k/pub.pem"), self.f("k/hc.jsonl")
        self.repo = self.f("repo")
        self.f("repo/MANIFEST.sha256", "aa  x.py\n"), self.f("repo/genesis.json", '{"hash": "0000beef"}')

    def git(self, *a):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "-C", self.repo, "-c", "commit.gpgsign=false", *a], check=True, capture_output=True, env=env)

    def commit_rows(self, n):
        return [HC.make_commitment(repo=self.repo, key_path=self.key, pubkey_path=self.pub, ledger=self.led,
                                   now=1700000000 + i)[0] for i in range(n)]

    def run_(self, *a):
        code, lines = VH.run(self.led, self.pub, self.repo, *a)
        return code, " ".join(lines)

    def test_H1_an_undetermined_binding_exits_2(self):
        self.commit_rows(1)
        code, said = self.run_()
        self.assertEqual(code, 2, said)
        self.assertNotIn("OVERALL: PASS", said)
        d = HW.detect_head_commitment_broken(ledger=self.led, pub=self.pub, repo=self.repo)
        self.assertEqual((d["state"], d["measured"]["verdict"]), (HW.ABSENT, "UNDETERMINED"), "not a tamper, and not a PASS")

    def test_H2_a_kept_commitment_shows_a_cut_ledger(self):
        self.git("init", "-q"), self.git("add", "-A"), self.git("commit", "-q", "-m", "c1")
        rows = self.commit_rows(3)
        held = [self.f("held%d.json" % i, json.dumps(r, indent=2, sort_keys=True)) for i, r in enumerate(rows)]
        self.assertEqual(self.run_()[0], 0)
        for h in held:
            self.assertEqual(self.run_(h)[0], 0)
        self.assertEqual(self.run_(self.f("none.json"))[0], 2, "a kept copy that cannot be read is not a pass")
        self.assertEqual(self.run_(self.f("bad.json", '{"payload": {}}'))[0], 2)
        with open(self.led, encoding="utf-8") as fh:
            lines = fh.readlines()
        self.f("k/hc.jsonl", "".join(lines[:2]))
        self.assertEqual(self.run_()[0], 0, "a ledger cut at its end is still whole; only a kept copy shows it")
        code, said = self.run_(held[2])
        self.assertEqual(code, 1)
        self.assertIn("cut off its end", said)
        self.assertEqual(self.run_(held[1])[0], 0)
        self.f("k/hc.jsonl", "")
        os.remove(self.led)
        self.commit_rows(3)                                        # rewritten whole with the same key
        self.assertEqual(self.run_()[0], 0)
        self.assertEqual(self.run_(self.f("held9.json", json.dumps(dict(rows[1], signature="AA=="))))[0], 1)
        p = subprocess.run([sys.executable, "-B", os.path.join(HERE, "verify_head_commitment.py"), "--ledger", self.led,
                            "--pubkey", self.pub, "--repo", self.repo, "--held", self.f("none.json")],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)


class Judges(Tmp):
    def test_J1_only_true_or_false_is_a_verdict(self):
        S = types.SimpleNamespace
        for r in (object(), {}, {"violates": True}, {"violates": False}, S(), S(violates=None), S(violates="false"), S(violates=0)):
            self.assertEqual(JR.as_verdict(r), JR.HOLD, r)
            self.assertEqual(JR.resolve(r, S(violates=False))[0], JR.HOLD, "an answer nobody gave does not clear")
        self.assertEqual(JR.as_verdict(S(violates=True)), JR.VIOLATES)
        self.assertEqual(JR.as_verdict(S(violates=False)), JR.CLEAN)
        self.assertEqual(JR.as_verdict(S(violates=True, not_understood=True)), JR.HOLD)

    def test_J2_the_deferring_judges_selftest_is_whole_and_offline(self):
        code = ("import socket, sys\nn = []\ndef no(*a, **k):\n    n.append(a)\n    raise OSError('no network in this test')\n"
                "socket.socket.connect = socket.socket.connect_ex = socket.create_connection = socket.getaddrinfo = no\n"
                "sys.path.insert(0, %r)\nimport covenant_judge_defer as D\nrc = D._selftest()\n"
                "print('network attempts: %%d' %% len(n))\nsys.exit(rc)\n" % HERE)
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8", timeout=100, cwd=HERE, env=env)
        self.assertEqual(p.returncode, 0, "\n".join(x for x in p.stdout.splitlines() if x.startswith("FAIL")) + p.stderr[-400:])
        self.assertIn("network attempts: 0", p.stdout)
        self.assertNotIn("FAIL", p.stdout)


if __name__ == "__main__":
    prog = unittest.main(verbosity=2, exit=False)
    n, bad = prog.result.testsRun, len(prog.result.failures) + len(prog.result.errors)
    print("A600: %d/%d passed" % (n - bad, n))        # the sweep reads this line; without it a run counts as no result
    sys.exit(1 if bad or not n else 0)

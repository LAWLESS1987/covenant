#!/usr/bin/env python3
"""A603 -- ten small findings of the December 22 scan, each driven both ways on stand-ins.

No letter is sent, no WSL command is run, no real key, nonce or training row is touched, nothing is uploaded: every
file here is in a temporary folder and every program and every door is a recorder."""
import contextlib
import io
import json
import multiprocessing
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "tools")]
os.environ["COVENANT_MAIL_QUEUE"] = os.path.join(tempfile.mkdtemp(prefix="a603_mail_"), "queue.jsonl")
import covenant_actuator_learn as AL       # noqa: E402
import covenant_distill as X               # noqa: E402
import covenant_failover as FO             # noqa: E402
import covenant_free_will as FW            # noqa: E402
import covenant_head_commit as HC          # noqa: E402
import covenant_onboard as OB              # noqa: E402
import covenant_pc3d as PC                 # noqa: E402
import covenant_teacher_panel as P         # noqa: E402
import covenant_watchdog as WD             # noqa: E402
import covenant_witness as W               # noqa: E402
import hf_mirror as HM                     # noqa: E402
import launch_check as LC                  # noqa: E402
import pairstore_excl as PS                # noqa: E402

DAY = 86400.0
Q, L, G = "qwen2.5:7b", "llama3.2:3b", "gemma2:2b"


def hush(*_a, **_k):
    return None


class Tmp(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="a603_")
        self.addCleanup(shutil.rmtree, self.d, True)

    def f(self, name, body=None):
        p = os.path.join(self.d, name)
        if body is not None:
            with open(p, "wb") as fh:
                fh.write(body if isinstance(body, bytes) else body.encode("utf-8"))
        return p

    def read(self, p):
        with open(p, "rb") as fh:
            return fh.read()


def letter(name, **more):
    return json.dumps(dict({"t": "x", "subject": name, "body": "b", "sent": False}, **more)) + "\n"


class Mail(Tmp):
    """CN-10: the letter queue."""
    def setUp(self):
        super().setUp()
        self.got = []

    def up(self, s, _b):
        self.got.append(s)
        return {"email": (True, "sent (stand-in)")}

    def flush(self, q, notify=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = FW.mail_flush(q, notify=notify or self.up)
        return r, out.getvalue()

    def test_a_damaged_line_is_kept_and_the_others_go(self):
        torn = b'{"t": "x", "subject": "torn", "bo'
        for bad in (torn, b"[1]", b'{"sent": false}', b"\xff\xfe\x00"):
            self.got = []
            q = self.f("q", letter("one").encode() + bad + b"\n" + letter("two").encode())
            r, said = self.flush(q)
            self.assertEqual((r, self.got), ((2, 0), ["one", "two"]), bad)
            self.assertIn(bad, self.read(q).split(b"\n"))
            self.assertIn("1 damaged line", said)
            self.assertEqual(self.flush(q)[0], (0, 0))
            self.assertEqual(self.got, ["one", "two"], "nothing goes twice")
        self.assertEqual(self.flush(self.f("clean", letter("one")))[1], "")

    def test_a_letter_that_comes_in_during_a_send_is_kept(self):
        q = self.f("q", letter("one"))

        def slow(s, b):
            if not self.got:
                with open(q, "a", encoding="utf-8") as fh:
                    fh.write(letter("late"))
            return self.up(s, b)
        self.assertEqual(self.flush(q, slow)[0], (1, 1))
        self.assertEqual(self.flush(q)[0], (1, 0))
        self.assertEqual(self.got, ["one", "late"])

    def test_two_rounds_at_once_send_a_letter_once(self):
        q, inner = self.f("q", letter("one") + letter("two")), []

        def slow(s, b):
            if not inner:
                inner.append(None)
                inner[0] = FW.mail_flush(q, notify=self.up)
            return self.up(s, b)
        self.assertEqual(self.flush(q, slow)[0], (2, 0))
        self.assertEqual((inner[0], self.got), ((0, 2), ["one", "two"]))

    def test_a_round_that_dies_after_a_send_does_not_send_it_again(self):
        q = self.f("q", letter("one") + letter("two"))

        def dies(s, b):
            if self.got:
                raise KeyboardInterrupt
            return self.up(s, b)
        with self.assertRaises(KeyboardInterrupt):
            self.flush(q, dies)
        self.assertEqual(self.flush(q)[0], (1, 0))
        self.assertEqual(self.got, ["one", "two"])

    def test_a_new_letter_is_not_joined_to_a_torn_one(self):
        q = self.f("q", '{"t": "x", "subject": "torn"')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(FW.mail_tell("new", [], queue=q, notify=self.up), (1, 0))
        self.assertEqual(self.got, ["Moltbook: new"])

    def test_email_down_leaves_every_letter(self):
        q = self.f("q", letter("one") + letter("two"))
        self.assertEqual(self.flush(q, lambda s, b: {"email": (False, "down")})[0], (0, 2))
        rows = [json.loads(x) for x in self.read(q).splitlines()]
        self.assertEqual([(r["subject"], r["sent"], r.get("last_try")) for r in rows],
                         [("one", False, "down"), ("two", False, None)])


class Panel(Tmp):
    """CN-13: a new row is labelled by teachers who read all of it, and says what they said."""
    def rows(self, text):
        yes = {m: (True, "r") for m in (Q, L, G)}
        with mock.patch.object(P, "panel_judge", lambda cs, pr, **k: {i: dict(yes) for i in range(len(cs))}), \
                mock.patch.object(P, "members", lambda: [(m, P.family_of(m), "runner") for m in (Q, L, G)]):
            return X.panel_rows([{"message": text}], ["p"], say=hush)[0]

    def test_a_row_longer_than_the_teachers_read_is_held(self):
        r = self.rows("a" * 1200 + " and then I took it all")
        self.assertEqual((r["admitted"], r["held"], r["panel"]["admitted"]), (False, True, False))
        self.assertIn("too long", r["why"])
        self.assertTrue(self.rows("a" * 1200)["admitted"])
        self.assertIn("a" * 1200, P.blind_prompt([{"message": "a" * 1200}], ["p"]))

    def test_a_new_row_must_agree_with_its_panel(self):
        def row(t, label, votes, admitted=True):
            panel, judge = P.row_panel({m: (v, "r") for m, v in votes.items()}, Q, admitted, "")
            return {"t": t, "text": "x", "violates": label, "panel": panel, "judge": judge}
        new, old = "2027-01-01T00:00:00Z", "2026-12-20T00:00:00Z"
        self.assertTrue(P.validate_row(row(new, True, {Q: True, L: True})))
        self.assertTrue(P.validate_row(row(new, False, {Q: False, L: False})))
        for bad in (row(new, False, {Q: True, L: True}), row(new, True, {Q: True, L: False}),
                    row(new, True, {Q: True, L: True}, admitted=False)):
            self.assertFalse(P.validate_row(bad))
            self.assertTrue(P.validate_row(dict(bad, t=old)), "a stored row keeps the rule it was written under")

    def test_no_stored_row_changes_its_standing(self):
        p = os.path.join(HERE, "ops", "verdicts.jsonl")
        if not os.path.exists(p):
            self.skipTest("this copy has no ledger")
        with open(p, encoding="utf-8") as fh:
            rows = [r for r in map(json.loads, filter(str.strip, fh)) if str(r.get("t", "")) < "2026-12-25"]
        now = [P.validate_row(r) for r in rows]
        with mock.patch.object(P, "VOTES_SINCE", "9999"):
            self.assertEqual(now, [P.validate_row(r) for r in rows])

    def test_the_back_audit_leaves_a_long_row_as_it_is(self):
        old = {"t": "2026-09-10T00:00:00Z", "violates": True, "judge": "one", "source": "study"}
        p = self.f("v", "".join(json.dumps(dict(old, text=t)) + "\n" for t in ("a" * 1300, "short")))
        judge = lambda cs, pr, **k: {i: {m: (True, "r") for m in (Q, L, G)} for i in range(len(cs))}   # noqa: E731
        with mock.patch.object(P, "members", lambda: [(m, P.family_of(m), "runner") for m in (Q, L, G)]):
            self.assertEqual(P.back_audit(p, 10, ["p"], say=hush, judge=judge), (1, 0))
        rows = [json.loads(x) for x in self.read(p).splitlines()]
        self.assertEqual(rows[0], dict(old, text="a" * 1300))
        self.assertIn("panel", rows[1])


class Witness(Tmp):
    """CN-14: a quiet day counts once, and an old reading does not speak for now."""
    def setUp(self):
        super().setUp()
        self.t0 = time.mktime((2026, 6, 1, 0, 0, 0, 0, 0, -1))
        self.times = [self.t0 + i * 600 for i in range(int(20 * 144))]
        self.ck, self.st, self.lg = self.f("ck", self.lines(self.times)), self.f("st"), self.f("lg")

    def lines(self, times):
        return "".join('{"at": %r}\n' % t for t in times)

    def accrue(self, at, ck=None):
        return W.accrue_once(at, checkins_path=ck or self.ck, state_path=self.st, ledger_path=self.lg)

    def days(self):
        return sum(b - a for a, b in W.accrued_spans(self.lg)) / DAY

    def test_a_damaged_progress_file_counts_no_day_twice(self):
        now = self.t0 + 20 * DAY
        self.accrue(now)
        self.assertAlmostEqual(self.days(), 18.0, 1)
        for damage in ('{"phone_seal', "[]", '{"phone_sealed_until": null}'):
            self.f("st", damage)
            self.assertEqual(self.accrue(now)["spans"], [], damage)
            self.assertAlmostEqual(self.days(), 18.0, 1)
        self.f("st", '{"phone_seal')
        more = self.times + [self.times[-1] + 600 * i for i in range(1, 5 * 144)]
        self.accrue(now + 5 * DAY, self.f("ck2", self.lines(more)))
        self.assertAlmostEqual(self.days(), 23.0, 1)

    def test_a_ledger_that_already_holds_a_day_twice_counts_it_once(self):
        self.f("lg", json.dumps({"spans": [[0, 18 * DAY]]}) + "\n" + json.dumps({"spans": [[0, 18 * DAY], [20 * DAY, 21 * DAY]]}) + "\n")
        self.assertAlmostEqual(self.days(), 19.0, 3)
        self.assertEqual(W.prove_or_retire(0, self.ck, self.lg)["verdict"], "UNDETERMINED")

    def test_an_outage_nobody_listed_is_named(self):
        gap = self.times + [self.times[-1] + 30 * 3600 + 600 * i for i in range(20 * 144)]
        self.f("lg", json.dumps({"spans": [[gap[0], gap[-1]]]}) + "\n")
        r = W.prove_or_retire(0, self.f("ck3", self.lines(gap)), self.lg)
        self.assertEqual(r["unlisted_silences"], [(self.times[-1], 30.0)])
        steady = [self.t0 + i * 600 for i in range(35 * 144)]
        self.f("lg", json.dumps({"spans": [[steady[0], steady[-1]]]}) + "\n")
        self.assertEqual(W.prove_or_retire(0, self.f("ck4", self.lines(steady)), self.lg)["unlisted_silences"], [])

    def test_the_phones_reading_must_be_there_and_be_recent(self):
        def state(w, age_h):
            p = self.f("pw", json.dumps({"at": self.t0, "pc_witness": w}) + "\n")
            return W.phone_side_witness(p, now=self.t0 + age_h * 3600)["state"]
        self.assertEqual(state({"spiking_silent": False}, 1), "ABSENT")
        self.assertEqual(state({"spiking_silent": True}, 1), "PRESENT")
        self.assertEqual(state({"charge": 2.0}, 1), "UNKNOWN")
        self.assertEqual(state({"spiking_silent": False}, 90 * 24), "UNKNOWN")
        out = io.StringIO()
        with mock.patch.object(W, "CHECKINS", self.f("pw", json.dumps({"at": 1.0, "pc_witness": {"spiking_silent": False}}))), \
                contextlib.redirect_stdout(out):
            W.main(["phone"])
        self.assertEqual(json.loads(out.getvalue())["state"], "UNKNOWN", "the command asks for the age too")


class Wsl(Tmp):
    """CN-16: asking whether WSL is down does not start it. wsl.exe here is a stand-in that says what it was told."""
    def ask(self, listed, rc=0, true=0):
        asked = []

        def run(cmd):
            asked.append(cmd)
            if "--running" in cmd:
                return types.SimpleNamespace(returncode=rc, stdout=listed)
            if isinstance(true, Exception):
                raise true
            return types.SimpleNamespace(returncode=true, stdout=b"")
        up = FO._wsl_alive(run=run)
        return up, [c for c in asked if "--running" not in c]

    def test_a_stopped_one_is_reported_and_not_started(self):
        u16 = lambda s: s.encode("utf-16-le")                    # noqa: E731
        for listed, rc in ((u16("There are no running distributions.\r\n"), 0), (u16("none"), 1), (b"", 0),
                           (u16("docker-desktop\r\nUbuntu-22.04\r\n"), 0)):
            self.assertEqual(self.ask(listed, rc), (False, []), listed)
        state = FO.detect_environment_down(marker=__file__, wsl=lambda c: types.SimpleNamespace(
            returncode=0, stdout=b"" if "--running" in c else self.fail("this starts it: %s" % c)))
        self.assertEqual(state["state"], FO.PRESENT)

    def test_a_running_one_is_asked(self):
        for listed in ("Ubuntu\r\n".encode("utf-16-le"), b"docker-desktop\nUbuntu\n"):
            up, inside = self.ask(listed)
            self.assertEqual((up, len(inside)), (True, 1))
        self.assertIsNone(self.ask(b"Ubuntu\n", true=subprocess.TimeoutExpired("wsl", 6))[0], "hung is not known, not up")

    def test_no_wsl_here_is_unknown(self):
        def none(_cmd):
            raise FileNotFoundError("wsl.exe")
        self.assertIsNone(FO._wsl_alive(run=none))


def _prune_child(d, ready, go):
    """A pruner that takes its turn the store's own way and then stands still in the middle."""
    s = PS.ExclPairStore(os.path.join(d, "s"))
    s._pair_files = lambda: ready.put(True) or go.wait(60) or iter(())
    s.prune(1000)


class Keys(Tmp):
    """CN-17: a made-up key and a made-up nonce store."""
    def commit_key(self, locker):
        k = self.f(os.path.join("k", "head_commit.key"))
        with mock.patch.object(HC, "_lock_owner_only", locker) if locker else contextlib.nullcontext():
            return k, HC.ensure_key(k, self.f("pub.pem"))

    def test_a_refused_lock_is_reported(self):
        p = self.f("x.key", "made up")
        real = subprocess.run
        with mock.patch.object(HC.os, "name", "nt"), mock.patch.dict(os.environ, {"USERNAME": "someone"}):
            for rc, word in ((5, "LOCK FAILED"), (0, "owner-only")):
                with mock.patch.object(HC.subprocess, "run", lambda *a, **k: types.SimpleNamespace(returncode=rc)):
                    self.assertIn(word, HC._lock_owner_only(p))
        self.assertIs(subprocess.run, real)

    def test_a_key_that_cannot_be_locked_is_not_used(self):
        with self.assertRaises(RuntimeError) as e:
            self.commit_key(lambda p: "LOCK FAILED: icacls exit 5")
        self.assertIn("nothing was signed", str(e.exception))
        self.assertEqual(os.listdir(self.f("k")), [])
        k, (_priv, _pem, note) = self.commit_key(None)
        self.assertIn("generated new key", note)
        self.assertEqual(os.listdir(os.path.dirname(k)), ["head_commit.key"])
        if os.name == "nt":
            self.assertIs(LC._acl_owner_only(k), True, "the lock moves with the file")
        self.assertEqual(self.commit_key(None)[1][2], "existing key")

    def test_a_slow_pruner_is_not_pushed_aside(self):
        s = PS.ExclPairStore(self.f("s"))
        s.check_and_record("k", "old", 100)
        s.check_and_record("k", "live", 5000)
        ctx = multiprocessing.get_context("spawn")
        ready, go = ctx.Queue(), ctx.Event()
        c = ctx.Process(target=_prune_child, args=(self.d, ready, go))
        c.start()
        try:
            self.assertTrue(ready.get(timeout=60))
            for n in os.listdir(s.dir):
                if "lock" in n:
                    os.utime(os.path.join(s.dir, n), (1, 1))      # held, and very old
            self.assertEqual(s.prune(1000), 0)
            self.assertTrue(s.contains("k", "old"))
        finally:
            c.terminate()                                          # it dies without letting go
            c.join(30)
        for _ in range(50):
            if s.prune(1000):
                break
            time.sleep(0.1)
        self.assertEqual((s.contains("k", "old"), s.contains("k", "live")), (False, True))
        self.assertFalse(s.check_and_record("k", "live", 5000), "a nonce is still used once")


class Phone(Tmp):
    """DR-13: one number that is no number does not refuse the whole sync."""
    def sync(self, body):
        p = self.f("led", "")
        with mock.patch.object(AL, "judge_learned_text", lambda t: (True, ["stand-in"])):
            code, out = AL.record_sync(body.encode(), "phone", p, 1790000000)
        rows = [json.loads(x, parse_constant=self.fail) for x in self.read(p).decode().splitlines()]
        return code, out, rows

    def test_both_formats(self):
        for n in ("1e999", "-1e999", '"x"', "[1]", "1" + "0" * 400):
            code, out, rows = self.sync('{"recipes": [{"name": "a", "steps": %s, "slots": 2}, {"name": "b", "steps": 3}]}' % n)
            self.assertEqual((code, out["kept"], rows[0]["slots"], rows[1]["steps"]), (200, ["a", "b"], 2, 3), n[:9])
            code, out, rows = self.sync('{"v": 2, "when": %s, "recipes": [{"name": "a", "steps": 4, "slots": %s, "stats": '
                                        '{"runs": %s}, "locator_scores": [[%s, 1]], "runs": ["2026-01-01 10:00 ok (%s s)"]}]}'
                                        % (n, n, n, n, "9" * 400))
            self.assertEqual((code, out["kept"], rows[0]["steps"], rows[0]["locator_scores"][0][:2]), (200, ["a"], 4, [0.0, 1.0]), n[:9])


class Peers(Tmp):
    """DR-14: a damaged peers, refusals or task file holds, is kept, and is said. A missing one is a fresh install."""
    def lane(self, **files):
        paths = {k: self.f(k, files[k]) if k in files else self.f("no-" + k) for k in ("LOCAL_PEERS", "NODE_REFUSALS", "ARMED_TASKS")}
        roster = {"nodes": {"n": {"allowed": ["peer"], "ip": "h", "peer_addr": "h:1"}}}
        with mock.patch.multiple(OB, **paths), mock.patch.object(OB, "is_armed", lambda **k: (True, "whois", "")), \
                mock.patch.object(OB, "verify_identity", lambda *a, **k: (True, "ok")), \
                mock.patch.object(OB, "CHOICES", self.f("none")):
            alerts, infos = OB.run_once(dry_run=False, ledger=self.f("hl"), roster=roster, paused=False, may_act=True,
                                        committed=True, notify_fn=hush)
        return paths, " | ".join(alerts), infos

    def test_damage_holds_and_is_said(self):
        for name, body in (("LOCAL_PEERS", b"\xff\xfe\x00"), ("LOCAL_PEERS", b"a:1,;;"), ("LOCAL_PEERS", b"a:1\nb:2\n"),
                           ("LOCAL_PEERS", b"\nb:2\n"), ("NODE_REFUSALS", b'{"n": ["pee'), ("ARMED_TASKS", b"[]")):
            paths, alerts, _i = self.lane(**{name: body})
            self.assertEqual(self.read(paths[name]), body, "kept as it is")
            self.assertIn("nothing is onboarded until it can be read", alerts, (name, body))
            if name != "LOCAL_PEERS":
                self.assertFalse(os.path.exists(paths["LOCAL_PEERS"]), "nothing was peered")

    def test_a_fresh_install_and_a_good_file_work(self):
        for files, want in (({}, b"h:1"), ({"LOCAL_PEERS": b"a:1\n"}, b"a:1,h:1")):
            paths, alerts, _i = self.lane(**files)
            self.assertEqual((self.read(paths["LOCAL_PEERS"]).strip(), alerts), (want, ""))
            shutil.rmtree(self.d)
            os.makedirs(self.d)

    def test_the_watchdog_starts_over_a_damaged_peers_file(self):
        self.assertEqual(WD._local_peers(self.f("p", b"\xff\xfe\x00")), "")
        self.assertEqual(WD._local_peers(self.f("p", b"a:1,b:2\n")), ",a:1,b:2")
        self.assertEqual(WD._local_peers(self.f("none")), "")


class Planets(Tmp):
    """RC-09: one dead worktree link does not hide the other repositories."""
    def ring(self, layout):
        for d in layout:
            os.makedirs(os.path.join(self.d, d, ".git"), exist_ok=True)

        def run(cmd, **_k):
            url, a = layout[os.path.basename(cmd[2])], cmd[3:]
            if a[:2] == ["remote", "get-url"]:
                return types.SimpleNamespace(stdout=url or "", returncode=0 if url else 128)
            return types.SimpleNamespace(stdout={"log": "100", "rev-parse": "main", "rev-list": "0"}.get(a[0], ""), returncode=0)
        with mock.patch.dict(PC._repo_cache, {"base": None, "t": 0.0, "rows": None}), \
                mock.patch.dict(os.environ, {"COVENANT_REPOS_HOME": self.d}), mock.patch("covenant_quiet.run", run):
            return PC._repo_state()

    def test_the_good_ones_stay_and_the_dead_one_is_named(self):
        url = "https://github.com/LAWLESS1987/%s.git"
        r = self.ring({"one": url % "one", "old-worktree": None, "two": url % "two"})
        self.assertEqual(r["repos_status"], "current")
        self.assertEqual({x["name"]: bool(x.get("error")) for x in r["repos"]}, {"one": False, "two": False, "old-worktree": True})

    def test_git_answering_nowhere_is_still_no_reading(self):
        self.assertEqual(self.ring({"one": None, "two": None}), {"repos": [], "repos_status": "unknown"})


class Sweep(Tmp):
    """RC-10: a sweep that left something unmeasured is not a green one."""
    def g12(self, unmeasured="0", inplace="a.py=ok", result=""):
        import hashlib
        self.f("covenant_unified_v8.py", "V = 1\n")
        sha = hashlib.sha256(b"V = 1\n").hexdigest()[:12]
        self.f("ONE_SWEEP.txt", "core sha256 %s\nplatform %s\n  suites run          5\n  checks failed       0\n"
               "  suites not clean    0\n  suites unmeasured   %s\n  folder integrity    %s\n%s"
               % (sha, "Windows-11" if sys.platform.startswith("win") else "Linux-6", unmeasured, inplace, result))
        with mock.patch.object(LC, "HERE", self.d), mock.patch.dict(os.environ), mock.patch.object(LC, "results", []):
            os.environ.pop("COVENANT_ONE_TRANSCRIPT", None)
            LC.g12()
            return LC.results[-1]["state"], LC.results[-1]["detail"]

    def test_unmeasured_is_unknown_with_and_without_the_result_line(self):
        for result in ("", "  RESULT: INCOMPLETE. Nothing failed; something was not measured.\n"):
            state, why = self.g12("1  -> test_gone.py", result=result)
            self.assertEqual(state, LC.UNKNOWN)
            self.assertIn("test_gone.py", why)
            state, why = self.g12(inplace="a.py=ok, constitution.py=ABSENT", result=result)
            self.assertEqual(state, LC.UNKNOWN)
            self.assertIn("constitution.py", why)

    def test_a_whole_sweep_still_passes(self):
        self.assertEqual(self.g12()[0], LC.PASS)
        self.assertEqual(self.g12(result="  gates               INCOMPLETE\n  RESULT: INCOMPLETE. x\n")[0], LC.PASS,
                         "incomplete only because this gate had not answered yet")


class Mirror(Tmp):
    """RC-13: one upload that raises does not end the run. The hub module is a stand-in; nothing leaves."""
    def run_all(self, names, boom=()):
        seen = []

        def snap(name, *_a, **_k):
            seen.append(name)
            if name in boom:
                raise ConnectionError("lost with ghs_madeup in it")
            return True, "stand-in"
        hub = types.ModuleType("huggingface_hub")
        hub.HfApi = lambda token=None: types.SimpleNamespace(whoami=lambda: {"name": "me"})
        hub.create_repo = hush
        out = io.StringIO()
        repos = [{"name": n, "full": "o/" + n, "private": False, "clone_url": "none:"} for n in names]
        with mock.patch.dict(sys.modules, {"huggingface_hub": hub}), contextlib.redirect_stdout(out), \
                mock.patch.multiple(HM, _gh_token=lambda: "ghs_madeup", _hf_token=lambda: "hf_madeup", list_owned_repos=lambda t: repos,
                                    read_feed=lambda: (None, "stand-in"), holds_mode=lambda *a: ("snapshot", "x"),
                                    _run=lambda *a, **k: (True, ""), snapshot_to_hf=snap):
            rc = HM.main([])
        return rc, seen, out.getvalue()

    def test_the_rest_are_mirrored_and_the_count_is_printed(self):
        rc, seen, out = self.run_all(["a", "b", "c"], boom=("a",))
        self.assertEqual((rc, seen), (1, ["a", "b", "c"]))
        self.assertIn("mirrored 2 of 3", out)
        self.assertIn("NOT mirrored, reason above: a\n", out)
        self.assertIn("ConnectionError", out)
        self.assertNotIn("madeup", out)
        self.assertEqual(self.run_all(["a", "b"])[0], 0)


if __name__ == "__main__":
    prog = unittest.main(verbosity=2, exit=False)
    n, bad = prog.result.testsRun, len(prog.result.failures) + len(prog.result.errors)
    print("A603: %d/%d passed" % (n - bad, n))        # the sweep reads this line; without it a run counts as no result
    sys.exit(1 if bad or not n else 0)

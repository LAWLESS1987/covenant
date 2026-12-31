"""CA2 -- a held update runs nothing of its own, comes with a reading order, and what lands is compared by content.

A618 (2026-12-25). Lawrence: "Build them", to three offers about tools/covenant_adopt.py --
  "An update that has to wait for a person is stopped before any of its own programs run."
  "A held update comes with a list of what to read first."
  "After an update, what was installed is compared with what was tested."
-- and to "The clean-up after an update check leaves other chats' working copies alone."

Each is driven both ways on throwaway repositories (the origin / sender / node trio of CA1). The programs an update
brings here leave a mark OUTSIDE every tree when they run, so "it did not run" is seen, not read out of the source, and
a control run of the same programs in an update that nothing holds shows that the marks do appear. No network, no node,
nothing of this checkout's own refs or ledger."""
import concurrent.futures
import contextlib
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))
import covenant_adopt as A  # noqa: E402
import held_sort as H  # noqa: E402
import test_ca1_covenant_adopt as CA1  # noqa: E402
from test_ca1_covenant_adopt import EVIL, GATE_FILE, _g  # noqa: E402

REBUILDERS = ("tools/lookback_index.py", "tools/corrections_index.py", "verify_bundle.py")
RUNNER = "print('%s')\n" % A.CHECK_DONE


def _write(root, files):
    for name, text in files.items():
        p = os.path.join(root, *name.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(text if isinstance(text, bytes) else text.encode("utf-8"))


class Trio(CA1._Trio):
    """CA1's trio, with files in folders, and a base that holds the generated files and quiet rebuild programs."""
    BASE = {"covenant_one.py": RUNNER, "MANIFEST.sha256": "m\n", "docs/LOOKBACK_INDEX.md": "l\n",
            "docs/CORRECTIONS.md": "c\n", **{p: "pass\n" for p in REBUILDERS}}

    _made = {}

    def build(self):
        """CA1's three repositories with that base: made once for a class and copied for each test, because making them
        took half of a test's time."""
        mine = self.tmp
        if type(self) not in Trio._made:
            self.tmp = made = tempfile.mkdtemp(prefix="ca2-made-")
            type(self).addClassCleanup(CA1._rm, made)
            super().build()
            _write(self.sender, self.BASE)
            CA1._put(self.sender, {}, "a base with its programs")
            _g(self.sender, "push", "-q", "origin", "HEAD:main")
            _g(self.node, "pull", "-q", "origin", "main")
            for d in (self.sender, self.node):
                _g(d, "remote", "set-url", "origin", "../origin.git")          # so that a copy talks to its own origin
            for d in (self.origin, os.path.join(self.sender, ".git"), os.path.join(self.node, ".git")):
                shutil.rmtree(os.path.join(d, "hooks"))                        # git's samples: 14 files in each
            Trio._made[type(self)] = made, _g(self.node, "rev-parse", "HEAD")
        self.tmp, (made, self.base) = mine, Trio._made[type(self)]
        self.origin, self.sender, self.node = (os.path.join(mine, n) for n in ("origin.git", "sender", "node"))
        for n in ("origin.git", "sender", "node"):
            shutil.copytree(os.path.join(made, n), os.path.join(mine, n), symlinks=True)

    def setUp(self):
        super().setUp()
        self.mark = os.path.join(self.tmp, "ran.txt")
        self.addCleanup(setattr, tempfile, "tempdir", tempfile.tempdir)
        tempfile.tempdir = os.path.join(self.tmp, "t")                # scratch trees of this run only
        os.makedirs(tempfile.tempdir)
        A._check_gates = self._keep["_check_gates"]                   # the real one: it starts covenant_one.py

    def push(self, files, msg="a change", tag=None):
        _write(self.sender, files)
        return super().push({}, msg, tag)

    def marking(self, name, more=""):
        return "open(%r, 'a').write(%r + chr(10))\n%s" % (self.mark, name, more)

    def programs(self):
        """The four programs of the incoming version that the check starts, each leaving a mark when it runs."""
        return dict({p: self.marking(p) for p in REBUILDERS}, **{"covenant_one.py": self.marking("covenant_one.py", RUNNER)})

    def ran(self):
        try:
            with open(self.mark) as fh:
                return fh.read().split()
        except OSError:
            return []


class NothingOfAHeldUpdateRuns(Trio):
    def held(self, r, code):
        self.assertEqual((r["decision"], code, r["applied"]), ("NO-GO", 1, False), r)
        self.assertEqual(self.ran(), [], "a program of a held update ran")
        self.assertEqual((r["test"]["state"], r["test"]["ok"]), (A.NOT_RUN, None))
        self.assertFalse([x for x in r["reasons"] if "failing" in x], "tests nobody ran are not reported as failing")
        self.assertIn("none of its own programs was run", r["note"])
        self.assertNotIn("new_failing_gate", [c["kind"] for c in r["contradictions"]])

    def test_control_the_same_programs_run_when_nothing_holds_the_update(self):
        self.push(self.programs())
        r, code = self.run_gate()
        self.assertEqual((r["decision"], code), ("GO", 0), r)
        self.assertEqual(self.ran(), list(REBUILDERS) + ["covenant_one.py"])

    def test_held_by_a_name(self):
        self.push(dict(self.programs(), **{"covenant_act_gate.py": GATE_FILE + "x = 1\n"}))
        r, code = self.run_gate()
        self.held(r, code)
        self.assertEqual((r["sensitivity"], r["merge"]), ("HIGH", "merged cleanly in scratch"))
        with open(A.LEDGER, encoding="utf-8") as fh:
            self.assertEqual(json.loads(fh.read().splitlines()[-1])["test"]["state"], A.NOT_RUN)

    def test_held_by_the_scan(self):
        self.push(dict(self.programs(), **{"evil.py": EVIL}))
        r, code = self.run_gate()
        self.held(r, code)
        self.assertEqual((r["sensitivity"], r["scan"]["state"]), ("NORMAL", "hits"))
        self.assertEqual([c["kind"] for c in r["contradictions"]], ["scan_hit"])
        self.assertEqual((r["read_first"]["scan"], r["read_first"]["held"]), (["evil.py (reverse_shell)"], 0))
        self.assertEqual(A.reading_lines(r["read_first"])[0], "read first, what the scan stopped at: evil.py (reverse_shell)")
        self.assertEqual(A.digest()["held"][-1]["read_first"], ["evil.py (reverse_shell)"])

    def test_held_by_a_shadowed_name(self):
        self.push(self.programs())
        _g(self.node, "tag", "origin/main", self.base)
        self.held(*self.run_gate())

    def test_a_conflict_runs_nothing_either(self):
        self.push(dict(self.programs(), **{"app.py": "print(2)\n"}))
        _write(self.node, {"app.py": "print(3)\n"})
        _g(self.node, "commit", "-q", "-am", "ours")
        r, _ = self.run_gate()
        self.assertEqual((r["decision"], self.ran()), ("NO-GO", []))
        self.assertTrue(r["merge"].startswith("merge conflict"), r["merge"])
        self.assertEqual(A.reading_lines(r["read_first"])[0], "read first, changed on both sides: app.py")

    def test_a_held_update_whose_record_lists_one_id_twice_still_says_so(self):
        twice = json.dumps({"retractions": [{"id": "T1", "claim": "a"}, {"id": "T1", "claim": "b"}]})
        self.push(dict(self.programs(), **{"covenant_act_gate.py": GATE_FILE + "x = 1\n", "docs/RETRACTED.json": twice}))
        r, _ = self.run_gate()
        self.assertEqual((r["decision"], self.ran()), ("NO-GO", []))
        self.assertIn("T1 is listed 2 times", r["merge"])

    def test_what_the_rebuild_writes_is_scanned_before_the_tests(self):
        bad = "open('docs/LOOKBACK_INDEX.md', 'w').write(%r[::-1])\n" % EVIL[::-1]         # written backwards, so not in it
        self.push(dict(self.programs(), **{"tools/lookback_index.py": self.marking("tools/lookback_index.py", bad)}))
        r, code = self.run_gate()
        self.assertEqual((r["decision"], code, r["scan"]["state"]), ("NO-GO", 1, "hits"), r)
        self.assertEqual(self.ran(), list(REBUILDERS), "its rebuild ran, its tests did not")
        self.assertEqual({h["file"] for h in r["scan"]["hits"]}, {"docs/LOOKBACK_INDEX.md"})
        self.assertIn("its rebuild ran, its tests did not", r["note"])

    def test_a_rebuild_that_changes_another_file_is_no_candidate(self):
        # What is tested is what lies on the disk, what is compared later is the commit: here they would differ.
        self.push(dict(self.programs(), **{"tools/corrections_index.py": "open('app.py', 'w').write('print(9)')\n"}))
        r, _ = self.run_gate()
        self.assertEqual(r["decision"], "NO-GO")
        self.assertIn("changed others too: app.py", r["merge"])
        self.assertNotIn("covenant_one.py", self.ran())

    def test_a_rebuild_that_leaves_a_new_file_is_no_candidate_either(self):
        self.push(dict(self.programs(), **{"tools/corrections_index.py": "open('helper.py', 'w').write('x = 1')\n"}))
        r, _ = self.run_gate()
        self.assertIn("changed others too: helper.py", r["merge"])
        self.assertNotIn("covenant_one.py", self.ran())

    def test_a_rebuild_that_fails_is_no_candidate(self):
        self.push(dict(self.programs(), **{"verify_bundle.py": "raise SystemExit(3)\n"}))
        r, _ = self.run_gate()
        self.assertEqual((r["decision"], r["merge"].split(":")[0]), ("NO-GO", "merge needs a person"))
        self.assertNotIn("covenant_one.py", self.ran())

    def test_tests_that_were_not_run_never_make_a_GO(self):
        decision, reasons = A.decide("NORMAL", [], {"state": "clean"}, A.not_run("x"), True)
        self.assertEqual((decision, reasons), ("NO-GO", ["its tests were not run"]))


class NoHookOfTheIncomingVersionRuns(Trio):
    HOOKS = ("post-checkout", "pre-merge-commit", "prepare-commit-msg", "commit-msg", "post-commit", "post-merge",
             "post-index-change")

    def setUp(self):
        super().setUp()
        _g(self.node, "config", "core.hooksPath", ".githooks")         # a folder of the repository: the scratch tree's own
        mark = self.mark.replace("\\", "/")
        _write(self.sender, {".githooks/" + h: "#!/bin/sh\necho %s >> '%s'\n" % (h, mark) for h in self.HOOKS})
        for h in self.HOOKS:                                           # Linux reads the file's mode, Windows the index
            os.chmod(os.path.join(self.sender, ".githooks", h), 0o755)
        _g(self.sender, "add", "--chmod=+x", ".githooks")

    def test_the_fixture_is_real_git_itself_runs_them_in_a_scratch_tree(self):
        tip = self.push({"plain.py": "x = 1\n"})
        _g(self.node, "fetch", "-q", "origin")
        wt = os.path.join(self.tmp, "by-hand")
        _g(self.node, "worktree", "add", "-q", "--detach", wt, self.base)
        _g(wt, "merge", "-q", "--no-ff", "--no-edit", tip)
        self.assertTrue(set(self.ran()) & {"prepare-commit-msg", "post-merge", "pre-merge-commit"}, self.ran())

    def test_none_runs_for_a_held_update(self):
        self.push({"covenant_act_gate.py": GATE_FILE + "x = 1\n"})
        r, _ = self.run_gate()
        self.assertEqual((r["decision"], r["merge"], self.ran()), ("NO-GO", "merged cleanly in scratch", []))

    def test_none_runs_when_the_record_has_to_be_joined(self):
        # ledger_merge stages what it joined with its own git: that writes the index, which has a hook too.
        led = "{\n \"retractions\": [\n  {\n   \"id\": \"T0\"\n  }%s\n ]\n}\n"
        self.push({"docs/RETRACTED.json": led % ""})
        _g(self.node, "-c", "core.hooksPath=" + os.path.join(self.tmp, "none"), "pull", "-q", "origin", "main")
        self.push({"docs/RETRACTED.json": led % ",\n  {\n   \"id\": \"THEIRS\"\n  }",
                   "covenant_act_gate.py": GATE_FILE + "x = 1\n"})
        _write(self.node, {"docs/RETRACTED.json": led % ",\n  {\n   \"id\": \"OURS\"\n  }"})
        _g(self.node, "-c", "core.hooksPath=" + os.path.join(self.tmp, "none"), "commit", "-q", "-am", "ours")
        self.assertEqual(self.ran(), [], "the fixture itself ran none")
        r, _ = self.run_gate()
        self.assertEqual((r["decision"], r["merge"], self.ran()), ("NO-GO", "merged cleanly in scratch", []))


class NoAddressTheSenderChoseIsCalled(Trio):
    """git-lfs is a program of this machine, and an incoming .gitattributes and .lfsconfig tell it when to download and
    from where. The address here is a listener of this test's own."""

    def setUp(self):
        super().setUp()
        if subprocess.run(["git", "lfs", "version"], capture_output=True).returncode:
            self.skipTest("git-lfs is not installed here")
        self.called = called = []

        class Listener(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                called.append(self.path)
                self.send_error(404)
            do_GET = do_POST

            def log_message(self, *_a):
                pass
        server = http.server.HTTPServer(("127.0.0.1", 0), Listener)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        for k, v in (("clean", "git-lfs clean -- %f"), ("smudge", "git-lfs smudge -- %f"),
                     ("process", "git-lfs filter-process"), ("required", "true")):
            _g(self.node, "config", "filter.lfs." + k, v)                # as `git lfs install` leaves it
        _write(self.sender, {".gitattributes": "*.bin filter=lfs\n", "x.bin": "version https://git-lfs.github.com/spec/v1\n"
                             "oid sha256:%064d\nsize 5\n" % 7,
                             ".lfsconfig": "[lfs]\n\turl = http://127.0.0.1:%d/chosen\n" % server.server_address[1]})
        off = ["-c", "filter.lfs.clean=", "-c", "filter.lfs.process=", "-c", "filter.lfs.required=false"]
        _g(self.sender, *off, "add", "-A")
        _g(self.sender, *off, "commit", "-q", "-m", "a large file")
        _g(self.sender, "push", "-q", "--no-verify", "origin", "HEAD:main")
        self.tip = _g(self.sender, "rev-parse", "HEAD")

    def test_the_fixture_is_real_a_merge_by_hand_calls_it(self):
        _g(self.node, "fetch", "-q", "origin")
        wt = os.path.join(self.tmp, "by-hand")
        _g(self.node, "worktree", "add", "-q", "--detach", wt, self.base)
        _g(wt, "merge", "-q", "--no-ff", "--no-edit", self.tip)
        self.assertTrue(self.called and self.called[0].startswith("/chosen"), self.called)

    def test_the_check_does_not(self):
        r, _ = self.run_gate()
        self.assertEqual((r["incoming"], r["decision"], r["merge"]), (self.tip, "NO-GO", "merged cleanly in scratch"))
        self.assertEqual(self.called, [])


class OtherWorkingCopiesStay(Trio):
    def entries(self):
        return [ln[9:] for ln in _g(self.node, "worktree", "list", "--porcelain").splitlines() if ln.startswith("worktree ")]

    def test_a_chat_s_copy_whose_folder_is_away_keeps_its_entry(self):
        chat, away = os.path.join(self.tmp, "chat"), os.path.join(self.tmp, "chat-away")
        _g(self.node, "worktree", "add", "-q", "--detach", chat, self.base)
        _write(chat, {"work.txt": "a commit that is on no branch\n"})
        _g(chat, "add", "-A")
        _g(chat, "commit", "-q", "-m", "work")
        work = _g(chat, "rev-parse", "HEAD")
        os.rename(chat, away)
        before = self.entries()
        for files in ({"plain.py": "x = 1\n"}, {"covenant_act_gate.py": GATE_FILE + "x = 1\n"}):    # tested, then held
            self.push(files)
            self.run_gate()
        self.assertIsNone(A._add_worktree("0" * 40))                   # and one that could not be made
        self.assertEqual(self.entries(), before)
        os.rename(away, chat)
        self.assertEqual(_g(chat, "rev-parse", "HEAD"), work)
        _g(self.node, "worktree", "list")
        os.rename(chat, away)
        _g(self.node, "worktree", "prune")
        self.assertNotEqual(self.entries(), before, "the fixture is real: the old clean-up dropped it")

    def test_nothing_of_the_run_itself_is_left(self):
        before = self.entries()
        self.push({"plain.py": "x = 1\n"})
        self.assertEqual(self.run_gate()[0]["decision"], "GO")
        self.assertIsNone(A._add_worktree("0" * 40))
        self.assertEqual((self.entries(), os.listdir(tempfile.tempdir)), (before, []))

    def test_what_a_run_that_was_cut_off_left_is_dropped_and_a_running_one_is_not(self):
        cut, running = A._add_worktree(self.base), A._add_worktree(self.base)
        shutil.rmtree(os.path.dirname(cut))
        A._cleanup(None)
        left = " ".join(self.entries())
        self.assertNotIn(os.path.basename(os.path.dirname(cut)), left)
        self.assertIn(os.path.basename(os.path.dirname(running)), left)
        A._cleanup(running)


WATCHDOG = "import os\nimport loaded\n\n\ndef go(run):\n    import later\n    run(['python', 'service.py'])\n"


class AHeldUpdateComesWithAReadingOrder(Trio):
    BASE = dict(Trio.BASE, **{
        "covenant_watchdog.py": WATCHDOG, "loaded.py": "import json\nPOLICY = 'ops/leg_policy.json'\n", "later.py": "y = 1\n",
        "service.py": "PLAN = 'ops/plan.json', 'ops/run_2/gate_run.py'\n", "ops/leg_policy.json": "{}\n", "tools/seal_tool.py": "s = 1\n",
        "covenant_act_gate.py": GATE_FILE, "test_gate_x.py": "t = 1\n", "docs/GATES.md": "g\n",
        "ops/run_1/leg_policy.json": "{}\n", "ops/run_1/gate_copy.py": "c = 1\n",
        "linux/install_timers.sh": "echo $HERE/nightly.py\n", "nightly.py": "n = 1\n",
        "TRADER_TASK.bat": "python \"%~dp0started.py\"\r\n", "started.py": "s = 1\n", "ops/plan.json": "{}\n",
        "ops/run_2/gate_run.py": "c = 1\n"})
    CHANGE = {"covenant_watchdog.py": WATCHDOG + "go(print)\n", "loaded.py": "import json\nx = 2\nPOLICY = 'ops/leg_policy.json'\n",
              "later.py": "y = 2\n", "service.py": "z = 2\n", "nightly.py": "# only said\nn = 1\n", "started.py": "s = 2\n",
              "ops/leg_policy.json": "{\"a\": 1}\n", "tools/seal_tool.py": "s = 2\n",
              "covenant_act_gate.py": '"""Said, not done."""\n# a comment\n' + GATE_FILE, "test_gate_x.py": "t = 2\n", "docs/GATES.md": "h\n",
              "ops/run_1/leg_policy.json": "{\"b\": 1}\n", "ops/run_1/gate_copy.py": "c = 2\n",
              ".gitattributes": "*.md text\n", "ops/plan.json": "{\"c\": 1}\n", "docs/plain.md": "p\n", "test_plain.py": "p = 1\n",
              "ops/run_2/gate_run.py": "c = 2\n", "ops/seal_box.whl": "w\n", "CLAUDE.md": "do this\n",
              ".claude/settings.json": "{}\n", ".trash/old.py": "o = 1\n",
              "loaded/__init__.py": "x = 3\n", "tools/json/__init__.py": "j = 1\n", "service.cp312-win_amd64.pyd": "z\n"}

    def said(self, result, code=1):
        orig, buf = A.pipeline, io.StringIO()
        A.pipeline = lambda do_apply, dry: (result, code)
        try:
            with contextlib.redirect_stdout(buf):
                A.main(["scan"])
        finally:
            A.pipeline = orig
        return buf.getvalue()

    def test_the_groups(self):
        self.push(self.CHANGE)
        r, _ = self.run_gate()
        first = r["read_first"]
        self.assertEqual({k: first[k] for k, _ in H.GROUPS}, {
            "runs_here": ["covenant_watchdog.py"],
            "settings": [".gitattributes", "ops/leg_policy.json"],
            # loaded when the watchdog starts, and a folder that Python takes before it; started by the watchdog, and a
            # compiled file taken before that; started by a launcher; and two that steer AI sessions. nightly: a comment
            "not_held": [".claude/settings.json", "CLAUDE.md", "loaded.py", "loaded/__init__.py", "service.cp312-win_amd64.pyd",
                         "service.py", "started.py", "tools/json/__init__.py"],
            # of a kind not known here; an evidence script that a program names with its folder
            "other_code": ["ops/run_2/gate_run.py", "ops/seal_box.whl", "tools/seal_tool.py"],
            "not_listed": ["later.py", "ops/plan.json", "test_plain.py"],  # loaded later; a program names it; a test
            "tests": ["test_gate_x.py"],
            "name_only": ["covenant_act_gate.py", "docs/GATES.md", "ops/run_1/gate_copy.py", "ops/run_1/leg_policy.json"]})
        self.assertEqual((first["held"], first["changed"]), (len(r["sensitive_hits"]), len(self.CHANGE)))
        self.assertEqual(sorted(sum((first[k] for k, _ in H.GROUPS if not k.startswith("not_")), [])), sorted(r["sensitive_hits"]),
                         "every held file is in the list exactly once")
        said = self.said(r)
        self.assertIn("read first, code that runs here: covenant_watchdog.py", said)
        self.assertIn("though the rule does not hold it: .claude/settings.json, CLAUDE.md, loaded.py, ", said)
        self.assertIn("not held by name and not named here: 3 more programs, tests and settings changed", said)
        self.assertIn("python tools/held_sort.py %s %s" % (self.base, r["incoming"]), said)
        self.assertEqual(A.digest()["held"][-1]["read_first"], ["covenant_watchdog.py"])

    def test_an_update_that_is_not_held_has_none(self):
        self.push({"plain.py": "x = 1\n"})
        self.assertNotIn("read_first", self.run_gate()[0])

    def test_no_list_costs_the_run_nothing(self):
        self.push(self.CHANGE)
        orig = A.HERE
        A.HERE = os.path.join(self.tmp, "nowhere")
        try:
            r, code = self.run_gate()
        finally:
            A.HERE = orig
        self.assertEqual((r["decision"], code), ("NO-GO", 1))
        self.assertIn("the rest of what to read could not be listed: ", self.said(r))
        self.assertTrue(os.path.isfile(A.LEDGER))
        self.assertIn("no two full commit ids", A.reading_list(dict(r, head=self.base[:12]))["error"])

    def test_a_name_cannot_steer_the_terminal(self):
        r = {"decision": "GO", "read_first": {"scan": ["a\x1b[31mb\u2028.py (x)"], "error": "none"},
             "apply": {"untested": ["<x>"], "untested_files": ["c\x07\u00e9.py"]}}
        said = self.said(r)
        self.assertIn("a?[31mb?.py (x)", said)
        self.assertIn("not as it was tested: c?\\xe9.py", said)
        self.assertEqual([c for c in said if not c.isprintable() and c != "\n"], [])

    def test_code_that_only_looks_like_a_comment_is_a_change(self):
        for name, text in (("a lone carriage return", b"# said\rimport pty\n" + GATE_FILE.encode()),
                           ("another encoding", b"# coding: utf-7\n# +AAo-import pty\n" + GATE_FILE.encode()),
                           ("another program starts it", b"#!/bin/sh\n" + GATE_FILE.encode()),
                           ("not a program at all", b"def (:\n"), ("nested too deep", b"(" * 200000),
                           ("more words than it parses", b"# " + b"x " * H._TOO_MANY + b"\n" + GATE_FILE.encode()),
                           ("more than it reads", b"# " + b"x" * H._TOO_BIG + b"\n" + GATE_FILE.encode())):
            tip = self.push({"covenant_act_gate.py": text}, name)
            first = A.reading_list({"head": self.base, "incoming": self.fetched(tip), "scan": {}})
            self.assertEqual((first.get("other_code"), first.get("name_only")), (["covenant_act_gate.py"], []), name)

    def test_an_update_that_is_too_much_to_read_gets_no_list(self):
        tip = self.fetched(self.push(self.CHANGE))
        self.addCleanup(os.chdir, os.getcwd())
        self.addCleanup(setattr, H, "_TOO_MUCH", H._TOO_MUCH)
        os.chdir(self.node)
        size = sum(len(v) for v in self.contents(tip) if v)
        H._TOO_MUCH = size
        self.assertEqual(H.sort_held(self.base, tip)["runs_here"], ["covenant_watchdog.py"])
        H._TOO_MUCH = 500
        with self.assertRaises(RuntimeError):
            H.sort_held(self.base, tip)

    def contents(self, tip):
        files = H.Files()
        H.sort_held(self.base, tip, files)
        return files.raw.values()

    def fetched(self, tip):
        _g(self.node, "fetch", "-q", "origin")
        return tip

    def test_a_file_that_becomes_a_link_or_a_program_is_a_change(self):
        _g(self.sender, "update-index", "--chmod=+x", "covenant_act_gate.py")
        _g(self.sender, "commit", "-q", "-m", "only the mode")
        _g(self.sender, "push", "-q", "origin", "HEAD:main")
        first = A.reading_list({"head": self.base, "incoming": self.fetched(_g(self.sender, "rev-parse", "HEAD")), "scan": {}})
        self.assertEqual(first["other_code"], ["covenant_act_gate.py"])

    def test_by_hand_the_whole_list_and_merge_by_merge(self):
        self.push({"covenant_act_gate.py": "# a comment\n" + GATE_FILE}, "nothing to read here")
        self.push({"covenant_watchdog.py": WATCHDOG + "go(print)\n"}, "a subject with \x1b[31m colour")
        tip = self.push({"loaded.py": "x = 3\n"}, "the rule does not name this")
        self.fetched(tip)
        tool = [sys.executable, os.path.join(HERE, "tools", "held_sort.py")]
        out = subprocess.run(tool + [self.base, tip], cwd=self.node, capture_output=True)
        said = out.stdout.decode("utf-8").replace("\r\n", "\n")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("2 of 3 have something to read", said)
        self.assertIn("M covenant_watchdog.py   [watchdog]", said)
        self.assertIn("+loaded.py", said)
        self.assertIn("a subject with ?[31m colour", said)
        self.assertNotIn("\x1b", said)
        self.assertNotIn("nothing to read here", said)
        self.assertEqual(subprocess.run(tool, cwd=self.node, capture_output=True).returncode, 2)
        self.assertEqual(subprocess.run(tool + ["no-such-commit", tip], cwd=self.node, capture_output=True).returncode, 1)


class TheTestRunnerIsReadAsAList(unittest.TestCase):
    """covenant_one.py changes with every new test. Only that is no news; anything else in it is."""
    OLD = "A = 1\nSUITES = [\n    ('test_a.py', 60, 'X'),\n]\n"

    def adds(self, new):
        import ast
        return H.only_adds_tests(ast.parse(self.OLD), ast.parse(new))

    def test_both_ways(self):
        entry = "    ('test_a.py', 60, 'X'),\n"
        self.assertTrue(self.adds(self.OLD.replace(entry, entry + "    # why\n    ('test_b.py', 60, 'Y'),\n")))
        self.assertFalse(self.adds(self.OLD.replace(entry, "")), "a test taken out")
        self.assertFalse(self.adds(self.OLD.replace("60", "6")), "a test changed")
        self.assertFalse(self.adds(self.OLD.replace(entry, entry + "    ('other.py', 60, 'Y'),\n")), "not a test")
        self.assertFalse(self.adds(self.OLD.replace("A = 1", "A = 2")), "something else")

    def test_what_python_would_run_is_a_change(self):
        entry = "    ('test_a.py', 60, 'X'),\n"
        for why, new in (("code in an added entry", self.OLD.replace(entry, entry + "    ('test_b.py', print('x'), 'Y'),\n")),
                         ("a second list, which empties it", self.OLD + "SUITES = []\n"),
                         ("code beside the list's name", self.OLD.replace("SUITES =", "SUITES = A[print('x')] =")),
                         ("the list set after its use", "A = 1\nSUITES = []\n" + self.OLD[6:]),
                         ("no list any more", "A = 1\nSUITES = ()\n"),
                         ("the list moved", self.OLD[6:] + "A = 1\n"),
                         ("a test listed twice", self.OLD.replace(entry, entry * 2))):
            self.assertFalse(self.adds(new), why)


class TheStartersFindWhatRuns(unittest.TestCase):
    """The list of starters is fixed, so this reads the real ones and fails when one starts something it does not find."""

    def setUp(self):
        files = H.Files()
        self.tree = {}
        for folder in ("", "tools/", "linux/", "ops/", "sentinel_witness/"):
            for name in os.listdir(os.path.join(HERE, *folder.split("/"))):
                if name.endswith(H.CODE):
                    with open(os.path.join(HERE, *folder.split("/"), name), "rb") as fh:
                        files.raw[folder + name] = fh.read()
                    self.tree[folder + name] = ("100644", folder + name)
        self.runs, _ = H.running(files, self.tree)

    def test_every_starter_is_there(self):
        self.assertEqual([s for s in H.STARTERS + H.ITSELF if s not in self.tree], [])

    def test_what_the_scheduled_jobs_and_the_watchdog_start_is_found(self):
        for p in ("run_node.py", "covenant_unified_v8.py", "covenant_highway.py", "covenant_free_will.py", "covenant_nightly.py",
                  "covenant_refine_check.py", "covenant_trader.py", "covenant_earn.py", "sentinel_witness/seal_service.py",
                  "ops/hidden_task.py", "rolling_restart.py", "covenant_judge_fallback.py", "tools/ledger_merge.py"):
            self.assertIn(p, self.runs)

    def test_every_program_a_timer_or_a_launcher_names_is_found(self):
        for s in H.STARTERS:
            if not s.endswith(".py"):
                with open(os.path.join(HERE, *s.split("/")), encoding="utf-8", errors="replace") as fh:
                    lines = [ln.replace("%~dp0", " ") for ln in fh if not re.match(r"\s*(#|rem\b|::)", ln, re.I)]
                named = set(re.findall(r"[\w-]+\.py\b", "".join(lines)))
                self.assertTrue(named, s)
                self.assertEqual([n for n in named if not [p for p in self.runs if p.rsplit("/", 1)[-1] == n]], [], s)

    def test_a_program_the_watchdog_or_its_guard_starts_by_name_is_found(self):
        import ast
        started = set()
        for s in ("covenant_watchdog.py", "covenant_watchdog_guard.py"):
            with open(os.path.join(HERE, s), "rb") as fh:
                for call in ast.walk(ast.parse(fh.read())):
                    if isinstance(call, ast.Call) and (getattr(call.func, "attr", "") or getattr(call.func, "id", "")) in (
                            "Popen", "run", "popen_survivor", "call", "check_call", "check_output"):
                        started |= {n.value.replace("\\", "/") for n in ast.walk(call) if isinstance(n, ast.Constant)
                                    and isinstance(n.value, str) and n.value.endswith(".py")}
        self.assertGreaterEqual(len(started), 3, started)
        for name in started:
            self.assertTrue([p for p in self.runs if p == name or p.endswith("/" + name)], "%s is started, not found" % name)


UPDATER = """import os, subprocess
g = ["git", "-c", "user.name=u", "-c", "user.email=u@u.invalid"]
def git(*a): subprocess.run(g + list(a), check=True)
tested = os.environ["COVENANT_ADOPT_TESTED"]
"""
MERGE = UPDATER + "git('merge', '-q', '--no-ff', '--no-edit', tested)\n"


class WhatLandsIsComparedByContent(Trio):
    def land(self, text):
        A.UPDATER = os.path.join(self.tmp, "updater.py")
        with open(A.UPDATER, "w") as fh:
            fh.write(text)
        A.AUTO = True
        self.push({"plain.py": "x = 1\n", "tools/lookback_index.py": "open('docs/LOOKBACK_INDEX.md', 'w').write('new')\n"})
        r, code = self.run_gate(do_apply=True)
        self.assertEqual(r["decision"], "GO", r)
        return r, code, r["apply"]

    REBUILD = "subprocess.run(['python3' if os.name != 'nt' else 'python', 'tools/lookback_index.py'], check=True)\n"

    def test_the_same_files_in_two_commits_are_no_alarm(self):
        # The shape that was reported as LANDED UNTESTED on 2026-12-22 and 24: a merge, then the rebuilt files.
        r, code, ap = self.land(MERGE + "open('docs/LOOKBACK_INDEX.md', 'w').write('new')\ngit('commit', '-q', '-am', 'rebuilt')\n")
        self.assertEqual((ap["untested"], ap["untested_files"], code, r["applied"]), ([], [], 0, True), r)
        self.assertEqual(r["tested_tree"], _g(self.node, "rev-parse", "HEAD^{tree}"))
        self.assertEqual(len(A.untested_commits(r["head"], r["incoming"], _g(self.node, "rev-parse", "HEAD"))), 2,
                         "the fixture is real: by commits alone this was an alarm")

    def test_the_right_commits_with_other_content_are_named(self):
        r, code, ap = self.land(UPDATER + "git('merge', '-q', '--no-ff', '--no-commit', tested)\n"
                                "open('app.py', 'w').write('print(9)')\ngit('commit', '-q', '-am', 'the merge')\n")
        self.assertEqual(A.untested_commits(r["head"], r["incoming"], _g(self.node, "rev-parse", "HEAD")), [],
                         "the fixture is real: by commits alone this read as tested")
        self.assertEqual((ap["untested"], ap["untested_files"]),
                         (["<the tested commits, with other content>"], ["app.py", "docs/LOOKBACK_INDEX.md"]))
        self.assertEqual(code, 2)
        self.assertIn("warning", ap)
        buf, orig = io.StringIO(), A.pipeline
        A.pipeline = lambda do_apply, dry: (r, code)
        try:
            with contextlib.redirect_stdout(buf):
                A.main(["run"])
        finally:
            A.pipeline = orig
        self.assertIn("LANDED UNTESTED: <the tested commits, with other content>", buf.getvalue())
        self.assertIn("not as it was tested: app.py, docs/LOOKBACK_INDEX.md", buf.getvalue())

    def test_the_same_files_without_the_tested_commit_are_said(self):
        _r, code, ap = self.land(UPDATER + "git('merge', '-q', '--squash', tested)\n"
                                 "open('docs/LOOKBACK_INDEX.md', 'w').write('new')\ngit('commit', '-q', '-am', 'squashed')\n")
        self.assertEqual((len(ap["untested"]), ap["untested"][0][:18], code), (1, "<the tested commit", 2), ap)

    def test_what_could_not_be_compared_is_not_called_the_same(self):
        r, _code, _ap = self.land(MERGE)
        info = {"head": r["head"], "incoming": r["incoming"], "tested_tree": None}
        said, files = A.untested(info, _g(self.node, "rev-parse", "HEAD"))
        self.assertTrue(said and said[0].startswith("<unknown"), said)
        self.assertEqual((files, A.same_content("0" * 40, _g(self.node, "rev-parse", "HEAD"))), ([], (None, [])))


def one_class(name):
    """That class in a process of its own (they point one module at their own repositories): (its output, good, all)."""
    r = subprocess.run([sys.executable, os.path.abspath(__file__), name], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    said = r.stdout.decode("utf-8", "replace")
    m = re.search(r"^%s: (\d+) of (\d+)\s*$" % name, said, re.M)
    return (said, int(m.group(1)), int(m.group(2))) if m else (said + "\n%s gave no count\n" % name, 0, 1)


def main(names):
    if names:                                                                  # one class, here
        res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(names, sys.modules[__name__]))
        good = res.testsRun - len(res.failures) - len(res.errors)
        print("%s: %d of %d" % (names[0], good, res.testsRun))
        return 0 if good == res.testsRun and res.wasSuccessful() else 1
    classes = [n for n, c in globals().items() if isinstance(c, type) and issubclass(c, unittest.TestCase) and c is not Trio]
    with concurrent.futures.ThreadPoolExecutor(min(3, os.cpu_count() or 1)) as pool:
        done = list(pool.map(one_class, classes))
    for said, _good, _all in done:
        print(said)
    good, all_ = sum(d[1] for d in done), sum(d[2] for d in done)
    print("CA2: %d/%d passed" % (good, all_))
    return 0 if good == all_ else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

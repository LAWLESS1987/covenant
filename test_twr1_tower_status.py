#!/usr/bin/env python3
"""TWR1 (2026-12-25): a tower's report about itself: the writer (linux/tower_status.py), the page GET /tower/status
(covenant_tower_status.py) and the reader (covenant_tower_watch.py).

  W  the writer: a good day; missing or damaged settings write nothing; no study is "not on this node"; what the study's
     own record says; tools that are silent, hang or print nonsense; a full disk and a kill leave the last file whole
  P  the page, mounted by the real covenant_council.register: who may ask, what it reads, what it can never publish
  J  the word: every field damaged in eleven ways is never "fine"; each limit from both sides; the order of the rules
  R  the reader against real web servers on free ports of this computer
  D  made-up days shaped like 8 and 19 to 20 December: never fine from the failure until the next good cycle; and one of a
     node that dies every 20 minutes and is started again each time

Only 127.0.0.1 is asked: no node, no model, no other machine. Nothing is written outside a temp folder. What needs Linux
says NOT RUN elsewhere.
NOT TESTED HERE: the journal and the units of a real tower (a stand-in speaks for systemd and apt), a real model server.

Run:  python test_twr1_tower_status.py
"""
import contextlib
import copy
import datetime
import http.server
import importlib.util
import io
import json
import logging
import os
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import types

os.environ.setdefault("COVENANT_QUIET", "1")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "tools")]
import child_python as CP  # noqa: E402
import covenant_tower_status as S  # noqa: E402
import covenant_tower_watch as T  # noqa: E402

WRITER = os.path.join(HERE, "linux", "tower_status.py")
_spec = importlib.util.spec_from_file_location("tower_status_writer", WRITER)
W = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(W)

LINUX = sys.platform.startswith("linux")
TMP = tempfile.mkdtemp(prefix="twr1_")
HOUR, DAY = 3600, 86400
UP_S = 9 * DAY                                                            # how long a made-up tower has been up
STRANGER = "192.0.2.10"                                                   # documentation address: nobody's
n_ok = n_bad = n_skip = 0


def check(name, ok, detail=""):
    global n_ok, n_bad
    n_ok, n_bad = n_ok + bool(ok), n_bad + (not ok)
    print(("  ok   " if ok else "  FAIL ") + name + ("" if ok or detail == "" else "  :: %s" % (str(detail)[:600],)), flush=True)


def not_run(name, why="it needs Linux"):
    global n_skip
    n_skip += 1
    print("  NOT RUN  %s (%s)" % (name, why), flush=True)


@contextlib.contextmanager
def put(where, **new):
    """Names of a module replaced for a while."""
    old = {k: getattr(where, k) for k in new}
    for k, v in new.items():
        setattr(where, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(where, k, v)


def friend():
    """Some address of the tailnet range, nobody's in particular."""
    import covenant_unified_v8 as cov
    return str(cov.TAILNET_CGNAT[2570])


class Clock:
    """The time module with the wall clock taken over."""
    def __init__(self, now):
        self.now = now

    def time(self):
        return self.now

    def __getattr__(self, name):
        return getattr(time, name)


def reply(code, body=b"", **headers):
    def write(h):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        h.send_response(code)
        for k, v in headers.items():
            h.send_header(k, v)
        h.send_header("Content-Length", str(len(data)))
        h.end_headers()
        h.wfile.write(data)
    return write


class Door:
    """A web server on a free port of this computer. pages: {path: what writes the answer}; anything else is 404."""
    def __init__(self, pages):
        door = self
        self.pages, self.asked = pages, []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                door.asked.append(self.path)
                with contextlib.suppress(OSError):
                    door.pages.get(self.path, reply(404))(self)

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def too_deep(*_a, **_k):
    """What Python 3.12 says of 4,000 open brackets. 3.14 reads on and calls them bad JSON, so it is played here."""
    raise RecursionError("maximum recursion depth exceeded")


def closed_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


MODEL = Door({"/health": reply(200, {"status": "ok"}), "/api/version": reply(200, {"version": "0"})})
# What a row of a real journal (systemd 259) has besides, by length: a limit that lets run() cut the last row must show here.
ROW = {"__SEQNUM": "391488", "__MONOTONIC_TIMESTAMP": "1210780444146", "_BOOT_ID": "c" * 32, "__SEQNUM_ID": "4" * 32,
       "__CURSOR": "s=%s;i=5f940;b=%s;m=119e82365f2;t=66378f3d30ba1;x=ca8a943ca5e491d4" % ("4" * 32, "c" * 32)}


class Tower:
    """What systemd, the journal, apt and the study's own records say on a made-up tower at the moment `now`."""
    def __init__(self, now=None):
        self.now = int(now or time.time())
        self.folder = tempfile.mkdtemp(dir=TMP)
        self.lists = os.path.join(self.folder, "lists")
        self.runs, self.running, self.failed, self.exit, self.every = [], [], [], {}, {}
        self.standing = {}                # {code: (ActiveState, SubState, NRestarts, seconds since it became active)}
        self.fetched = {"security.example_dists_x-security_InRelease": 5 * HOUR, "other.example_dists_x_InRelease": 60}
        self.gate = None                  # the rows of the gate's own ledger; None: one good decision for each good run
        self.days, self.cycles, self.apt = [], [], "Listing...\n"
        self.settings = {"node": "T", "model": {"kind": "llama", "port": MODEL.port}, "study_folder": self.folder,
                         "units": {c: "unit-" + c for c in S.UNITS}, "max_age_s": {}}

    def run(self, args, timeout=None):
        """Stands in for the writer's run(). runs are (when it ended, code, "done" or "failed"), running is (code, from, to),
        every is {code: seconds} for a timer that never fails."""
        if args[0] == "apt":
            return self.apt
        if args[0] == "journalctl":
            want = {}                     # as journalctl reads it: the same field twice is either of them, two fields are both
            for field, value in (a.split("=", 1) for a in args if a[0].isupper() and "=" in a):
                want.setdefault(field, []).append(value)
            ends = [r for r in self.runs if r[0] <= self.now] + [(self.now - self.now % s, c, "done") for c, s in self.every.items()]
            rows = [{"USER_UNIT": "unit-%s.service" % c, "JOB_TYPE": "start", "JOB_RESULT": result, "__REALTIME_TIMESTAMP": "%d123456" % t}
                    for t, c, how in sorted(ends) for result in (None, how)]          # "Starting ...", and what came of it
            rows = [r for r in rows if all(r.get(field) in values for field, values in want.items())][-int(args[args.index("-n") + 1]):]
            return "".join(json.dumps(dict(ROW, **{k: r[k] for k in ("JOB_RESULT", "__REALTIME_TIMESTAMP") if r[k]})) + "\n"
                           for r in rows)[:262144] or ("" if "-q" in args else "-- No entries --\n")     # as systemd 249 to 257 do, in json too
        if "list-units" in args:
            return json.dumps([{"unit": u, "active": "failed"} for u in self.failed])
        out = []
        for c in [a[5:-8] for a in args if a.startswith("unit-")]:
            if c in W.STANDING:
                state, sub, again, up_s = self.standing.get(c, ("active", "running", 0, 5 * DAY))
                out.append("Id=unit-%s.service\nActiveState=%s\nSubState=%s\nNRestarts=%s\nActiveEnterTimestampMonotonic=%d\n"
                           "ExecMainStatus=0\nExecMainExitTimestampMonotonic=0" % (c, state, sub, again, (UP_S - up_s) * 1e6))
                continue
            out.append("Id=unit-%s.service\nActiveState=%s\nNRestarts=0\nActiveEnterTimestampMonotonic=0\nExecMainStatus=%d\n"
                       "ExecMainExitTimestampMonotonic=%d" % (
                           c, "activating\nSubState=start" if any(r == c and a <= self.now < b for r, a, b in self.running) else
                           "inactive\nSubState=dead", self.exit.get(c, 0), 77 * any(r == c and t <= self.now for t, r, _how in self.runs)))
        return "\n\n".join(out) + "\n"

    def records(self):
        iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
        gate = [(t, {"decision": "NONE"}) for t, c, how in self.runs if (c, how) == ("adopt", "done")] if self.gate is None else self.gate
        for name, key, rows in (("daily_choices.jsonl", "at_utc", self.days), ("cycles.jsonl", "t", self.cycles), ("gate.jsonl", "t", gate)):
            with open(os.path.join(self.folder, name), "w", encoding="utf-8") as fh:
                fh.writelines(json.dumps(dict(row, **{key: iso(t)})) + "\n" for t, row in rows if t <= self.now)

    def measure(self, **more):
        self.records()
        shutil.rmtree(self.lists, ignore_errors=True)
        os.mkdir(self.lists)
        for name, ago in self.fetched.items():
            open(os.path.join(self.lists, name), "w").close()
            os.utime(os.path.join(self.lists, name), (self.now - ago,) * 2)
        clock = Clock(self.now)
        clock.monotonic = lambda: float(UP_S)
        with put(W, **dict({"run": self.run, "time": clock, "used_pct": lambda p: 41, "APT_LISTS": self.lists,
                            "LEDGER": os.path.join(self.folder, "gate.jsonl"),
                            "swap_and_boot": lambda: (78, self.now - 5 * DAY)}, **more)):
            return W.measure(self.settings)


def good_tower(now=None):
    t = Tower(now)
    t.days = [(t.now - 5 * HOUR, {"result": "studying"})]
    t.cycles = [(t.now - 5 * HOUR + 240 * i, {"ok": True}) for i in range(1, 7)]
    t.runs = [(t.now - ago, c, "done") for c, ago in (("study", 4 * HOUR), ("adopt", 3 * HOUR), ("refine", 600), ("health", 120),
                                                      ("heal", 60), ("watch", 300), ("backup", 6 * HOUR))]
    return t


def said(code, body=None, health=True, roads=1):
    """What ask_machine brings back."""
    return {"code": code, "body": body, "health": health, "roads": roads}


def judged(doc, age=60, now=None, **more):
    """The word for a document as the page would hand it out `age` seconds after it was written."""
    body = dict(copy.deepcopy(doc), state="fresh", age_s=age, **more)
    at = doc.get("written_at") if isinstance(doc, dict) else 0
    return T.judge(said(200, body), now if now is not None else (at if type(at) is int else 0) + age)


def words_in(x):
    return ([x] if isinstance(x, str) else [w for v in (x.values() if isinstance(x, dict) else x) for w in words_in(v)]
            if isinstance(x, (dict, list)) else [])


KNOWN = set(S.UNITS + S.STUDY + S.MODEL) | set("ABCDEFGHIJKLMNOPQRSTUVWXYZ")


# ------------------------------------------------------------------------------------------------ W, the writer

def writer():
    print("W  the writer")
    tower = good_tower()
    doc = tower.measure()
    check("W1 a good day: every field comes back unchanged through the page's own check", S.clean(doc) == doc, doc)
    check("W1 ...in under 4,096 bytes, with words from the fixed lists only, which are the same in both files", len(json.dumps(doc)) < 1500 and
          set(words_in(doc)) <= KNOWN and (W.UNITS, W.NOT_HERE, tuple(W.MAX_AGE_S), W.STARTS_MOST) == (S.UNITS, S.NOT_HERE, S.JOBS, S.STARTS_MOST))
    check("W1 ...and the reader calls it fine", judged(doc) == ("fine", [], []), judged(doc))
    tower.apt = ("Listing...\nlibx/stable-security 2 amd64 [upgradable from: 1]\nliby/stable 2 amd64 [upgradable from: 1]\n"
                 "libz/stable-updates,stable-security 2 all [upgradable from: 1]\n")
    tower.failed = ["unit-model.service", "somebody-elses.service"]
    tower.settings["max_age_s"] = {"study": 8 * DAY, "heal": 60}
    doc = tower.measure()
    check("W1 two security updates of three, a failed unit by its code, a stranger's unit only counted",
          (doc["sec_updates"], doc["units_failed"], doc["units_failed_other"]) == (2, ["model"], 1), doc)
    check("W1 the longest and the shortest limit the settings allow pass the page's check", S.clean(doc) == doc and
          (doc["jobs"]["study"]["max_age_s"], doc["jobs"]["heal"]["max_age_s"]) == (8 * DAY, 60), doc["jobs"])

    # settings
    good, folder = good_tower().settings, tempfile.mkdtemp(dir=TMP)
    path, out = os.path.join(folder, "settings.json"), os.path.join(folder, "out")
    os.makedirs(out)
    last = os.path.join(out, "status.json")
    with open(last, "w") as fh:
        fh.write("the last file")

    def main_says(text):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            code = W.main(["--settings", path, "--folder", out])
        return code, err.getvalue()

    bad = []
    for key in ("node", "model", "study_folder", "units"):
        for new in (DROP, True, 3, 3.5, "", [], {}, ["x"], None):
            if new is not None or key not in ("model",):
                bad.append(changed(good, (key,), new))
    for code in S.UNITS:
        for new in (DROP, True, 3, "", "a b", "--all", "x.service", "x;y", [], {}):
            bad.append(changed(good, ("units", code), new))
    bad += [changed(good, ("units", "study"), None), changed(good, ("units", "extra"), "x"), changed(good, ("node",), "tower"),
            changed(good, ("node",), "h"), changed(good, ("password",), "x"), changed(good, ("model", "port"), 0),
            changed(good, ("model", "port"), "8081"), changed(good, ("model", "kind"), "other"),
            changed(good, ("model", "url"), "http://x"), changed(good, ("max_age_s",), {"study": 1}),
            changed(good, ("max_age_s",), {"node": 600}), changed(good, ("max_age_s",), None)]
    bad += [dict(good, study_hours=new) for new in (0, -1, 25, "3", True, [], {})]
    bad.append(dict(changed(changed(good, ("units", "study"), None), ("study_folder",), None), study_hours=3))
    texts = [json.dumps(b) for b in bad] + ["", "{", "null", "[]", json.dumps(good)[:-20]]
    codes = [main_says(t)[0] for t in texts]
    check("W2 %d damaged settings: exit 2 each time" % len(texts), set(codes) == {2}, [t for t, c in zip(texts, codes) if c != 2][:3])
    os.remove(path)
    with contextlib.redirect_stderr(io.StringIO()) as err:
        code = W.main(["--settings", path, "--folder", out])
    with open(last) as fh:
        kept = fh.read()
    check("W2 no settings: exit 2, it says so, and nothing was written over the last file or beside it",
          code == 2 and "nothing written" in err.getvalue() and kept == "the last file" and os.listdir(out) == ["status.json"])
    with open(path, "w") as fh:
        json.dump(good, fh)
    text = W.__doc__
    example = json.JSONDecoder().raw_decode(text[text.index('{"node"'):])[0]
    with open(os.path.join(folder, "example.json"), "w") as fh:
        json.dump(example, fh)
    with open(os.path.join(folder, "hours.json"), "w") as fh:
        json.dump(dict(good, study_hours=2.5), fh)
    check("W2 the other way: good settings are taken, with and without the hours of a study, and so is the example in the file's own header",
          W.load_settings(path) == dict(good, study_hours=None) and W.load_settings(os.path.join(folder, "hours.json"))["study_hours"] == 2.5
          and W.load_settings(os.path.join(folder, "example.json"))["node"] == "E")

    # not on this node
    bare, asked = good_tower(), []
    bare.settings.update(study_folder=None, model=None, units=dict.fromkeys(S.UNITS))
    real, bare.run = bare.run, lambda args, timeout=None: (asked.append(args[0]), real(args))[1]
    doc = bare.measure()
    word, why, notes = judged(doc)
    check("W3 without study, model and jobs the report says 'not on this node', never 'unknown', and no journal is asked",
          doc["study"] == {"result": S.NOT_HERE, "at": None, "cycles_ok": None} and doc["model_http"] == S.NOT_HERE == doc["node_starts"] and
          set(doc["jobs"].values()) == {S.NOT_HERE} and "journalctl" not in asked and S.clean(doc) == doc, doc)
    check("W3 ...and the reader says so instead of keeping quiet", word == "fine" and
          notes == ["how often the node was started is not counted: its settings name no unit for it",
                    "not on this node: study, adopt, refine, health, heal, watch, backup, model"], (word, why, notes))

    # what the study's own record says
    now = tower.now
    start = (now - 5 * HOUR, {"result": "studying"})
    yes, no, empty = ((lambda i, row=row: (now - 5 * HOUR + 240 * i, row)) for row in ({"ok": True}, {"ok": False}, {"no_results": True}))
    cases = (
        ("good cycles", [start], [yes(1), yes(2)], None, ("studied", 2)),
        ("one bad cycle at the very end is not a broken day", [start], [yes(1), yes(2), no(3)], None, ("studied", 2)),
        ("five bad ones in a row: it gave up, and systemd still says done", [start], [yes(1)] + [no(i) for i in range(2, 7)], None, ("cut_short", 1)),
        ("a search that found nothing is no failure", [start], [yes(1), empty(2)], None, ("studied", 1)),
        ("nothing found all day is not a good day either", [start], [empty(1), empty(2)], None, ("cut_short", 0)),
        ("no cycle at all", [start], [], None, ("cut_short", 0)),
        ("yesterday's cycles do not count for today", [start], [(now - 30 * HOUR, {"ok": True})], None, ("cut_short", 0)),
        ("the model did not answer", [(now - HOUR, {"skipped": "model not answering on its port"})], [], None, ("no_model", 0)),
        ("skipped for another reason", [(now - HOUR, {"skipped": "already done"})], [], None, ("skipped", 0)),
        ("it chose something else", [(now - HOUR, {"result": "rest"})], [], None, ("not_studied", 0)),
        ("still running", [start], [], "study", ("running", 0)))
    for name, days, cycles, running, want in cases:
        t = good_tower(now)
        t.days, t.cycles, t.running = days, cycles, [(running, now - HOUR, now + HOUR)]
        got = t.measure()["study"]
        check("W4 %s: %s" % (name, want[0]), (got["result"], got["cycles_ok"]) == want, got)
    t = good_tower(now)
    t.cycles = []
    check("W4 systemd does not say whether it runs, and there is no cycle yet: unknown, not a failure", t.measure(
        run=lambda args, timeout=None: None if "show" in args else t.run(args))["study"]["result"] == "unknown")
    got = [t.measure(run=lambda args, timeout=None: (t.run(args) or "").replace("inactive\nSubState=dead", state))["study"]["result"]
           for state in ("active\nSubState=running", "active\nSubState=exited")]
    check("W4 a unit that systemd keeps 'active (exited)' after its end is not running: cut_short", got == ["running", "cut_short"], got)
    got = {}
    for name, last, running, hours in (("after 3 of 34 cycles", 3, None, 3), ("in its last planned hour", 34, None, 3), ("in the hour before", 29, None, 3),
                                       ("no plan in the settings", 3, None, None), ("still at work", 3, "study", 3), ("planned for less than an hour", 3, None, 0.5)):
        t = good_tower(now)
        t.cycles, t.settings["study_hours"] = [yes(i) for i in range(1, last + 1)], hours
        t.running = [(running, now - HOUR, now + HOUR)]
        got[name] = t.measure()["study"]["result"]
        t.cycles = [(empty if i > 29 or i == last else yes)(i) for i in range(1, last + 1)]          # 30 begins the third hour
        got[name + ", its last searches found nothing"] = t.measure()["study"]["result"]
        got[name + ", systemd silent"] = t.measure(run=lambda args, timeout=None: None if "show" in args else t.run(args))["study"]["result"]
    want = {"after 3 of 34 cycles": ("cut_short", "unknown"), "in its last planned hour": ("studied", "studied"), "in the hour before": ("cut_short", "unknown"),
            "no plan in the settings": ("studied", "studied"), "still at work": ("running", "unknown"), "planned for less than an hour": ("studied", "studied")}
    check("W4 a study cut off hours before its planned end is no whole day, where the settings say the plan: %d cases" % len(got), got == {
        k + more: v[how] for k, v in want.items() for more, how in (("", 0), (", its last searches found nothing", 0), (", systemd silent", 1))}, got)
    t = good_tower(now)
    t.records()
    with open(os.path.join(t.folder, "cycles.jsonl"), "a") as fh:
        fh.write('{"t": "2026-12-2')
    check("W4 a line cut in half is left out", W.study(t.folder, False)["result"] == "studied")
    check("W4 a time that names no zone is UTC, as both records are kept", W.epoch("2026-12-08T02:00:00") == 1796695200 ==
          W.epoch("2026-12-08T02:00:00Z") == W.epoch("2026-12-08T03:00:00+01:00"), W.epoch("2026-12-08T02:00:00"))
    check("W4 ...and one as the gate writes it, without a colon", W.epoch("2026-12-07T21:00:00-0500") == 1796695200, W.epoch("2026-12-07T21:00:00-0500"))
    got = []
    for text in ("", "nonsense\n", "[1]\n", "{}\n", '{"at_utc": 5}\n', '{"at_utc": "soon"}\n'):
        with open(os.path.join(t.folder, "daily_choices.jsonl"), "w") as fh:
            fh.write(text)
        got.append(W.study(t.folder, False)["result"])
    shutil.rmtree(t.folder)
    check("W4 a damaged record, and none at all: unknown", set(got) == {"unknown"} and W.study(t.folder, False)["result"] == "unknown", got)

    # the five services that should always run
    got, want = {}, {("active", "running", 0, DAY): False, ("active", "running", 0, 5): False, ("active", "running", 4, 299): True,
                     ("active", "running", 4, 301): False, ("active", "exited", 0, DAY): False, ("activating", "auto-restart", 0, UP_S): True,
                     ("activating", "auto-restart-queued", 9, 9): True, ("activating", "start", 0, UP_S): False, ("activating", "start", 2, UP_S): True,
                     ("deactivating", "stop-sigterm", 0, DAY): False, ("inactive", "dead", 0, UP_S): True, ("failed", "failed", 5, UP_S): True}
    for how in want:
        t = good_tower()
        t.standing = {"model": how}
        doc = t.measure()
        got[how] = {(): False, ("model",): True}.get(tuple(doc["units_failed"]), doc["units_failed"])
        if judged(doc)[0] != ("failed" if want[how] else "fine"):
            got[how] = judged(doc)
    check("W10 a service that stops again and again, or ended without an error, is not running, and one that starts or runs is: %d states" % len(want),
          got == want, {k: v for k, v in got.items() if v != want[k]})
    t = good_tower()
    t.standing = dict.fromkeys(W.STANDING, ("inactive", "dead", 0, UP_S))
    t.failed = ["unit-model.service", "unit-adopt.service"]
    check("W10 all five, each by its code and once", t.measure()["units_failed"] == sorted(W.STANDING + ("adopt",)), t.measure()["units_failed"])
    t = good_tower()
    t.standing = {"node": ("active", "running", "", DAY)}
    check("W10 a count of restarts that is not there: unknown, not fine", (t.measure()["units_failed"], judged(t.measure())[0]) == (None, "unknown"))

    # the gate's own ledger
    got, ago = {}, lambda hours, how: (now - hours * HOUR, {"decision": how})
    for name, rows in (("nothing new", [ago(3, "NONE")]), ("held back", [ago(27, "GO"), ago(3, "HOLD")]), ("GitHub not read since yesterday", [ago(27, "NONE"), ago(3, "ERROR")]),
                       ("a crash that ends as a good run", [ago(27, "NONE")]), ("only a row of another kind since", [ago(27, "NONE"), (now - HOUR, {"note": 1})]), ("never", [])):
        t = good_tower(now)
        t.gate = rows
        got[name] = judged(t.measure())[:2]
    t = good_tower(now)
    got["no ledger"] = judged(t.measure(LEDGER=os.path.join(t.folder, "none.jsonl")))[:2]
    got["a folder in its place"] = judged(t.measure(LEDGER=t.lists))[:2]
    old, none = ("failed", ["adopt: the last good run was 27 h ago, 26 h are allowed"]), ("failed", ["adopt: no good run on record"])
    check("W11 the gate's last decision counts, not that its unit ended well", got == {
        "nothing new": ("fine", []), "held back": ("fine", []), "GitHub not read since yesterday": old, "a crash that ends as a good run": old,
        "only a row of another kind since": old, "never": none, "no ledger": none, "a folder in its place": ("unknown", ["not readable: adopt ok_at"])}, got)

    # the list of security updates
    got = {}
    for name, ages in (("a week", {"a-security_InRelease": 7 * DAY, "b_InRelease": 60}), ("nine days, another source fresh", {"a-security_InRelease": 9 * DAY, "b_InRelease": 60}),
                       ("two, one of them old", {"a-security_InRelease": HOUR, "b-security_Release": 9 * DAY, "b-security_main_Packages": 90 * DAY}),
                       ("no such list", {"b_InRelease": 60}), ("none at all", {})):
        t = good_tower(now)
        t.fetched = ages
        got[name] = judged(t.measure())[:2]
    old = ("unknown", ["its list of updates is 9 days old, so the count means nothing"])
    check("W12 the oldest list of security updates counts, not when the folder last changed", got == {
        "a week": ("fine", []), "nine days, another source fresh": old, "two, one of them old": old, "no such list": ("unknown", ["not readable: sec_lists_at"]),
        "none at all": ("unknown", ["not readable: sec_lists_at"])}, got)

    # how often the node was started
    ago = lambda *seconds, how="done", unit="node": [(now - s, unit, how) for s in seconds]                                # noqa: E731
    over, five = "the node was started %s in the last day, 5 are allowed", (5 * HOUR, 4 * HOUR, 3 * HOUR, 2 * HOUR, HOUR)
    cases = (
        ("dies every 20 minutes and is back 4 minutes later", ago(*range(0, DAY, 1440)), 60, ("failed", [over % "60 times"], [])),
        ("six starts, the first a second less than a day ago", ago(DAY - 1, *five), 6, ("failed", [over % "6 times"], [])),
        ("the same, the first a whole day ago", ago(DAY, *five), 5, ("fine", [], ["the node was started 5 times in the last day"])),
        ("three starts and three that failed", ago(*five[:3]) + ago(*five[2:], how="failed"), 6, ("failed", [over % "6 times"], [])),
        ("one, after an update", ago(4 * HOUR), 1, ("fine", [], [])),
        ("sixty, all of them yesterday", ago(*range(DAY, 2 * DAY, 1440)), 0, ("fine", [], [])),
        ("another unit's 720", ago(*range(0, DAY, 120), unit="health"), 0, ("fine", [], [])),
        ("more than are counted", ago(*range(0, DAY, 60)), 200, ("failed", [over % "200 times or more"], [])))
    got = {}
    for name, rows, _n, _said in cases:
        t = good_tower(now)
        t.standing, t.runs = {"node": ("active", "exited", 0, 60)}, t.runs + rows         # what systemd says of it meanwhile
        doc = t.measure()
        got[name] = (doc["node_starts"], judged(doc)) if S.clean(doc) == doc and doc["units_failed"] == [] else doc
    check("W13 a node that is started again and again, which its unit does not show: counted over one day, and trouble from six on: %d cases" % len(got),
          got == {name: (n, what) for name, _rows, n, what in cases}, {k: v for k, v in got.items() if v != {c[0]: c[2:] for c in cases}[k]})
    t = good_tower(now)
    t.runs += ago(*five)
    whole = lambda args: "USER_UNIT=unit-node.service" in args                                                            # noqa: E731
    got = [judged(t.measure(run=lambda args, timeout=None: text(t.run(args)) if whole(args) else t.run(args)))[:2] for text in (
        lambda said: None, lambda said: "nonsense\n", lambda said: said[:-30], lambda said: said + "{}\n", lambda said: said)]
    check("W13 the journal silent, or one row of it damaged: unknown, not a smaller number", got == [
        ("unknown", ["not readable: node_starts"])] * 4 + [("fine", [])], got)
    t.settings["units"]["node"], asked = None, []
    doc = t.measure(run=lambda args, timeout=None: (asked.append(args), t.run(args))[1])
    check("W13 no unit for the node in the settings: said to be not counted, and the journal is not asked", doc["node_starts"] == S.NOT_HERE and
          judged(doc) == ("fine", [], ["how often the node was started is not counted: its settings name no unit for it"]) and
          len(asked) > 9 and not any("unit-node" in a or "None" in a for args in asked for a in args), (judged(doc), asked))

    # the tools
    got = {}
    for text in (None, "", "x", "[]", "{}", "null", "[1]", '[{"unit": 3}]', "\0", "Listing...\nnonsense\n", "Id=\n\n=\n", "9" * 5000):
        doc = good_tower().measure(run=lambda args, timeout=None: text)
        got[text] = judged(doc)[0] if S.clean(doc) == doc else "not a clean document"
    check("W5 every tool silent, failing or printing nonsense, %d kinds: a clean document, never fine" % len(got),
          set(got.values()) <= {"failed", "unknown"}, got)
    got = {}
    for tool in ("list-units", "journalctl", "apt", "show"):
        for text in (None, "nonsense"):
            t = good_tower()
            got[tool, text] = judged(t.measure(run=lambda args, timeout=None: text if tool in args else t.run(args)))[:2]
    for name, more in (("the disk", {"used_pct": lambda p: None}), ("memory and start", {"swap_and_boot": lambda: (None, None)})):
        got[name] = judged(good_tower().measure(**more))[:2]
    check("W5 one of them alone: unknown, and it says what is missing", got == dict(
        [((tool, text), ("unknown", ["not readable: " + gap])) for text in (None, "nonsense") for tool, gap in (
            ("list-units", "units_failed, units_failed_other"), ("apt", "sec_updates"), ("show", "units_failed"), ("journalctl", ", ".join(
                sorted(["node_starts"] + ["%s %s" % (c, k) for c in S.JOBS for k in ("ok_at", "fail_at") if (c, k) != ("adopt", "ok_at")]))))] +
        [("the disk", ("unknown", ["not readable: disk_pct, tmp_pct"])), ("memory and start", ("unknown", ["not readable: boot_at, swap_pct"]))]), got)

    # the model's server
    llama, ollama = {"kind": "llama", "port": MODEL.port}, {"kind": "ollama", "port": MODEL.port}
    check("W6 a model server that answers: ok, for both kinds", (W.model_http(llama), W.model_http(ollama)) == ("ok", "ok"))
    odd, got = Door({}), []
    llama["port"] = odd.port
    for page in (reply(503, {"error": "loading"}), reply(200, {"status": "error"}), reply(200, b"ok"), reply(200, [1]), reply(500),
                 reply(302, Location="http://127.0.0.1:%d/health" % MODEL.port), lambda h: h.wfile.write(b"\0\1\2\n")):
        odd.pages["/health"] = page
        got.append(W.model_http(llama))
    odd.close()
    check("W6 loading is said; an error, nonsense, or a sign to another door is unknown, and the sign is not followed",
          got == ["loading"] + ["unknown"] * 6 and MODEL.asked[-1] == "/api/version", got)
    check("W6 nobody listens: no answer", W.model_http({"kind": "llama", "port": closed_port()}) == "no_answer")

    # writing
    folder = tempfile.mkdtemp(dir=TMP)
    last = os.path.join(folder, "status.json")
    W.write(folder, {"old": 1})
    before = open(last, "rb").read()

    def full(_fd):
        raise OSError(28, "No space left on device")

    ended = []
    for doc, how in (({"new": "x" * 5000}, {}), ({"new": 2}, {"fsync": full})):
        try:
            with put(W.os, **how):
                W.write(folder, doc)
            ended.append("written")
        except (OSError, ValueError) as e:
            ended.append(type(e).__name__)
    check("W7 too long, or no room on the disk: an error, and the last file is as it was",
          ended == ["ValueError", "OSError"] and open(last, "rb").read() == before, ended)
    done = killed("w.write(%r, {'new': 3})" % folder)
    whole, left = open(last, "rb").read() == before, sorted(os.listdir(folder))
    for more in range(50, -1, -1):
        try:
            W.write(folder, {"new": 4})
            break
        except PermissionError:                   # seen once: Windows still held the dead process's file. Where the writer
            if LINUX or not more:                 # runs, on Linux, no open file stops a rename, and there the first try counts.
                raise
            time.sleep(0.1)
    check("W7 killed between writing and renaming: the last file is as it was, and the next run recovers",
          done and whole and left == [".status.tmp", "status.json"] and os.listdir(folder) == ["status.json"]
          and json.load(open(last)) == {"new": 4}, (done, whole, left))
    writer_on_linux()


def killed(line):
    """Runs one line of the writer's in a second Python that stands still between writing and renaming, and ends it there.
    Through tools/child_python.py: on Windows the process that Popen knows is only the launcher of the real one."""
    child, pid, _parent = CP.start(
        "import importlib.util, os, sys, time\n"
        "sys.dont_write_bytecode = True\n"
        "spec = importlib.util.spec_from_file_location('w', %r)\n"
        "w = importlib.util.module_from_spec(spec); spec.loader.exec_module(w)\n"
        "os.fsync = lambda fd: (print('writing', flush=True), time.sleep(60))\n" % WRITER + line)
    said_so = CP.readline(child) == "writing"
    gone = CP.kill(child, pid)
    child.stdout.close()
    return said_so and gone


def writer_on_linux():
    names = ("W8 the whole program: exit 0, one file of mode 600, words from the lists", "W8 a second writer stops with an error",
             "W8 a kill in the middle: the lock is free and the next run recovers", "W8 a disk that takes no more: an error, the "
             "last file whole, and the next run recovers", "W9 every tool hanging: cut off in time, never fine",
             "W9 a program that needs a temp file finds the status folder, not /tmp")
    if not LINUX:
        for name in names:
            not_run(name)
        return
    import fcntl
    import resource
    tower = good_tower()
    tower.records()
    base = tempfile.mkdtemp(dir=TMP)
    path, folder = os.path.join(base, "settings.json"), os.path.join(base, "state", "tower-status")
    with open(path, "w") as fh:
        json.dump(tower.settings, fh)
    args = [WRITER, "--settings", path, "--folder", folder]
    last = os.path.join(folder, "status.json")

    def program(**more):
        return subprocess.run([sys.executable, "-I", "-B"] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, **more)

    t0 = time.monotonic()
    p = program()
    took = time.monotonic() - t0
    doc = json.load(open(last))
    check(names[0] + " (%.1f s, %d bytes)" % (took, os.path.getsize(last)), p.returncode == 0 and not p.stdout and
          stat.S_IMODE(os.stat(last).st_mode) == 0o600 and sorted(os.listdir(folder)) == [".lock", "status.json"] and
          S.clean(doc) == doc and doc["study"]["result"] == "studied" and set(words_in(doc)) <= KNOWN and
          None not in (doc["disk_pct"], doc["tmp_pct"], doc["swap_pct"], doc["boot_at"]), (p, doc))
    before = open(last, "rb").read()
    with open(os.path.join(folder, ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        p = program()
    check(names[1], p.returncode != 0 and open(last, "rb").read() == before, p)
    done = killed("w.main(%r)" % args[1:])
    whole = open(last, "rb").read() == before
    p = program()
    check(names[2], done and whole and p.returncode == 0 and sorted(os.listdir(folder)) == [".lock", "status.json"], (done, whole, p))
    before = open(last, "rb").read()
    p = program(preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (64, 64)))
    whole, again = open(last, "rb").read() == before, program()
    check(names[3], p.returncode != 0 and whole and again.returncode == 0, (p, whole, again))

    tools = tempfile.mkdtemp(dir=TMP)
    for name, script in (("systemctl", "exec sleep 3"), ("journalctl", "exec sleep 3"), ("apt", "exec sleep 3"),
                         ("where", "mktemp")):
        with open(os.path.join(tools, name), "w") as fh:
            fh.write("#!/bin/sh\n%s\n" % script)
        os.chmod(os.path.join(tools, name), 0o700)
    t0 = time.monotonic()
    with put(W, TOOLS=tools + ":/usr/bin:/bin", TOOL_S=0.2, APT_S=0.2, LEDGER=os.path.join(tower.folder, "gate.jsonl")):
        doc = W.measure(tower.settings)
        took = time.monotonic() - t0
        with put(W.os, environ=dict(os.environ, TMPDIR=folder)):
            made = (W.run(["where"], timeout=30) or "").strip()       # what is asked is the folder, not the speed: a busy tower needs longer than TOOL_S
    check(names[4] + " (%.1f s)" % took, took < 10 and S.clean(doc) == doc and judged(doc)[0] == "unknown", (took, doc))
    check(names[5], made and os.path.dirname(made) == folder and os.path.exists(made), made)


# ------------------------------------------------------------------------------------------------ P, the page

def mounted():
    """The real covenant_council.register on a stand-in node. (app, what the node noted as refused)."""
    from flask import Flask
    import covenant_council
    noted = []
    node = types.SimpleNamespace(anomaly_monitor=types.SimpleNamespace(record=lambda kind, who="": noted.append((kind, who))))
    app = Flask("twr1")
    covenant_council.register(types.SimpleNamespace(app=app, node=node))
    return app, noted


def page(app, path):
    print("P  the page")
    client = app[0].test_client()

    def get(addr="127.0.0.1", query="", page="/tower/status"):
        return client.get(page + query, environ_base={"REMOTE_ADDR": addr})

    def save(x):
        with open(path, "wb") as fh:
            fh.write(x if isinstance(x, bytes) else json.dumps(x).encode())

    doc = good_tower().measure()
    r = get()
    check("P1 no file: 503 and nothing but its state", (r.status_code, r.get_json()) == (503, {"v": 1, "state": "none"}), r.get_data())
    save(doc)
    want = dict(doc, state="fresh")
    for addr in ("127.0.0.1", friend()):
        got = get(addr).get_json()
        age = got.pop("age_s")
        check("P2 %s gets the report" % ("this computer" if addr == "127.0.0.1" else "a machine of the tailnet"), got == want and 0 <= age < 60, got)
    for addr in (STRANGER, ""):
        n = len(app[1])
        a, b = get(addr), get(addr, page="/pc/training")
        check("P2 %s is refused exactly as at /pc/training, and it is noted" % ("a stranger" if addr else "a caller without an address"),
              a.status_code == 403 and (a.status_code, a.get_json()) == (b.status_code, b.get_json()) and
              app[1][n:] == [("mobile_page_refused", addr or "unknown")] * 2, (a.get_data(), app[1][n:]))
    for other in ("post", "put", "delete", "patch"):
        r = getattr(client, other)("/tower/status", environ_base={"REMOTE_ADDR": "127.0.0.1"})
        if r.status_code != 405:
            break
    check("P3 only GET: POST, PUT, DELETE and PATCH are 405", r.status_code == 405, (other, r.status_code))
    secret = os.path.join(TMP, "secret.json")
    with open(secret, "w") as fh:
        json.dump(dict(doc, node="X"), fh)
    r = get(query="?path=%s&file=%s&node=X" % (secret, secret))
    check("P3 a parameter changes nothing", r.get_json()["node"] == "T" and r.headers["Cache-Control"] == "no-store", r.get_data())

    # what it reads
    reads, real = [], os.read

    def spy(fd, n):
        got = real(fd, n)
        reads.append((n, len(got)))
        return got

    raw, codes = json.dumps(doc).encode(), []
    for data in (raw + b" " * (4096 - len(raw)), raw + b" " * (4097 - len(raw)), raw + b" " * 1000000):
        save(data)
        with put(S.os, read=spy):
            codes.append(get().status_code)
    check("P4 4,096 bytes are read, 4,097 and a million are refused, and never more than 4,097 are taken in",
          codes == [200, 503, 503] and reads == [(4097, 4096), (4097, 4097), (4097, 4097)], (codes, reads))
    codes = {}
    for data in (b"", b"{", raw[:len(raw) // 2], b"null", b"[]", b'"fine"', b"7", b"[" * 4000, b"\xff\xfe\x00", b"NaN",
                 json.dumps(dict(doc, v=2)).encode(), json.dumps(dict(doc, v=True)).encode(), json.dumps(dict(doc, v="1")).encode()):
        save(data)
        r = get()
        codes[data[:20]] = (r.status_code, r.get_json())
    check("P4 half a file, nonsense, another version, %d kinds: 503" % len(codes), all(
        v == (503, {"v": 1, "state": "none"}) for v in codes.values()), codes)
    save(doc)
    with put(S, json=types.SimpleNamespace(loads=too_deep)):
        code = get().status_code
    check("P4 nested too deep for the parser: 503", code == 503, code)
    os.remove(path)
    os.mkdir(path)
    code = get().status_code
    os.rmdir(path)
    check("P4 a folder in its place: 503", code == 503, code)
    if LINUX:
        os.mkfifo(path)
        codes = []
        asking = threading.Thread(target=lambda: codes.append(get().status_code), daemon=True)
        asking.start()
        asking.join(5)
        held = asking.is_alive()
        if held:
            open(path, "wb").close()                                      # let it go, so that the check can say what was wrong
            asking.join(5)
        full = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        os.write(full, raw)                                               # a whole, good report, but not in a file
        codes.append(get().status_code)
        os.close(full)
        os.remove(path)
        os.symlink(secret, path)
        codes.append(get().status_code)
        os.remove(path)
        check("P4 a pipe, empty or full, does not hold the node and is not read, and a link is not followed", codes == [503] * 3 and
              not held, (codes, held))
    else:
        not_run("P4 a pipe, empty or full, does not hold the node and is not read, and a link is not followed")

    # how old
    now, got = int(time.time()), {}
    clock = Clock(now)
    with put(S, time=clock):
        for age in (-HOUR, -6, -5, 0, 60, 899, 900, 901, DAY, 400 * DAY):
            save(dict(doc, written_at=now - age))
            got[age] = get().get_json()
        save(dict(doc, written_at="now"))
        got["no time"] = get().get_json()
        fresh = {k for k, v in got.items() if v["state"] == "fresh"}
        check("P5 fresh from 5 s ahead to 900 s old, stale outside", fresh == {-5, 0, 60, 899, 900}, fresh)
        check("P5 a stale answer holds v, node, state and age_s, and no old value", all(
            v == {"v": 1, "node": "T", "state": "stale", "age_s": None if k == "no time" else k} for k, v in got.items() if k not in fresh), got)
        save(dict(doc, disk_pct=55))
        a = get().get_json()["disk_pct"]
        save(dict(doc, disk_pct=56))
        clock.now += 30
        b = get().get_json()
        check("P6 nothing is kept: the next request reads the file and the clock again", (a, b["disk_pct"], b["age_s"]) == (
            55, 56, clock.now - doc["written_at"]), (a, b))

    def nothing(*a, **k):
        raise AssertionError("a program was started")

    save(doc)
    threads, names = threading.active_count(), sorted(os.listdir(os.path.dirname(path)))
    with put(subprocess, Popen=nothing), put(os, system=nothing):
        codes = [get().status_code for _ in range(5)]
    check("P6 it starts no program and no thread, and writes nothing", codes == [200] * 5 and threads == threading.active_count() and
          names == sorted(os.listdir(os.path.dirname(path))), codes)

    # what it can never publish
    text, leaks, n = "PLANTED /home/somebody 192.0.2.77", [], 0
    for spot in list(paths(doc)) + [()]:
        for new in (text, [text], {text: text}, text[:1], "study", ["study", text]):
            d = changed(doc, spot + ("extra",) if spot == () or isinstance(at(doc, spot), dict) else spot, new)
            save(changed(d, spot, new) if spot and new != text[:1] else d)
            answer, n = get().get_json(), n + 1
            odd = set(words_in(answer)) - KNOWN - {"fresh", "stale", "none"}
            if odd or set(answer) - set(doc) - {"state", "age_s"} or "PLANTED" in json.dumps(answer):
                leaks.append((spot, new, answer))
    check("P7 text planted in %d places and shapes: only names and words from the fixed lists ever come out" % n, not leaks, leaks[:1])

    # a missing or broken module costs the node this page only
    import covenant_council
    got = {}
    for what, module in (("missing", None), ("broken", types.ModuleType("covenant_tower_status"))):
        real = sys.modules["covenant_tower_status"]
        sys.modules["covenant_tower_status"] = module
        try:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                other = mounted()[0].test_client()
        finally:
            sys.modules["covenant_tower_status"] = real
        got[what] = [other.get(p, environ_base={"REMOTE_ADDR": "127.0.0.1"}).status_code for p in ("/pc", "/tower/status")] + [
            "could not be registered" in out.getvalue()]
    check("P8 the module missing or broken: said out loud, /pc still answers, this page is 404",
          got == {"missing": [200, 404, True], "broken": [200, 404, True]} and covenant_council, got)
    save(doc)
    return get, save


# ------------------------------------------------------------------------------------------------ J, the word

DROP = object()
DAMAGE = (DROP, None, "fine", True, -1, 10 ** 12, 3.5, [], {}, ["x"], "\0")


def paths(d, before=()):
    for k, v in d.items():
        yield before + (k,)
        if isinstance(v, dict):
            yield from paths(v, before + (k,))


def at(d, path):
    for k in path:
        d = d[k]
    return d


def changed(doc, path, new):
    """A copy of `doc` with one spot dropped or replaced."""
    d = copy.deepcopy(doc)
    spot = at(d, path[:-1])
    if new is DROP:
        del spot[path[-1]]
    else:
        spot[path[-1]] = new
    return d


def damaged(doc):
    """(where, what was put there, the document) for every field and every kind of damage that changes it."""
    for path in list(paths(doc)):
        for new in DAMAGE:
            if new is DROP or type(new) is not type(at(doc, path)) or new != at(doc, path):
                yield path, new, changed(doc, path, new)


def word(get, save):
    print("J  the word")
    doc = good_tower().measure()
    fine = {"the page": [], "no page in between": []}
    n = 0
    for path, new, d in damaged(doc):
        n += 1
        save(d)
        r = get()
        by_page = T.judge(said(r.status_code, r.get_json()), time.time())[0]
        for how, w in (("the page", by_page), ("no page in between", judged(d, now=doc["written_at"] + 60)[0])):
            if w == "fine" and not (path[-1] == "exit" and (new is DROP or new is None)):
                fine[how].append((path, new))
    check("J1 %d damaged reports (%d fields, %d kinds of damage) through the page: none is fine but a job's missing or null exit"
          % (n, len(list(paths(doc))), len(DAMAGE)), n > 400 and not fine["the page"], fine["the page"][:4])
    check("J1 ...nor when a page hands them out unchecked", not fine["no page in between"], fine["no page in between"][:4])
    allowed = [judged(changed(doc, ("jobs", c, "exit"), new))[0] for c in S.JOBS for new in (DROP, None)]
    check("J1 ...and a job that has not ended yet, so without an exit code, is no fault", set(allowed) == {"fine"}, allowed)
    odd = {}
    for key in ("state", "age_s"):
        for new in DAMAGE:
            if (key, new) != ("age_s", -1):                               # one second ahead is within the rounding
                body = changed(dict(doc, state="fresh", age_s=60), (key,), new)
                odd[key, repr(new)] = T.judge(said(200, body), doc["written_at"] + 60)[0]
    check("J1 ...nor with a damaged state or age: stale", set(odd.values()) == {"stale"}, odd)
    now, odd = doc["written_at"], {}
    for path in [("boot_at",), ("sec_lists_at",), ("study", "at")] + [("jobs", c, k) for c in S.JOBS for k in ("ok_at", "fail_at")]:
        for name, new in (("1970", 5), ("tomorrow", now + DAY)):
            odd[path, name] = judged(changed(doc, path, new))[0]
    check("J1 ...nor with a time from 1970 or from tomorrow in any of the %d time fields: a good run dated ahead would hide "
          "that the job is overdue" % (len(odd) // 2), set(odd.values()) == {"unknown"}, {k: v for k, v in odd.items() if v != "unknown"})

    def one(*changes, **more):
        d = doc
        for path, new in changes:
            d = changed(d, path, new)
        return judged(d, **more)

    job, study = lambda c, k: ("jobs", c, k), lambda k: ("study", k)
    sides = (
        ("the disk at 89 / 90", [(("disk_pct",), 89)], [(("disk_pct",), 90)], "failed", "the disk is 90 % full"),
        ("/tmp at 89 / 90", [(("tmp_pct",), 89)], [(("tmp_pct",), 90)], "failed", "/tmp is 90 % full"),
        ("the swap at 78 and 89 / 90", [(("swap_pct",), 89)], [(("swap_pct",), 90)], "failed", "the swap is 90 % full"),
        ("a job's unit has failed", [], [(("units_failed",), ["adopt"])], "failed", "the unit 'adopt' has failed"),
        ("a service is not running", [], [(("units_failed",), ["model"])], "failed", "the unit 'model' does not run, or stops again and again"),
        ("a unit its settings do not name has failed", [], [(("units_failed_other",), 1)], "failed", "1 unit(s) that its settings do not name have failed"),
        ("the node started 5 / 6 times in a day", [(("node_starts",), 5)], [(("node_starts",), 6)], "failed",
         "the node was started 6 times in the last day, 5 are allowed"),
        ("the node's starts not counted here / not readable", [(("node_starts",), S.NOT_HERE)], [(("node_starts",), S.STARTS_MOST + 1)], "unknown",
         "not readable: node_starts"),
        ("a job's failure after / before its last good run", [(job("adopt", "fail_at"), now - 4 * HOUR)],
         [(job("adopt", "fail_at"), now - 2 * HOUR)], "failed", "adopt: its last run failed"),
        ("a daily job 26 h ago / a second more", [(job("adopt", "ok_at"), now - 93600)], [(job("adopt", "ok_at"), now - 93601)], "failed",
         "adopt: the last good run was 26 h ago, 26 h are allowed"),
        ("a job with no good run on record", [], [(job("heal", "ok_at"), 0)], "failed", "heal: no good run on record"),
        ("the study had no model", [], [(study("result"), "no_model")], "failed", "study: its model did not answer"),
        ("the study broke off", [], [(study("result"), "cut_short")], "failed", "study: it broke off or brought nothing (6 good cycles)"),
        ("the study's record stands still while its job says done", [(study("at"), now - 93600)], [(study("at"), now - 93601)], "failed",
         "study: nothing new in its record for 26 h"),
        ("the last study ended 27 h ago, but the next is running / nothing is", [(study("result"), "running"), (job("study", "ok_at"), now - 27 * HOUR)],
         [(job("study", "ok_at"), now - 27 * HOUR)], "failed", "study: the last good run was 27 h ago, 26 h are allowed"),
        ("a study running for 26 h / a second more", [(study("result"), "running"), (study("at"), now - 93600)],
         [(study("result"), "running"), (study("at"), now - 93601)], "failed", "study: nothing new in its record for 26 h"),
        ("the model's server is loading", [], [(("model_http",), "loading")], "failed", "the model's server is still loading"),
        ("the model's server does not answer", [], [(("model_http",), "no_answer")], "failed", "the model's server does not answer"),
        ("the model's server says something odd", [], [(("model_http",), "unknown")], "unknown", "not readable: model_http"),
        ("the study's record cannot be read", [], [(study("result"), "unknown")], "unknown", "not readable: study result"),
        ("the list of updates is 8 days old / a second more", [(("sec_lists_at",), now - 8 * DAY)], [(("sec_lists_at",), now - 8 * DAY - 1)], "unknown",
         "its list of updates is 8 days old, so the count means nothing"),
        ("a study running with / without a good cycle", [(study("result"), "running")], [(study("result"), "running"), (study("cycles_ok"), 0)],
         "unknown", "study: running, no good cycle yet"),
        ("the study here, its job not", [], [(("jobs", "study"), S.NOT_HERE)], "unknown", "study: the report contradicts itself"),
        ("its job here, the study not", [], [(("study",), {"result": S.NOT_HERE, "at": None, "cycles_ok": None})], "unknown",
         "study: the report contradicts itself"))
    for name, near, over, want, reason in sides:
        a, b = one(*near), one(*over)
        check("J2 %s: fine / %s" % (name, want), a[0] == "fine" and b[0] == want and b[1] == [reason], (a, b))
    got = [one(now=now + 60 + d)[0] for d in (-121, -120, 0, 120, 121, HOUR, -HOUR)]
    check("J2 clocks 120 s apart are fine, 121 s or an hour either way unknown", got == ["unknown"] + ["fine"] * 3 + ["unknown"] * 3, got)

    broken = [(("units_failed",), ["study"]), (("swap_pct",), None)]
    got = one(*broken)
    check("J3 failed goes before unknown, and both reasons are said", got[0] == "failed" and got[1] == [
        "the unit 'study' has failed", "not readable: swap_pct"], got)
    got = one(*broken, age=901)
    check("J3 stale goes before failed, and an old value is not used", got == ("stale", ["its report is 15 min old, so the writer there "
                                                                                          "has stopped"], []), got)
    got = [T.judge(said(None, health=False), now, m, k)[0] for m, k in ((1, True), (2, True), (3, True), (9, True), (9, False))]
    check("J3 no answer: unknown twice, unreachable the third time; a machine that never gave a report is never called unreachable",
          got == ["unknown", "unknown", "unreachable", "unreachable", "unknown"], got)
    got = [T.judge(said(c), now) for c in (None, 200, 302, 403, 404, 429, 500, 503)]
    check("J3 only /health answers, or the page gives anything but a report: unknown, and it says what", {g[0] for g in got} == {"unknown"}
          and [g[1][0][11:] for g in got] == ["its node answers, but not this page", "the answer is not a report", "the page answered 302",
                                              "it refused me", "its node has no such page", "it is too busy", "the page answered 500",
                                              "it has none to show"], got)
    got = one((("sec_updates",), 3), (("node_starts",), 2), (job("adopt", "exit"), 1), (job("refine", "exit"), 4), (job("heal", "fail_at"), now - 2 * DAY),
              (job("health", "fail_at"), now - 8 * DAY), (study("result"), "skipped"))
    check("J4 fine with notes: updates, two starts of the node, an update held back, an exit code, a failure of the last 7 days, a skipped study", got == ("fine", [], [
        "3 security update(s) wait", "the node was started 2 times in the last day", "an update is held back for a person to look at", "refine: last exit code 4",
        "heal: failed 2 days ago and has worked since", "study: skipped"]), got)


# ------------------------------------------------------------------------------------------------ R, the reader

def reader(app, save):
    print("R  the reader")
    from werkzeug.serving import make_server
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    real = make_server("127.0.0.1", 0, app[0], threaded=True)            # the page itself, over a real socket
    threading.Thread(target=real.serve_forever, args=(0.05,), daemon=True).start()
    folder = tempfile.mkdtemp(dir=TMP)
    names, state = os.path.join(folder, "machines.txt"), os.path.join(folder, "logs", "tower_reports.json")

    def listed(text):
        with open(names, "w") as fh:
            fh.write(text)

    def run(*args, **more):
        with put(T, **dict({"STATE": state, "roads": lambda e: road.get(e["name"], [])}, **more)):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = T.main(list(args) + ["--list", names])
        return code, out.getvalue()

    def rows():
        with open(state, encoding="utf-8") as fh:
            return json.load(fh)["machines"]

    here = ("127.0.0.1", real.server_port)
    road = {"tower-1": [here]}
    listed("count = 2\ntower-1 = 192.0.2.11\ntower-2 = 192.0.2.12 ; off until 2099-01-01\n")
    code, text = run("--last")
    check("R1 before the first asking: exit 2, never asked", code == 2 and "never asked" in text and "fine" not in text, text)
    doc = good_tower().measure()
    save(dict(doc, sec_updates=2))
    code, text = run()
    check("R1 a good report over a real socket: exit 0, fine, with its note, and when it was asked", code == 0 and
          "tower-1 (tower T): fine since " in text and "note: 2 security update(s) wait" in text and text.startswith("asked 20"), text)
    check("R1 a machine marked off is not asked and not called fine", "tower-2: unknown" in text and "marked off until 2099-01-01, not asked" in text, text)
    code, text = run("--json")
    check("R1 as data too", code == 0 and json.loads(text)["machines"]["tower-1"]["word"] == "fine", text[:300])
    save(dict(doc, units_failed=["model"]))
    code, text = run()
    check("R1 a failed unit: exit 1 and the reason", code == 1 and "failed, not fine since" in text and "the unit 'model' does not run" in text, text)
    save(dict(doc, written_at=doc["written_at"] - DAY))
    code, text = run()
    check("R1 an old file: exit 1, stale, and not one old value", code == 1 and "stale, not fine since" in text and "24 h old" in text and
          "'model'" not in text, text)
    with put(S, time=Clock(time.time() - HOUR)):
        save(dict(good_tower(time.time() - HOUR).measure()))
        code, text = run()
    check("R1 a tower whose clock is an hour slow: exit 2, unknown", code == 2 and "its clock and mine are 60 min apart" in text, text)
    everything = text + open(state).read()
    check("R1 no address in the text or in the file", "192.0.2" not in everything and "127.0.0" not in everything)

    # answers that are no report
    def slow(h):
        for _ in range(12):
            h.wfile.write(b" ")
            time.sleep(0.1)

    odd, good = Door({"/health": reply(200, b"{}")}), dict(good_tower().measure(), state="fresh", age_s=1)
    road["tower-1"], got = [("127.0.0.1", odd.port)], {}
    for name, write in (("404", None), ("503", reply(503, {"v": 1, "state": "none"})), ("500", reply(500, good)), ("text", reply(200, b"fine")),
                        ("half", reply(200, json.dumps(good).encode()[:300])), ("a list", reply(200, [good])), ("deep", reply(200, b"[" * 8000)),
                        ("too long", reply(200, json.dumps(good).encode() + b" " * 9000)), ("no HTTP", lambda h: h.wfile.write(b"fine\n")),
                        ("sent elsewhere", reply(302, Location="http://127.0.0.1:%d/tower/status" % real.server_port)), ("slow", slow)):
        odd.pages["/tower/status"] = write or reply(404)
        got[name] = run(MACHINE_S=0.5 if name == "slow" else T.MACHINE_S)[0], rows()["tower-1"]["word"]
    check("R2 %d answers that are no report: exit 2, unknown, and a sign to another door is not followed" % len(got),
          set(got.values()) == {(2, "unknown")}, got)
    odd.pages["/tower/status"] = reply(200, good)
    with put(T, json=types.SimpleNamespace(loads=too_deep, load=too_deep)):
        got = T.ask("127.0.0.1", odd.port, "/tower/status", time.monotonic() + 9), T._load(state)["asked_at"]
    check("R2 nested too deep for the parser: no report, and a note of the last asking like that is none", got == ((200, None), 0), got)
    check("R2 the other way: the same server with a report is fine", (run()[0], rows()["tower-1"]["word"]) == (0, "fine"), rows())

    # silence
    road["tower-1"], got, t0 = [("127.0.0.1", closed_port())], [], int(time.time())
    for i in range(3):
        got.append((run(ROAD_S=0.3, time=Clock(t0 + 600 * i))[0],) + tuple(rows()["tower-1"][k] for k in ("word", "misses", "since")))
    check("R3 nobody answers: unknown, unknown, then unreachable, and not fine since the first of the three", got == [
        (2, "unknown", 1, t0), (2, "unknown", 2, t0), (1, "unreachable", 3, t0)], got)
    road["tower-1"] = [here]
    save(good_tower().measure())
    got = run()[0], rows()["tower-1"]
    check("R3 the road back: fine at once, and the count starts again", got[0] == 0 and got[1]["word"] == "fine" and got[1]["misses"] == 0, got)
    listed("count = 2\ntower-1 = 192.0.2.11\ntower-3 = 192.0.2.13\n")
    mute = Door(dict.fromkeys(("/tower/status", "/health"), lambda h: None))              # hangs up without a word, at once
    road["tower-3"] = [("127.0.0.1", mute.port)]
    code, text = run()
    check("R3 a machine that never gave a report is said, and is no alarm", code == 0 and "tower-3: unknown" in text and
          "no answer, and it never gave a report" in text and mute.asked == ["/tower/status", "/health"], (text, mute.asked))
    both = Door({"/tower/status": reply(403)})
    road["tower-1"] = [("127.0.0.1", both.port), here]
    got = run()[0], rows()["tower-1"]["word"], both.asked
    check("R3 refused on one road, the report on the next: the report counts", got == (0, "fine", ["/tower/status"]), got)

    # when nobody asks
    odd.asked.clear()
    road["tower-1"], road["tower-3"] = [("127.0.0.1", odd.port)], []
    run()
    asked, at_ = len(odd.asked), json.load(open(state))["asked_at"]
    got = {}
    for name, later in (("now", 0), ("half an hour", 1800), ("a second more", 1801), ("a day", DAY), ("the clock set back", -HOUR)):
        code, text = run("--last", time=Clock(at_ + later))
        got[name] = (code, ": fine since" in text, "not asked since " + T._when(at_) in text)
    check("R4 --last asks nobody; the words stand for half an hour, then 'not asked since ...' and nothing reads as fine", got == {
        "now": (0, True, False), "half an hour": (0, True, False), "a second more": (2, False, True), "a day": (2, False, True),
        "the clock set back": (2, False, True)} and len(odd.asked) == asked, got)
    with put(T, roads=lambda e: road.get(e["name"], [])):
        for every, want in ((600, 0), (0, 1)):
            before = len(odd.asked)
            T.look(every, names, state)
            got[every] = len(odd.asked) - before == want
    check("R4 look(600) leaves a younger asking alone, look(0) asks", got[600] and got[0], got)
    whole, got = open(state, encoding="utf-8").read(), {}
    for name, text in (("empty", ""), ("half", whole[:len(whole) // 2]), ("a list", "[]"), ("no rows", '{"asked_at": %d}' % time.time()),
                       ("a word of its own", whole.replace('"fine"', '"splendid"')), ("a text for a number", whole.replace('"misses": 0', '"misses": "0"'))):
        with open(state, "w", encoding="utf-8") as fh:
            fh.write(text)
        code, text = run("--last")
        got[name] = code, "never asked" in text, "fine" in text
    check("R4 a damaged note of the last asking, %d kinds: never asked, never fine" % len(got), set(got.values()) == {(2, True, False)}, got)

    before = len(odd.asked)
    got = {}
    for name, text in (("damaged", "count = 3\ntower-1 = 192.0.2.11\n"), ("empty", "")):
        listed(text)
        got[name] = run()
    os.remove(names)
    got["none"] = run()
    check("R5 no list, or a damaged one: exit 2, it says so, and nobody is asked", all(c == 2 and "list" in t and "fine" not in t for c, t in got.values())
          and len(odd.asked) == before, got)
    entry = {"name": "x", "addrs": [("192.0.2.5", None), ("127.0.0.1", 15001), ("tower.example", 5101), ("localhost", 5001), (friend(), 5001)]}
    got = T.roads(entry)
    check("R5 the page is one port below the peer port, a tunnel on this computer is no road, a local address comes last",
          got == [("tower.example", 5100), (friend(), 5000), ("192.0.2.5", 5000)], got)
    tunnel = T.ask_machine({"name": "x", "addrs": [("127.0.0.1", odd.port + 1)]})
    got = T.judge(tunnel, time.time(), 9), len(odd.asked) == before
    check("R5 ...and a machine with nothing but a tunnel was not asked, which is not the same as silent", got == (
        ("unknown", ["not asked: no address on the list leads to its page"], []), True), got)

    # what the highway would be told
    base = dict(T.BLANK, node="T", report_at=1, since=5000)
    say = lambda after, lasting=0, **m: tuple(map(len, T.trouble({"asked_at": 5000 + after, "why": None, "machines": {"tower-1": dict(base, **m)}}, lasting)))  # noqa: E731
    got = [say(0, 600, word="failed"), say(599, 600, word="failed"), say(600, 600, word="failed"), say(0, word="stale"), say(DAY - 1, word="unknown"),
           say(DAY, word="unknown"), say(9 * DAY, word="fine"), say(9 * DAY, word="failed", off=True), say(9 * DAY, word="failed", report_at=0)]
    check("R6 trouble: only what lasts, an unknown that lasts a day, nothing from a machine marked off or never heard to report", got == [
        (0, 1), (0, 1), (1, 0), (1, 0), (0, 1), (1, 0), (0, 0), (0, 1), (0, 1)], got)
    bad, _unsure = T.trouble({"asked_at": 6000, "why": None, "machines": {"tower-1": dict(base, word="failed", why=["the disk is 95 % full"])}})
    check("R6 ...and it names the tower by its letter only", len(bad) == 1 and bad[0].startswith(
        "tower T: failed: the disk is 95 % full (not fine since ") and "tower-1" not in bad[0], bad)
    for door in (odd, both, mute):
        door.close()
    real.shutdown()


# ------------------------------------------------------------------------------------------------ D, the days

def days():
    print("D  the days")
    t0 = 1796688000                                                      # some midnight, 2026-12-08 UTC
    study = lambda d: t0 + d * DAY + 2 * HOUR                             # noqa: E731  the study starts at two in the morning

    def tower(kind):
        """Five days: a good one, bad ones, good ones again. (tower, when it went wrong, the next success). The success is the
        first good cycle, or the end of the next good run where the job itself had failed."""
        t, bad = Tower(t0), {"gives up": (1,), "no model": (1, 2), "unit fails": (1,), "nothing starts": (1, 2, 3)}[kind]
        length = 240 * 60 + 30                                            # a good study: 60 cycles of four minutes
        t.runs.append((study(-1) + length, "study", "done"))
        for d in range(5):
            start, wrong = study(d), d in bad
            if wrong and kind == "nothing starts":
                continue
            if wrong and kind == "no model":
                t.days.append((start, {"skipped": "model not answering"}))
                end = start + 60
            else:
                t.days.append((start, {"result": "studying"}))
                good = {"gives up": 2, "unit fails": 3}[kind] if wrong else 60
                t.cycles += [(start + 240 * i, {"ok": i <= good}) for i in range(1, (good + 5 if wrong and kind == "gives up" else good) + 1)]
                end = start + 240 * (good + (5 if wrong and kind == "gives up" else 0)) + 30
            t.running.append(("study", start, end))
            t.runs.append((end, "study", "failed" if wrong and kind == "unit fails" else "done"))
        t.runs += [(t0 + 3 * HOUR + d * DAY, c, "done") for d in range(-1, 5) for c in ("adopt", "backup")]
        t.every = {"refine": 900, "health": 120, "heal": 120, "watch": 900}
        first = {"gives up": study(1) + 240 * 7 + 30, "no model": study(1) - 1, "unit fails": study(1) + 240 * 3 + 30,
                 "nothing starts": study(0) + 93600}[kind]
        return t, first, study(max(bad) + 1) + (length if kind == "unit fails" else 240)

    for kind, name in (("gives up", "8 December, five bad cycles and exit 0"), ("no model", "19 to 20 December, two mornings without a model"),
                       ("unit fails", "the unit itself fails"), ("nothing starts", "the timer has died, so nothing fails at all")):
        t, first, again = tower(kind)
        got, failed_said = [], []
        for t.now in list(range(study(0), study(4) + 5 * HOUR, HOUR)) + [first - 1, first + 1, again - 1, again + 1]:
            t.failed = ["unit-study.service"] if kind == "unit fails" and first <= t.now < study(2) else []
            word = judged(t.measure(model_http=lambda model: "ok"))[0]    # the server is part W6's; here it is asked 400 times
            inside = first < t.now < again
            got.append(word == "fine" or (word == "unknown" and any(a <= t.now < a + 240 for _c, a, _b in t.running)) if not inside else word != "fine")
            failed_said.append(word == "failed") if inside and not any(a <= t.now < b for _c, a, b in t.running) else None
        check("D1 %s: never fine from then until the next good cycle, fine before and after (%d moments)" % (name, len(got)), all(got), got.count(False))
        check("D1 ...and 'failed' at every moment of that time when no study is running (%d)" % len(failed_said), len(failed_said) > 20 and all(failed_said),
              failed_said.count(False))

    got = []
    for hour in range(-1, 49):                                            # it dies from midnight to midnight and is repaired then
        t = good_tower(t0 + hour * HOUR)
        t.runs += [(t0 + 1440 * i, "node", "done") for i in range(60)]
        got += [hour] * (judged(t.measure(model_http=lambda model: "ok"))[0] == "failed")
    check("D2 a node that dies every 20 minutes and is back 4 minutes later: 'failed' at every full hour from its sixth start on, and after "
          "the repair until fewer than six are younger than a day", got == list(range(2, 46)), got)


def main():
    t0 = time.monotonic()
    path = os.path.join(TMP, "node", "status.json")
    os.makedirs(os.path.dirname(path))
    try:
        writer()
        with put(S, PATH=path):
            app = mounted()
            get, save = page(app, path)
            word(get, save)
            reader(app, save)
        days()
    finally:
        MODEL.close()
        shutil.rmtree(TMP, ignore_errors=True)
    print("\nTWR1: %d/%d passed%s (%.0f s)" % (n_ok, n_ok + n_bad, ", %d NOT RUN here: they need Linux" % n_skip if n_skip else "", time.monotonic() - t0))
    return 1 if n_bad else 0


if __name__ == "__main__":
    sys.exit(main())

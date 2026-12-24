#!/usr/bin/env python3
"""A592 -- a question to the public judge job is sealed, and nothing of it or its answer can be read there.

Runs the REAL steps of .github/workflows/judge.yml ("Check the request", "Answer", "Show the server log on
failure") under bash, with the real covenant_github_judge.ask on the other side and a stub model server between
them. A small stand-in for GitHub refuses inputs the workflow does not declare, prints each step's env as the
real log does (the secret masked), and keeps everything a stranger could read: log, summary, files, artifact.
Planted sentences are then searched for in all of it, plainly and in the encodings they could hide in.
Every key is made here and thrown away. No network, no model, no real key.
"""
import base64
import contextlib
import hashlib
import http.server
import importlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
from pathlib import Path

os.environ.setdefault("COVENANT_QUIET", "1")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tools"))

try:
    from cryptography.hazmat.primitives import hpke                 # noqa: F401
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
except ImportError:
    print("NO RESULT: this Python's cryptography package has no HPKE; run it with the project's .venv")
    sys.exit(2)

import covenant_github_judge as GH          # noqa: E402
import covenant_judge_seal as SEAL          # noqa: E402

YML = HERE / ".github" / "workflows" / "judge.yml"
REPO = "someone/covenant"
Q_CANARY, S_CANARY, A_CANARY = "quokka lantern owes 412", "marmoset rule nine", "the answer names heron"
QUESTION = "He wrote: \u201c%s\u201d \U0001F33E\nand a second line." % Q_CANARY
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("  [%s] %s%s" % ("ok" if ok else "FAIL", name, "" if ok else "  <- %s" % str(detail)[:600]), flush=True)


def bash():
    if os.name != "nt":
        return "bash"
    root, found = os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows")), []
    git = shutil.which("git")
    if git:
        for up in Path(git).resolve().parents:                       # inside a hook git is found deeper down (libexec/git-core)
            found += [up / "bin" / "bash.exe", up / "usr" / "bin" / "bash.exe"]
    for c in found:
        if c.is_file() and not os.path.normcase(str(c)).startswith(root):
            return str(c)
    print("NO RESULT: no POSIX shell beside git on this machine, so the workflow's steps were not run")
    sys.exit(2)


SHELL = bash()


# ---------------------------------------------------------------- the workflow, read as text
def step(name, yml):
    part = yml.split("      - name: %s\n" % name, 1)[1]
    part = re.split(r"\n      (?:- name:|# )", part, maxsplit=1)[0]
    run = textwrap.dedent(part.split("        run: |\n", 1)[1])
    env = dict(re.findall(r"^          (\w+): (\$\{\{.*)$", part.split("        run: |\n", 1)[0], re.M))
    return run, env


def declared_inputs(yml):
    block = yml.split("    inputs:\n", 1)[1].split("\npermissions:", 1)[0]
    return set(re.findall(r"^      (\w+):$", block, re.M))


class Model(http.server.BaseHTTPRequestHandler):
    """The stub model server. `mode` picks what it says; every body it was sent is kept in `asked`."""
    mode, asked, log = "answer", [], None

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Model.asked.append(body)
        said = "%s, because he wrote %s" % (A_CANARY, body["messages"][-1]["content"])
        if Model.log:                                                # a real server may quote the prompt in its log
            with open(Model.log, "a", encoding="utf-8") as fh:
                fh.write("parse error near: %s\n" % said)
        code, raw = 200, json.dumps({"choices": [{"message": {"content": said}, "finish_reason": "stop"}]}).encode()
        if Model.mode == "http500":
            code, raw = 500, json.dumps({"error": {"message": said}}).encode()
        elif Model.mode == "notjson":
            raw = said.encode()
        elif Model.mode == "wrongshape":
            raw = json.dumps({"choices": [{"message": said}]}).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


class GitHub:
    """What the caller meets instead of api.github.com, running the workflow's own steps."""

    def __init__(self, port, secret="", yml=None, tamper=None):
        self.port, self.secret, self.tamper = port, secret, tamper
        self.yml = yml if yml is not None else YML.read_text(encoding="utf-8")
        self.sent, self.public, self.answer, self.ok, self.dir = [], "", None, None, None

    def req(self, path, tok, data=None, method=None, timeout=30):
        if path.endswith("/dispatches"):
            inputs = data["inputs"]
            self.sent.append(inputs)
            extra = sorted(set(inputs) - declared_inputs(self.yml))
            if extra:
                raise RuntimeError("GitHub answered HTTP 422 on %s: {\"message\": \"Unexpected inputs provided: %s\"}" % (path, extra))
            self.run_job(dict({"sealed": "", "prompt_b64": "", "system_b64": "", "json_only": "false"}, **inputs))
            return 204, {}
        if "/runs?" in path:
            return 200, {"workflow_runs": [{"id": 1, "name": "judge %s" % self.sent[-1]["tag"], "html_url": "u"}]}
        return 200, {"status": "completed", "conclusion": "success" if self.ok else "failure", "html_url": "u"}

    def run_step(self, name, inputs):
        run, env_map = step(name, self.yml)
        run = run.replace("127.0.0.1:8080", "127.0.0.1:%d" % self.port)
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH",)}
        shown = []
        for k, expr in env_map.items():
            def value(m):
                e = m.group(1).strip()
                neg = e.endswith(" != ''")
                e = e[:-6].strip() if neg else e
                v = {"runner.temp": self.dir, "secrets.COVENANT_JUDGE_KEY": self.secret}.get(e)
                v = inputs[e[7:]] if e.startswith("inputs.") else v
                if v is None:
                    raise AssertionError("the test does not know the expression %r" % e)
                return ("true" if v else "false") if neg else v
            env[k] = re.sub(r"\$\{\{(.*?)\}\}", value, expr)
            shown.append("  %s: %s" % (k, env[k].replace(self.secret, "***") if self.secret else env[k]))
        summary = os.path.join(self.dir, "summary.md")
        env.update(GITHUB_STEP_SUMMARY=summary, RUNNER_TEMP=self.dir, PY=sys.executable, PYTHONIOENCODING="utf-8", PYTHONUTF8="1",
                   GGUF_REV="r", GGUF_SHA256="s", LLAMA_TARBALL_SHA256="t", LLAMA_BUILD="b", GGUF_REPO="g", GGUF_FILE="f")
        p = subprocess.run([SHELL, "-e", "-c", 'python3() { "$PY" "$@"; }\n' + run], cwd=self.dir, env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        self.public += "== %s\n%s\n%s\n%s\n" % (name, "\n".join(shown), p.stdout, p.stderr)
        return p.returncode == 0

    def run_job(self, inputs):
        self.dir, self.public, self.answer = tempfile.mkdtemp(prefix="a592j_"), "", None
        for f, n in (("t_start", "100"), ("t_pulled", "110"), ("t_ready", "120"), ("log_before", "1")):
            Path(self.dir, f).write_text(n + "\n")
        Path(self.dir, "llama.log").write_text("server started\n")
        Model.log = os.path.join(self.dir, "llama.log")
        if self.tamper:
            inputs = self.tamper(inputs)
        self.ok = self.run_step("Check the request", inputs) and self.run_step("Answer", inputs)
        if not self.ok:
            self.run_step("Show the server log on failure", inputs)
        for f in sorted(os.listdir(self.dir)):                       # every file the job left, but the server's own raw log,
            if f != "llama.log":                                     # which is on the runner only and is checked by name below
                self.public += "== file %s\n%s\n" % (f, Path(self.dir, f).read_text(encoding="utf-8", errors="replace"))
        a = Path(self.dir, "answer.json")
        self.answer = json.loads(a.read_text(encoding="utf-8")) if a.exists() else None


def found(public, *needles):
    """Which planted words can be read in `public`: as they are, or as base64 (any alignment), hex or JSON escapes."""
    hits = []
    squeezed = re.sub(r"\s+", "", public)
    for n in needles:
        raw = n.encode("utf-8")
        forms = [n, json.dumps(n)[1:-1], raw.hex(), hashlib.sha256(raw).hexdigest()[:16]]
        for pad in range(3):
            e = base64.b64encode(b"\0" * pad + raw).decode()
            forms.append(e[{0: 0, 1: 2, 2: 3}[pad]:-4])
        hits += [n for f in forms if f in public or f in squeezed][:1]
    return hits


@contextlib.contextmanager
def world(gh, key_file=None):
    saved = (GH._req, GH.artifact, GH.token, SEAL.PUBLIC_KEY_FILE, dict(GH._CACHE), {k: os.environ.get(k) for k in ENV})
    GH._req, GH.artifact, GH.token = gh.req, (lambda tok, rid, tag: gh.answer and dict(gh.answer)), (lambda: "t")
    SEAL.PUBLIC_KEY_FILE = str(key_file or os.path.join(tempfile.gettempdir(), "a592-no-such-key.json"))
    GH._CACHE.clear()
    for k in ENV:
        os.environ.pop(k, None)
    os.environ["COVENANT_GITHUB_REPO"] = REPO
    try:
        yield
    finally:
        GH._req, GH.artifact, GH.token, SEAL.PUBLIC_KEY_FILE = saved[:4]
        GH._CACHE.clear()
        GH._CACHE.update(saved[4])
        for k, v in saved[5].items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


ENV = ("COVENANT_GITHUB_REPO", "COVENANT_JUDGE_REQUIRE_SEAL")


def ask(gh, key_file=None, **kw):
    """(answer or None, the error's words, what was printed to stderr)."""
    err = io.StringIO()
    with world(gh, key_file), contextlib.redirect_stderr(err):
        os.environ.update(kw.pop("env", {}))
        try:
            return GH.ask(kw.pop("prompt", QUESTION), kw.pop("system", "Obey %s." % S_CANARY), **kw), "", err.getvalue()
        except Exception as e:                                       # noqa: BLE001
            return None, "%s: %s" % (type(e).__name__, e), err.getvalue()


def make_key(folder, repo=REPO):
    k = X25519PrivateKey.generate()
    raw = k.public_key().public_bytes_raw()
    f = Path(folder, "pub-%s.json" % os.urandom(3).hex())
    f.write_text(json.dumps({"repo": repo, "alg": SEAL.ALG, "key_id": SEAL.key_id(raw), "public_b64": base64.b64encode(raw).decode()}))
    return base64.b64encode(k.private_bytes_raw()).decode(), f


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")       # a failing check may print the question's emoji
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port, tmp = srv.server_address[1], tempfile.mkdtemp(prefix="a592k_")
    secret, pub = make_key(tmp)
    planted = (Q_CANARY, S_CANARY, A_CANARY)

    print("A -- a sealed question, all the way there and back")
    g = GitHub(port, secret)
    ans, why, err = ask(g, pub, json_only=True)
    want = "%s, because he wrote %s" % (A_CANARY, QUESTION)
    check("A1 the caller gets the model's whole answer back", ans is not None and ans["content"] == want and ans["sealed"] is True, (why, g.public[-600:]))
    check("A2 the model was given exactly the question, the system text and the JSON setting",
          Model.asked[-1]["messages"] == [{"role": "system", "content": "Obey %s." % S_CANARY}, {"role": "user", "content": QUESTION}]
          and "response_format" in Model.asked[-1], Model.asked[-1:])
    check("A3 nothing planted is readable in the log, the env printout, the summary, any file or the artifact", found(g.public, *planted) == [], found(g.public, *planted))
    check("A4 nor in what was sent to GitHub, which carries only the tag, the model and the sealed question",
          found(json.dumps(g.sent), *planted) == [] and sorted(g.sent[0]) == ["model", "sealed", "tag"], g.sent and sorted(g.sent[0]))
    fp = hashlib.sha256(QUESTION.encode()).hexdigest()[:16]
    check("A5 no fingerprint of the question is public either (a guess could be tested against it)", fp not in g.public and ans and ans["prompt_sha256"] == fp)
    check("A6 the times and lengths are still readable", all(k in g.public for k in ("seconds_answer", "seconds_to_model", '"prompt_chars": %d' % len(QUESTION), "finish_reason")))
    check("A7 the private key is in nothing the job printed or wrote", secret not in g.public)
    g2 = GitHub(port, secret)
    ask(g2, pub, json_only=True)
    check("A8 the same question sealed twice looks different each time", g.sent[0]["sealed"].split(".")[2][:44] != g2.sent[0]["sealed"].split(".")[2][:44])
    window = [{"role": "system", "content": "s " + S_CANARY}, {"role": "user", "content": Q_CANARY}]
    g3 = GitHub(port, secret)
    ans3, why3, _ = ask(g3, pub, prompt="", system="", messages=window)
    check("A9 a chat window arrives whole and leaves nothing readable", ans3 is not None and Model.asked[-1]["messages"] == window and found(g3.public, *planted) == [], why3)

    print("B -- wrong key, altered text, another run's tag: all refused, and nothing is shown")
    other_secret, other_pub = make_key(tmp)
    g = GitHub(port, other_secret)
    n = len(Model.asked)
    ans, why, _ = ask(g, pub)
    check("B1 a job holding another key refuses and names both key ids", ans is None and "is sealed to key" in g.public and len(Model.asked) == n, g.public[-400:])
    check("B1 ...and the caller's error names the secret the repository needs", "COVENANT_JUDGE_KEY" in why, why)

    def relabel(i):
        v, _k, box = i["sealed"].split(".")
        return dict(i, sealed="%s.%s.%s" % (v, SEAL.key_id(X25519PrivateKey.from_private_bytes(base64.b64decode(other_secret)).public_key().public_bytes_raw()), box))
    g = GitHub(port, other_secret, tamper=relabel)
    ans, why, _ = ask(g, pub)
    check("B2 with the key id forged to match, the wrong key still opens nothing", ans is None and "does not open" in g.public and len(Model.asked) == n, g.public[-400:])

    def flip(at):
        def t(i):
            v, k, box = i["sealed"].split(".")
            b = bytearray(base64.b64decode(box))
            b[at] ^= 1
            return dict(i, sealed="%s.%s.%s" % (v, k, base64.b64encode(bytes(b)).decode()))
        return t
    for at, what in ((5, "the one-time key"), (60, "the text"), (-1, "the seal at the end")):
        g = GitHub(port, secret, tamper=flip(at))
        ans, why, _ = ask(g, pub)
        check("B3 one bit changed in %s is refused" % what, ans is None and not g.ok and len(Model.asked) == n and found(g.public, *planted) == [], g.public[-300:])
    g = GitHub(port, secret, tamper=lambda i: dict(i, tag=i["tag"] + "x"))
    ans, why, _ = ask(g, pub)
    check("B4 a sealed question moved to another run's tag is refused", ans is None and "belongs to another run" in g.public and len(Model.asked) == n, g.public[-300:])
    g = GitHub(port, secret, tamper=lambda i: dict(i, model="gemma2:2b"))
    ans, why, _ = ask(g, pub)
    check("B5 the same question pointed at another model is refused", ans is None and "another model" in g.public and len(Model.asked) == n, g.public[-300:])

    print("C -- the answer, on the way back")
    box, once = SEAL.seal_question(base64.b64decode(json.loads(pub.read_text())["public_b64"]), "t1", "m", "q")

    def sealed_answer(tag, to=None, body=None):
        s = SEAL._suite().encrypt(json.dumps(body or {"content": "c", "prompt_sha256": "p"}).encode(), (to or once).public_key(), info=SEAL.ANSWER_INFO + tag.encode())
        return base64.b64encode(s).decode()

    def refused(blob, key=once, tag="t1"):
        try:
            SEAL.open_answer(blob, key, tag)
            return False
        except SEAL.SealError:
            return True
    good = sealed_answer("t1")
    bad = bytearray(base64.b64decode(good)); bad[-1] ^= 1
    check("C1 the right answer opens", SEAL.open_answer(good, once, "t1")["content"] == "c")
    check("C2 an altered answer, one for another run, one sealed to someone else, one without its fields, and noise are refused",
          refused(base64.b64encode(bytes(bad)).decode()) and refused(sealed_answer("t2")) and refused(sealed_answer("t1", X25519PrivateKey.generate()))
          and refused(sealed_answer("t1", body={"content": "c"})) and refused("not base64!") and refused(""))
    check("C3 someone else's one-time key does not open it", refused(good, X25519PrivateKey.generate()))

    class Clear(GitHub):
        def run_job(self, inputs):
            super().run_job(inputs)
            self.answer = {"tag": inputs["tag"], "content": "readable", "prompt_sha256": hashlib.sha256(QUESTION.encode()).hexdigest()[:16]}
    ans, why, _ = ask(Clear(port, secret), pub)
    check("C4 a job that answers a sealed question in the clear is refused", ans is None and "in the clear" in why, why)

    print("D -- the job fails: the reason is given, the words are not")
    for mode in ("http500", "notjson", "wrongshape"):
        Model.mode = mode
        g = GitHub(port, secret)
        ans, why, _ = ask(g, pub)
        raw = Path(g.dir, "llama.log").read_text(encoding="utf-8")
        check("D1 %s: it fails, says where, and shows nothing planted; the server's log is cut before the question" % mode,
              ans is None and "::error::judge: failed while" in g.public and found(g.public, *planted) == []
              and found(raw, Q_CANARY) and "server started" in g.public, (g.public[-500:], found(g.public, *planted)))
    Model.mode = "answer"

    print("E -- no key, a fork, a damaged key, an old library")
    g = GitHub(port, "")
    ans, why, err = ask(g)
    old_inputs = {"tag": g.sent[0]["tag"], "model": GH.DEFAULT_MODEL, "prompt_b64": base64.b64encode(QUESTION.encode()).decode(),
                  "system_b64": base64.b64encode(("Obey %s." % S_CANARY).encode()).decode(), "json_only": "false"}
    check("E1 without a key a caller works as before, sending exactly what it always sent", ans is not None and ans["content"] == want and ans["sealed"] is False and g.sent == [old_inputs], (why, g.public[-500:]))
    check("E2 ...and says out loud that anyone can read it", "NOT sealed" in err and "read by anyone" in err, err)
    check("E3 control: the search DOES find the planted words in that readable run, so A3 is measuring", found(g.public, *planted) == list(planted), found(g.public, *planted))
    check("E4 control: it finds them in the env printout alone, as base64", found(g.public.split("== Answer")[1].split("JUDGE_KEY")[0], Q_CANARY) == [Q_CANARY])
    g = GitHub(port, "")
    ans, why, _ = ask(g, env={"COVENANT_JUDGE_REQUIRE_SEAL": "1"})
    check("E5 COVENANT_JUDGE_REQUIRE_SEAL=1 and no key: nothing is sent", ans is None and g.sent == [] and "not sent" in why, why)
    g = GitHub(port, "")
    ans, why, _ = ask(g, pub)
    check("E6 a repository with the public key and no secret (a fork, or the secret not added yet) says so plainly before fetching anything",
          ans is None and "has no COVENANT_JUDGE_KEY secret" in g.public and "judge_seal_keygen.py" in g.public and "== Answer" not in g.public, g.public[-400:])
    _s, foreign = make_key(tmp, repo="owner/other")
    g = GitHub(port, "")
    ans, why, err = ask(g, foreign)
    check("E7 a key that belongs to another repository is not used, and the notice says whose it is", ans is not None and ans["sealed"] is False and "belongs to owner/other" in err, (why, err))
    good_file = json.loads(pub.read_text())
    damaged = {"cut short": "{", "another key's id": json.dumps(dict(good_file, key_id="0" * 16)), "31 bytes": json.dumps(dict(good_file, public_b64=base64.b64encode(b"x" * 31).decode())),
               "no repository": json.dumps({k: v for k, v in good_file.items() if k != "repo"}), "a list": "[]", "empty": ""}
    leaks = []
    for what, text in damaged.items():
        f = Path(tmp, "damaged.json"); f.write_text(text)
        g = GitHub(port, secret)
        ans, why, _ = ask(g, f)
        if ans is not None or g.sent or "SealError" not in why:
            leaks.append((what, why))
    check("E8 a damaged key file (%d ways) stops the question; it never falls back to sending it readable" % len(damaged), leaks == [], leaks)
    real = sys.modules["cryptography.hazmat.primitives.hpke"]
    parent = importlib.import_module("cryptography.hazmat.primitives")
    sys.modules["cryptography.hazmat.primitives.hpke"] = None
    del parent.hpke
    try:
        g = GitHub(port, secret)
        ans, why, _ = ask(g, pub)
    finally:
        sys.modules["cryptography.hazmat.primitives.hpke"] = real
        parent.hpke = real
    check("E9 a Python whose library cannot seal sends nothing and says what to run instead", ans is None and g.sent == [] and ".venv" in why, why)
    g = GitHub(port, secret, tamper=lambda i: dict(i, prompt_b64="eA=="))
    check("E10 a request with both forms, or with neither, is refused before anything else",
          ask(g, pub)[0] is None and "not both" in g.public and ask(GitHub(port, secret, tamper=lambda i: dict(i, sealed="")), pub)[0] is None)

    print("F -- landing order, both ways")
    yml = YML.read_text(encoding="utf-8")
    old_yml = re.sub(r"      sealed:\n(?:        .*\n)+", "", yml)       # a workflow that does not declare `sealed`
    check("F0 the stand-in for the old workflow really lacks the new input", declared_inputs(yml) - declared_inputs(old_yml) == {"sealed"}, declared_inputs(old_yml))
    g = GitHub(port, "", yml=old_yml)
    ans, why, _ = ask(g)
    check("F1 callers first, no key yet: accepted by a workflow that does not know `sealed`", g.sent == [dict(old_inputs, tag=g.sent[0]["tag"])] and "422" not in why, why)
    g = GitHub(port, "", yml=old_yml)
    ans, why, _ = ask(g, pub)
    check("F2 callers and key first, workflow old: refused with the order to land in, and nothing goes out readable",
          ans is None and "Land the workflow first" in why and found(json.dumps(g.sent), *planted) == [], why)
    g = GitHub(port, secret)
    with world(g):
        GH._req("/x/dispatches", "t", {"ref": "main", "inputs": dict(old_inputs, tag="old")})
    check("F3 workflow and secret first, caller old: its readable question is answered as before, with every key it reads",
          g.ok and g.answer["content"] == want and g.answer["prompt_sha256"] == fp and "sealed_answer" not in g.answer
          and {"tag", "model", "place", "seconds_answer", "seconds_to_ollama", "seconds_to_model", "content", "prompt_chars", "prompt_sha256", "finish_reason", "runtime"} <= set(g.answer), g.answer)

    print("G -- the callers that carry his words, and no second way out")
    import covenant_chat as CHAT
    import covenant_route as ROUTE
    g = GitHub(port, secret)
    with world(g, pub), contextlib.redirect_stdout(io.StringIO()):
        got = CHAT._ask_runner([{"role": "system", "content": "s"}, {"role": "user", "content": Q_CANARY}])
    check("G1 the chat's turn goes sealed", got["content"].startswith(A_CANARY) and list(g.sent[0]) == ["tag", "model", "sealed"] and found(g.public, *planted) == [])
    g = GitHub(port, secret)
    with world(g, pub):
        _o, raw, view = ROUTE.ask("TASK: " + Q_CANARY)
    check("G2 the router's task goes sealed, and its log line says so", raw.startswith(A_CANARY) and view["sealed"] is True and "sealed" in g.sent[0] and found(g.public, *planted) == [])
    import covenant_judge_defer as JD
    g = GitHub(port, secret)
    j = JD.DeferringJudge(judge_id="local:0", index=0)
    j.policy = {"primary": "ollama", "github_when_local_down": True, "local_in_chain": False}
    n = len(Model.asked)
    with world(g, pub), contextlib.redirect_stderr(io.StringIO()):
        j.evaluate({"message": Q_CANARY}, ["p"])
    check("G3 the gate's fallback, were it switched on, goes sealed", len(Model.asked) == n + 1 and "sealed" in g.sent[0]
          and Q_CANARY in json.dumps(Model.asked[-1]) and found(g.public, *planted) == [], (g.sent, g.public[-300:]))
    ls = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "*.py"], cwd=str(HERE), capture_output=True, text=True, encoding="utf-8")
    doors = sorted(f for f in ls.stdout.split() if not f.startswith((".trash/", "test_", "ops/", "pending-"))
                   and re.search(r"actions/workflows/[^\"']*dispatches|prompt_b64", (HERE / f).read_text(encoding="utf-8", errors="replace")))
    check("G4 the only code that starts a workflow is the sealed one and the phone build's (which sends no text)",
          ls.returncode == 0 and doors == ["covenant_github_judge.py", "covenant_highway.py"], doors)

    print("K -- the tool that makes the pair")
    import judge_seal_keygen as KG
    out, d = io.StringIO(), tempfile.mkdtemp(prefix="a592g_")
    pfile, ufile = os.path.join(d, "private.txt"), os.path.join(d, "public.json")
    with contextlib.redirect_stdout(out):
        rc = KG.main(["--private-out", pfile, "--public-out", ufile, "--repo", REPO])
        again = KG.main(["--private-out", pfile + "2", "--public-out", ufile, "--repo", REPO])
        inside = KG.main(["--private-out", str(HERE / "ops" / "a592-never.txt"), "--public-out", ufile + "2", "--repo", REPO])
        over = KG.main(["--private-out", pfile, "--public-out", ufile + "3", "--repo", REPO])
    private = Path(pfile).read_text().strip()
    stray = HERE / "ops" / "a592-never.txt"
    was_written = stray.exists()
    if was_written:
        stray.unlink()                                               # a throwaway key this suite's own failure left behind
    check("K1 it prints the public half and never the private one", rc == 0 and json.loads(Path(ufile).read_text())["public_b64"] in out.getvalue() and private not in out.getvalue())
    check("K2 it refuses to replace a key, to write the private half into a checkout, or over a file",
          (again, inside, over) == (2, 2, 2) and not was_written and sorted(os.listdir(d)) == ["private.txt", "public.json"], (again, inside, over, os.listdir(d)))
    g = GitHub(port, private)
    ans, why, _ = ask(g, ufile)
    check("K3 the pair it made works from end to end", ans is not None and ans["content"] == want and ans["sealed"] is True, why)

    srv.shutdown()
    print("\nA592 sealed judge: %d/%d passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())

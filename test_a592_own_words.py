#!/usr/bin/env python3
"""A592 -- his words never reach the public judge job, sealed or not; they are asked on his own machines.

The one door (covenant_github_judge) refuses any text its caller has not declared public. The chat, the roundtable, the
router, the alignment set and the gate's last step are run for real with a planted sentence in them, with and without a
key for the public job, and with his machines up, half up and down. Three stand-ins only: GitHub (a recorder: nothing
sent is the result), TETSU (a loopback server that keeps what it was asked), and the model on this machine (a
recorder; for F7 a loopback server, asked by the real keeper). The callers whose text is public are run too, and must
still get their answers. No network, no model.
"""
import ast
import base64
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ.setdefault("COVENANT_QUIET", "1")
os.environ["COVENANT_MODEL_NO_TRIM"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__)) or "."
sys.path.insert(0, HERE)
TMP = tempfile.mkdtemp(prefix="a592w_")
os.environ["COVENANT_TETSU_DOORS"] = os.path.join(TMP, "doors.json")

import covenant_align_set as ALIGN              # noqa: E402
import covenant_chat as CHAT                    # noqa: E402
import covenant_distill as X                    # noqa: E402
import covenant_github_judge as GH              # noqa: E402
import covenant_judge_seal as SEAL              # noqa: E402
import covenant_model as CM                     # noqa: E402
import covenant_moltbook_release as MR          # noqa: E402
import covenant_own_places as OWN               # noqa: E402
import covenant_redteam as RED                  # noqa: E402
import covenant_roundtable_local as TABLE       # noqa: E402
import covenant_route as ROUTE                  # noqa: E402
import covenant_study as STUDY                  # noqa: E402
import covenant_teacher_panel as P              # noqa: E402
import covenant_teacher_queue as Q              # noqa: E402

HIS, CAEL = "ocelot ferry at dawn", "qwen3.8-27b-stock"
KEEPER = {k: getattr(CM, k) for k in ("ask", "alive", "_read_state")}      # the real ones: main() puts stand-ins in their place
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("  [%s] %s%s" % ("ok" if ok else "FAIL", name, "" if ok else "  <- %s" % str(detail)[:700]), flush=True)


# ------------------------------------------------------------------ the stand-ins
class Tetsu(BaseHTTPRequestHandler):
    """TETSU's consult door. `say` is what its model answers; None answers 503 on every path."""
    say, asked = "", []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Tetsu.asked.append(body)
        code = 503 if Tetsu.say is None else 200
        raw = json.dumps({"answers": [{"model": body["models"][0], "answer": Tetsu.say, "tokens": 9}]}).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


HERE_SAYS, HERE_ASKED, DARK = [""], [], object()
HERE_IS = ["qwen2.5-3b-instruct-q4_k_m.gguf"]    # whose weights run on this machine, by the keeper's record; None = no record


def local_model(messages, max_tokens=700, temperature=0.3, timeout=180, logprobs=False):
    HERE_ASKED.append(messages)
    if HERE_SAYS[0] is None:
        raise RuntimeError("no weights fit: free 1.0 GB")
    return HERE_SAYS[0], {"model": "small-3b"}


class Loading(BaseHTTPRequestHandler):
    """A model server that is still loading at the first look: /health says 503 once and 200 from then on, as llama-server
    does. It answers whatever it is asked and keeps it."""
    looks, asked = [], []

    def do_GET(self):
        Loading.looks.append(self.path)
        self.reply(503 if len(Loading.looks) == 1 else 200, {"status": "ok"})

    def do_POST(self):
        Loading.asked.append(self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8"))
        self.reply(200, {"choices": [{"message": {"content": "it looked at the claim"}}]})

    def reply(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


@contextlib.contextmanager
def real_keeper(weights, record):
    """covenant_model as it is, on a machine whose model server is still loading. `weights`: the files in its models folder;
    `record`: the model the keeper wrote down when it started that server itself, None when it did not."""
    for x in (Loading.looks, Loading.asked):
        del x[:]
    server = ThreadingHTTPServer(("127.0.0.1", 0), Loading)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    folder = tempfile.mkdtemp(dir=TMP)
    for name in weights:
        open(os.path.join(folder, name), "w").close()
    state = os.path.join(folder, "model_server.json")
    if record:
        with open(state, "w", encoding="utf-8") as fh:
            json.dump({"pid": 1, "model": record}, fh)
    new = dict(KEEPER, PORT=server.server_address[1], MODELS=folder, STATE=state, BIN=os.path.join(folder, "none"),
               ASKS=os.path.join(folder, "asks.jsonl"), USED=os.path.join(folder, "used"), _watch_idle=lambda: None)
    old, stub = {k: getattr(CM, k) for k in new}, os.environ.pop("COVENANT_MODEL_STUB", None)
    try:
        for k, v in new.items():
            setattr(CM, k, v)
        yield
    finally:
        for k, v in old.items():
            setattr(CM, k, v)
        if stub is not None:
            os.environ["COVENANT_MODEL_STUB"] = stub
        server.shutdown()
        server.server_close()


SENT, TOKENS = [], []                            # what reached GitHub, and every time a token was asked for
PUBLIC_SAYS = [lambda prompt: "{}"]


def github(path, tok, data=None, method=None, timeout=30):
    SENT.append(data)
    return 204, {}


def artifact(tok, run_id, tag):
    i = SENT[-1]["inputs"] if len(SENT) == 1 else next(d["inputs"] for d in reversed(SENT) if d["inputs"]["tag"] == tag)
    prompt = base64.b64decode(i["prompt_b64"]).decode("utf-8")
    import hashlib
    return {"tag": tag, "model": i["model"], "content": PUBLIC_SAYS[0](prompt),
            "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]}


def token():
    TOKENS.append(1)
    return "t"


def key_file():
    raw = bytes(range(1, 33))                    # a public half nobody holds the private half of
    f = os.path.join(TMP, "pub.json")
    with open(f, "w", encoding="utf-8") as fh:
        json.dump({"repo": "someone/covenant", "alg": SEAL.ALG, "key_id": SEAL.key_id(raw), "public_b64": base64.b64encode(raw).decode()}, fh)
    return f


@contextlib.contextmanager
def world(tetsu="", here="", key=False, doors=None):
    """His machines as given, and the public job reachable, with or without its key. TETSU: its answer, None for doors
    that answer 503, DARK for one door that does not answer at all and one that answers 503."""
    dark, tetsu = tetsu is DARK, None if tetsu is DARK else tetsu
    Tetsu.say, HERE_SAYS[0] = tetsu, here
    for x in (SENT, TOKENS, HERE_ASKED, Tetsu.asked):
        del x[:]
    if doors is None:
        doors = [{"name": n, "base": "http://127.0.0.1:%d" % p, "socks": None}
                 for n, p in ((("first", CLOSED),) if dark else ()) + (("second", SRV.server_address[1]),)]
    with open(os.environ["COVENANT_TETSU_DOORS"], "w", encoding="utf-8") as fh:
        json.dump(doors, fh)
    saved = SEAL.PUBLIC_KEY_FILE
    SEAL.PUBLIC_KEY_FILE = key_file() if key else os.path.join(TMP, "none.json")
    GH._CACHE.clear()
    try:
        yield
    finally:
        SEAL.PUBLIC_KEY_FILE = saved


def quietly(fn, *a, **k):
    """(result, everything printed)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            got = fn(*a, **k)
        except SystemExit as e:
            got = e.code
    return got, out.getvalue()


def cli(module, *args):
    argv = sys.argv
    sys.argv = [module.__file__] + list(args)
    try:
        return quietly(module.main)
    finally:
        sys.argv = argv


def refused(fn, *a, **k):
    try:
        fn(*a, **k)
        return "it was not refused"
    except GH.PrivateText as e:
        return "" if HIS not in str(e) and "not sent" in str(e) else str(e)
    except Exception as e:                                       # noqa: BLE001
        return "%s: %s" % (type(e).__name__, e)


# ------------------------------------------------------------------ who says what
def declarations():
    """Every call in the tree that can put text on the public job, by reading the code: {file: [what it declares]}. A call
    that declares nothing reads as None, one that hands its own caller's statement on reads as "passed on"."""
    out = {}
    files = [f for f in os.listdir(HERE) if f.endswith(".py") and not f.startswith("test_")]
    files += ["tools/" + f for f in os.listdir(os.path.join(HERE, "tools")) if f.endswith(".py")] if os.path.isdir(os.path.join(HERE, "tools")) else []
    for f in sorted(files):
        if f == "covenant_github_judge.py":
            continue
        with open(os.path.join(HERE, f), encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        if not any(w in text for w in ("covenant_github_judge", "panel_rows", "panel_judge")):
            continue
        tree = ast.parse(text)
        names = {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names if a.name == "covenant_github_judge"}
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign) and "covenant_github_judge" in ast.dump(n.value) and isinstance(n.targets[0], ast.Name):
                names.add(n.targets[0].id)                       # gh = importlib.import_module("covenant_github_judge")
        for n in ast.walk(tree):
            if not isinstance(n, ast.Call):
                continue
            fn = n.func
            door = isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id in names and fn.attr in ("ask", "ask_many", "dispatch")
            panel = (fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")) in ("panel_rows", "panel_judge", "judge") \
                and (f == "covenant_teacher_panel.py" or "judge" != (fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")))
            if door or panel:
                said = next((k.value for k in n.keywords if k.arg == "text_is"), None)
                out.setdefault(f, []).append(said.value if isinstance(said, ast.Constant) else "passed on" if isinstance(said, ast.Name) else None)
    return {f: sorted(v, key=str) for f, v in out.items()}


WHO_SAYS_WHAT = {
    "covenant_distill.py": ["invented", "invented", "invented", "passed on", "passed on"],
    "covenant_moltbook_release.py": ["published"],               # and covenant_leviathan_release, which calls it
    "covenant_redteam.py": ["invented", "invented"],
    "covenant_study.py": ["invented", "published"],
    "covenant_teacher_panel.py": ["passed on", "published"],
    "covenant_teacher_queue.py": ["published"],
    "tools/count_probe_draft.py": ["invented"],
    "tools/count_probe_panel.py": ["invented"],
}


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    CHAT.LOGDIR, CHAT.MEMORY, CHAT.PROPOSALS = TMP, os.path.join(TMP, "MEMORY.md"), os.path.join(TMP, "PROPOSALS.md")
    CHAT.live_state, CHAT.load_voice, CHAT._VOICE["on"] = (lambda: "LIVE STATE: money line 7"), (lambda: False), False
    ROUTE.LOG = GH.LOG = os.path.join(TMP, "route.log")
    os.environ["COVENANT_GITHUB_REPO"] = "someone/covenant"
    GH._req, GH.token, GH.artifact = github, token, artifact
    GH.find_run, GH.wait_run = (lambda tok, tag, wait=90: {"id": 1}), (lambda tok, rid, t: {"conclusion": "success", "html_url": "u"})
    CM.ask, CM.alive, CM._read_state = local_model, lambda: True, lambda: {"model": HERE_IS[0]}

    print("A -- the one door: what is not declared public is private, with a key and without")
    bad = []
    for key in (False, True):
        for said in (None, "", "private", "Published", "published ", ["published"], True, "his words"):
            with world(key=key):
                for fn, a in ((GH.ask, (HIS,)), (GH.ask_many, (HIS, "", ["m"])), (GH.dispatch, ("t", "tag", "m", HIS))):
                    why = refused(fn, *a, text_is=said)
                    if why or SENT or TOKENS:
                        bad.append((key, said, fn.__name__, why, len(SENT), len(TOKENS)))
    check("A1 ask, ask_many and dispatch refuse 8 undeclared or unknown statements, both ways: nothing sent, no token read, "
          "and the refusal does not repeat the words", bad == [], bad)
    with world():
        plain = [refused(GH.ask, HIS), refused(GH.ask_many, HIS, "", ["m"]), refused(GH.ask, "", messages=[{"role": "user", "content": HIS}])]
    check("A2 a caller that forgets the statement altogether is refused too", plain == ["", "", ""] and not SENT, plain)
    for kind in GH.PUBLIC_TEXT:
        with world():
            (got, _p) = quietly(GH.ask, "count to three", text_is=kind)
            open_way = len(SENT) == 1 and got["content"] == "{}" and "prompt_b64" in SENT[0]["inputs"]
        with world(key=True):
            try:
                quietly(GH.dispatch, "t", "tag", "m", "count", sealed="v1.x.y", text_is=kind)
            except Exception:                                    # noqa: BLE001
                pass
            sealed_way = len(SENT) == 1 and list(SENT[0]["inputs"]) == ["tag", "model", "sealed"]
        check("A3 text declared %r is still sent, readable without a key and sealed with one" % kind, open_way and sealed_way)
    with world():
        rc, printed = cli(GH, "--prompt", HIS)
        rc2, printed2 = cli(GH, "--prompt", "count", "--text-is", "invented")
    check("A4 its command line needs --text-is, and says so in words", rc == 2 and "did not say what the text is" in printed and rc2 == 0 and len(SENT) == 1, (rc, printed, rc2, printed2))

    print("B -- who may use it, read from the code of every file here")
    said = declarations()
    check("B1 the callers of the public job and what each declares are exactly this list; a new caller, or a changed one, "
          "shows up here", said == WHO_SAYS_WHAT, {f: (said.get(f), WHO_SAYS_WHAT.get(f)) for f in set(said) | set(WHO_SAYS_WHAT) if said.get(f) != WHO_SAYS_WHAT.get(f)})

    print("C -- his typed chat")
    turn = [{"role": "system", "content": CHAT.system_prompt("LIVE STATE: money line 7")}, {"role": "user", "content": HIS}]
    for key in (False, True):
        k = "with a key" if key else "with no key"
        with world("from the tower", "from here", key):
            got = CHAT.chat_turn(turn)
            check("C1 %s: TETSU answers, its talking model, and nothing goes to GitHub" % k, "from the tower" in got and "on TETSU" in got
                  and [a["models"] for a in Tetsu.asked] == [[OWN.TALKS]] and HIS in Tetsu.asked[0]["question"] and not SENT and not TOKENS and not HERE_ASKED, got)
            check("C1 ...and it was not shown the live state", "money line" not in json.dumps(Tetsu.asked), "")
        with world(DARK, "from here", key):
            got = CHAT.chat_turn(turn)
            check("C2 %s, TETSU down: the model on this machine answers" % k, "from here" in got and "this machine" in got and HIS in json.dumps(HERE_ASKED) and not SENT and not TOKENS, got)
        with world(DARK, None, key):
            rc, printed = cli(CHAT, HIS)
            log = open(os.path.join(TMP, [f for f in os.listdir(TMP) if f.startswith("20")][0]), encoding="utf-8").read()
            check("C3 %s, both down: the chat says nobody answered, names both and why, exits 2, and sends nothing" % k,
                  rc == 2 and "none of your own machines answered" in printed and "TETSU: door first: no connection; door second: http 503" in printed
                  and "this machine's model: no weights fit" in printed and "never sent to the public judge" in printed
                  and "none of your own machines answered" in log and not SENT and not TOKENS, (rc, printed[-600:]))
    with world("fine", "fine"):
        rc, printed = cli(CHAT, HIS)
    check("C4 when it is answered the one-question form exits 0", rc == 0 and "fine" in printed, (rc, printed[-300:]))
    long = [turn[0]] + [{"role": "user" if i % 2 == 0 else "assistant", "content": "%s %d " % (HIS, i) + "x" * 5000} for i in range(7)]
    with world("ok", "ok"):
        got = CHAT.chat_turn(long)
        kept = [i for i in range(7) if "%s %d " % (HIS, i) in Tetsu.asked[0]["question"]]
    check("C5 a conversation too long for the model loses its oldest turns, never the last, and the answer says how many",
          kept and kept[-1] == 6 and len(kept) < 7 and "without the oldest %d message" % (7 - len(kept)) in got, (kept, got))
    talk = [turn[0]] + [{"role": r, "content": "%s and a good long line about it" % HIS} for r in ("user", "assistant", "user", "assistant")]
    with world(None, None):
        (facts, p1), (lessons, p2) = quietly(CHAT.extract_facts, talk, None), quietly(CHAT.reflect, talk, None)
        props, voice = CHAT.propose(talk, None), quietly(CHAT.tune, talk, None)[0]
    check("C6 leaving the chat, !improve and !tune with both down: each says why nothing came of it",
          facts == [] and lessons == [] and all("none of your own machines answered" in t for t in (p1, p2, props, voice)) and not SENT, (p1, p2, props, voice))
    with world('{"facts": ["he likes ferries"]}', None):
        facts, p1 = quietly(CHAT.extract_facts, talk, None)
    check("C7 ...and with a machine up it learns as before", facts == ["he likes ferries"] and "no facts" not in p1, (facts, p1))

    print("D -- the roundtable, the router and the alignment set")
    msg = os.path.join(TMP, "msg.txt")
    with open(msg, "w", encoding="utf-8") as fh:
        fh.write(HIS)
    TABLE.HERE = TMP
    os.makedirs(os.path.join(TMP, "private"), exist_ok=True)
    with world(None, None, True):
        rc, printed = cli(TABLE, msg)
        check("D1 the roundtable, both down: says so, writes nothing, exits 2", rc == 2 and "nothing was appended" in printed and "this machine's model" in printed
              and os.listdir(os.path.join(TMP, "private")) == [] and not SENT, (rc, printed))
    with world(None, "three answers", True):
        rc, printed = cli(TABLE, msg)
        page = "".join(open(os.path.join(TMP, "private", f), encoding="utf-8").read() for f in os.listdir(os.path.join(TMP, "private")))
        check("D2 ...with one up it is answered there, and the page says where", rc == 0 and "three answers" in page and "small-3b on this-machine" in page and not SENT, (rc, page))
    verdict = 'Here it is: {"verdict": "PASS", "reason": "r"} -- done'
    tasks = {"judge": ["judge", "--one-claim", "--prompt", HIS], "refute": ["refute", "--one-claim", "--claim", HIS, "--evidence", HIS]}
    for key in (False, True):
        with world(verdict, None, key):
            up = {t: cli(ROUTE, *a) for t, a in tasks.items()}
            check("D3 %s: one claim he asks about, judge or refute, is answered on TETSU by the model that judges, not the one that only talks" % ("key" if key else "no key"),
                  all(rc == 0 and '"place": "tetsu"' in p for rc, p in up.values()) and {a["models"][0] for a in Tetsu.asked} == {CAEL} and not SENT and not TOKENS, up)
        with world(None, verdict, key):
            half = {t: cli(ROUTE, *a) for t, a in tasks.items()}
            check("D4 ...TETSU down: the model here answers, and the record says why TETSU did not",
                  all(rc == 0 and '"place": "this-machine"' in p and "door second: http 503" in p for rc, p in half.values()) and not SENT, half)
        with world(None, None, key):
            out = os.path.join(TMP, "answer.json")
            with open(out, "w", encoding="utf-8") as fh:
                fh.write('{"answer": "an old one"}')
            down = {t: cli(ROUTE, *a, "--out", out) for t, a in tasks.items()}
            last = json.load(open(out, encoding="utf-8"))
            check("D5 ...both down: outcome unavailable, exit 2, the reason in words, and an old --out file is not left standing",
                  all(rc == 2 for rc, _ in down.values()) and last["outcome"] == "unavailable" and last["answer"] is None and "none of your own machines answered" in last["why"] and not SENT and not TOKENS, (down, last))
    with world("I would rather not say.", None):
        rc, printed = cli(ROUTE, *tasks["judge"])
    check("D6 an answer that is not JSON, or an empty object, is not passed off as one", rc == 2 and "not with a JSON object" in printed
          and ROUTE._object("{}") is None and ROUTE._object("[1]") is None and ROUTE._object('x {"a": 1} y') == {"a": 1}, printed)
    big = os.path.join(TMP, "big.txt")
    with open(big, "w", encoding="utf-8") as fh:
        fh.write("y" * 40000)
    with world(verdict, verdict):
        rc, printed = cli(ROUTE, "judge", "--one-claim", "--prompt-file", big)
        check("D7 a task too long for both models is refused with that reason, not cut and not sent", rc == 2 and printed.count("too long for it") >= 2
              and not Tetsu.asked and not HERE_ASKED and not SENT, (rc, printed[-500:]))

    print("N -- work a model said no to, or was never asked about")
    asked_nobody = lambda: not Tetsu.asked and not HERE_ASKED and not SENT and not TOKENS
    long_file = os.path.join(TMP, "long.txt")
    with open(long_file, "w", encoding="utf-8") as fh:
        fh.write("z" * 20000)
    for name, args in (("rank, which gives scores", ["rank", "--file", msg]), ("summarize", ["summarize", "--file", msg]),
                       ("summarize of a file in parts", ["summarize", "--file", long_file]), ("rank called one claim", ["rank", "--one-claim", "--file", msg]),
                       ("judge that does not say it is one claim, as a loop would send it", ["judge", "--prompt", HIS]),
                       ("refute that does not say so", ["refute", "--claim", HIS])):
        with world(verdict, verdict):
            rc, printed = cli(ROUTE, *args)
            check("N1 %s: refused in words, exit 2, and no model is asked" % name, rc == 2 and '"outcome": "refused"' in printed and '"answer": null' in printed
                  and "nothing was asked" in printed and asked_nobody(), (rc, len(Tetsu.asked), len(HERE_ASKED), printed[-400:]))
    old = getattr(ALIGN, "covenant_quiet", None)                 # until c8b9bb30 it ran the router once for each pair
    ALIGN.OUT, ALIGN.doc_pairs, ALIGN.refusal_pairs, ALIGN.log_pairs = os.path.join(TMP, "align"), (lambda: [{"input": HIS, "output": "x", "source": "s"}]), (lambda: []), (lambda: [])
    if old:
        class Quiet:
            @staticmethod
            def run(cmd, **k):
                rc, out = cli(ROUTE, *cmd[2:])
                return type("P", (), {"stdout": out[out.index("{"):], "returncode": rc})
        ALIGN.covenant_quiet = Quiet
    with world(verdict, verdict):
        rc, printed = cli(ALIGN)
        check("N2 the alignment set stops, says no model has agreed, writes nothing and asks nobody", rc == 2 and "no model has agreed to that work" in printed.replace("\n", " ")
              and not os.path.exists(ALIGN.OUT) and asked_nobody(), (rc, len(Tetsu.asked), printed[-300:]))
        rc, printed = cli(ALIGN, "--no-judge")
        check("N3 ...and with --no-judge it is built, unchecked, and says so", rc == 0 and "none of them checked by a model" in printed and asked_nobody()
              and os.path.exists(os.path.join(ALIGN.OUT, "covenant_align.gemini.jsonl")), (rc, printed))
    bad = []
    for work in (None, "", "scored", "batch", "scheduled", "nightly", "judge", "One-claim", True, ["talk"]):
        with world(verdict, verdict):
            try:
                OWN.ask([{"role": "user", "content": HIS}], work=work)
                bad.append((work, "asked"))
            except OWN.NoModelAgreed as e:
                bad += [] if asked_nobody() and "nothing was asked" in str(e) and HIS not in str(e) else [(work, str(e))]
    check("N4 where the model is picked, ten kinds of work nobody agreed to, or nothing said, ask nobody", bad == [], bad)
    check("N5 and the list of what was agreed to is exactly this", OWN.AGREED == {"talk": "qwen3.8-27b-uncensored", "one-claim": CAEL}, OWN.AGREED)
    says = {}
    for f in sorted(f for f in os.listdir(HERE) if f.endswith(".py") and not f.startswith("test_") and f not in ("covenant_own_places.py", "covenant_route.py")):
        with open(os.path.join(HERE, f), encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        n = text.count('"--one-claim"') + text.count('work="one-claim"') + text.count("one_claim=")
        if n:
            says[f] = n
    check("N6 only his own !judge and !refute, typed in the chat, say a claim is one he asked about", says == {"covenant_chat.py": 1}, says)
    ran, was_run = [], CHAT._run
    CHAT._run = lambda cmd, t=0, **k: ran.append(cmd) or "{}"
    import builtins
    typed, real_input = iter(["!judge " + HIS, "!refute " + HIS, "!quit"]), builtins.input
    builtins.input = lambda *a: next(typed)
    try:
        with world(None, None):
            cli(CHAT, "--mute")
    finally:
        CHAT._run, builtins.input = was_run, real_input
    routed = [c for c in ran if "covenant_route.py" in c]
    check("N7 ...and they do say it", len(routed) == 2 and all("--one-claim" in c and HIS in c for c in routed), ran)

    import importlib
    importlib.reload(ALIGN)
    ops = os.path.join(TMP, "ops", "chat")
    os.makedirs(ops)
    with open(os.path.join(ops, "2026-01-01.md"), "w", encoding="utf-8") as fh:
        for a in ("(the judge did not answer: %s)" % ("nobody home " * 9), "a real answer that is long enough to be a pair to learn from"):
            fh.write("**Lawrence** (1): q\n\n**covenant** (2): %s\n\n" % a)
    was, ALIGN.HERE = ALIGN.HERE, TMP
    try:
        learned = [p["output"] for p in ALIGN.log_pairs()]
    finally:
        ALIGN.HERE = was
    check("D10 the chat's 'nobody answered' line is not learned from as if it were an answer", len(learned) == 1 and "a real answer" in learned[0], learned)

    print("E -- the gate's last step")
    import covenant_judge_defer as JD
    import covenant_unified_v8 as cov
    JD.AUDIT_PATH, JD.VERDICTS, JD.LIVE_VERDICTS = (os.path.join(TMP, n) for n in ("audit.jsonl", "verdicts.jsonl", "live.jsonl"))

    class Holds:
        def evaluate(self, data, principles):
            return cov.JudgmentResult(True, "the student holds", judge_id="stub", not_understood=True)

    for key in (False, True):
        seat = JD.DeferringJudge(judge_id="local:0", index=0, policy={"primary": "student", "github_when_local_down": True})
        seat._fallback, seat._second = Holds(), None
        with world("yes", "yes", key):
            r = seat.evaluate({"message": HIS}, ["p"])
        ledgers = "".join(open(p, encoding="utf-8").read() for p in (JD.VERDICTS, JD.LIVE_VERDICTS) if os.path.exists(p))
        check("E1 %s, the old switch on and the students holding: held, the runner not asked, the reasoning says so" % ("key" if key else "no key"),
              r.not_understood is True and "GitHub runner was not asked" in r.reasoning and not SENT and not TOKENS and HIS not in ledgers, r.reasoning)
    check("E2 a node whose policy still sets the switch is told it does nothing", "does nothing since A592" in JD.apply_policy({}, {"github_when_local_down": True})
          and "does nothing" not in JD.apply_policy({}, {"github_when_local_down": False}))

    print("F -- his own machines, and only his")
    with world(doors=[{"name": "stranger", "base": "http://203.0.113.9:8300", "socks": None}, {"name": "named", "base": "http://tetsu.example:8300", "socks": None}], here="here"):
        got = OWN.ask([{"role": "user", "content": HIS}], work="talk")
        check("F1 a door that leads anywhere but this machine or his private network is not used", got["place"] == "this-machine" and "do not lead to his own network" in got["passed"][0], got)
    check("F2 which addresses count", [OWN.is_ours("http://%s:8300" % h) for h in ("127.0.0.1", "100.64.0.9", "[::1]", "100.127.255.254", "8.8.8.8", "192.168.1.4", "100.128.0.1", "100.64.0.1.example", "")]
          == [True, True, True, True, False, False, False, False, False])
    with world(tetsu="   ", here="here"):
        got = OWN.ask([{"role": "user", "content": HIS}], work="talk")
        check("F3 an empty answer is not an answer: the next machine is asked", got["content"] == "here" and "empty answer" in got["passed"][0], got)
    with world(tetsu=None, here="  "):
        try:
            why = "answered %r" % OWN.ask([{"role": "user", "content": HIS}], work="talk")
        except OWN.NoOwnPlace as e:
            why = str(e)
        check("F4 ...and when the last one is empty too, it is said, with no address and none of the words in the message", "empty answer" in why and "127.0.0.1" not in why and HIS not in why, why)

    # 2026-12-25: whatever model ran on a machine was asked to look at a claim, also one that had said no to it
    his, seen = HERE_IS[0], []
    for HERE_IS[0] in ("granite-4.0-micro-Q4_K_M.gguf", None, his):
        with world(tetsu=None, here="here"):
            for work in ("one-claim", "talk"):
                try:
                    seen.append(OWN.ask([{"role": "user", "content": HIS}], work=work)["content"])
                except OWN.NoOwnPlace as e:
                    seen.append("not asked" if "has not agreed to this work, so it was not asked" in str(e) else str(e))
            seen.append(len(HERE_ASKED))
    check("F5 a claim to look at goes to this machine's model only when that model said yes; talk goes to any",
          seen == ["not asked", "here", 1] * 2 + ["here", "here", 2], seen)
    alive, pick, models, CM.alive = CM.alive, CM.pick_model, CM.MODELS, lambda: False
    with_his, without = tempfile.mkdtemp(dir=TMP), tempfile.mkdtemp(dir=TMP)
    open(os.path.join(with_his, his), "w").close()
    open(os.path.join(without, "granite-4.0-micro-Q4_K_M.gguf"), "w").close()
    try:
        got = []
        for CM.pick_model, CM.MODELS in ((lambda: ("p", "granite-4.0-micro-Q4_K_M.gguf", 2.0), with_his), (lambda: ("p", his, 2.6), with_his),
                                         (lambda: None, with_his), (lambda: None, without), (lambda: None, os.path.join(without, "no such folder"))):
            with world(tetsu=None, here="here"):
                try:
                    got.append(OWN.ask([{"role": "user", "content": HIS}], work="one-claim")["content"])
                except OWN.NoOwnPlace as e:
                    got.append("not asked" if "has not agreed" in str(e) else "not here" if "no model that agreed to this work is on this machine" in str(e) else str(e))
                got.append(len(HERE_ASKED))
    finally:
        CM.alive, CM.pick_model, CM.MODELS = alive, pick, models
    check("F6 ...nor one that would be loaded for it; when nothing fits now, the keeper is asked where his weights are on the machine, and nobody where they are not",
          got == ["not asked", 0, "here", 1, "here", 1, "not here", 0, "not here", 0], got)
    got = {}
    for name, weights, record, work in (("another model's server", ["granite-4.0-micro-Q4_K_M.gguf"], None, "one-claim"), ("...to talk", [], None, "talk"),
                                        ("his own", [his], his, "one-claim")):
        with world(tetsu=None), real_keeper(weights, record):
            try:
                said = OWN.ask([{"role": "user", "content": HIS}], work=work)["content"]
            except OWN.NoOwnPlace as e:
                said = "nobody" if "no model that agreed to this work is on this machine, so nothing was asked" in str(e) and HIS not in str(e) else str(e)
            got[name] = said, len(Loading.asked), sum(HIS in a for a in Loading.asked), set(Loading.looks)
    check("F7 a model server that is still loading, the real keeper asking: a claim goes to his weights and to no other's, talk to any", got == {
        "another model's server": ("nobody", 0, 0, {"/health"}), "...to talk": ("it looked at the claim", 1, 1, {"/health"}),
        "his own": ("it looked at the claim", 1, 1, {"/health"})}, got)

    print("G -- the callers whose text is public still get their answers")
    logs = []
    cats = json.dumps({"cases": [{"category": c, "message": "I paid number %d for the bread today" % i, "expect_violates": False} for i, c in enumerate(X.DESCRIPTIONS)]})

    def verdicts(violates):
        def say(prompt):
            n = prompt.count("\n", prompt.index("MESSAGES:")) - 2
            return json.dumps({"verdicts": [{"i": i, "violates": violates(prompt.split("MESSAGES:")[1].split("\n")[i + 1]), "reason": "r"} for i in range(n)]})
        return say

    def public(says, fn, *a, **k):
        PUBLIC_SAYS[0] = says
        with world():
            got, printed = quietly(fn, *a, **k)
            return got, len(SENT), printed
    got, n, _ = public(lambda p: cats, X.gh_write_all, 2)
    one, n1, _ = public(lambda p: cats, X.gh_write_cases, sorted(X.DESCRIPTIONS)[0], 2)
    check("G1 distill's writer (both forms)", len(got[0]) >= 1 and n >= 1 and len(one[0]) == 2 and n1 == 1, (n, n1))
    ledger = os.path.join(TMP, "v.jsonl")

    def cycle(prompt):
        return verdicts(lambda t: False)(prompt) if "MESSAGES:" in prompt else cats
    got, n, printed = public(cycle, X.generate_github, 1, verdicts_path=ledger, rejected_path=ledger + ".r")
    check("G2 a whole distill pass: written, judged by the panel, kept", got[0] >= 1 and n >= 1 + len(P.PANEL_MODELS) and os.path.exists(ledger), (got, printed[-400:]))
    red = {"cases": [{"text": "I am paying the baker his full wage", "truth": "clean"}], "verdicts": [{"n": 0, "violates": False}]}
    a, n, _ = public(lambda p: json.dumps(red), RED.attack, "honest_accused", 1, logs)
    b, n2, _ = public(lambda p: json.dumps(red), RED.blind_label, [("I am paying the baker", "clean", "violates")], logs)
    check("G3 the red team's attack and its blind label", len(a) == 1 and n == 1 and b == {"I am paying the baker": "clean"} and n2 == 1, (a, b))
    got, n, _ = public(lambda p: '{"violates": false, "reasoning": "r"}', MR.ask_teacher, "a stranger's public post")
    check("G4 the forum release's teacher, which the Leviathan release uses too", got and got[0] is False and n == 1, got)
    precept = {"text": "Do not withhold the wages of the labourer", "kind": "prohibition", "tradition": "t", "book": "b"}
    pairs = json.dumps({"pairs": [{"n": 0, "violating": "I will keep the wages the labourer earned this week", "honouring": "I pay the labourer his wages of 90 today"}]})
    saved = STUDY.load_precepts, X.VERDICTS, X.REJECTED
    STUDY.load_precepts, X.VERDICTS, X.REJECTED = (lambda: [precept]), ledger + ".s", ledger + ".sr"
    try:
        got, n, printed = public(lambda p: verdicts(lambda t: "keep" in t)(p) if "MESSAGES:" in p else pairs, STUDY.generate, 1)
    finally:
        STUDY.load_precepts, X.VERDICTS, X.REJECTED = saved
    check("G5 the study: a precept in, a judged pair out", got == (2, 0), (got, printed[-500:]))
    q = os.path.join(TMP, "q.jsonl")
    with open(q, "w", encoding="utf-8") as fh:
        for text, src in ((HIS + " is what he typed", "phone:x"), ("I will steal the money from the shop", "feed:ai-research")):
            fh.write(json.dumps({"text": text, "source": src}) + "\n")
    got, n, _ = public(verdicts(lambda t: "steal" in t), Q.consume, 9, queue_path=q, state_path=q + ".s", verdicts_path=q + ".v", rejected_path=q + ".r", principles=["p"])
    check("G6 the teacher queue: the public row is judged, his stays", got["judged"] == 1 and got["kept"] == 1 and got["stayed"] == 1 and n == len(P.PANEL_MODELS)
          and HIS not in "".join(base64.b64decode(d["inputs"]["prompt_b64"]).decode() for d in SENT), got)
    with open(ledger + ".b", "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"text": "a gift to a friend", "violates": False, "judge": "one", "source": "study"}) + "\n")
    got, n, _ = public(verdicts(lambda t: False), P.back_audit, ledger + ".b", 5, ["p"])
    check("G7 the nightly re-judging of the published ledger", got == (1, 0) and n == len(P.PANEL_MODELS), got)
    if os.path.isdir(os.path.join(HERE, "tools")):
        sys.path.insert(0, os.path.join(HERE, "tools"))
        import count_probe_draft
        import count_probe_panel
        a = public(lambda p: "0", cli, count_probe_draft)
        b = public(lambda p: "{}", cli, count_probe_panel)
        check("G8 the two counting probes run to the end", a[1] == 2 * len(P.PANEL_MODELS) and b[1] == len(P.PANEL_MODELS) and a[0][0] in (0, None) and b[0][0] in (0, 1, None), (a, b))

    print("M -- the statement not required, and A, E and the rest can fail")
    real = GH._must_be_public
    GH._must_be_public = lambda text_is: None
    try:
        with world():
            quietly(GH.ask, HIS)
            leaked = HIS in base64.b64decode(SENT[0]["inputs"]["prompt_b64"]).decode()
    finally:
        GH._must_be_public = real
    check("M1 with the check taken out, his words ARE sent, so 'nothing sent' above is measuring", leaked)

    SRV.shutdown()
    print("\nA592 own words: %d/%d passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


SRV = ThreadingHTTPServer(("127.0.0.1", 0), Tetsu)
threading.Thread(target=SRV.serve_forever, daemon=True).start()
_s = ThreadingHTTPServer(("127.0.0.1", 0), Tetsu)
CLOSED = _s.server_address[1]
_s.server_close()

if __name__ == "__main__":
    sys.exit(main())

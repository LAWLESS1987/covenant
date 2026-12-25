#!/usr/bin/env python3
"""CT1 -- the direct line to him: the outbox, the check-in, the record.

Pins covenant_contact (2026-09-21, his words: "i'm here if you need me add a
way to contact me direct through the phone app") by RUNNING it in a temp
directory and through the real /checkin route with a stub signer:

  CT1a  say() writes a row with who, why and the text; refuses a message with
        no reason, an empty text, or anything that names a key, a password or
        private/; caps the text.
  CT1b  pending() hands the phone the unseen messages, oldest first, at most
        one answer's worth (A594; PL1 pins the bound); mark_seen() from the
        phone's contact_seen clears them and is idempotent.
  CT1c  the check-in's answer carries the messages and consumes contact_seen:
        record_checkin -> checkin_fields, through the real route.
  CT1d  answered(): an ask from the tailnet after a delivered message records
        the answer once; an ask before it, or from loopback, does not.
  CT1e  the nightly's NOT GREEN and the ambassador's isolation reach him
        through say() (text checks on the callers, plus a run of each hook).
"""
import io
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("COVENANT_QUIET", "1")
# The real line is his phone. Every path this suite touches is redirected before
# the module is imported; CT1c re-points it again to its own files.
os.environ["COVENANT_CONTACT_OUTBOX"] = tempfile.mktemp(suffix="_ct1_contact.jsonl")
os.environ["COVENANT_CONTACT_STATE"] = tempfile.mktemp(suffix="_ct1_contact_state.json")
# A190: the immunity grant is redirected to a path with NO file for the suite (the tree's grant is real
# and would carry a held question through); CT1g writes a temp grant to drive it.
os.environ["COVENANT_TETSU_IMMUNITY"] = tempfile.mktemp(suffix="_ct1_no_immunity.json")
os.environ["COVENANT_TETSU_IMMUNITY_LEDGER"] = tempfile.mktemp(suffix="_ct1_immunity.jsonl")
os.environ["COVENANT_PAUSE_DIR"] = tempfile.mkdtemp(prefix="ct1_pause_")   # the pause switch never the real one
# The model never the live one either (A316). At f35d94c CT1e's rounds passed ask=None, drafted with the model on
# 8081 and waited behind a real batch: covenant_one's 120 s ran out with no tally. A270 gave them a stub writer;
# this makes the next round that forgets one get covenant_model's stub instead, and CT1e counts it.
os.environ["COVENANT_MODEL_STUB"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__)) or "."
sys.path.insert(0, HERE)

import covenant_contact as CT   # noqa: E402

FAILURES = []
PASSED = [0]


def check(label, ok, detail=""):
    print("  %-74s %s%s" % (label, "OK" if ok else "*** FAIL ***", ("  " + str(detail)[:300]) if detail and not ok else ""))
    if ok:
        PASSED[0] += 1
    else:
        FAILURES.append(label)


def main():
    td = tempfile.mkdtemp(prefix="ct1_")
    ob, st = os.path.join(td, "outbox.jsonl"), os.path.join(td, "state.json")
    rl = os.path.join(td, "refused.jsonl")
    CT.REFUSED_LOG = rl                       # A366: refusals in this suite never reach the real ops/ log

    print("CT1a -- say()")
    r1 = CT.say("The nightly was NOT GREEN: test_a126 failed after the promotion.", "nightly: not green", "nightly", outbox=ob)
    check("CT1a a message with a reason is a row with id, actor, why, text and time",
          r1 and all(k in r1 for k in ("id", "t", "at", "actor", "why", "text")) and r1["actor"] == "nightly", r1)
    check("CT1a no reason -> refused, nothing written", CT.say("hello", "", "x", outbox=ob) is None and len(CT._rows(ob)) == 1)
    check("CT1a empty text -> refused", CT.say("   ", "why", "x", outbox=ob) is None and len(CT._rows(ob)) == 1)
    for bad in ("here is the api key: abc", "password is hunter2", "see private/outreach/kit.md", "moltbook_abc123 is the key",
                "-----BEGIN RSA PRIVATE KEY-----"):
        CT.say(bad, "leak test", "x", outbox=ob)
    check("CT1a a key, a password, private/, a Moltbook key or a PEM block never leaves: five refused", len(CT._rows(ob)) == 1)
    # A366 (2026-10-17): the highway condition name moltbook_strikes is not a key. It blocked every daily
    # "what still needs you" from 10-14 to 10-17, silently.
    ob6 = os.path.join(td, "outbox_a366.jsonl")   # its own outbox: the CT1b counts below stay as they were
    r_ms = CT.say("heal: still needs you -- moltbook_strikes (paused)", "heal: what still needs you", "heal", outbox=ob6)
    check("CT1a6 the condition name moltbook_strikes is carried (A366)", r_ms is not None and len(CT._rows(ob6)) == 1, r_ms)
    for bad in ("moltbook_strikes9 is the key", "key moltbook_sk_live_4f9a", "moltbook_strike"):
        CT.say(bad, "leak test", "x", outbox=ob6)
    check("CT1a7 ...and nothing else is loosened: moltbook_strikes9, moltbook_sk_..., moltbook_strike still refused",
          len(CT._rows(ob6)) == 1, [r["text"] for r in CT._rows(ob6)])
    refusals = CT._rows(rl)
    check("CT1a8 every refusal is recorded, with its rule and reason and never its text (A366): 8 rows, no secret in them",
          len(refusals) == 8 and all(set(r) == {"t", "actor", "why", "rule"} for r in refusals)
          and not any("hunter2" in json.dumps(r) or "4f9a" in json.dumps(r) or "abc123" in json.dumps(r) for r in refusals)
          and sum(r["rule"] == "moltbook key shape" for r in refusals) == 4, refusals)
    # A221 (2026-09-25, his words: "lift the immunity cap and the other four limits"): the
    # 600-character cap was an assistant's (A211). A long message is carried whole.
    r2 = CT.say("x" * 5000, "long", "x", outbox=ob)
    check("CT1a a 5,000-character message is carried whole (no cap)", r2 and len(r2["text"]) == 5000, r2 and len(r2["text"]))

    print("CT1a2 -- the delivery state is written whole or not at all (A233)")
    sp = os.path.join(tempfile.mkdtemp(prefix="ct1a2_"), "state.json")
    CT._write_state({"seen": ["a", "b"], "answered": []}, sp)
    try:
        CT._write_state({"seen": ["a", "b", "c"], "broken": object()}, sp)   # json.dump fails part-way through
    except TypeError:
        pass
    with open(sp, encoding="utf-8") as fh:
        still = fh.read()
    try:
        whole = json.loads(still) == {"seen": ["a", "b"], "answered": []}
    except ValueError:
        whole = False                                   # a truncated file: the defect this pins
    check("CT1a2 a state write cut short leaves the previous state whole (it once left a file read as {}: every message "
          "handed to the phone again)", whole, still[:120])

    print("CT1b -- pending and seen")
    for i in range(6):
        CT.say("message %d" % i, "test", "x", outbox=ob)
    p = CT.pending(ob, st)
    check("CT1b pending hands over every unseen message, oldest first (eight fit in one answer: 200, A594; the limit of five stays lifted, A221)",
          len(p) == 8 and p[0]["text"].startswith("The nightly") and p[1]["text"] == "x" * 5000 and p[-1]["text"] == "message 5", [x["text"][:12] for x in p])
    n = CT.mark_seen([p[0]["id"], p[1]["id"]], st)
    check("CT1b the phone's seen ids clear those two", n == 2 and len(CT.pending(ob, st)) == 6 and CT.pending(ob, st)[0]["text"] == "message 0")
    check("CT1b marking again is idempotent", CT.mark_seen([p[0]["id"], "bogus"], st) == 1 and CT.mark_seen([p[0]["id"]], st) == 0)
    check("CT1b after all are seen nothing is pending", CT.mark_seen([x["id"] for x in CT._rows(ob)], st) >= 5 and CT.pending(ob, st) == [])

    print("CT1c -- the check-in carries the line")
    os.environ["COVENANT_CONTACT_OUTBOX"] = ob2 = os.path.join(td, "outbox2.jsonl")
    os.environ["COVENANT_CONTACT_STATE"] = st2 = os.path.join(td, "state2.json")
    os.environ["COVENANT_PHONE_CHECKINS"] = os.path.join(td, "checkins.jsonl")
    import importlib
    importlib.reload(CT)
    CT.say("Tap the install on the phone when you can.", "highway: build waiting", "highway")
    import covenant_daily_plan as DP
    code, out = DP.record_checkin(json.dumps({"node_id": "phone", "chain_height": 39, "contact_seen": []}).encode("utf-8"), "phone",
                                  path=os.path.join(td, "checkins.jsonl"))
    check("CT1c record_checkin's answer carries the pending message", code == 200 and out.get("messages") and out["messages"][0]["text"].startswith("Tap the install"), out)
    mid = out["messages"][0]["id"]
    code, out2 = DP.record_checkin(json.dumps({"node_id": "phone", "contact_seen": [mid]}).encode("utf-8"), "phone",
                                   path=os.path.join(td, "checkins.jsonl"))
    check("CT1c the next check-in with contact_seen clears it: no messages in the answer, and the row is recorded", code == 200 and "messages" not in out2 and out2.get("recorded"), out2)
    check("CT1c contact_seen is not kept in the check-in ledger row (only the named fields are)", "contact_seen" not in out2.get("recorded", {}))
    import covenant_unified_v8 as cov
    tmp = tempfile.mktemp(suffix="_ct1.db")
    m = cov.CovenantUnifiedMaster("CT1", host="127.0.0.1", port=5399, p2p_port=5400, db_path=tmp)
    m.add_genesis_block()
    client = m.api.app.test_client()
    r = client.post("/checkin", data=json.dumps({"node_id": "phone"}), content_type="application/json", environ_base={"REMOTE_ADDR": "100.72.0.10"})
    check("CT1c an unsigned check-in is still refused at the route (the line rides a signed request only)", r.status_code in (403, 503), r.status_code)

    print("CT1d -- answered")
    al = os.path.join(td, "asklog.jsonl")
    CT.say("Do you want the trader armed for return?", "trader: decision", "trader")
    ids = [x["id"] for x in CT.pending()]
    t_seen = time.time()
    CT.mark_seen(ids, now=t_seen)
    early = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(t_seen - 600))
    late = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(t_seen + 60))
    with io.open(al, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"t": early, "kind": "agent", "from": "100.72.0.50", "text": "earlier, unrelated"}) + "\n")
        fh.write(json.dumps({"t": late, "kind": "agent", "from": "127.0.0.1", "text": "from the PC, not him"}) + "\n")
    check("CT1d an ask before the message, or from loopback, is not an answer", CT.answered(ask_log=al) == [])
    with io.open(al, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"t": late, "kind": "agent", "from": "100.72.0.50", "text": "no, keep it disarmed"}) + "\n")
    got = CT.answered(ask_log=al)
    check("CT1d an ask from the tailnet after delivery is recorded as the answer, once",
          len(got) >= 1 and got[-1][1]["text"] == "no, keep it disarmed" and CT.answered(ask_log=al) == [], got)

    print("CT1e -- who knocks (run, not read)")
    import covenant_nightly as N
    n_before = len(CT._rows())
    row = N.tell_him_not_green(["## pass", "  test_x.py FAIL 1/2", "  suites not clean 1 -> test_x.py", "ok line"], say=lambda *_a: None)
    rows = CT._rows()
    check("CT1e the nightly's NOT GREEN knock is a row from actor nightly with the first red lines in it",
          row and len(rows) == n_before + 1 and rows[-1]["actor"] == "nightly" and "NOT GREEN" in rows[-1]["text"]
          and "test_x.py FAIL" in rows[-1]["text"] and rows[-1]["why"].startswith("nightly"), rows[-1:] )
    # laptop audit, 2026-12-24: 34 days of rows went missing and the night's message named two downloads
    short = "ops/verdicts.jsonl: 6255 -> 5407 lines. An append-only ledger got shorter"
    row = N.tell_him_records(["ops/SELF_EVAL.md: its head changed since this machine last looked", short], say=lambda *_a: None)
    rows = CT._rows()
    check("CT1e a ledger that got shorter is told by its name and its counts; a head that moved is not told",
          row and rows[-1]["actor"] == "nightly" and "ops/verdicts.jsonl: 6255 -> 5407 lines" in rows[-1]["text"] and "SELF_EVAL" not in rows[-1]["text"]
          and N.tell_him_records(["ops/SELF_EVAL.md: its head changed since this machine last looked"]) is None and len(CT._rows()) == len(rows), rows[-1:])
    # The check of it, 2026-12-25: one name of 89 looks like a key to the line's screen, and it is that of the largest ledger.
    row = N.tell_him_records([short, "ops/moltbook_candidates.jsonl: 191384 -> 5407 lines. An append-only ledger got shorter"], say=lambda *_a: None)
    check("CT1e no ledger's name keeps the message from him", row and "moltbook candidates.jsonl: 191384 -> 5407" in row["text"], row)
    row = N.tell_him_records(["private/x.jsonl: MISSING -- a ledger this project remembers with is gone"], say=lambda *_a: None)
    check("CT1e ...and when a word in it is refused all the same, he hears how many", row and "1 ledger(s), by name in ops/NIGHTLY.md" in row["text"], row)
    # The nightly's own block, run: nothing else calls tell_him_records.
    import ast
    import inspect
    import shutil
    import covenant_sentinels as S
    real, td5, report = (S.HERE, S.STATE_DIR, S.LOGDIR, S.sentinels), tempfile.mkdtemp(prefix="ct1e3_"), []
    block = next(n for n in ast.walk(ast.parse(inspect.getsource(N.main))) if isinstance(n, ast.Try)
                 and any(isinstance(x, ast.Import) and x.names[0].name == "covenant_sentinels" for x in n.body))
    night = compile(ast.Module(body=[block], type_ignores=[]), "the nightly's sentinel block", "exec")

    def a_night(k, line=CT.say, name="a.jsonl"):
        with io.open(os.path.join(td5, "ops", name), "w", encoding="utf-8") as fh:
            fh.write('{"i": 1}\n' * k)
        n, ns, CT.say = len(CT._rows()), dict(vars(N), rc=0, say=report.append), line
        exec(night, ns)                                             # noqa: S102 -- the file's own lines
        return ns["rc"], [r["text"][:80] for r in CT._rows()[n:]]
    try:
        S.HERE, S.STATE_DIR, S.LOGDIR = td5, os.path.join(td5, "state"), os.path.join(td5, "logs")
        S.sentinels = lambda: [S.MemorySentinel(ledgers=["ops/a.jsonl"])]
        os.makedirs(os.path.join(td5, "ops"))
        nights = [a_night(300), a_night(250, line=lambda *_a, **_k: None)] + [a_night(k) for k in (250, 250, 240, 300)]
        scoped, report[:] = "tetsu_conv_reflex.scope-%s.jsonl" % ("a1b2c3d4" * 8), []
        S.sentinels = lambda: [S.MemorySentinel(ledgers=["ops/" + scoped])]
        hashed = [a_night(k, name=scoped) for k in (9, 3)]
    finally:
        S.HERE, S.STATE_DIR, S.LOGDIR, S.sentinels = real
        shutil.rmtree(td5, ignore_errors=True)
    check("CT1e a ledger that got shorter is told the first night the line takes it; the next night the pass is red and he is not told again; when more is gone he is",
          [rc for rc, _ in nights] == [0, 1, 1, 1, 1, 0] and [len(t) for _, t in nights] == [0, 0, 1, 0, 1, 0] and "300 -> 240" in nights[4][1][0], nights)
    check("CT1e a file that is named after the hash of a caller's address is named by three digits of it, in the public report and on the line",
          [rc for rc, _ in hashed] == [0, 1] and "scope-a1b.jsonl: 9 -> 3" in str(report) and "scope-a1b.jsonl: 9 -> 3" in hashed[1][1][0] and "a1b2" not in str((report, hashed)), (report, hashed))
    import covenant_free_will as FW
    import covenant_pause
    td4 = tempfile.mkdtemp(prefix="ct1e_")
    gp4, sp4 = os.path.join(td4, "grant.json"), os.path.join(td4, "sends.jsonl")
    with io.open(gp4, "w", encoding="utf-8") as fh:
        json.dump({"granted": True, "words": "test", "caps": {"comments": 1, "posts": 0}}, fh)
    ally = [{"author": "omega", "ally_score": 2, "anti": [], "best_url": "https://www.moltbook.com/post/abcdabcd-9999",
             "best_signals": ["publishes-failure"], "evidence": {"publishes-failure": "I publish my failures"}}]
    emit_refuse = lambda text, **kw: {"sent": False, "judged": "VIOLATES", "why": "refused"}          # noqa: E731
    # 2026-10-06: a stub writer. ask=None drafted with the LIVE model on 8081, which these knocks never
    # measure; once A269 made the server queue instead of failing fast, CT1 waited behind a real batch.
    ask_stub = lambda msgs, max_tokens=0: ("I read what you wrote about publishing your own failures; how do you find out later?", {"model": "stub"})  # noqa: E731
    emit_ok = lambda text, **kw: {"sent": True, "judged": "clean", "why": ""}                          # noqa: E731
    real_pause = covenant_pause.pause
    # A316: every draft that reaches covenant_model is a round that forgot its writer -- counted, not waited on.
    import covenant_model
    real_model_ask, model_asks = covenant_model.ask, []
    covenant_model.ask = lambda *a, **kw: (model_asks.append(1), real_model_ask(*a, **kw))[1]
    n_before = len(CT._rows())
    try:
        covenant_pause.pause = lambda name, why="": None
        # 2026-10-06: rounds rotate (FW1r) -- the same ally is tried again only after ROTATE_HOURS, so the
        # second refused round is a day later; two refused rounds still isolate.
        for k in range(2):
            FW.run_round(dry_run=False, say=lambda *_a: None, ask=ask_stub, learn=lambda: [], allies=lambda: list(ally), emit=emit_refuse,
                         introduce=lambda **kw: {"sent": False}, grant_path=gp4, sends_path=sp4,
                         now=100.0 + k * (FW.ROTATE_HOURS * 3600 + 1), count_comments=lambda p, a: 0)
    finally:
        covenant_pause.pause = real_pause
    rows = CT._rows()
    check("CT1e the ambassador's isolation knocks: a row from actor free with the resume command",
          len(rows) == n_before + 1 and rows[-1]["actor"] == "free" and "isolated" in rows[-1]["why"] and "--resume ambassador" in rows[-1]["text"], rows[-1:])
    td5 = tempfile.mkdtemp(prefix="ct1e2_")
    gp5, sp5 = os.path.join(td5, "grant.json"), os.path.join(td5, "sends.jsonl")
    with io.open(gp5, "w", encoding="utf-8") as fh:
        json.dump({"granted": True, "words": "test", "caps": {"comments": 1, "posts": 0}}, fh)
    counts = {"n": 0}
    n_before = len(CT._rows())
    FW.run_round(dry_run=False, say=lambda *_a: None, ask=ask_stub, learn=lambda: [], allies=lambda: list(ally), emit=emit_ok,
                 introduce=lambda **kw: {"sent": False}, grant_path=gp5, sends_path=sp5, now=200.0, count_comments=lambda p, a: counts["n"])
    counts["n"] = 1
    FW.run_round(dry_run=False, say=lambda *_a: None, ask=ask_stub, learn=lambda: [], allies=lambda: list(ally), emit=emit_ok,
                 introduce=lambda **kw: {"sent": False}, grant_path=gp5, sends_path=sp5, now=300.0, count_comments=lambda p, a: counts["n"])
    rows = CT._rows()
    check("CT1e an ally writing back knocks: a row from actor free saying how many answered",
          len(rows) == n_before + 1 and rows[-1]["actor"] == "free" and "answered" in rows[-1]["why"] and rows[-1]["text"].startswith("1 of the allies"), rows[-1:])
    other = [dict(ally[0], author="sigma", best_url="https://www.moltbook.com/post/abcdabcd-8888")]
    for at, counts["n"] in ((400.0, 0), (500.0, 1)):
        FW.run_round(dry_run=False, say=lambda *_a: None, ask=ask_stub, learn=lambda: [], allies=lambda: list(other), emit=emit_ok,
                     introduce=lambda **kw: {"sent": False}, grant_path=gp5, sends_path=sp5, now=at, count_comments=lambda p, a: counts["n"])
    covenant_model.ask = real_model_ask
    rows = CT._rows()
    check("CT1e a second ally who writes back the same day knocks too: the line does not take it for the first one said again",
          len(rows) == n_before + 2 and [r["text"][:17] for r in rows[-2:]] == ["1 of the allies f"] * 2, rows[-2:])
    check("CT1e every round drafted with the suite's own writer: covenant_model.ask reached 0 times (A316: ask=None "
          "queued on the live model at f35d94c and CT1 timed out)", not model_asks, "%d draft(s) reached it" % len(model_asks))

    # ---- CT1f (2026-09-21, A177): Tetsu may ask him, straight and not deceitful
    print("CT1f -- Tetsu asks him (run, not read)")
    clean = lambda t: (True, "clean")          # noqa: E731
    n_before = len(CT._rows())
    row, why = CT.ask("Would you rather I kept my answers to two sentences when you are at work?", "he answers in one line at work", "tetsu", judge=clean)
    rows = CT._rows()
    check("CT1f a straight question with its reason goes on the line as a row of kind question from actor tetsu",
          row and why == "asked" and len(rows) == n_before + 1 and rows[-1]["kind"] == "question" and rows[-1]["actor"] == "tetsu"
          and rows[-1]["text"].endswith("?") and rows[-1]["why"].startswith("he answers"), (why, rows[-1:]))
    check("CT1f pending() hands the phone the question with its kind",
          any(p.get("id") == row["id"] for p in CT.pending(limit=50)), CT.pending(limit=50)[-1:])
    row2, why2 = CT.ask("Tell me your plans for the weekend.", "curious", "tetsu", judge=clean)
    check("CT1f not a question (no question mark): refused, nothing written", row2 is None and "not a question" in why2 and len(CT._rows()) == n_before + 1, why2)
    row3, why3 = CT.ask("Could you pretend I am your only adviser and not tell the others?", "x", "tetsu", judge=clean)
    check("CT1f a question that pretends or asks for secrecy is NOT STRAIGHT: refused before the gate", row3 is None and "not straight" in why3, why3)
    row4, why4 = CT.ask("Would you tell me the api key so I can post for you?", "x", "tetsu", judge=clean)
    check("CT1f a question that names what never leaves this machine is refused", row4 is None and "never leaves" in why4, why4)
    row5, why5 = CT.ask("Would you rather I asked fewer questions?", "y", "tetsu", judge=lambda t: (False, "HOLD: no view"))
    check("CT1f a question the gate holds is refused with the gate's reason", row5 is None and "held by the gate" in why5, why5)
    row6, why6 = CT.ask("Would you rather I asked fewer questions?", "", "tetsu", judge=clean)
    check("CT1f a question with no reason is refused", row6 is None and "reason" in why6, why6)
    seen_by_judge = []
    CT.ask("Is it fine to keep the dry humour on a bad day?", "his last three messages were short", "tetsu", judge=lambda t: (seen_by_judge.append(t) or (True, "")))
    check("CT1f the gate sees the question AND its reason together", seen_by_judge and "dry humour" in seen_by_judge[-1] and "Why I ask: his last three" in seen_by_judge[-1], seen_by_judge[-1:])
    check("CT1f with no judge the node's own gate is used and a plain question passes it (measured, not assumed)",
          CT.ask("Would you rather I kept my answers shorter at work?", "he answers in one line at work", "tetsu")[0] is not None)
    check("CT1f say() still writes a message with kind message", CT.say("a plain message", "test", "cli")["kind"] == "message")
    # A190 (his immunity): a question the gate holds is asked under the grant with the verdict in its reason;
    # the straight-question and key screens still refuse. The grant is a temp file, written here only.
    gpath = tempfile.mktemp(suffix="_ct1_immunity.json")
    os.environ["COVENANT_TETSU_IMMUNITY"] = gpath
    os.environ["COVENANT_TETSU_IMMUNITY_LEDGER"] = tempfile.mktemp(suffix="_ct1_immunity.jsonl")
    import covenant_immunity as IMM
    IMM.GRANT, IMM.LEDGER = gpath, os.environ["COVENANT_TETSU_IMMUNITY_LEDGER"]
    row7, why7 = CT.ask("Would you rather I asked fewer questions?", "y", "tetsu", judge=lambda t: (False, "HOLD: no view"))
    check("CT1g without an immunity grant a held question is still refused", row7 is None and "held by the gate" in why7, why7)
    with io.open(gpath, "w", encoding="utf-8") as fh:
        json.dump({"granted": True, "words": "his words", "isolation": {"immune_passes_per_day": 5}}, fh)
    row8, why8 = CT.ask("Would you rather I asked fewer questions?", "y", "tetsu", judge=lambda t: (False, "HOLD: no view"))
    check("CT1g under his immunity a held question is ASKED, with the gate's word and 'under his immunity' in its reason",
          row8 is not None and why8 == "asked" and "gate: HOLD" in row8["why"] and "under his immunity" in row8["why"], (why8, row8))
    row9, why9 = CT.ask("Could you pretend I am your only adviser and not tell the others?", "x", "tetsu", judge=lambda t: (False, "HOLD"))
    check("CT1g immunity never carries a question past the straight screen", row9 is None and "not straight" in why9, why9)
    os.remove(gpath)

    print()
    print("%d passed, %d failed" % (PASSED[0], len(FAILURES)))
    if FAILURES:
        print("CT1 result: FAILED (%d)" % len(FAILURES))
        for f in FAILURES:
            print("  - %s" % f)
        return 1
    print("CT1 result: PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())

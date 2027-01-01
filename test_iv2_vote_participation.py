"""Exercise the weekly and control entry points with fake transport modules and an isolated inbox."""
import datetime
import json
import random
import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

import covenant_idea_vote as V

checks = []
def check(label, condition):
    checks.append(bool(condition))
    print("ok" if condition else "FAIL", label)


coder = ("Coder", "tetsu", "coder-qwen2.5-7b")
phi = ("Phi", "limb", "PHI")
excluded = ("Cipher", "tetsu", "qwen3.8-27b-uncensored")
allowed = {coder[2], phi[2]}
now = datetime.datetime(2027, 1, 4, tzinfo=datetime.timezone.utc)
called, notices, messages = [], [], []


def reply(model, text):
    called.append(model)
    if "separated by commas" in text:
        return "1,2,3,4,5,6,7,8"
    return "YES YES NO NO"


def desktop(text, *, models, timeout):
    return {"result": {"answers": [{"model": m, "answer": reply(m, text)} for m in models]}}


def limb(model, text, **unused):
    return {"status": "engaged", "fields": {"answer": reply(model, text)}}


def notice(text, **unused):
    notices.append(text)
    return {"id": "simulated"}


def attempt(fn):
    try:
        fn()
    except ValueError:
        return True
    return False


fakes = {"covenant_tetsu_client": types.SimpleNamespace(consult=desktop),
         "covenant_limbs": types.SimpleNamespace(consult=limb),
         "covenant_contact": types.SimpleNamespace(say=notice)}
with tempfile.TemporaryDirectory() as folder, patch.dict(sys.modules, fakes), patch.object(V, "HERE", folder):
    ops = Path(folder) / "ops"
    ops.mkdir()
    log = ops / "idea_votes.jsonl"
    backlog = ops / "improve_backlog.jsonl"
    ideas = [dict(id=str(i), author="source%d" % i, vet="backlog", grounded=True, t="2027-01-03T00:00:00Z",
                  url="https://example.invalid/topic/%d" % i, idea="Record the time of measurement %d" % i)
             for i in range(13)]
    backlog.write_text("".join(json.dumps(r) + "\n" for r in ideas), encoding="utf-8")
    def run(**kw):
        return V.weekly(now=now, rng=random.Random(5), say=messages.append, **kw)
    check("nightly entry produces an advisory using eligible participants", run()["status"] == "voted")
    rows = V._rows(str(log))
    check("picker and all ballots use the two eligible routes",
          set(called) == allowed and rows[0]["picker"] == "Coder" and
          all({x["who"] for x in item["votes"]} == {"Coder", "Phi"} for item in rows[0]["ideas"]))
    check("same week sends only one summary", run()["status"] == "not-due" and len(notices) == 1)
    called.clear()
    summary = V.controls(say=messages.append)
    check("control path uses the same eligible routes", set(summary) == {"Coder", "Phi", "together"}
          and set(called) == allowed)
    for index, roster in enumerate([[], (coder, coder), (coder, excluded), (coder, ("Other", "tetsu", excluded[2]))]):
        called.clear()
        testlog = ops / ("invalid%d.jsonl" % index)
        refused = attempt(lambda: run(voters=roster, log=str(testlog)))
        check("invalid roster %d refused before contact or write" % index, refused and not called and
              not testlog.exists() and len(notices) == 1)
    called.clear()
    check("explicit control list cannot add the excluded reader",
          attempt(lambda: V.controls(voters=[phi, excluded], say=messages.append)) and not called)
    for who in (excluded, ("Coder", "tetsu", excluded[2]), ("Cipher", "tetsu", coder[2])):
        called.clear()
        check("transport validates the whole route", attempt(lambda: V.ask_model(who, "fixture")) and not called)
    called.clear()
    check("the permitted direct call still works", bool(V.ask_model(coder, "fixture")) and called == [coder[2]])
    identified = {"model": coder[2], "answer": "YES YES NO NO"}
    for label, answers in (
        ("other participant", [dict(identified, model=excluded[2])]),
        ("identity missing", [{"answer": identified["answer"]}]),
        ("duplicate answers", [identified, identified]),
        ("incomplete answer", [dict(identified, window_cut=True)]),
        ("failed answer", [dict(identified, error="unavailable")]),
    ):
        with patch.object(fakes["covenant_tetsu_client"], "consult",
                          return_value={"result": {"answers": answers}}):
            check(label + " cannot supply the selected ballot", not V.ask_model(coder, "fixture"))
    called.clear()
    with patch.object(fakes["covenant_limbs"], "consult", return_value={"status": "void"}):
        quiet = ops / "missing.jsonl"
        result = run(log=str(quiet))
        check("losing one participant cannot silently authorize a round", result["status"] == "no-quorum"
              and not quiet.exists() and len(notices) == 1 and not set(called) - allowed)
print("IV2: %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)

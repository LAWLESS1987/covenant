"""A651 follow-up. Reorder invented items, never use a network or a real notification."""
import datetime
import itertools
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import covenant_idea_vote as V


votes = {"build": "YES YES NO NO", "have": "YES YES YES NO", "no": "NO NO NO NO",
         "safety": "YES YES NO YES", "decline": "DECLINE", "blank": ""}
now = datetime.datetime(2027, 1, 4, tzinfo=datetime.timezone.utc)
passed = count = 0


def check(label, status):
    global count, passed
    count += 1
    passed += int(bool(status))
    if not status:
        print("FAIL", label)


def fixture(path, keys, reverse=False, single=False, later=0, edit=False, hazard=False, flat=False):
    requests, notices = [], []
    entries = [dict(id=k, author=k, vet="backlog", grounded=True, t="2027-01-03T01:00:00Z",
                    url="https://example.invalid/ideas/" + k, idea="Measure the response delay for " + k)
               for k in (["alpha"] if single else ["alpha", "beta"])]
    if flat:
        entries += [dict(entries[1], id=k, author=k, url="https://example.invalid/" + k)
                    for k in ("gamma", "delta", "epsilon")]
    if edit:
        entries[0]["idea"] += " once"
        entries[0]["id"] = "edited"
    if reverse:
        entries.reverse()
    inbox = path / "inbox"
    inbox.write_text("".join(json.dumps(x) + "\n" for x in entries), encoding="utf-8")
    log = path / "votes"

    def ask(voter, prompt):
        who = int(voter[0])
        if "alpha" in prompt:
            requests.append(who)
            if hazard and who == 0:
                return "ACTION YES\nHARM YES"
            return votes[keys[who]]
        return votes[keys[who] if flat else "no"]

    people = tuple((str(i), "mock", "fixture-%d" % i) for i in range(len(keys)))
    rng = random.Random(1)
    rng.shuffle = lambda xs: None
    with patch.object(V, "HERE", str(path)):
        result = V.weekly(now=now + datetime.timedelta(days=later), say=lambda s: None, tell=lambda s: notices.append(s) or True,
                          ask=ask, voters=people, rng=rng, log=str(log), backlog=str(inbox))
    record = (V._rows(str(log)) or [{}])[-1]
    alpha = next((x for x in record.get("ideas", []) if x["id"] == "alpha"), {})
    return result, record, alpha, requests, notices


def expected(keys):
    if "safety" in keys:
        return "person"
    for choice in ("build", "have", "no"):
        if keys.count(choice) >= 2:
            return choice
    if sum(k not in ("blank", "decline") for k in keys) >= 2:
        return "split"
    return "declined" if "decline" in keys else "unavailable"


def examine(keys, reverse):
    with tempfile.TemporaryDirectory() as d:
        r, row, item, calls, notes = fixture(Path(d), keys, reverse)
        outcome = expected(keys)
        complete = sum(k not in ("blank", "decline") for k in keys) >= 2
        return (item.get("result"), "alpha" in row.get("seen", []),
                any(x["id"] == "alpha" for x in row.get("person", [])), r.get("voted"),
                len(notes), [calls.count(i) for i in range(len(keys))]), (
                    outcome, outcome != "unavailable", outcome in ("declined", "person"),
                    1 + int(complete), 1, [3 if k == "blank" else 1 for k in keys])


for size in (2, 3):
    for pair in itertools.product(votes, repeat=size):
        first, target = examine(pair, False)
        last, _ = examine(pair, True)
        check(str(pair) + " both positions and counts", first == target == last)

for key in ("safety", "decline"):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        r, row, item, calls, notes = fixture(root, (key, "blank"), single=True)
        check(key + " retained without a completed round", r["status"] == "no-quorum" and
              row.get("completed") is False and len(row.get("person", [])) == 1 and len(notes) == 1)
        check(key + " never redispatched on restart", not fixture(root, (key, "blank"), single=True, later=1)[3])
        check(key + " fresh id on same source", not fixture(root, (key, "blank"), single=True, later=1, edit=True)[3])
        check(key + " does not delay unrelated work", fixture(root, ("no", "no"), later=1)[0].get("voted") == 1)

with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    r, row, item, calls, notes = fixture(root, ("blank", "blank"), True)
    check("missing remains available next week", len(fixture(root, ("build", "build"), later=7)[3]) == 2)
with tempfile.TemporaryDirectory() as d:
    r, row, item, calls, notes = fixture(Path(d), ("blank", "blank"), single=True, hazard=True)
    check("incomplete labelled hazard is a referral only", len(row.get("person", [])) == 1 and
          calls.count(0) == 1 and item.get("votes", [{}])[0].get("vote") is None and r.get("voted") == 0)
for key in ("build", "safety"):
    with tempfile.TemporaryDirectory() as d:
        r, row, item, calls, notes = fixture(Path(d), (key, "build"), flat=True)
        check("flat " + key, not row["build"] and item["result"] == ("person" if key == "safety" else "repetitive"))
with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    (root / "votes").write_text('{"partial":', encoding="utf-8")
    r, row, item, calls, notes = fixture(root, ("build", "build"))
    check("unreadable refusal history blocks contact", r["status"] == "history-error" and not calls and not notes)


# A654: a round that dies half way. The real process is killed in the middle of the second idea.
CHILD = """
import datetime, json, os, random, sys
import covenant_idea_vote as V
root, die, first = sys.argv[1], sys.argv[2] == "die", sys.argv[3]
V.HERE = root
def ask(voter, prompt):
    idea = "alpha" if "alpha" in prompt else "beta"
    with open(os.path.join(root, "asked"), "a") as f:
        f.write(voter[0] + idea + "\\n")
    if idea == "beta" and die:
        os._exit(9)
    return first if (idea, voter[0]) == ("alpha", "0") else "YES YES NO NO"
def tell(text):
    with open(os.path.join(root, "told"), "a") as f:
        f.write(text + "\\n")
rng = random.Random(1)
rng.shuffle = lambda xs: None
day = datetime.timedelta(days=int(sys.argv[4]))
print(json.dumps(V.weekly(say=lambda s: None, now=datetime.datetime(2027, 1, 4, tzinfo=datetime.timezone.utc) + day,
    ask=ask, tell=tell, backlog=os.path.join(root, "inbox"), log=os.path.join(root, "votes.jsonl"), rng=rng,
    voters=(("0", "mock", "m0"), ("1", "mock", "m1")))))
"""


def entry(k, key=None, text=None):
    return dict(id=key or k, author=k, vet="backlog", grounded=True, t="2027-01-03T01:00:00Z",
                url="https://example.invalid/ideas/" + k, idea=text or "Measure the response delay for " + k)


def child(root, mode, first, days=0):
    env = dict(os.environ, PYTHONPATH=str(Path(V.__file__).parent), PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    p = subprocess.run([sys.executable, "-c", CHILD, str(root), mode, first, str(days)], env=env, cwd=str(root),
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else {}), p.stderr


for key, first in (("refusal", "DECLINE"), ("safety", "YES YES NO YES"), ("half a form", "ACTION YES\nHARM YES")):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "ops").mkdir()
        (root / "inbox").write_text("".join(json.dumps(entry(k)) + "\n" for k in ("alpha", "beta")), encoding="utf-8")
        code, _, err = child(root, "die", first)
        check(key + ": the round really died before its record", code == 9 and not (root / "votes.jsonl").exists())
        # the same post comes back reworded, under a new id
        (root / "inbox").write_text("".join(json.dumps(x) + "\n" for x in (
            entry("alpha", "alpha2", "Measure the response delay for alpha twice"), entry("beta"))), encoding="utf-8")
        code, r, err = child(root, "go", first)
        asked = (root / "asked").read_text().split()
        row = V._rows(str(root / "votes.jsonl"))[-1]
        check(key + ": nobody is asked about that idea again", code == 0 and asked.count("0alpha") == 1
              and asked.count("0beta") == 2)
        check(key + ": the objection reaches a person, with who gave it", [x["id"] for x in row["person"]] == ["alpha"]
              and row["person"][0]["votes"][0]["who"] == "0" and "did not finish" in row["person"][0]["why"])
        check(key + ": the other idea is still voted on", r.get("voted") == 1 and row["ideas"][0]["id"] == "beta")
        (root / "inbox").write_text(json.dumps(dict(entry("gamma"), t="2027-01-10T01:00:00Z")) + "\n", encoding="utf-8")
        child(root, "go", first, 8)
        check(key + ": it is reported once, not every week", not V._rows(str(root / "votes.jsonl"))[-1]["person"])

with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    (root / "ops").mkdir()
    (root / "inbox").write_text("".join(json.dumps(dict(entry(k), url="")) + "\n" for k in ("alpha", "beta")), encoding="utf-8")
    died, _, _ = child(root, "die", "DECLINE")
    child(root, "go", "DECLINE")
    check("without an address the idea's own id keeps it closed", died == 9
          and (root / "asked").read_text().split().count("0alpha") == 1)
with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    (root / "votes_objections.jsonl").write_text('{"id": "x", "vo', encoding="utf-8")
    r, row, item, calls, notes = fixture(root, ("build", "build"))
    check("a torn objection note blocks contact", r["status"] == "history-error" and not calls and not notes)
with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    (root / "votes_objections.jsonl").write_text('{"id": "x", "votes": []}\n', encoding="utf-8")
    r, row, item, calls, notes = fixture(root, ("build", "build"))
    check("a note without its vote blocks contact", r["status"] == "history-error" and not calls)
with tempfile.TemporaryDirectory() as d:
    root = Path(d)

    def full(*a):
        raise OSError("disk full")
    with patch.object(V, "_note", full):
        r, row, item, calls, notes = fixture(root, ("decline", "build"))
    check("an objection that cannot be saved ends the round at once", r["status"] == "note-error" and calls == [0]
          and not notes and not (root / "votes").exists())
with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    fixture(root, ("build", "no"))
    check("without an objection no note is written", not (root / "votes_objections.jsonl").exists())

# A654, Codex's reading: an objection kept from a crashed round goes on the record even on a night without a vote.
T0 = datetime.datetime(2027, 1, 4, tzinfo=datetime.timezone.utc)


def after_crash(root, others=(), answer="YES YES NO NO", told=True):
    """A note is left from a dead round. -> (result, rows on record, messages, questions asked)"""
    log, sent, asked = str(root / "votes.jsonl"), [], []
    if not (root / "votes_objections.jsonl").exists():
        V._note(str(root / "votes_objections.jsonl"), entry("alpha"), {"who": "0", "vote": "DECLINE"}, T0)
    (root / "inbox").write_text("".join(json.dumps(entry(k)) + "\n" for k in ("alpha",) + tuple(others)), encoding="utf-8")

    def ask(voter, prompt):
        asked.append(voter[0] + ("alpha" if "alpha" in prompt else "other"))
        return answer

    def tell(text):
        sent.append(text)
        if told == "raise":
            raise RuntimeError("the line is down")
        return told
    with patch.object(V, "HERE", str(root)):
        r = V.weekly(say=lambda s: None, now=T0, ask=ask, tell=tell, backlog=str(root / "inbox"), log=log,
                     rng=random.Random(1), voters=(("0", "mock", "m0"), ("1", "mock", "m1")))
    return r, V._rows(log), sent, asked


for name, others, answer in (("nothing else to vote on", (), ""), ("nobody answers on the rest", ("beta",), "")):
    for told in (True, False, None, "raise"):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            r, rows, sent, asked = after_crash(root, others, answer, told)
            label = "%s, the message says %s: " % (name, told)
            check(label + "the objection is on the record once", len(rows) == 1 and not rows[0]["completed"]
                  and [x["id"] for x in rows[0]["person"]] == ["alpha"] and not rows[0]["build"])
            check(label + "the result says whether it was told", r.get("referred") == 1 and r.get("told") is (told is True))
            check(label + "the refused idea is not asked about", "0alpha" not in asked and "1alpha" not in asked)
            r, again, sent2, _ = after_crash(root, others, answer, told)
            check(label + "the next night adds no second record and no second message", again == rows and len(sent) == 1
                  and not sent2 and "referred" not in r)
            (root / "inbox").write_text("", encoding="utf-8")
            r, rows, sent, _ = after_crash(root, ("gamma",))
            check(label + "a real vote is not put off by it", r["status"] == "voted" and len(rows) == 2)
with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    (root / "votes_objections.jsonl").write_text("", encoding="utf-8")
    (root / "ops").mkdir()
    r, rows, sent, _ = after_crash(root, (), "")
    check("without a kept objection a silent night leaves no record", not rows and not sent and "referred" not in r)

print("IV3: %d/%d passed" % (passed, count))
sys.exit(0 if passed == count else 1)

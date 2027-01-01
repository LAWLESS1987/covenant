"""A651 follow-up. Reorder invented items, never use a network or a real notification."""
import datetime
import itertools
import json
import random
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

print("IV3: %d/%d passed" % (passed, count))
sys.exit(0 if passed == count else 1)

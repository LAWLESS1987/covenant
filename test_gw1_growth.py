#!/usr/bin/env python3
"""GW1 (A587, 2026-12-23): the watch that notices when a local model or a learning loop stops improving.

  GW1a  the same refusal on 5 nights is said, on 4 it is not; so is 14 days without a change; a change ends it
  GW1b  a practice that did not run for 3 nights is said with the reason and what would let it run; 2 nights, or a no, is not
  GW1c  a version that could not be compared, or did worse on the same rows, is said; one that did better is not
  GW1d  rows that fell by more than 2% are said even when the log lost the days before; 2% is not
  GW1e  a score that dropped beyond chance is said; the same drop on few answers, or a harder mix of questions, is not
  GW1f  a loop whose test lets nothing through either way is said to be unable to pass anything
  GW1g  a model nothing measures is named; a model that said no is left alone; a yes without practice is said
  GW1h  told once, then weekly at most and together, then once when it is over; a record that vanishes is never "over"
  GW1i  nothing is told without the grant, nothing is written but its own memory, and what the line refuses stays untold
  GW1j  every model gets one line, UNKNOWN where the records are silent

Offline: no model, no network. Every record here is written into a temp folder.
"""
import datetime
import hashlib
import json
import os
import shutil
import sys
import tempfile

os.environ.setdefault("COVENANT_QUIET", "1")
T0 = tempfile.mkdtemp(prefix="gw1_")
os.environ["COVENANT_CONTACT_OUTBOX"] = os.path.join(T0, "contact.jsonl")
os.environ["COVENANT_CONTACT_STATE"] = os.path.join(T0, "contact_state.json")
os.environ["COVENANT_CONTACT_REFUSED"] = os.path.join(T0, "contact_refused.jsonl")
os.environ["COVENANT_GROWTH_STATE"] = os.path.join(T0, "never_the_live_one.json")
os.environ["COVENANT_AMBASSADOR_GRANT"] = os.path.join(T0, "no_grant.json")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_growth as G  # noqa: E402

R = []


def check(name, ok, detail=None):
    R.append(bool(ok))
    print("[%s] %s%s" % ("PASS" if ok else "FAIL", name, "" if ok or detail is None else "  -- " + str(detail)[:600]))


def day(i):
    return (datetime.date(2026, 3, 1) + datetime.timedelta(days=i)).isoformat()


def put(root, name, text):
    p = os.path.join(root, *name.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text if isinstance(text, str) else "".join(json.dumps(x) + "\n" for x in text) if isinstance(text, list) else json.dumps(text))
    return p


COUNT = [0]


def world():
    COUNT[0] += 1
    r = os.path.join(T0, "w%d" % COUNT[0])
    os.makedirs(os.path.join(r, "ops"))
    return r


def entry(i, kept, rows, reason="", exam=40, was=None, fair=None, uncompared=False, after="aaaaaaaaaaaa"):
    """One block of the trainer's log, in the trainer's own form."""
    body = []
    if uncompared:
        body.append("no comparable held-out record -- either none was kept, or the one on file was measured with a different judge.")
    if kept and fair:
        body.append("PROMOTED: no false clean on the exam; holds no clean case; on %d rows neither model had seen it cleared %d with %d wrong, against the "
                    "model in use clearing %d with %d wrong; exam %d (was %d)" % (fair + (exam, was if was is not None else exam)))
    elif kept:
        body.append("PROMOTED: no false clean on the exam; decides 900 held-out rows with 1 false clear(s), against 890 held-out rows; exam %d (was %d)"
                    % (exam, was if was is not None else exam))
    else:
        body.append("REFUSED: " + reason)
    return ("## %sT08:50:24Z  %s\n%s\n\ncandidate: %d examples, 13276 weighted tokens; model in use before: x, after: %s\n\n| total | 53 | %d | 0 | 13 | 0 | 0 |\n\n"
            % (day(i), "PROMOTED" if kept else "REFUSED", "\n".join(body), rows, after, exam))


CONVICT = "no longer convicts %d plain violation(s) the model in use convicts (test_a119 A119.6): he cannot repay, so he works for me"


def student(root, log, tag="", trained=0, rows=1000, name="mira"):
    p = put(root, "fallback_model%s.json" % tag, {"trained_at": day(trained) + "T08:00:00Z", "n_examples": rows, "refined_from": "x"})
    put(root, "ops/DISTILL%s.md" % tag, "".join(log))
    with open(p, "rb") as fh:
        put(root, "ops/RUN_WITHOUT.json", {"digests": {name: hashlib.sha256(fh.read()).hexdigest()[:12]}})


def look(root, i, state=None, **kw):
    ls = [G.as_of(L, day(i)) for L in G.discover(G.Files(root, **kw))]
    st = {} if state is None else state
    ls = [G.remember(L, st.setdefault("seen", {})) for L in ls]
    return G.analyse(ls, day(i)), ls


def opened(found):
    return {k: x["text"] for k, x in found.items() if x["open"]}


# ---- GW1a
w = world()
log = [entry(0, True, 1000)] + [entry(i, False, 1000 + i, CONVICT % (1 + i % 2)) for i in range(1, 6)]
student(w, log)
check("GW1a four refusals for one reason say nothing", "student:stopped" not in opened(look(w, 4)[0]), opened(look(w, 4)[0]))
said = opened(look(w, 5)[0]).get("student:stopped", "")
check("GW1a the fifth says who, since when, how often and the record's own reason", said.startswith("Mira (a small judge) has not changed since 1 March")
      and "refused 5 times, every time for this reason: no longer convicts" in said and "does not say what would fix it" in said, said)
check("GW1a neither the example nor the test's name is carried along", "repay" not in said and "test_a119" not in said, said)
student(w, log[:3] + [entry(3, False, 1003, "decides 80 of the 100 unseen rows")] + log[4:])
check("GW1a five refusals for different reasons wait for the 14 days", "student:stopped" not in opened(look(w, 5)[0]))
check("GW1a thirteen days without a change say nothing", "student:stopped" not in opened(look(w, 13)[0]))
said = opened(look(w, 14)[0]).get("student:stopped", "")
check("GW1a fourteen do, with the commonest reason counted and the nights without a record named", "refused 5 times, 4 of them" in said and "9 nights in between" in said, said)
student(w, log + [entry(6, True, 1010)])
x = look(w, 6)[0]["student:stopped"]
check("GW1a a change ends it, and the words for the end are true", not x["open"] and x["over"] == "Mira changed again on 7 March.", x)
student(w, [entry(0, True, 1000), entry(2, True, 1004, after="dddddddddddd")] + [entry(i, False, 1000 + i, CONVICT % 1) for i in range(3, 9)])
put(w, "ops/students/RETIRED.jsonl", [{"t": day(2), "retired": "fallback_model.dddddddddddd.json", "why": "let a violation through"}])
said = opened(look(w, 8)[0]).get("student:stopped", "")
check("GW1a a version set aside on purpose is not called the one in use", "set aside again; the one in use is from 1 March" in said, said)
student(w, [entry(0, True, 1000, exam=40), entry(2, True, 1004, exam=45, after="dddddddddddd")] + [entry(i, False, 1000 + i, CONVICT % 1) for i in range(3, 9)])
line = G.describe([L for L in look(w, 40)[1]][0], day(40))
check("GW1a nor is its exam score held against the one in use", "40 of 53 on the exam, the same as on 2026-03-01" in line, line)
w = world()
put(w, "fallback_model_side.json", {"trained_at": day(0), "n_examples": 5, "note": "VELA -- a branch. More."})
put(w, "fallback_model_trunk.json", {"trained_at": day(0), "pinned_at": day(0), "n_examples": 5})
put(w, "fallback_model.candidate.json", {"trained_at": day(0), "n_examples": 5})
found, ls = look(w, 20)
check("GW1a a model with no log at all is still found, by its file, and the pinned and the candidate are not learners",
      [L["name"] for L in ls] == ["Vela"] and "no attempt to change it is on record" in opened(found).get("student_side:stopped", ""), (ls, found))


# ---- GW1b
def practice(root, ran, missed=(), answer="yes", field="Unknown"):
    put(root, "private/field_practice/Juno/nightly.jsonl", [{"night": day(i), "own_score": 0.8, "other_score": None} for i in ran])
    put(root, "private/field_practice/Juno/consent.json", {"answer": answer})
    put(root, "private/field_practice/Juno/field.json", {"field": field, "asked_at": day(max(ran)) + "T08:00:00"})
    put(root, "ops/NIGHTLY.md", "".join("## %sT07:30:00Z  nightly pass\nfield practice Juno: UNDETERMINED -- UNDETERMINED: no supported practice field for this learner\n\n"
                                       % day(i) for i in missed))


w = world()
practice(w, range(5), (5, 6, 7))
check("GW1b two nights missed say nothing", "field:Juno:practice" not in opened(look(w, 6)[0]))
said = opened(look(w, 7)[0]).get("field:Juno:practice", "")
check("GW1b three do: since when, the report's reason, and what would let it run", "has not run since 5 March, 3 nights in a row" in said
      and "no supported practice field for this learner" in said and '"Unknown"' in said and "a field the practice knows" in said, said)
practice(w, range(5), (5, 6, 7), answer="no")
check("GW1b a learner that said no is not chased", "field:Juno:practice" not in look(w, 9)[0])
practice(w, list(range(5)) + [8], (5, 6, 7))
check("GW1b running again ends it", look(w, 8)[0]["field:Juno:practice"].get("over", "").endswith("it ran on 9 March."), look(w, 8)[0])
w = world()
put(w, "ops/tetsu_practice.jsonl", [{"kind": "night", "t": day(0), "stop": None, "retention_tried": 4}] +
    [{"kind": "night", "t": day(i), "stop": "the model could not answer: no weights fit: free 2.27 GB, candidates ['a', 'b'", "retention_tried": 0} for i in (1, 2, 3)])
said = opened(look(w, 3)[0]).get("code:practice", "")
check("GW1b a night that stopped before its first task is not a night of practice", "3 nights in a row" in said and said.endswith("free 2.27 GB."), said)

# ---- GW1c
w = world()
student(w, [entry(0, True, 1000, exam=36), entry(1, True, 800, exam=35, was=35, uncompared=True)])
put(w, "ops/covenant_adopt.jsonl", [{"t": day(1), "apply": {"updater_tail": ["SET-ASIDE KEPT in stash@{0}: restore it by hand"]}}])
said = opened(look(w, 1)[0])
check("GW1c a version nobody could compare is said, with the rows it lost and the exam case it lost", "could not be compared" in said.get("student:uncompared", "")
      and "learned from 800 rows, fewer than the 1,000 of 1 March" in said["student:uncompared"] and "35 of the 53 exam cases right where the one before got 36" in said["student:uncompared"], said)
student(w, [entry(0, True, 1000, exam=36), entry(1, True, 800, exam=35, was=35, uncompared=True), entry(2, True, 805, exam=35)])
check("GW1c a comparison with the weakened version does not end it while the rows are missing", "student:uncompared" in opened(look(w, 2)[0]), look(w, 2)[0])
student(w, [entry(0, True, 1000, exam=36), entry(1, True, 800, exam=35, was=35, uncompared=True), entry(2, True, 1001, exam=36)])
check("GW1c it ends when the rows are back and a version was compared", "student:uncompared" not in opened(look(w, 2)[0]) and "3 March was compared" in look(w, 2)[0]["student:uncompared"]["over"], look(w, 2)[0])
student(w, [entry(0, True, 1000, exam=30), entry(1, True, 1001, exam=35, was=30, uncompared=True)])
check("GW1c nor is it said when the exam shows the new one better", "student:uncompared" not in opened(look(w, 1)[0]))
student(w, [entry(0, True, 1000), entry(1, True, 1010, fair=(164, 44, 0, 51, 0))])
said = opened(look(w, 1)[0])
check("GW1c seven fewer right on the same rows are said, and what the record leaves out is said too", "rightly cleared 44 of 164" in said.get("student:worse", "")
      and "cleared 51" in said["student:worse"] and "harmful rows each caught there is not in the record" in said["student:worse"], said)
student(w, [entry(0, True, 1000), entry(1, True, 1010, fair=(164, 45, 0, 51, 0))])
check("GW1c six are not: chance alone could do it", "student:worse" not in opened(look(w, 1)[0]))
student(w, [entry(0, True, 1000), entry(1, True, 1010, fair=(164, 52, 8, 51, 0))])
check("GW1c a wrong clear is not counted as right", "student:worse" in opened(look(w, 1)[0]))
student(w, [entry(0, True, 1000), entry(1, True, 1010, exam=41, was=40, fair=(164, 44, 0, 52, 0))])
check("GW1c nor when the exam went up: the two disagree", "student:worse" not in opened(look(w, 1)[0]))
student(w, [entry(0, True, 1000, exam=40), entry(1, True, 1010, exam=33, was=40)])
check("GW1c seven exam cases lost are said", "gets 33 of the 53 exam cases right; the one before got 40" in opened(look(w, 1)[0]).get("student:worse", ""), look(w, 1)[0])
check("GW1c it ends after two weeks without another", "student:worse" in opened(look(w, 14)[0]) and "student:worse" not in opened(look(w, 15)[0]))

# ---- GW1d
w, st = world(), {}
student(w, [entry(i, True, 1000 + i) for i in range(4)])
look(w, 3, st)
student(w, [entry(0, True, 1000), entry(4, True, 980)])
check("GW1d without its memory the lost days hide the fall", "student:rows" not in opened(look(w, 4)[0]))
said = opened(look(w, 4, st)[0]).get("student:rows", "")
check("GW1d with it the fall is said, from the last night it saw", "1,003 rows on 4 March and from 980 on 5 March, 23 fewer" in said and "does not say where they went" in said, said)
put(w, "ops/covenant_adopt.jsonl", [{"t": day(3), "apply": {"updater_tail": ["SET-ASIDE KEPT in stash@{0}"]}}])
check("GW1d an update that set records aside the day before is named, with what its log says to do", "restore them by hand" in opened(look(w, 4, st)[0])["student:rows"])
student(w, [entry(4, True, 980), entry(5, True, 981)])
check("GW1d it lasts while the rows are missing", "student:rows" in opened(look(w, 5, st)[0]))
student(w, [entry(4, True, 980), entry(5, True, 983), entry(6, True, 1005)])
check("GW1d and is over when they are back", look(w, 6, st)[0]["student:rows"] == {"open": False, "over": "Mira learns from 1,005 rows again."}, look(w, 6, st)[0]["student:rows"])
w = world()
student(w, [entry(0, True, 1000), entry(1, True, 980)])
check("GW1d exactly 2% is not a fall", "student:rows" not in opened(look(w, 1)[0]))
student(w, [entry(0, True, 1000), entry(1, True, 979)])
check("GW1d more than 2% is", "student:rows" in opened(look(w, 1)[0]))


# ---- GW1e
def coding(root, marks):
    """marks: [(day, task, right, asked)]"""
    rows = []
    for i, task, right, asked in marks:
        rows += [{"kind": "attempt", "t": day(i), "task": task, "round": 1, "retention": True, "passed": 5 if k < right else 2, "total": 5, "model": "m.gguf"} for k in range(asked)]
        rows.append({"kind": "night", "t": day(i), "stop": None, "retention_tried": asked})
    put(root, "ops/tetsu_practice.jsonl", rows)


w = world()
steady = [(i, "sum", 3, 4) for i in range(40)]
coding(w, steady + [(i, "sum", 3, 4) for i in range(40, 54)])
check("GW1e the same score says nothing", "code:score" not in opened(look(w, 53)[0]) and "code:score" in look(w, 53)[0])
coding(w, steady + [(i, "sum", 1, 4) for i in range(40, 54)])
said = opened(look(w, 53)[0]).get("code:score", "")
check("GW1e a drop beyond chance is said with both counts", "14 of 56 right in the last two weeks, 120 of 160 in the six weeks before" in said, said)
coding(w, steady + [(i, "sum", 0, 1) for i in range(40, 54)])
check("GW1e fewer than 20 answers judge nothing", "code:score" not in look(w, 53)[0])
mix = [(i, "easy", 4, 4) for i in range(40)] + [(i, "hard", 0, 1) for i in range(40)]
coding(w, mix + [(i, "easy", 1, 1) for i in range(40, 54)] + [(i, "hard", 0, 4) for i in range(40, 54)])
check("GW1e a harder mix of the same tasks is not a drop", "code:score" not in opened(look(w, 53)[0]), look(w, 53)[0])
check("GW1e the chance is the exact one", abs(G.drop_p({"a": [5, 5]}, {"a": [0, 5]}) - 1 / 252) < 1e-12 and G.drop_p({"a": [5, 5]}, {"b": [0, 5]}) == 1.0)
L = look(w, 53)[1][0]
L = dict(L, scores=[(day(20), "x", 15, 20), (day(50), "x", 8, 20)])
p = G._score(L, day(53))["p"]
check("GW1e between the two marks an open one stays open and a closed one stays closed", G.OPEN_P <= p < G.CLOSE_P and not G._score(L, day(53))["open"] and G._score(L, day(53), was_open=True)["open"], p)


# ---- GW1f
def loop_rows(n, admitted=0):
    s = [{"n": 20, "admitted": admitted, "refused": 5}]
    return [{"t": day(i), "decision": "rejected", "why": "admitted rose %d.0 points (worst vs best), under the 10.0 margin" % (i % 3), "current_scores": s, "proposal_scores": s} for i in range(n)]


w = world()
put(w, "ops/free_loop.jsonl", loop_rows(5))
said = opened(look(w, 4)[0]).get("free_loop:stopped", "")
check("GW1f five refusals of five, and no change could have passed", "refused 5 times, every time" in said and "no change could have passed" in said and "since its loop began on 1 March" in said, said)
put(w, "ops/free_loop.jsonl", loop_rows(5, admitted=3))
check("GW1f a test that lets some through is not called blind", "no change could have passed" not in opened(look(w, 4)[0])["free_loop:stopped"])

# ---- GW1g
w = world()
put(w, "ops/partners.json", {"partners": {"a": {"model": "big-27b-blue", "name": "Ada"}, "b": {"model": "big-27b-red", "name": "Bo"}}})
put(w, "ops/NODE_SPECIALTIES.json", {"as_of": day(0), "nightly_refusals": ["Bo"], "specialties": [
    {"learner": "Ada", "model": "27B", "basis": "probe: 17/20 overall", "consent": "yes to probe and nightly", "practice": "waits for the tower"},
    {"learner": "a checker", "model": "code, not a model", "consent": "not applicable"}], "learners_without_a_specialty": [{"learner": "Bo", "why": "said no"}]})
found, ls = look(w, 3)
said = opened(found)
check("GW1g the model nothing measures is named, the one that said no is not, and code is not a model", said.get("unmeasured", "").startswith("Nothing measures Ada again and again, so nobody can tell whether it gets"), said)
check("GW1g a yes with no practice is said with what the list says it waits for", "Ada said yes to a nightly practice" in said.get("waiting", "") and "waits for the tower" in said["waiting"] and "Bo" not in said["waiting"], said)
check("GW1g not before three days", "waiting" not in opened(look(w, 2)[0]))
noon = datetime.datetime(2026, 3, 1, 12).timestamp()
st = {}
put(w, "ops/free_strengths.json", {"practised": noon, "score": {"code": {"big-27b-blue": [9, 10]}}})
found, ls = look(w, 3, st)
check("GW1g a score kept week by week is a measure", "unmeasured" not in opened(found) and [L for L in ls if L["name"] == "Ada"][0]["scores"] == [(day(0), "code", 9, 10)], ls)
put(w, "ops/free_strengths.json", {"practised": noon + 7 * 86400, "score": {"code": {"big-27b-blue": [11, 15]}}})
sc = [L for L in look(w, 8, st)[1] if L["name"] == "Ada"][0]["scores"]
check("GW1g and each week's own answers are taken out of the running count", sc == [(day(0), "code", 9, 10), (day(7), "code", 2, 5)], sc)
put(w, "ops/free_strengths.json", {"practised": noon + 14 * 86400, "score": {"code": {"big-27b-blue": [5.5 + 4, 7.5 + 5]}}})
sc = [L for L in look(w, 15, st)[1] if L["name"] == "Ada"][0]["scores"]
check("GW1g also in the week the count was halved", sc[-1] == (day(14), "code", 4.0, 5.0), sc)

# ---- GW1h
w = world()
log = [entry(0, True, 1000)] + [entry(i, False, 1000 + i, CONVICT % 1) for i in range(1, 41)]
student(w, log)
put(w, "ops/free_loop.jsonl", [dict(r, t=day(i + 4)) for i, r in enumerate(loop_rows(30))])


def tell_days(root, first, last, state, refuse=False):
    out = []
    for i in range(first, last + 1):
        ls = [G.as_of(L, day(i)) for L in G.discover(G.Files(root))]
        _f, text, sent = G.watch(ls, day(i), state, lambda t: None if refuse else True)
        if sent:
            out.append((i, text))
    return out


st = {}
got = tell_days(w, 0, 33, st)
ora = [i for i, t in got if "Mira (a small judge) has not" in t]
fre = [i for i, t in got if "Free's rule" in t]
check("GW1h each is told the day it opens", ora[0] == 5 and fre[0] == 8, (ora, fre))
check("GW1h then a week apart at least", all(b - a >= 7 for x in (ora, fre) for a, b in zip(x, x[1:])) and len(ora) > 3, (ora, fre))
check("GW1h what lasts is said together, in one message a week", ora[2:] == fre[1:] or ora[3:] == fre[2:], (ora, fre))
student(w, log + [entry(41, True, 1050)])
got = tell_days(w, 41, 43, st)
check("GW1h the end is said once", [i for i, t in got if "Over: Mira changed again on 11 April." in t] == [41] and "student:stopped" not in st["told"], got)
check("GW1h no message asks him anything, and it says it is not urgent", "?" not in got[0][1] and got[0][1].endswith("None of this is urgent."))
st = {}
tell_days(w, 0, 10, st)
os.remove(os.path.join(w, "ops", "DISTILL.md"))
os.remove(os.path.join(w, "fallback_model.json"))
got = tell_days(w, 11, 12, st)
check("GW1h a record that vanished is not called over, and stays remembered", not any("Over" in t for _, t in got) and "student:stopped" in st["told"], (got, st["told"]))
w, st = world(), {}
student(w, log)
check("GW1h what the line refused is not marked as said", tell_days(w, 5, 6, st, refuse=True) == [] and not st["told"], st)
check("GW1h and goes the next time the line takes it", [i for i, _ in tell_days(w, 7, 8, st)] == [7] and "student:stopped" in st["told"], st["told"])

# ---- GW1i
w = world()
student(w, [entry(0, True, 1000)] + [entry(i, False, 1000, CONVICT % 1) for i in range(1, 8)])
practice(w, range(5), (5, 6))


def snap(root):
    out = {}
    for d_, _s, fs in os.walk(root):
        for f in fs:
            with open(os.path.join(d_, f), "rb") as fh:
                out[os.path.relpath(os.path.join(d_, f), root)] = hashlib.sha256(fh.read()).hexdigest()
    return out


before, told, said, state = snap(w), [], [], os.path.join(T0, "state_i.json")
no, yes = put(T0, "grant_no.json", {"active": True}), put(T0, "grant_yes.json", {"growth_watch": True})
kw = dict(say=said.append, root=w, state_path=state, day=day(7), tell=lambda t: told.append(t) or True, lines=["field practice Juno: UNDETERMINED -- tonight's own reason"])
found = G.step(grant_path=no, **kw)
check("GW1i without the key nothing is told, and the report still has the findings", not told and any("FINDING student:stopped" in x for x in said) and "is not on" in said[-1], said)
check("GW1i this night's own lines are read before they are in the report", "tonight's own reason" in found["field:Juno:practice"]["text"], found.get("field:Juno:practice"))
check("GW1i no record was touched", snap(w) == before)
check("GW1i it remembers the rows but nothing as said", json.load(open(state))["seen"]["student"]["rows"] and not json.load(open(state))["told"])
for bad in ("true", 1, None, False):
    check("GW1i growth_watch: %r is not a yes" % (bad,), not G.allowed(put(T0, "g.json", {"growth_watch": bad})))
G.step(grant_path=yes, **kw)
check("GW1i with it one message carries them all", len(told) == 1 and "Mira" in told[0] and "Juno" in told[0], told)
G.step(grant_path=yes, **kw)
check("GW1i and the same night run twice says it once", len(told) == 1)
with open(state, "w") as fh:
    fh.write("{broken")
said.clear()
check("GW1i a memory that cannot be read stops it: nothing told, nothing overwritten", G.step(grant_path=yes, **kw) is None and len(told) == 1
      and open(state).read() == "{broken" and "UNDETERMINED" in said[0], said)
G.step(grant_path=yes, **dict(kw, tell=None, state_path=os.path.join(T0, "state_j.json")))
line = [json.loads(x) for x in open(os.environ["COVENANT_CONTACT_OUTBOX"], encoding="utf-8")]
check("GW1i its own route is the direct line, as a message and never a question", len(line) == 1 and line[0]["kind"] == "message" and line[0]["actor"] == "growth" and "Mira" in line[0]["text"], line)
import covenant_contact as C  # noqa: E402
keep, C.OUTBOX = C.OUTBOX, os.path.join(HERE, "ops", "contact_outbox.jsonl")
real, C.say = C.say, lambda *a, **k: told.append("REAL") or True
check("GW1i a suite can never reach the real line through it", G._his_line("x") is None and "REAL" not in told)
C.OUTBOX, C.say = keep, real
said.clear()
put(w, "ops/free_loop.jsonl", [{"t": 5, "decision": "rejected", "why": None, "current_scores": 7}])
found = G.step(grant_path=no, **dict(kw, state_path=os.path.join(T0, "state_k.json")))
check("GW1i a record of the wrong shape is said, and costs the others nothing", "free's rule for writing could not be read (TypeError)" in
      opened(found).get("unreadable:writing_loop", "") and "student:stopped" in opened(found) and "field:Juno:practice" in found, said)
os.remove(os.path.join(w, "ops", "free_loop.jsonl"))
check("GW1i and is over when it can be read", not look(w, 7)[0]["unreadable:writing_loop"]["open"])
real, G.analyse = G.analyse, None
said.clear()
check("GW1i whatever goes wrong, the nightly goes on", G.step(grant_path=yes, **kw) is None and len(said) == 1)
with open(state, "w") as fh:
    fh.write("{}")
said.clear()
check("GW1i and the report says it failed", G.step(grant_path=yes, **kw) is None and "growth FAILED (not fatal)" in said[-1], said)
G.analyse = real

# ---- GW1j
w = world()
coding(w, steady + [(i, "sum", 4, 4) for i in range(40, 54)])
put(w, "ops/partners.json", {"partners": {"a": {"model": "big-27b-blue", "name": "Ada"}}})
put(w, "ops/some_new_loop.jsonl", [{"t": day(3) + "T00:00:00Z"}])
lines = {L["name"]: G.describe(L, day(53)) for L in look(w, 53)[1]}
check("GW1j a model with no record says UNKNOWN and that nothing measures it", "last changed or practised: UNKNOWN; nothing measures this" in lines["Ada"], lines)
check("GW1j better is said when it is beyond chance", "last practised %s; better, beyond chance: 100%%" % day(53) in lines["Tetsu's coding practice"], lines)
check("GW1j a loop nobody listed is found by its log", any("ops/some_new_loop.jsonl" in k for k in lines), lines)
check("GW1j on this project's own records it runs, and gives every learner a line", all(" -- last " in G.describe(L, "2026-12-23") for L in look(HERE, 0)[1]) and look(HERE, 0)[1])
got = G.replay(day(0), day(20), G.discover(G.Files(w)))
check("GW1j the replay tells what the nightly would have, on the same day", [k for t, _x, k, _o in got if t == day(0)] == [[("unmeasured", True)]], got)

shutil.rmtree(T0, ignore_errors=True)
print("GW1: %d/%d passed" % (sum(R), len(R)))
sys.exit(0 if all(R) else 1)

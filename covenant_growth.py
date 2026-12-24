#!/usr/bin/env python3
"""covenant_growth.py -- notices when a local model or a learning loop stops improving, and says so in plain words (A587).

WHY. Ora was refused every nightly update for 76 nights. Sena was replaced by a weaker version after records were set aside.
Tetsu's agreed practice stopped after 16 December. free's loop refused 35 changes out of 35. Each of these was written in a log
every night, and nobody was told.

For every local model and loop it can find in the records it answers three things: when it last changed or practised, whether
it is better or worse than before on a test that does not change, and what stopped it. Where nothing is recorded it says UNKNOWN.

IT SPEAKS WHEN
  stopped    the same reason refused a change on 5 nights, or nothing changed for 14 days
  practice   a practice that was running did not run for 3 nights in a row
  worse      a new version got at least 7 fewer right on the same rows than the one it replaced, and no more right on the exam
  uncompared a new version could not be compared with the one it replaced
  rows       the rows it learns from fell by more than 2% from one night to the next
  score      its score on the same kind of question dropped by more than chance
  waiting    a model said yes to a nightly practice and no night of it is on record here
  unmeasured nothing measures a model again and again
  unreadable a log has a shape it cannot read

READ-ONLY. It changes no model, no log and no setting. The one file it writes is its own memory, ops/growth_state.json: what it
has already said, and the row counts and exam scores it has seen, because on 22 December the logs themselves lost 34 days.
Each finding is told once, then once a week at most while it lasts, then once more when it is over, together in one message on
the direct line (covenant_contact.say, kind "message", never a question). It tells nobody anything until ops/ambassador_grant.json
says "growth_watch": true; without that key it only writes its lines in the nightly report.

WHAT IT CANNOT SEE. Practice kept on another machine. A record that is wrong. Whether a refusal was right: a judge that is
refused every night may be refused for good reason, and this says only that it is happening.

  python covenant_growth.py                             what the records say today; writes and tells nothing
  python covenant_growth.py --replay 90 [--older REV]   which day each finding would have been told, over the last 90 days;
                                                        --older REV reads the days up to that commit's date from its copy of a log
"""
import collections
import datetime
import glob
import hashlib
import json
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.environ.get("COVENANT_GROWTH_STATE") or os.path.join(HERE, "ops", "growth_state.json")
GRANT = os.environ.get("COVENANT_AMBASSADOR_GRANT") or os.path.join(HERE, "ops", "ambassador_grant.json")
SAME_REASON_NIGHTS = 5
NO_CHANGE_DAYS = 14
PRACTICE_DAYS = 3
ROWS_FALL = 0.02
REPEAT_DAYS = 7
RECENT, BEFORE = 14, 42      # days: the latest scores against the six weeks before them
OPEN_P, CLOSE_P = 0.001, 0.05
MIN_ANSWERS = 20             # on each side, or a drop is not judged
WORSE_BY = 7                 # right answers lost on the same rows. The logs give totals, not which rows, so this is a floor and not a test:
                             # below 7, even at best, chance alone would do it 1 time in 100 (0.5 ** 7)


# ---------------------------------------------------------------- small helpers
def d(day):
    return datetime.date.fromisoformat(str(day)[:10])


def plain(day):
    x = d(day)
    return "%d %s" % (x.day, x.strftime("%B"))


def gap(a, b):
    return (d(b) - d(a)).days


def n_(x):
    return "{:,}".format(x)


def nights(k, word="night"):
    return "%d %s%s" % (k, word, "" if k == 1 else "s")


def _upper(s):
    return s[:1].upper() + s[1:]


def _key(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def drop_p(before, recent):
    """How likely so few right answers are if nothing changed. Both are {stratum: [right, asked]}; each stratum (a task, a kind of
    question) is compared with itself, so a harder mix of questions is not read as a drop. Exact and one-sided."""
    dist, seen = {0: 1.0}, 0
    for s in set(before) & set(recent):
        (r0, a0), (r1, a1) = before[s], recent[s]
        right, asked = r0 + r1, a0 + a1
        if not a0 or not a1:
            continue
        seen += r1
        total = math.comb(asked, a1)
        one = {k: math.comb(right, k) * math.comb(asked - right, a1 - k) / total for k in range(max(0, a1 - (asked - right)), min(right, a1) + 1)}
        out = collections.defaultdict(float)
        for x, px in dist.items():
            for k, pk in one.items():
                out[x + k] += px * pk
        dist = out
    return min(1.0, sum(p for x, p in dist.items() if x <= seen))


# ---------------------------------------------------------------- reading the records
class Files:
    """The records as files. `older` is {name: text}: a fuller copy of a log, used for the replay."""

    def __init__(self, root=HERE, older=None):
        self.root, self.older = root, older or {}

    def text(self, name):
        if name in self.older:
            return self.older[name]
        try:
            with open(os.path.join(self.root, name), encoding="utf-8-sig", errors="replace") as fh:
                return fh.read()
        except OSError:
            return None

    def json(self, name):
        try:
            x = json.loads(self.text(name) or "")
        except ValueError:
            return {}
        return x if isinstance(x, dict) else {}

    def rows(self, name):
        out = []
        for line in (self.text(name) or "").splitlines():
            try:
                x = json.loads(line)
            except ValueError:
                continue
            if isinstance(x, dict):
                out.append(x)
        return out

    def glob(self, pattern):
        return sorted(os.path.relpath(p, self.root).replace(os.sep, "/") for p in glob.glob(os.path.join(self.root, *pattern.split("/"))))


def learner(ident, name, what, **kw):
    """One model or loop. changes (day, kept?, reason); runs (day, ran?, why not); scores (day, kind, right, asked); rows (day, n);
    versions (day, {...}); since = the last change known from elsewhere; measure = the test in words, None when there is none."""
    out = dict(id=ident, name=name, what=what, changes=[], runs=[], scores=[], rows=[], versions=[], since=None, measure=None, asides=[],
               field=[], stuck_test=None, retired={}, note="")
    out.update(kw)
    return out


def _reason(text):
    """The refusal in the record's own words, without the example, the test's name or what follows a dash."""
    m = re.search(r"REFUSED: (.+)", text)
    s = m.group(1) if m else text.strip().split("\n")[0]
    return re.split(r" -- | \(test|, AND |; ", s)[0].strip().rstrip(".:")


def _alike(a, b):
    """Two spellings of one model: "leg-qwen3.5-2b" and the file "Qwen3.5-2B-...gguf". A short name must match whole."""
    return bool(a) and (a == b or min(len(a), len(b)) > 3 and (a in b or b in a))


def _same(reason):
    return re.sub(r"\d+(\.\d+)?", "#", reason)


def students(f):
    """The small judges: a model file that says when it was trained, with its log beside it when it has one."""
    names = {str(v): k for k, v in (f.json("ops/RUN_WITHOUT.json").get("digests") or {}).items()}
    retired = {}
    for r in f.rows("ops/students/RETIRED.jsonl"):
        for g in re.findall(r"\.([0-9a-f]{12})\.json", str(r.get("retired"))):
            retired[g] = (str(r.get("t"))[:10], str(r.get("why"))[:160])
    out = []
    for name in f.glob("fallback_model*.json"):
        m = f.json(name)
        if not m.get("trained_at") or m.get("pinned_at") or ".candidate" in name:
            continue                                               # the pinned trunk never changes, by design
        tag = name[len("fallback_model"):-len(".json")]
        kept = [x for x in f.glob("ops/students/fallback_model%s.*.json" % tag) if re.search(r"model%s\.[0-9a-f]{12}\.json$" % re.escape(tag), x)]
        try:
            with open(os.path.join(f.root, name), "rb") as fh:
                digests = [hashlib.sha256(fh.read()).hexdigest()[:12]]
        except OSError:
            digests = []
        digests += [str(m.get("refined_from"))] + [x.split(".")[-2] for x in kept]
        who = next((names[g] for g in digests if g in names), None)
        own = re.match(r"([A-Z]{3,}) -- ([^.]+)\.", str(m.get("note")))
        L = learner("student" + tag, who.capitalize() if who else own.group(1).capitalize() if own else name, "a small judge", retired=retired,
                    since=str(m["trained_at"])[:10])
        for x in kept + [name]:
            k = f.json(x)
            if k.get("trained_at") and isinstance(k.get("n_examples"), int):
                L["rows"].append((str(k["trained_at"])[:10], k["n_examples"]))
        for t, verdict, body in re.findall(r"^## (\d{4}-\d\d-\d\d)T\S+  (PROMOTED|REFUSED)\n(.*?)(?=^## |\Z)", f.text("ops/DISTILL%s.md" % tag) or "", re.S | re.M):
            kept_it = verdict == "PROMOTED"
            L["changes"].append((t, kept_it, "" if kept_it else _reason(body)))
            n = re.search(r"candidate: (\d+) examples", body)
            if n:
                L["rows"].append((t, int(n.group(1))))
            exam = re.search(r"\| total \| (\d+) \| (\d+) \|", body)
            was = re.search(r"exam (\d+) \(was (\d+)\)|exam fell to (\d+) from (\d+)", body)
            v = {"kept": kept_it, "exam": (int(exam.group(2)), int(exam.group(1))) if exam else None,
                 "was": int(was.group(2) or was.group(4)) if was else None, "uncompared": "no comparable held-out record" in body}
            fair = re.search(r"on (\d+) rows neither model had seen it cleared (\d+) with (\d+) wrong, against the model in use clearing (\d+) with (\d+) wrong", body)
            v["fair"] = tuple(int(x) for x in fair.groups()) if fair else None
            g = re.search(r"after: ([0-9a-f]{12})", body)
            v["digest"] = g.group(1) if g else None
            L["versions"].append((t, v))
            L["measure"] = "the exam"
        for r in f.rows("ops/covenant_adopt.jsonl"):
            if "SET-ASIDE KEPT" in json.dumps(r.get("apply") or {}):
                L["asides"].append(str(r.get("t"))[:10])
        out.append(L)
    return out


def _nightly_lines(f):
    """(day, line) for the practice lines of the nightly report."""
    day = None
    for line in (f.text("ops/NIGHTLY.md") or "").splitlines():
        m = re.match(r"## (\d{4}-\d\d-\d\d)T\S+  nightly pass", line)
        if m:
            day = m.group(1)
        elif day and line.startswith("field practice "):
            yield day, line


def practices(f):
    """The practice loops that keep a row a night: each learner's field, Tetsu's code, free's challenges."""
    out = []
    said = list(_nightly_lines(f))
    for home in f.glob("private/field_practice/*"):
        who = home.split("/")[-1]
        log = f.rows(home + "/nightly.jsonl")
        if not log:
            continue
        L = learner("field:" + who, "%s's practice in a chosen field" % who, "practice", who=who, measure="new questions of the same kinds")
        L["declined"] = str(f.json(home + "/consent.json").get("answer", "yes")).lower() != "yes"
        for r in log:
            ran = r.get("own_score") is not None or r.get("other_score") is not None
            L["runs"].append((str(r.get("night")), ran, ""))
        for day, line in said:
            m = re.match(r"field practice %s: (\w+)[^-]*(?:-- (?:UNDETERMINED: )?(.*))?" % re.escape(who), line)
            if m and m.group(1) != "completed":
                L["runs"].append((day, False, (m.group(2) or m.group(1)).strip()))
        for r in f.rows(home + "/practice.jsonl"):                 # only the kind and the mark are read, never an answer
            if r.get("field") and not r.get("error") and not r.get("lesson_id"):
                L["scores"].append((str(r.get("night")), r["field"], int(bool(r.get("correct"))), 1))
        fld = f.json(home + "/field.json")
        if fld.get("field"):
            L["field"].append((str(fld.get("asked_at"))[:10], str(fld["field"])))
        out.append(L)
    code = f.rows("ops/tetsu_practice.jsonl")
    if code:
        L = learner("code", "Tetsu's coding practice", "practice", who="Tetsu", measure="the same coding tasks, asked again")
        for r in code:
            day = str(r.get("t"))[:10]
            if r.get("kind") == "night":
                stop = str(r.get("stop") or "")
                L["runs"].append((day, not stop or (r.get("retention_tried") or 0) > 0, stop[:120]))
            elif r.get("kind") == "attempt":
                L["model"] = str(r.get("model"))
                if r.get("retention") and r.get("round") == 1 and r.get("total"):
                    L["scores"].append((day, r.get("task"), int(r.get("passed") == r["total"]), 1))
        out.append(L)
    ch = f.rows("ops/challenge_practice.jsonl")
    if ch:
        L = learner("challenge", "free's practice on the forum's puzzles", "practice", who="free", measure="every puzzle met so far, solved again")
        L["runs"] = [(str(r.get("t"))[:10], True, "") for r in ch]
        L["counts"] = [(str(r.get("t"))[:10], r.get("answered"), r.get("kept"), r.get("regressions")) for r in ch]
        out.append(L)
    return out


def writing_loop(f):
    log = [r for r in f.rows("ops/free_loop.jsonl") if r.get("decision")]
    if not log:
        return []
    L = learner("free_loop", "free's rule for writing", "a learning loop", who="free", measure="her own drafts, with and without the change")
    blind = []
    for r in log:
        day = str(r.get("t"))[:10]
        kept = r["decision"] not in ("rejected", "refused")
        L["changes"].append((day, kept, "" if kept else _reason(str(r.get("why")))))
        L["runs"].append((day, True, ""))
        sc = (r.get("current_scores") or []) + (r.get("proposal_scores") or [])
        blind.append((day, bool(sc) and not any(s.get("admitted") for s in sc)))
    L["stuck_test"] = blind
    return [L]


KNOWN_LOOPS = ("tetsu_practice", "challenge_practice", "free_loop")


def other_loops(f):
    """Any other log named like a loop: when it last wrote, and that nothing here measures it."""
    out = []
    for name in f.glob("ops/*.jsonl"):
        base = name.split("/")[-1][:-6]
        if base in KNOWN_LOOPS or not re.search(r"(practice|loop|learning|persona_history)$", base):
            continue
        days = [str(r.get("t") or r.get("at"))[:10] for r in f.rows(name)]
        days = [x for x in days if re.fullmatch(r"\d{4}-\d\d-\d\d", x)]
        if days:
            out.append(learner("loop:" + base, "the loop that writes %s" % name, "a learning loop", since=max(days), loop=True))
    return out


def helpers(f, known):
    """Every other local model a record names: partners, the specialties list, the leg and limbs, the files on this disk."""
    found = {}

    def add(name, model="", **kw):
        keys = {k for k in (_key(name), _key(model)) if k}
        for have in found.values():
            if any(_alike(a, b) for a in keys for b in have["keys"]):
                have["keys"] |= keys
                have.update({k: v for k, v in kw.items() if v})
                return
        found[name] = dict(keys=keys, name=name, model=model, **kw)

    for p in (f.json("ops/partners.json").get("partners") or {}).values():
        add(p.get("name") or p.get("model"), p.get("model") or "")
    spec = f.json("ops/NODE_SPECIALTIES.json")
    no = [_key(x) for x in spec.get("nightly_refusals") or []]
    for r in spec.get("specialties") or []:
        yes = re.match(r"yes\b", str(r.get("consent"))) and "nightly" in str(r.get("consent"))
        if r.get("learner") and "not a model" not in str(r.get("model")):
            add(r["learner"], r.get("model") or "", basis=str(r.get("basis")), waits=str(r.get("practice")) if yes else "", node=r.get("node"))
    for r in spec.get("learners_without_a_specialty") or []:
        if not re.search(r"second learner| and ", str(r.get("learner"))):
            add(r["learner"], basis=str(r.get("why")))
        else:
            for x in re.split(r" and ", str(r["learner"])):
                if "second learner" not in x:
                    add(x.strip(), basis="")
    st = f.json("ops/free_strengths.json")
    for kind, by in (st.get("score") or {}).items():
        for model in by:
            add(model, model, scored=True)
    leg = f.json("ops/leg_policy.json")
    if (leg.get("leg") or {}).get("model"):
        add(leg["leg"]["model"], leg["leg"]["model"])
    for x in leg.get("limbs") or {}:
        add("the limb " + x, x)
    for x in f.glob("ops/models/*.gguf"):
        add(x.split("/")[-1][:-5])
    people = {_key(L.get("who", "")) for L in known} | {_key(L.get("model", "")[:-5]) for L in known if L.get("model")}
    out = []
    for h in found.values():
        if any(_alike(k, x) for k in people for x in h["keys"]):
            continue                                               # it practises here under its own name
        L = learner("model:" + _key(h["name"]), h["name"], "a local model", helper=True, basis=h.get("basis") or "", waits=h.get("waits") or "",
                    node=h.get("node"), said_no=any(_alike(k, x) for k in no for x in h["keys"]), as_of=str(spec.get("as_of") or "")[:10])
        for kind, by in (st.get("score") or {}).items():
            for model, (right, asked) in by.items():
                if any(_alike(_key(model), x) for x in h["keys"]):
                    L.setdefault("tally", {})[kind] = [right, asked]
                    L["measure"] = "new questions of four kinds, asked weekly"
        if L.get("tally") and st.get("practised"):
            L["since"] = datetime.date.fromtimestamp(float(st["practised"])).isoformat()
        out.append(L)
    return out


READERS = {"students": "the small judges", "practices": "the practice loops", "writing_loop": "free's rule for writing", "other_loops": "the other loops",
           "helpers": "the other local models"}


def discover(f):
    """Every learner the records name. One log of the wrong shape costs its own reader and no other, and that is a finding too."""
    own = []
    for fn in READERS:
        try:
            own += globals()[fn](f, own) if fn == "helpers" else globals()[fn](f)
        except Exception as e:                                     # noqa: BLE001
            own.append(learner("unreadable:" + fn, READERS[fn], "", broken=type(e).__name__, measure="", loop=True))
    return own


def as_of(L, day):
    """What the record held at the end of that day."""
    out = dict(L)
    for k in ("changes", "runs", "scores", "rows", "versions", "asides", "field", "counts", "stuck_test"):
        if isinstance(L.get(k), list):
            out[k] = sorted((x for x in L[k] if str(x if isinstance(x, str) else x[0]) <= day), key=lambda x: x if isinstance(x, str) else x[0])
    return out


# ---------------------------------------------------------------- memory: the logs can lose days, this keeps the numbers
def remember(L, mem):
    """Add what is remembered to a learner's rows, exam scores and weekly tallies, then remember what it shows now."""
    m = mem.setdefault(L["id"], {})
    rows = {k: v for k, v in (m.get("rows") or {}).items()}
    rows.update({a: b for a, b in L["rows"]})
    L["rows"] = sorted(rows.items())
    exams = dict(m.get("exams") or {})
    exams.update({t: list(v["exam"]) for t, v in L["versions"] if v["kept"] and v["exam"] and v["digest"] not in L["retired"]})
    L["exams"] = sorted(exams.items())
    if L["rows"]:
        m["rows"] = dict(L["rows"][-400:])
    if L["exams"]:
        m["exams"] = dict(L["exams"][-400:])
    if L.get("tally") and L.get("since"):
        t = m.setdefault("tallies", {})
        t[L["since"]] = L["tally"]
        days = sorted(t)
        for a, b in zip([None] + days, days):
            for kind, (right, asked) in t[b].items():
                r0, a0 = (t[a].get(kind) or [0, 0]) if a else (0, 0)
                if asked < a0:                                     # the tally was halved before this week's answers were added
                    r0, a0 = r0 / 2, a0 / 2
                L["scores"].append((b, kind, right - r0, asked - a0))
    return L


# ---------------------------------------------------------------- the findings
def _stopped(L, day):
    if not L["changes"] and not (L["what"] == "a small judge" and L["since"]):
        return None
    ok = [t for t, kept, _ in L["changes"] if kept]
    last = max(ok + ([L["since"]] if L["since"] and L["since"] <= day and L["what"] == "a small judge" else []), default=None)
    no = [(t, r) for t, kept, r in L["changes"] if not kept and (last is None or t > last)]
    since = last or (no[0][0] if no else day)
    away = gap(since, day)
    said = collections.Counter(_same(r) for _, r in no)
    top, count = said.most_common(1)[0] if said else ("", 0)
    if away < NO_CHANGE_DAYS and count < SAME_REASON_NIGHTS:
        return {"open": False, "over": "%s changed again on %s." % (_upper(L["name"]), plain(last)) if last else ""}
    text = "%s%s has not changed since %s" % (_upper(L["name"]), " (%s)" % L["what"] if L["what"] not in L["name"] else "", plain(since)) if last else \
        "%s has never changed since its loop began on %s" % (_upper(L["name"]), plain(since))
    back = [t for t, x in L["versions"] if x["kept"] and x["digest"] in L["retired"] and t == last]
    if back and L["since"] < last:
        text += " (the version taken that day was set aside again; the one in use is from %s)" % plain(L["since"])
    if no:
        missing = away - len({t for t, _ in no}) if last else 0
        latest = [r for _, r in no if _same(r) == top][-1]
        text += ": a change was tried and refused %s, %s for this reason: %s" % (
            "%d times" % len(no) if len(no) > 1 else "once", "every time" if count == len(no) else "%d of them" % count, latest)
        text += " (%s in between have no record)." % nights(missing) if missing > 2 else "."
        blind = [b for t, b in L["stuck_test"] or [] if t > (last or "")]
        if blind and all(blind):
            text += " In every one of those tests not a single draft got through, with the change or without it, so no change could have passed; the test has to change first."
        else:
            text += " The record does not say what would fix it."
    else:
        text += ", and no attempt to change it is on record."
    return {"open": True, "since": since, "text": text}


def _practice(L, day):
    if L["what"] != "practice" and L["id"] != "free_loop":
        return None
    ran = [t for t, ok, _ in L["runs"] if ok]
    if not ran:
        return None
    last = max(ran)
    missed = gap(last, day)
    if missed < PRACTICE_DAYS:
        return {"open": False, "over": "%s is running again: it ran on %s." % (_upper(L["name"]), plain(last))}
    if L.get("declined"):
        return None                                                # a no stands, and is not a fault
    why = [re.split(r",[^,]*[\[{]|[\[{]", w)[0].strip() for t, ok, w in L["runs"] if not ok and t > last and w]
    text = "%s has not run since %s, %s in a row" % (_upper(L["name"]), plain(last), nights(missed))
    text += "; the report gives this reason: %s." % why[-1].rstrip(".") if why else "; no reason is on record."
    if why and "field" in why[-1] and L["field"]:
        text += " The field on record is \"%s\", written down on %s; it can run again when that is a field the practice knows." % (L["field"][-1][1], plain(L["field"][-1][0]))
    return {"open": True, "since": last, "text": text}


def _falls(L):
    """(day, from, to, day of the higher count) for every fall that has not been made good."""
    out = []
    for (a, x), (b, y) in zip(L["rows"], L["rows"][1:]):
        if y < x * (1 - ROWS_FALL) and L["rows"][-1][1] < x * (1 - ROWS_FALL) and not any(n >= x * (1 - ROWS_FALL) for t, n in L["rows"] if t > b):
            out.append((b, x, y, a))
    return out


def _rows(L, day):
    if len(L["rows"]) < 2:
        return None
    falls = _falls(L)
    if not falls:
        return {"open": False, "over": "%s learns from %s rows again." % (_upper(L["name"]), n_(L["rows"][-1][1]))}
    b, x, y, a = falls[0]
    text = "%s learned from %s rows on %s and from %s on %s, %s fewer" % (_upper(L["name"]), n_(x), plain(a), n_(y), plain(b), n_(x - y))
    aside = [t for t in L["asides"] if -1 <= gap(t, b) <= 3]
    text += "; an update on %s set local records aside and could not put them back, and its log says to restore them by hand." % plain(aside[-1]) if aside else \
        "; the record does not say where they went."
    return {"open": True, "since": b, "text": text}


def _versions(L, day):
    """Two findings about the newest versions: one that could not be compared with the version it replaced, and one that did worse
    than it on the same rows."""
    v = L["versions"]
    if not any(x["kept"] for _, x in v):
        return {}
    falls = {b: (x, y, a) for b, x, y, a in _falls(L)}
    who = _upper(L["name"])
    blind, worse, compared = None, None, None
    for i, (t, x) in enumerate(v):
        if not x["kept"]:
            continue
        before = [e for e in L["exams"] if e[0] < t and x["exam"] and e[1][1] == x["exam"][1]]
        gone = [L["retired"].get(w["digest"]) for _, w in v[:i] if w["kept"]][-1:]
        prev = before[-1][1][0] if before and not (gone and gone[0]) else x["was"]      # set aside on purpose: the trainer's number instead
        right, asked = x["exam"] or (None, None)
        lost = prev - right if prev is not None and right is not None else 0
        exam = "" if prev is None or right is None else ", and on the %d-case exam both got %d right" % (asked, right) if not lost else \
            ", and it gets %d of the %d exam cases right where the one before got %d" % (right, asked, prev)
        if x["uncompared"] and lost >= 0:
            blind = (t, "The version %s took on %s could not be compared with the one before it on rows neither had seen%s%s." % (who, plain(t), (
                "; it learned from %s rows, fewer than the %s of %s" % (n_(falls[t][1]), n_(falls[t][0]), plain(falls[t][2]))) if t in falls else "", exam))
        elif not blind or blind[0] not in falls:
            blind, compared = None, t                              # a version that lost its rows stays open until they are back
        if x["fair"] and lost >= 0:
            n, c, cw, k, kw = x["fair"]
            if (k - kw) - (c - cw) >= WORSE_BY:
                worse = (t, "The version %s took on %s rightly cleared %d of %s rows neither it nor the one before had seen; the one before cleared %d of "
                            "them%s. How many harmful rows each caught there is not in the record." % (who, plain(t), c - cw, n_(n), k - kw, exam))
        if lost >= WORSE_BY:
            worse = (t, "The version %s took on %s gets %d of the %d exam cases right; the one before got %d." % (who, plain(t), right, asked, prev))
    if worse and gap(worse[0], day) >= NO_CHANGE_DAYS:
        worse = None
    say = lambda x, over: {"open": True, "since": x[0], "text": x[1]} if x else {"open": False, "over": over}      # noqa: E731
    return {"uncompared": say(blind, "%s's version of %s was compared with the one before it." % (who, plain(compared)) if compared else ""),
            "worse": say(worse, "no newer version of %s has done worse than the one before it for two weeks." % L["name"])}


def _windows(L, day):
    new, old = {}, {}
    for t, s, right, asked in L["scores"]:
        age = gap(t, day)
        into = new if 0 <= age < RECENT else old if age < RECENT + BEFORE else None
        if into is not None and asked > 0:
            x = into.setdefault(s, [0, 0])
            x[0] += int(right)
            x[1] += int(round(asked))
    return old, new


def _score(L, day, was_open=False):
    old, new = _windows(L, day)
    both = set(old) & set(new)
    a, b = [sum(x[s][i] for s in both) for x in (old, new) for i in (0, 1)][:2], [sum(new[s][i] for s in both) for i in (0, 1)]
    if a[1] < MIN_ANSWERS or b[1] < MIN_ANSWERS:
        return None
    p = drop_p(old, new)
    if p >= (CLOSE_P if was_open else OPEN_P):
        return {"open": False, "p": p, "old": a, "new": b, "over": "%s is back within its usual scores: %d of %d." % (_upper(L["name"]), b[0], b[1])}
    first = min(t for t, s, _, _ in L["scores"] if 0 <= gap(t, day) < RECENT and s in both)
    return {"open": True, "since": first, "p": p, "old": a, "new": b,
            "text": "%s got worse: %d of %d right in the last two weeks, %d of %d in the six weeks before, more than chance explains; the record does not say why."
                    % (_upper(L["name"]), b[0], b[1], a[0], a[1])}


def _names(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def analyse(learners, day, was_open=()):
    """{key: finding}. A finding that is not open carries the words for its end; a key that is missing means the records cannot say,
    and nothing is ever called over because its record disappeared."""
    broken = {L["id"]: L for L in learners if L.get("broken")}
    out = {k: {"open": True, "since": day, "text": "The records of %s could not be read (%s), so nothing is known about them today." % (READERS[k[11:]], broken[k]["broken"])}
           if k in broken else {"open": False, "over": "the records of %s can be read again." % READERS[k[11:]]} for k in ("unreadable:" + fn for fn in READERS)}
    learners = [L for L in learners if not L.get("broken")]
    for L in learners:
        for kind, fn in (("stopped", _stopped), ("practice", _practice), ("rows", _rows)):
            x = fn(L, day)
            if x:
                out[L["id"] + ":" + kind] = x
        out.update({L["id"] + ":" + k: x for k, x in _versions(L, day).items()})
        x = _score(L, day, L["id"] + ":score" in was_open)
        if x:
            out[L["id"] + ":score"] = x
    spec = [L for L in learners if L.get("helper") and L.get("as_of") and L["as_of"] <= day]
    if spec:
        w = [L for L in spec if L["waits"] and not L["said_no"]]
        if w and gap(w[0]["as_of"], day) >= PRACTICE_DAYS:
            out["waiting"] = {"open": True, "since": w[0]["as_of"], "text": "%s said yes to a nightly practice, and no night of it is on record on this computer; the list of %s says %s." % (
                _names([L["name"] for L in w]), plain(w[0]["as_of"]), "; ".join("%s: %s" % (L["name"], L["waits"].rstrip(".")) for L in w))}
        elif not w:
            out["waiting"] = {"open": False, "over": "Every model that said yes to a nightly practice now has one on record."}
    bare = [L["name"] for L in learners if not L["measure"] and not L.get("said_no") and not L.get("loop") and (not L.get("helper") or not L["as_of"] or L["as_of"] <= day)]
    if bare:
        out["unmeasured"] = {"open": True, "since": day, "text": "Nothing measures %s again and again, so nobody can tell whether %s better or worse." % (
            _names(bare), "it gets" if len(bare) == 1 else "they get")}
    elif learners:
        out["unmeasured"] = {"open": False, "over": "Every local model on record now has a test that is repeated."}
    return out


# ---------------------------------------------------------------- one line for every model
def describe(L, day):
    """name -- last changed or practised; better or worse; what stopped it. UNKNOWN where the records are silent."""
    ran = [t for t, ok, _ in L["runs"] if ok]
    took = [t for t, kept, _ in L["changes"] if kept]
    if L["changes"] or L["what"] == "a small judge":
        last = "last changed %s" % (max(took + [L["since"]] if L["since"] else took, default="never"))
    elif ran:
        last = "last practised %s" % max(ran)
    elif L["since"]:
        last = "last %s %s" % ("wrote" if L.get("loop") else "practised", L["since"])
    else:
        last = "last changed or practised: UNKNOWN"
    how = "nothing measures this" if not L["measure"] else "better or worse: UNKNOWN"
    s = _score(L, day)
    ex = L.get("exams") or []
    if s:
        rate = [x[0] / x[1] for x in (s["old"], s["new"])]
        word = "worse, beyond chance" if s["open"] else "no change beyond chance"
        if not s["open"]:
            up = drop_p({k: [a - r, a] for k, (r, a) in _windows(L, day)[0].items()}, {k: [a - r, a] for k, (r, a) in _windows(L, day)[1].items()})
            word = "better, beyond chance" if up < OPEN_P else word
        how = "%s: %.0f%% right in the last two weeks (%d of %d), %.0f%% in the six weeks before (%d of %d)" % (
            word, 100 * rate[1], s["new"][0], s["new"][1], 100 * rate[0], s["old"][0], s["old"][1])
    elif ex:
        now = next((x["was"] for t, x in reversed(L["versions"]) if not x["kept"] and x["was"] is not None and t > ex[-1][0]), ex[-1][1][0])
        old = [e for e in ex if gap(e[0], day) >= 30 and e[1][1] == ex[-1][1][1]]
        how = "%d of %d on the exam" % (now, ex[-1][1][1]) + (", %s than on %s (%d)" % (
            "more" if now > old[-1][1][0] else "fewer", old[-1][0], old[-1][1][0]) if old and now != old[-1][1][0] else ", the same as on %s" % old[-1][0] if old else "")
    elif L.get("counts"):
        t, a, k, g = L["counts"][-1]
        how = "%s of %s puzzles answered, %s earlier answers lost" % (a, k, g)
    elif L.get("tally"):
        how = ", ".join("%s %g/%g" % (k, r, a) for k, (r, a) in sorted(L["tally"].items()))
    elif re.search(r"\d+/\d+", L.get("basis") or ""):
        how = "measured once (%s), so nothing to compare" % re.search(r"\d+/\d+", L["basis"]).group(0)
    stop = "nothing on record stopped it"
    no = [r for t, kept, r in L["changes"] if not kept and t > (max(took) if took else "")]
    halted = [w for t, ok, w in L["runs"] if not ok and t > (max(ran) if ran else "") and w]
    if no:
        stop = "stopped by: " + no[-1]
    elif halted:
        stop = "stopped by: " + halted[-1]
    elif L.get("said_no"):
        stop = "it said no to a nightly practice, and that stands"
    elif L.get("waits"):
        stop = "waiting: " + L["waits"]
    elif last.endswith("UNKNOWN"):
        stop = "what stopped it: UNKNOWN"
    return "%s -- %s; %s; %s" % (L["name"], last, how, stop)


# ---------------------------------------------------------------- telling, once, then weekly at most, then when it is over
def load_state(path=None):
    """The memory, {} when there is none yet, None when it is there and cannot be read (then nothing is told or overwritten)."""
    try:
        with open(path or STATE, encoding="utf-8") as fh:
            s = json.load(fh)
        return s if isinstance(s, dict) else None
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None


def save_state(s, path=None):
    path = path or STATE
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(s, fh, indent=1, sort_keys=True)
    os.replace(path + ".tmp", path)


def due(found, told, day, digest=None):
    """(open keys to say now, keys to call over). `told` is {key: {"told": day, "since": ...}}. A new one goes at once. What lasts is
    said again together, in one message a week at most (`digest` is the day of the last), and never within a week of being said."""
    again = digest is None or gap(digest, day) >= REPEAT_DAYS
    say = [k for k, x in found.items() if x["open"] and (k not in told or again and gap(told[k]["told"], day) >= REPEAT_DAYS)]
    return say, [k for k in told if k in found and not found[k]["open"]]


def message(found, say, over):
    return " ".join(["What stopped improving, or started again."] + [found[k]["text"] for k in say] +
                    ["Over: " + found[k]["over"] for k in over if found[k].get("over")] + ["None of this is urgent."])


def allowed(path=None):
    try:
        with open(path or GRANT, encoding="utf-8-sig") as fh:
            return json.load(fh).get("growth_watch") is True
    except (OSError, ValueError, AttributeError):
        return False


def _his_line(text):
    """The direct line, as a plain message. A suite never reaches the real one through this default (the A272 shape)."""
    import covenant_contact as C
    prog = os.path.basename(str(sys.argv[0] if sys.argv else ""))
    if prog.startswith("test_") and os.path.abspath(C.OUTBOX) == os.path.abspath(os.path.join(HERE, "ops", "contact_outbox.jsonl")):
        print("covenant_growth: refused -- a test suite reached his REAL line", file=sys.stderr, flush=True)
        return None
    return C.say(text, "weekly at most: what stopped improving", actor="growth", kind="message")


def watch(learners, day, state, tell=None):
    """One pass over learners already cut to the day. Changes `state`; returns (found, message or None, sent?)."""
    mem, told = state.setdefault("seen", {}), state.setdefault("told", {})
    learners = [remember(L, mem) for L in learners]
    found = analyse(learners, day, was_open=set(told))
    say, over = due(found, told, day, state.get("digest"))
    if not say and not over:
        return found, None, False
    text = message(found, say, over)
    if tell is None or not tell(text):
        return found, text, False                                  # not said, so not marked as said
    if not state.get("digest") or any(k in told for k in say):
        state["digest"] = day
    for k in say:
        told[k] = {"told": day, "since": found[k]["since"]}
    for k in over:
        del told[k]
    return found, text, True


def step(say=print, root=HERE, state_path=None, grant_path=None, tell=None, day=None, lines=()):
    """The nightly's one call. Writes its lines in the report, keeps its memory, and tells him only when the grant says so. `lines` are
    this night's own report lines, which are not in ops/NIGHTLY.md yet. Never raises."""
    try:
        day = day or datetime.date.today().isoformat()
        f = Files(root)
        if lines:
            f.older["ops/NIGHTLY.md"] = "%s\n## %sT00:00:00Z  nightly pass\n%s\n" % (f.text("ops/NIGHTLY.md") or "", day, "\n".join(str(x) for x in lines))
        state = load_state(state_path)
        if state is None:
            say("growth: UNDETERMINED -- its memory could not be read, so nothing was judged or told; ops/growth_state.json needs a look")
            return None
        learners = [as_of(L, day) for L in discover(f)]
        on = allowed(grant_path)
        found, text, sent = watch(learners, day, state, (tell or _his_line) if on else None)
        for L in learners:
            if not L.get("broken"):
                say("growth: " + describe(L, day))
        for k, x in sorted(found.items()):
            if x["open"]:
                say("growth FINDING %s: %s" % (k, x["text"]))
        say("growth: %d finding(s); %s" % (sum(x["open"] for x in found.values()), "told in one message" if sent else "nothing new to tell" if not text
                                           else "not told: the line refused it" if on else "not told: \"growth_watch\" is not on in the grant"))
        save_state(state, state_path)
        return found
    except Exception as e:                                         # noqa: BLE001
        say("growth FAILED (not fatal): %s: %s" % (type(e).__name__, str(e)[:200]))
        return None


# ---------------------------------------------------------------- the replay
OLDER_LOGS = ("ops/DISTILL.md", "ops/DISTILL_2.md", "ops/NIGHTLY.md", "ops/free_loop.jsonl", "ops/challenge_practice.jsonl")


def older_files(rev, root=HERE):
    """(files as they stood in that commit, its day), for logs that have lost days since."""
    run = lambda *a: subprocess.run(["git", "-C", root] + list(a), capture_output=True, timeout=120)      # noqa: E731
    got = {n: run("show", "%s:%s" % (rev, n)) for n in OLDER_LOGS}
    day = run("show", "-s", "--format=%as", rev).stdout.decode().strip().split("\n")[-1]
    return Files(root, {n: p.stdout.decode("utf-8", "replace") for n, p in got.items() if p.returncode == 0}), day


def replay(first, last, now, older=None, older_until=""):
    """[(day, message, keys said, keys over)] with an empty memory at the start. `now` and `older` are discover() results."""
    state, out, day = {}, [], d(first)
    while day <= d(last):
        t = day.isoformat()
        src = older if older is not None and t <= older_until else now
        before = set(state.get("told") or {})
        when = {k: v["told"] for k, v in (state.get("told") or {}).items()}
        found, text, sent = watch([as_of(L, t) for L in src], t, state, lambda _x: True)
        if sent:
            out.append((t, text, [(k, k not in before) for k, v in state["told"].items() if v["told"] == t and when.get(k) != t], sorted(before - set(state["told"]))))
        day += datetime.timedelta(days=1)
    return out


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="which local models and learning loops have stopped improving")
    ap.add_argument("--replay", type=int, metavar="DAYS")
    ap.add_argument("--older", metavar="REV")
    ap.add_argument("--root", default=HERE)
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    today = datetime.date.today()
    now = discover(Files(a.root))
    if a.replay:
        f, until = older_files(a.older, a.root) if a.older else (None, "")
        for day, text, said, over in replay(today - datetime.timedelta(days=a.replay), today, now, discover(f) if f else None, until):
            print("%s  %s\n    %s\n" % (day, ", ".join([k + (" NEW" if new else " again") for k, new in said] + [k + " OVER" for k in over]), text))
        return 0
    learners = [remember(as_of(L, today.isoformat()), {}) for L in now]
    for L in learners:
        print(describe(L, today.isoformat()))
    print()
    for k, x in sorted(analyse(learners, today.isoformat()).items()):
        if x["open"]:
            print("FINDING %s: %s" % (k, x["text"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

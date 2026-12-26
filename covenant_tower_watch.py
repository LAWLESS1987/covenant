#!/usr/bin/env python3
"""covenant_tower_watch.py: one word about the inside of each tower (unreachable, stale, failed, unknown or fine) and why.

It asks the machines on the list covenant_cutoff.py already uses (ops/expected_machines.txt, kept on this computer) for
GET /tower/status, checks the answer once more with the tower's own rules, and writes down what it found and WHEN it
asked. There is no second list: that one also holds machines that are not towers, so a machine counts as a tower from its
first report on, and until then it is said to have never given one.

THE WORDS. The first rule that applies gives the word; every reason found is said.
  unreachable  neither the page nor /health answered, three askings in a row
  stale        the report is old or dated in the future, so the writer has stopped; its values are not used
  failed       a unit or a job failed, or a job's last good run is too old; the node was started again and again; the
               study had no model, broke off or left nothing new; the model's server does not answer; a disk or the swap
               is nearly full
  unknown      no report; something in it missing, mistyped or out of range; the two clocks too far apart; an old list of
               updates; or nobody asked lately ("not asked since ...")
  fine         none of these. What is still worth knowing is said beside it.

CANNOT SEE: a model that hangs between two studies while its server says ok; system services that need root; why a tower is
unreachable; who really answered at an address; why a node was started, or that it was started without its unit.
The list gives a node's PEER port, or none when that is 5001; the page is one port lower.

Run:  python covenant_tower_watch.py            ask now, say it, write it down
      python covenant_tower_watch.py --last     what the last asking found; nobody is asked
Exit code: 0 every tower is fine, 1 one is not, 2 not known.   Public domain, standard library only.
"""
import argparse
import concurrent.futures
import datetime
import http.client
import ipaddress
import json
import os
import sys
import time
import urllib.error
import urllib.request

import covenant_cutoff as K
import covenant_tower_status as S
import durable

STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs", "tower_reports.json")   # this computer only

UNREACHABLE, STALE, FAILED, UNKNOWN, FINE = WORDS = "unreachable", "stale", "failed", "unknown", "fine"

UNREACHABLE_AFTER = 3        # askings in a row: one or two silent ones can be a restart or the nightly update
CLOCK_APART_S = 120          # further apart than this, a time written on one machine means little on the other
LISTS_OLD_S = 8 * 86400      # the date is when the list of security updates was published, which is not every day
DISK_FULL_PCT = 90           # the last tenth is what the database, the logs and an update need to end cleanly
SWAP_FULL_PCT = 90           # A PROPOSAL. Swap in use is no fault: Linux moves idle memory there and leaves it. Nearly
#                              full is one: then the kernel ends a program to get room, and the model is the largest. One
#                              tower stands at 78 now, so a limit of 80 would cry on the first day and teach nobody.
STARTS_A_DAY = 5             # MINE, NOT MEASURED. A usual day has one or two: a boot, an update. An update that is taken back
#                              and somebody at work on the tower make a few more. A node that dies every 20 minutes and is
#                              back 4 minutes later has 60. The day slides, so after a repair this is said for up to a day.
RECOVERED_S = 7 * 86400      # how long a failure that a good run has followed is still mentioned
NOT_ASKED_S = 1800           # three askings of ten minutes; after that the last words are no longer news
UNKNOWN_TOLD_S = 86400       # a tower that cannot be judged for a whole day is trouble too, not a gap to live with
ROAD_S, MACHINE_S = 4, 15    # seconds for one address, and for all the addresses of one machine
MAX_ANSWER = 8192
NO_REPORT = {403: "it refused me", 404: "its node has no such page", 429: "it is too busy", 503: "it has none to show"}
# since: when it stopped being fine, or began to be. A lost asking between two failures must not start the count again.
BLANK = {"word": UNKNOWN, "why": [], "notes": [], "node": None, "since": 0, "misses": 0, "report_at": 0, "off": False}


def _span(s):
    return "%d s" % s if s < 120 else "%d min" % (s // 60) if s < 7200 else "%d h" % (s // 3600) if s < 172800 else (
        "%d days" % (s // 86400))


def _when(t):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(t))


# ------------------------------------------------------------------------------------------------ the judgement

def judge(answer, now, misses=0, known=True):
    """(word, reasons, notes). Pure: no clock, no network, no file. `answer` is ask_machine's, `now` this computer's time
    when it came, `misses` the askings in a row without any answer, `known` whether this machine ever gave a report."""
    code, doc = answer["code"], S.clean(answer["body"])
    never = "" if known else ", and it never gave a report"
    if not answer["roads"]:
        return UNKNOWN, ["not asked: no address on the list leads to its page" + never], []
    if code is None and not answer["health"]:
        if known and misses >= UNREACHABLE_AFTER:
            return UNREACHABLE, ["no answer, %d times in a row" % misses], []
        return UNKNOWN, ["no answer%s (%d in a row)" % (never, misses)], []
    if code != 200 or doc is None:
        why = ("its node answers, but not this page" if code is None else "the answer is not a report" if code == 200
               else NO_REPORT.get(code, "the page answered %d" % code))
        return UNKNOWN, ["no report: " + why + never], []

    age, at = answer["body"].get("age_s"), doc["written_at"]
    if answer["body"].get("state") != "fresh" or type(age) is not int or not -S.AHEAD_S <= age <= S.FRESH_S:
        why = ("its report has no time I can read" if type(age) is not int else
               "its report is dated in the future, so a clock was changed there" if age < 0 else
               "its report is %s old, so the writer there has stopped" % _span(age))
        return STALE, [why], []

    bad = ["the unit '%s' %s" % (u, "has failed" if u in S.JOBS else "does not run, or stops again and again")
           for u in doc["units_failed"] or []]
    if doc["units_failed_other"]:
        bad.append("%d unit(s) that its settings do not name have failed" % doc["units_failed_other"])
    starts = doc["node_starts"] if type(doc["node_starts"]) is int else 0
    often = "the node was started %d times%s in the last day" % (starts, " or more" if starts == S.STARTS_MOST else "")
    if starts > STARTS_A_DAY:
        bad.append("%s, %d are allowed" % (often, STARTS_A_DAY))
    here, study = {c: j for c, j in doc["jobs"].items() if j != S.NOT_HERE}, doc["study"]
    for c, j in here.items():
        if None not in (j["ok_at"], j["fail_at"]) and j["fail_at"] > j["ok_at"]:
            bad.append("%s: its last run failed" % c)
        elif c == "study" and study["result"] == "running":
            pass                    # it runs for hours: after a short day 26 hours pass before this one ends. See below.
        elif j["ok_at"] == 0:
            bad.append("%s: no good run on record" % c)
        elif None not in (at, j["ok_at"], j["max_age_s"]) and at - j["ok_at"] > j["max_age_s"]:
            bad.append("%s: the last good run was %s ago, %s are allowed" % (c, _span(at - j["ok_at"]), _span(j["max_age_s"])))
    if study["result"] == "no_model":
        bad.append("study: its model did not answer")
    elif study["result"] == "cut_short":
        bad.append("study: it broke off or brought nothing" + (
            "" if study["cycles_ok"] is None else " (%d good cycles)" % study["cycles_ok"]))
    if "study" in here and None not in (at, study["at"], here["study"]["max_age_s"]) and (
            at - study["at"] > here["study"]["max_age_s"]):   # it hangs, or its job says done while its record stands still
        bad.append("study: nothing new in its record for %s" % _span(at - study["at"]))
    bad += {"no_answer": ["the model's server does not answer"], "loading": ["the model's server is still loading"]}.get(
        doc["model_http"], [])
    bad += ["%s is %d %% full" % (name, doc[key]) for key, name, most in (
        ("disk_pct", "the disk", DISK_FULL_PCT), ("tmp_pct", "/tmp", DISK_FULL_PCT), ("swap_pct", "the swap", SWAP_FULL_PCT))
        if doc[key] is not None and doc[key] >= most]

    read = {k: v for k, v in doc.items() if k not in ("study", "jobs")}
    read.update(("study " + k, v) for k, v in study.items() if study["result"] != S.NOT_HERE)
    read.update((c + " " + k, v) for c, j in here.items() for k, v in j.items() if k != "exit")
    blank = sorted(k for k, v in read.items() if v is None or v == "unknown")
    gaps = ["not readable: " + ", ".join(blank)] if blank else []
    if (study["result"] == S.NOT_HERE) == ("study" in here):
        gaps.append("study: the report contradicts itself")
    if study["result"] == "running" and study["cycles_ok"] == 0:          # the last one may have failed: not fine yet
        gaps.append("study: running, no good cycle yet")
    if at is not None and abs(at + age - now) > CLOCK_APART_S:
        gaps.append("its clock and mine are %s apart" % _span(abs(at + age - now)))
    if None not in (at, doc["sec_lists_at"]) and at - doc["sec_lists_at"] > LISTS_OLD_S:
        gaps.append("its list of updates is %s old, so the count means nothing" % _span(at - doc["sec_lists_at"]))

    notes = ["%d security update(s) wait" % doc["sec_updates"]] if doc["sec_updates"] else []
    if 1 < starts <= STARTS_A_DAY:
        notes.append(often)
    if doc["node_starts"] == S.NOT_HERE:
        notes.append("how often the node was started is not counted: its settings name no unit for it")
    for c, j in here.items():
        if j["exit"]:
            notes.append("an update is held back for a person to look at" if (c, j["exit"]) == ("adopt", 1) else
                         "%s: last exit code %d" % (c, j["exit"]))
        if None not in (at, j["ok_at"], j["fail_at"]) and j["ok_at"] >= j["fail_at"] >= at - RECOVERED_S:
            notes.append("%s: failed %s ago and has worked since" % (c, _span(at - j["fail_at"])))
    if study["result"] in ("running", "skipped", "not_studied"):
        notes.append("study: " + study["result"].replace("_", " "))
    absent = [c for c in S.JOBS if c not in here] + ["model"] * (doc["model_http"] == S.NOT_HERE)
    if absent:
        notes.append("not on this node: " + ", ".join(absent))
    return (FAILED if bad else UNKNOWN if gaps else FINE), bad + gaps, notes


# ------------------------------------------------------------------------------------------------ asking

def roads(entry):
    """[(host, port of the page)] of one machine on the list. An address on this same computer is a tunnel to the peer
    port and leads to no page. Addresses of the local network come last: the page refuses a caller from there and notes
    the refusal."""
    def local(host):
        try:
            return ipaddress.ip_address(host).is_private
        except ValueError:
            return False
    found = [(h, 5000 if p is None else p - 1) for h, p in entry["addrs"] if not K.is_loopback(h)]
    return sorted(found, key=lambda road: local(road[0]))


def ask(host, port, page, until):
    """(HTTP code, JSON or None), or None when nothing there speaks HTTP. One GET as covenant_cutoff sends it: no proxy, no
    redirect, a limit on time and size."""
    opener, got = urllib.request.build_opener(urllib.request.ProxyHandler({}), K._NoRedirect()), b""
    try:
        with opener.open("http://%s:%d%s" % (host, port, page), timeout=max(0.1, min(ROAD_S, until - time.monotonic()))) as r:
            code = r.status
            while len(got) <= MAX_ANSWER and time.monotonic() < until:
                part = r.read1(4096)
                got += part
                if not part:
                    break
            else:
                got = b""                         # too long or too slow to be a report
    except urllib.error.HTTPError as e:
        return e.code, None
    except (OSError, http.client.HTTPException, ValueError):
        return None
    try:
        return code, json.loads(got.decode("utf-8"))
    except (ValueError, RecursionError):
        return code, None


def ask_machine(entry):
    """{"code", "body", "health", "roads", "at"}: the first report on any of its roads, else what the page said instead,
    else whether at least /health answers. "roads" is how many addresses there were to ask."""
    until, said, all_roads = time.monotonic() + MACHINE_S, None, roads(entry)
    for road in all_roads:
        got = ask(*road, "/tower/status", until)
        if got and got[0] == 200:
            said = got
            break
        said = said or got
    health = bool(said) or any(ask(*road, "/health", until) for road in all_roads)
    return {"code": said[0] if said else None, "body": said[1] if said else None, "health": health, "roads": len(all_roads),
            "at": time.time()}


def _load(path):
    """What the last asking wrote down. Missing or damaged: nobody ever asked, so nothing can read as fine."""
    try:
        with open(path, encoding="utf-8") as fh:
            st = json.load(fh)
        shape = {k: type(v) for k, v in BLANK.items() if k != "node"}
        if type(st["asked_at"]) is int and all(
                {k: type(r[k]) for k in shape} == shape and r["word"] in WORDS and type(r["node"]) in (str, type(None)) and
                all(type(x) is str for x in r["why"] + r["notes"]) for r in st["machines"].values()):
            return {"v": 1, "asked_at": st["asked_at"], "why": None, "machines": st["machines"]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        pass
    return {"v": 1, "asked_at": 0, "why": None, "machines": {}}


def _aged(st, now):
    """Old words are no news: after NOT_ASKED_S every one of them becomes "unknown: not asked since ..."."""
    if 0 <= now - st["asked_at"] <= NOT_ASKED_S:
        return st
    said = "not asked since " + _when(st["asked_at"]) if st["asked_at"] else "never asked"
    return dict(st, why=said, machines={n: dict(m, word=UNKNOWN, why=[said], notes=[], since=st["asked_at"])
                                        for n, m in st["machines"].items()})


def look(every_s=0, list_path=None, state_path=None):
    """{"asked_at", "why", "machines": {name: row}}. Asks everyone now, unless the last asking is younger than `every_s`
    seconds. None never asks."""
    path = state_path or STATE
    old, now = _load(path), time.time()
    if every_s is None or 0 <= now - old["asked_at"] < every_s:
        return _aged(old, now)
    entries, why, _problems = K.load_list(list_path)
    if why:
        return dict(_aged(old, now), why=K.WHY[why])                     # nobody was asked, so nothing is written down
    on = [e for e in entries if not (e["off_until"] and datetime.date.today() <= e["off_until"])]
    with concurrent.futures.ThreadPoolExecutor(8) as pool:                # one that is off must not hold up the others
        answers = dict(zip([e["name"] for e in on], pool.map(ask_machine, on)))
    st = {"v": 1, "asked_at": int(time.time()), "why": None, "machines": {}}
    for e in entries:
        was, a = old["machines"].get(e["name"], BLANK), answers.get(e["name"])
        row = dict(was, off=a is None, misses=was["misses"] + 1 if a and a["roads"] and not a["health"] else 0)
        if a is None:
            row.update(word=UNKNOWN, why=["marked off until %s, not asked" % e["off_until"]], notes=[])
        else:
            row["word"], row["why"], row["notes"] = judge(a, a["at"], row["misses"], bool(was["report_at"]))
            doc = S.clean(a["body"]) if a["code"] == 200 else None
            if doc:
                row.update(report_at=int(a["at"]), node=doc["node"] or was["node"])
        if not was["since"] or (row["word"] == FINE) != (was["word"] == FINE):
            row["since"] = st["asked_at"]
        st["machines"][e["name"]] = row
    try:
        durable.write_json(path, st)
    except OSError as e:
        st["why"] = "this asking could not be written down: %s" % type(e).__name__
    return st


# ------------------------------------------------------------------------------------------------ in words

def trouble(r, lasting_s=0):
    """(what is wrong, what is not known) as sentences that name a tower by its letter only, from the machines that have
    given a report before. What is wrong for less than `lasting_s` is put with what is not known: a restart is no news."""
    rows = [m for m in r["machines"].values() if m["report_at"] and not m["off"]]
    bad, unsure = [], [r["why"]] if r["why"] else [] if rows else ["no machine has given a report yet"]
    for m in rows:
        if m["word"] != FINE:
            stands = r["asked_at"] - m["since"]
            text = "tower %s: %s: %s (not fine since %s)" % (m["node"] or "?", m["word"], "; ".join(m["why"]), _when(m["since"]))
            (bad if stands >= (UNKNOWN_TOLD_S if m["word"] == UNKNOWN else lasting_s) else unsure).append(text)
    return bad, unsure


def say(r):
    lines = [r["why"] or "asked " + _when(r["asked_at"])]
    for name, m in sorted(r["machines"].items()):
        lines.append("  %s%s: %s%s since %s" % (name, " (tower %s)" % m["node"] if m["node"] else "", m["word"],
                                                "" if m["word"] == FINE else ", not fine", _when(m["since"])))
        lines += ["      " + w for w in m["why"]] + ["      note: " + n for n in m["notes"]]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Is anything wrong inside the towers?")
    ap.add_argument("--last", action="store_true", help="what the last asking found; nobody is asked")
    ap.add_argument("--list", default=None, help="another list than ops/expected_machines.txt")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    r = look(None if a.last else 0, a.list)
    print(json.dumps(r, indent=1) if a.json else say(r))
    bad, unsure = trouble(r)
    return 1 if bad else 2 if unsure else 0


if __name__ == "__main__":
    sys.exit(main())

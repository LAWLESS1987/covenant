#!/usr/bin/env python3
"""covenant_tower_status.py: GET /tower/status, a tower's own short report about what is wrong inside it.

WHY (2026-12-25). Twice in December a tower's daily study failed, or its model stopped answering, for a day or more and
nobody was told: the other machines only ask whether the tower's node answers. linux/tower_status.py writes one small
file on the tower, this page hands it out, and covenant_tower_watch.py on another machine turns it into one word.

THE PAGE starts nothing, keeps nothing between requests and takes no parameter. Each request reads at most 4,097 bytes
of one fixed file. No file, or one that is not a version 1 document: 503. An old or future-dated file: "stale", with its
values withheld. Otherwise the document is REBUILT by clean() from the names, words and ranges below, so a file that
somebody edited can publish a wrong number, but never a text, a path, a name or an address.
covenant_council.register mounts it behind the caller check that /pc uses. Public domain, standard library and Flask.
"""
import json
import os
import stat
import time

PATH = os.path.join(os.path.expanduser("~"), ".local", "state", "tower-status", "status.json")
MAX_BYTES = 4096
FRESH_S = 900                       # the writer runs every five minutes, so this is three runs missed
AHEAD_S = 5                         # rounding and a small clock step; more than that is a date in the future
LATER_S = 600                       # the file's own time is taken first, and measuring can take minutes after it
FIRST, LAST = 1577836800, 4102444800                                      # a time is between 2020 and 2100
LONGEST_S = 8 * 86400               # the most a tower may allow between two good runs of a job: a week and a day
STARTS_MOST = 200                   # the node's starts of the last day are counted up to here: it says "200 or more"

NOT_HERE = "not_on_this_node"       # said on purpose by the tower's settings; it is neither unknown nor good
JOBS = ("study", "adopt", "refine", "health", "heal", "watch", "backup")  # timers: they run, end, and run again
UNITS = ("node", "model", "observer", "link1", "link2") + JOBS
STUDY = ("studied", "running", "skipped", "not_studied", "no_model", "cut_short", "unknown", NOT_HERE)
MODEL = ("ok", "loading", "no_answer", "unknown", NOT_HERE)


def clean(doc):
    """`doc` rebuilt from the names, words and ranges above. What is missing, mistyped or out of range is null; what is
    not listed here does not appear at all. None when it is not a version 1 document."""
    if not isinstance(doc, dict) or type(doc.get("v")) is not int or doc["v"] != 1:
        return None

    def num(d, key, high, low=0):
        x = d.get(key)
        return x if type(x) is int and low <= x <= high else None         # type(): True is an int to isinstance()

    def word(x, words):
        return x if type(x) is str and x in words else None

    def when(d, key, never=False):                                        # never: 0 may stand for "none on record"
        x = num(d, key, (at or LAST) + LATER_S)
        return x if x is None or x >= FIRST or (never and x == 0) else None

    def job(j):
        if j == NOT_HERE:
            return NOT_HERE
        if not isinstance(j, dict) or (j.get("exit") is not None and num(j, "exit", 255) is None):
            j = {}                  # a null exit is allowed (it has not ended yet), so a damaged one must not become null
        return {"ok_at": when(j, "ok_at", True), "fail_at": when(j, "fail_at", True), "exit": num(j, "exit", 255),
                "max_age_s": num(j, "max_age_s", LONGEST_S, 60)}

    at = num(doc, "written_at", LAST, FIRST)
    failed, study, jobs = doc.get("units_failed"), doc.get("study"), doc.get("jobs")
    study, jobs = (x if isinstance(x, dict) else {} for x in (study, jobs))
    if not isinstance(failed, list) or None in [word(u, UNITS) for u in failed]:
        failed = None
    return {"v": 1, "node": word(doc.get("node"), tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ")), "written_at": at,
            "boot_at": when(doc, "boot_at"), "units_failed": failed and sorted(set(failed)),
            "units_failed_other": num(doc, "units_failed_other", 999),
            "node_starts": NOT_HERE if doc.get("node_starts") == NOT_HERE else num(doc, "node_starts", STARTS_MOST),
            "study": {"result": word(study.get("result"), STUDY), "at": when(study, "at"),
                      "cycles_ok": num(study, "cycles_ok", 999)},
            "model_http": word(doc.get("model_http"), MODEL), "jobs": {c: job(jobs.get(c)) for c in JOBS},
            "disk_pct": num(doc, "disk_pct", 100), "tmp_pct": num(doc, "tmp_pct", 100),
            "swap_pct": num(doc, "swap_pct", 100), "sec_updates": num(doc, "sec_updates", 999),
            "sec_lists_at": when(doc, "sec_lists_at")}


def read_file():
    """The JSON in the one file, or None. It is opened so that a pipe or a link in its place cannot hold the node or
    lead it to another file."""
    flags = os.O_RDONLY | sum(getattr(os, f, 0) for f in ("O_NONBLOCK", "O_NOFOLLOW", "O_BINARY"))
    try:
        fd = os.open(PATH, flags)
        try:
            raw = os.read(fd, MAX_BYTES + 1) if stat.S_ISREG(os.fstat(fd).st_mode) else b""
        finally:
            os.close(fd)
        return json.loads(raw.decode("utf-8")) if len(raw) <= MAX_BYTES else None
    except (OSError, ValueError, RecursionError):
        return None


def answer():
    """(HTTP code, body) for one request."""
    doc = clean(read_file())
    if doc is None:
        return 503, {"v": 1, "state": "none"}
    age = None if doc["written_at"] is None else int(time.time()) - doc["written_at"]
    if age is None or not -AHEAD_S <= age <= FRESH_S:
        return 200, {"v": 1, "node": doc["node"], "state": "stale", "age_s": age}
    return 200, dict(doc, state="fresh", age_s=age)


def register(api, caller, refused):
    """Mount the page. `caller` and `refused` are covenant_council's, so this door is the /pc door."""
    from flask import jsonify

    @api.app.route("/tower/status", methods=["GET"])
    def tower_status():
        ok, addr = caller()
        if not ok:
            return refused(addr)
        code, body = answer()
        reply = jsonify(body)
        reply.headers["Cache-Control"] = "no-store"
        return reply, code

#!/usr/bin/env python3
"""tower_status.py: write one small typed status file about this tower. A timer runs it every five minutes; the tower's
node hands the file out at GET /tower/status (covenant_tower_status.py), and another machine reads it.

It changes nothing on the tower and asks no model anything: the one request is a GET to the model server's own state page
on this same computer. Every word it writes is from the fixed lists in covenant_tower_status.py. What could not be
measured is null, never a good value. Standard library only.

    python3 -I -B linux/tower_status.py [--settings FILE] [--folder FOLDER]        exit 0 means the file was written

THE SETTINGS are ~/.config/tower-status/settings.json, on the tower only, never in the repository. Every name below must
be there; null is how a tower says "not on this node". With no settings, or damaged ones, nothing is written and the
exit code is 2: the last file then reads as stale, never as fine.
    {"node": "E",
     "model": {"kind": "llama", "port": 8081},
     "study_folder": "~/covenant/ops/FOLDER_OF_THE_STUDY",
     "units": {"node": "tower-node", "model": "tower-model", "observer": null, "link1": null, "link2": null,
               "study": "tower-study-daily", "adopt": "tower-adopt", "refine": "covenant-refine-check",
               "health": "tower-health", "heal": null}}
kind is llama (llama-server, asked at /health) or ollama (asked at /api/version). The study needs its folder and its unit,
or neither. "max_age_s": {"adopt": 200000} may be added for a job that runs less often than the ones here.

THE TIMER is two files in ~/.config/systemd/user, then: systemctl --user daemon-reload
                                                        systemctl --user enable --now tower-status.timer
    tower-status.service    [Unit]
                            Description=Write this tower's status file
                            [Service]
                            Type=oneshot
                            ExecStart=/usr/bin/python3 -I -B %h/covenant/linux/tower_status.py
                            TimeoutStartSec=280
    tower-status.timer      [Unit]
                            Description=Write this tower's status file every five minutes
                            [Timer]
                            OnCalendar=*:0/5
                            [Install]
                            WantedBy=timers.target
UNDO: systemctl --user disable --now tower-status.timer, then move the two files and ~/.local/state/tower-status away.
"""
import argparse
import datetime
import http.client
import json
import os
import re
import subprocess
import sys
import time

NOT_HERE = "not_on_this_node"
UNITS = ("node", "model", "observer", "link1", "link2", "study", "adopt", "refine", "health", "heal")
# The jobs, and how old each one's last good run may get before it counts as missed: a daily job 26 hours, one that runs
# every 15 minutes three runs, one that runs every few minutes ten minutes.
MAX_AGE_S = {"study": 93600, "adopt": 93600, "refine": 2700, "health": 600, "heal": 600}
MODEL_PAGE = {"llama": "/health", "ollama": "/api/version"}
UNIT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9:_.@-]{0,99}")              # a letter first, so it can never be an option
APT_ROW = re.compile(r"[^/\s]+/(\S+) \S+ \S+ \[upgradable from: \S+\]")
TOOLS = "/usr/bin:/bin"
TOOL_S, APT_S = 15, 60                       # all of them hanging is 245 s: still less than the timer's five minutes
APT_LISTS = "/var/lib/apt/lists"


def load_settings(path):
    """The settings, checked. ValueError says what is wrong: a guess here could make a sick tower look well."""
    def need(ok, text):
        if not ok:
            raise ValueError(text)

    def number(x, low, high):
        return type(x) is int and low <= x <= high

    with open(path, encoding="utf-8") as fh:
        s = json.load(fh)
    need(isinstance(s, dict) and set(s) - {"max_age_s"} == {"node", "model", "study_folder", "units"},
         "it must have node, model, study_folder and units, and may have max_age_s; nothing else")
    need(isinstance(s["node"], str) and re.fullmatch("[A-Z]", s["node"]), "node must be one capital letter")
    units, model, folder, ages = s["units"], s["model"], s["study_folder"], s.setdefault("max_age_s", {})
    need(isinstance(units, dict) and set(units) == set(UNITS), "units must name each of %s; null means not on this node"
         % ", ".join(UNITS))
    need(all(u is None or isinstance(u, str) and UNIT_NAME.fullmatch(u) and not u.endswith(".service")
             for u in units.values()), "a unit is null or its name without .service")
    need(model is None or isinstance(model, dict) and set(model) == {"kind", "port"} and model["kind"] in
         tuple(MODEL_PAGE) and number(model["port"], 1, 65535), "model must be null or have a kind (%s) and a port"
         % " or ".join(MODEL_PAGE))
    need(folder is None or isinstance(folder, str) and folder, "study_folder must be null or a folder")
    need((folder is None) == (units["study"] is None), "the study needs its folder and its unit, or neither")
    need(isinstance(ages, dict) and set(ages) <= set(MAX_AGE_S) and all(number(x, 60, 8 * 86400) for x in ages.values()),
         "max_age_s may hold %s, each 60 to %d seconds" % (", ".join(MAX_AGE_S), 8 * 86400))
    return s


def run(args, timeout=None):
    """A program's output (the first 256 KiB), or None when it failed, hung or is missing."""
    env = {"PATH": TOOLS, "LC_ALL": "C", "XDG_RUNTIME_DIR": "/run/user/%d" % os.getuid()}
    env.update((k, os.environ[k]) for k in ("HOME", "TMPDIR") if k in os.environ)
    try:
        r = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=timeout or TOOL_S, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout[:262144].decode("utf-8", "replace") if r.returncode == 0 else None


def failed_units(units):
    """(codes of the tower's listed units that have failed, how many other user units have). A failed unit that is not
    in the settings is counted and never named, so a wrong name in the settings cannot hide a failure."""
    out = run(["systemctl", "--user", "list-units", "--all", "--state=failed", "--output=json", "--no-pager"])
    try:
        names = [str(u["unit"]) for u in json.loads(out)]
    except (TypeError, ValueError, KeyError):
        return None, None
    code = {u + ".service": c for c, u in units.items() if u}
    return sorted(code[n] for n in names if n in code), min(999, sum(n not in code for n in names))


def job_states(names):
    """{unit: (running now, last exit code or None)}. A unit that is told to stay "active" after its end has not run on:
    systemd calls that active (exited), and a study that broke off would otherwise look as if it were still at work."""
    out = names and run(["systemctl", "--user", "show", "--no-pager", "-p", "Id,ActiveState,SubState,ExecMainStatus,"
                         "ExecMainExitTimestampMonotonic"] + [n + ".service" for n in names])
    states = {}
    for block in (out or "").split("\n\n"):
        f = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        ended, code = f.get("ExecMainExitTimestampMonotonic", "0") not in ("", "0"), f.get("ExecMainStatus", "")
        states[f.get("Id", "")[:-len(".service")]] = (
            f.get("ActiveState") in ("activating", "active") and f.get("SubState") != "exited",
            int(code) if ended and re.fullmatch("[0-9]{1,3}", code) else None)
    return states


def journal_at(unit, result):
    """When the unit's newest start job ended this way: epoch seconds, 0 = none on record, None = could not be read.
    -q: without it journalctl says "-- No entries --" on its output, in json too (read in the source of systemd 249, 252,
    255 and 257), and a job that never failed would count as one that could not be read."""
    out = run(["journalctl", "-q", "--user", "--no-pager", "-o", "json", "-n", "1", "--output-fields=JOB_RESULT",
               "USER_UNIT=%s.service" % unit, "JOB_TYPE=start", "JOB_RESULT=" + result])
    try:
        return None if out is None else int(json.loads(out)["__REALTIME_TIMESTAMP"]) // 10**6 if out.strip() else 0
    except (ValueError, KeyError, TypeError):
        return None


def tail_rows(folder, name, limit):
    """The JSON objects in the last `limit` bytes of one of the study's own records. A half-written line is left out."""
    with open(os.path.join(folder, name), "rb") as fh:
        size = fh.seek(0, 2)
        fh.seek(max(0, size - limit))
        lines, rows = fh.read(limit).split(b"\n")[1 if size > limit else 0:], []
    for line in lines:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return [r for r in rows if isinstance(r, dict)]


def epoch(text):
    """Both records are kept in UTC; one that does not say so is read as UTC too."""
    t = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    return int((t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)).timestamp())


def study(folder, running):
    """The last study by its own record, because niche_study.py gives up after five bad cycles in a row and still exits 0,
    which systemd calls a success. "cut_short": its last five judged cycles were all bad, or none was good. A search that
    found nothing has no "ok" and is neither. `running` None: systemd did not say, and a study that has only just begun
    also has no good cycle yet. Only a fixed word, a time and a count leave here, no question and no answer."""
    if folder is None:
        return {"result": NOT_HERE, "at": None, "cycles_ok": None}
    try:
        folder = os.path.expanduser(folder)
        day = tail_rows(folder, "daily_choices.jsonl", 65536)[-1]
        at, good = epoch(day["at_utc"]), 0
        if day.get("skipped"):
            result = "no_model" if str(day["skipped"]).startswith("model not answering") else "skipped"
        elif day.get("result") != "studying":
            result = "not_studied"
        else:
            cycles = [r["ok"] for r in tail_rows(folder, "cycles.jsonl", 1 << 20)
                      if type(r.get("ok")) is bool and epoch(r["t"]) >= at]
            good = min(999, cycles.count(True))
            result = ("running" if running else "studied" if True in cycles[-5:] else
                      "unknown" if running is None else "cut_short")
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
        return {"result": "unknown", "at": None, "cycles_ok": None}
    return {"result": result, "at": at, "cycles_ok": good}


def model_http(model):
    """Does the model's web server answer? That is NOT proof that the model does: a server can say ok while the model
    behind it hangs. The study's own record is what shows that."""
    if model is None:
        return NOT_HERE
    door = http.client.HTTPConnection("127.0.0.1", model["port"], timeout=5)
    try:
        door.request("GET", MODEL_PAGE[model["kind"]])
        r = door.getresponse()
        if r.status == 503:
            return "loading"
        said = json.loads(r.read(4096)) if r.status == 200 else None
    except (ValueError, http.client.HTTPException):
        return "unknown"
    except OSError:
        return "no_answer"
    finally:
        door.close()
    good = isinstance(said, dict) and (said.get("status") == "ok" if model["kind"] == "llama" else "version" in said)
    return "ok" if good else "unknown"


def used_pct(path):
    try:
        s = os.statvfs(path)
        used = s.f_blocks - s.f_bfree
        return round(100 * used / (used + s.f_bavail))
    except (OSError, ZeroDivisionError):
        return None


def swap_and_boot():
    try:
        with open("/proc/meminfo") as fh:
            mem = {line.split(":")[0]: int(line.split()[1]) for line in fh}
        with open("/proc/stat") as fh:
            boot = next(int(line.split()[1]) for line in fh if line.startswith("btime "))
        total = mem["SwapTotal"]
        return (round(100 * (total - mem["SwapFree"]) / total) if total else 0), boot
    except (OSError, ValueError, KeyError, IndexError, StopIteration):
        return None, None


def security_updates():
    """(packages with a security update waiting, when the package lists last changed). With old lists a 0 means nothing,
    so the time goes with it. Output that does not look as expected gives None, not 0."""
    rows = [line for line in (run(["apt", "list", "--upgradable"], APT_S) or "").splitlines() if line.strip()]
    hits = [APT_ROW.fullmatch(line) for line in rows[1:]]
    good = bool(rows) and rows[0].startswith("Listing") and None not in hits
    try:
        lists = int(os.stat(APT_LISTS).st_mtime)
    except OSError:
        lists = None
    return (min(999, sum("-security" in m.group(1) for m in hits)) if good else None), lists


def measure(s):
    now = int(time.time())                       # taken first: nothing in the file is older than it says
    units, ages = s["units"], dict(MAX_AGE_S, **s["max_age_s"])
    failed, other = failed_units(units)
    states = job_states([units[c] for c in MAX_AGE_S if units[c]])
    swap, boot = swap_and_boot()
    updates, lists = security_updates()

    def job(code):
        unit = units[code]
        return NOT_HERE if unit is None else {
            "ok_at": journal_at(unit, "done"), "fail_at": journal_at(unit, "failed"),
            "exit": states.get(unit, (None, None))[1], "max_age_s": ages[code]}

    return {"v": 1, "node": s["node"], "written_at": now, "boot_at": boot, "units_failed": failed,
            "units_failed_other": other, "study": study(s["study_folder"], states.get(units["study"], (None,))[0]),
            "model_http": model_http(s["model"]), "jobs": {c: job(c) for c in MAX_AGE_S},
            "disk_pct": used_pct("/"), "tmp_pct": used_pct("/tmp"), "swap_pct": swap,
            "sec_updates": updates, "sec_lists_at": lists}


def write(folder, doc):
    """All or nothing: a crash, a kill or a full disk leaves the last file as it was, and that one then reads as stale."""
    data, tmp = json.dumps(doc, separators=(",", ":")).encode("ascii") + b"\n", os.path.join(folder, ".status.tmp")
    if len(data) > 4096:
        raise ValueError("the status is over 4 KiB")
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600), "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, os.path.join(folder, "status.json"))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Write this tower's status file.")
    ap.add_argument("--settings", default=os.path.expanduser("~/.config/tower-status/settings.json"))
    ap.add_argument("--folder", default=os.path.expanduser("~/.local/state/tower-status"))
    a = ap.parse_args(argv)
    try:
        s = load_settings(a.settings)
    except (OSError, ValueError) as e:
        print("tower_status: nothing written. The settings cannot be used: %s" % e, file=sys.stderr)
        return 2
    import fcntl                                 # Linux only, and only here, so the rest can be tested anywhere
    os.makedirs(a.folder, mode=0o700, exist_ok=True)
    os.environ["TMPDIR"] = a.folder              # the tools leave nothing in /tmp
    with open(os.path.join(a.folder, ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)       # a second writer stops here with an error
        write(a.folder, measure(s))
    return 0


if __name__ == "__main__":
    sys.exit(main())

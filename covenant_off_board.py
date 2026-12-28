#!/usr/bin/env python3
"""covenant_off_board.py -- one line a day about what is switched off here, and a flag on every change nobody explained (A641).

Lawrence, 2026-12-27: nothing that was built is to be switched off "without me knowing". A review of that day found a dozen
things off, some for weeks, that no daily report named. This is that review, done by the system, every day.

WHAT IT READS, on the machine it runs on:
  pause:NAME        a file in ops/pause/ stops NAME
  file:NAME         ops/NAME.disabled stops NAME
  task:NAME         a scheduled task of ours that is disabled or gone (Windows)
  FILE:KEY          every plain value in the grants and policies (ops/*grant*.json, ops/quorum_policy.json): a limit made
                    smaller or a judge switched off is a change of a value
WHAT IT FLAGS:
  a pause, a .disabled file or a disabled task without who, why and whether he was told;
  a value that is not what it was at the last look, or that is gone, until it is explained;
  an end date that has passed: somebody looks again. A date that passes is never a yes.
WHAT IT CANNOT SEE: a default inside the code, another machine, the phone, a job in somebody else's app. A value that was already off
when the board first ran is taken as it is; it is listed only when somebody notes it.

    python covenant_off_board.py                      the board, nothing written
    python covenant_off_board.py note NAME --who W --why Y --told "when and how, or no" [--since YYYY-MM-DD] [--until YYYY-MM-DD --owner O]
    (a NAME the board cannot see, such as a job in another app, may be noted too: it then stands on the board as off)

It switches nothing on or off."""
import argparse
import datetime
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NEEDED = ("who", "why", "told")


def ops():
    return os.environ.get("COVENANT_OFF_BOARD_OPS") or os.path.join(HERE, "ops")


def _load(name):
    """The object in ops/NAME, {} when there is none. A damaged one raises: it must not read as 'nothing noted'."""
    path = os.path.join(ops(), name)
    if not os.path.lexists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    if not isinstance(d, dict):
        raise ValueError(name + " is not an object")
    return d


def _save(name, obj):
    path = os.path.join(ops(), name)
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, indent=1, ensure_ascii=False, sort_keys=True)
    os.replace(path + ".tmp", path)


def _tasks():
    """{name: True when it may run} of our scheduled tasks; None when they cannot be read; {} where there is no Windows."""
    if os.name != "nt":
        return {}
    cmd = "Get-ScheduledTask -ErrorAction Stop | Where-Object { $_.TaskName -like 'covenant*' } | ForEach-Object { $_.TaskName + '=' + [int]$_.State }"
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    rows = [ln.rsplit("=", 1) for ln in p.stdout.splitlines() if "=" in ln]
    return {n: s.strip() != "1" for n, s in rows} if p.returncode == 0 and rows else None       # state 1 = Disabled


def look(tasks=_tasks):
    """(off, values, unread): what a file or a task switches off, every plain value of the grants, what could not be read."""
    off, values, unread = {}, {}, []
    for path in sorted(glob.glob(os.path.join(ops(), "pause", "*"))):
        off["pause:" + os.path.basename(path)] = os.path.getmtime(path)
    for path in sorted(glob.glob(os.path.join(ops(), "*.disabled"))):
        off["file:" + os.path.basename(path)[:-len(".disabled")]] = os.path.getmtime(path)
    for path in sorted(set(glob.glob(os.path.join(ops(), "*grant*.json")) + glob.glob(os.path.join(ops(), "quorum_policy.json")))):
        name = os.path.basename(path)
        if name.endswith(".example.json"):
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
            for k, v in d.items():
                if not k.startswith("_") and (v is None or isinstance(v, (bool, int, float))):      # words change without switching anything
                    values["%s:%s" % (name, k)] = v
        except (OSError, ValueError, AttributeError):
            unread.append(name)
    t = tasks()
    if t is None:
        unread.append("scheduled tasks")
    else:
        for n, may_run in t.items():
            values["task:" + n] = may_run
            if not may_run:
                off["task:" + n] = None
    return off, values, unread


def board(tasks=_tasks, today=None):
    """{"off": [lines], "flags": {key: line}, "values": ..., "unread": ...}. Reads only."""
    today = today or datetime.date.today().isoformat()
    off, values, unread = look(tasks)
    notes, last = _load("off_notes.json"), _load("off_board_state.json")
    flags, lines = {}, []
    for name, since in sorted(off.items()):
        n = notes.get(name) or {}
        when = n.get("since") or (datetime.date.fromtimestamp(since).isoformat() if since else "date unknown")
        missing = [k for k in NEEDED if not n.get(k)]
        lines.append("%s is off since %s%s" % (name, when, "" if missing else "; by %(who)s; %(why)s; told: %(told)s" % n))
        if missing:
            flags["unexplained " + name] = "%s is off and nobody wrote down %s" % (name, ", ".join(missing))
    for name, n in sorted(notes.items()):
        still = bool(n.get("off")) and values.get(name, "absent") == n.get("value")      # switched on since: the note is history
        if name not in off and still:
            lines.append("%s is off since %s; by %s; %s; told: %s" % (name, n.get("since"), n.get("who"), n.get("why"), n.get("told")))
        if n.get("until") and str(n["until"]) < today and (name in off or still):
            flags["past " + name + " " + n["until"]] = "%s was to be off until %s; %s looks again (this is not a yes)" % (name, n["until"], n.get("owner") or "nobody named")
    was, base = last.get("values"), dict(values)
    for k in sorted(set(was or {}) | set(values)) if was is not None else ():
        source = "scheduled tasks" if k.startswith("task:") else k.split(":")[0]
        a, b = was.get(k, "absent"), values.get(k, "absent")
        if source in unread:                                       # not read today: the last known value stays the one to compare with
            base.update({k: a} if k in was else {})
            continue
        if (type(a), a) == (type(b), b) or (a == "absent" and b):  # a new switch that is on takes nothing away
            continue
        n = notes.get(k) or {}
        if "value" in n and (type(n["value"]), n["value"]) == (type(b), b) and all(n.get(x) for x in NEEDED):
            continue
        flags["changed %s %s" % (k, b)] = "%s went from %s to %s and nobody wrote down who, why and whether he was told" % (k, a, b)
        base.pop(k, None)                                          # an unexplained change stays a change until it is explained
        base.update({k: a} if k in was else {})
    for u in unread:
        flags["unread " + u] = "%s could not be read, so nothing is known about it" % u
    return {"off": lines, "flags": flags, "values": base}


def daily(tell=None, tasks=_tasks, today=None):
    """Once a day, from the daily cycle: writes one line to ops/OFF_BOARD.md, tells him about each new flag once. Never raises."""
    try:
        today = today or datetime.date.today().isoformat()
        b = board(tasks, today)
        state = _load("off_board_state.json")
        new = [k for k in b["flags"] if k not in (state.get("told") or [])]
        line = "%d off, %d to explain%s" % (len(b["off"]), len(b["flags"]), "" if not b["flags"] else ": " + "; ".join(list(b["flags"].values())[:3]))
        with open(os.path.join(ops(), "OFF_BOARD.md"), "a", encoding="utf-8", newline="\n") as fh:
            fh.write("- %s: %s%s\n" % (today, line, "" if not b["off"] else " | off: " + " / ".join(b["off"])))
        told = [k for k in state.get("told") or [] if k in b["flags"]]
        if new:
            text = "What is off on this machine: " + "; ".join(b["flags"][k] for k in new[:3]) + (" (and %d more)" % (len(new) - 3) if len(new) > 3 else "")
            if tell is None:
                import covenant_contact
                sent = covenant_contact.say(text, "what is off", actor="tetsu")
            else:
                sent = tell(text, "what is off")
            if sent:
                told += new
            else:
                line += " (not told: the message did not go out)"
        _save("off_board_state.json", {"values": b["values"], "told": told, "at": today})
        return line
    except Exception as e:                                   # noqa: BLE001 -- the cycle goes on without it, and says so
        return "NOT READ (%s: %s)" % (type(e).__name__, str(e)[:120])


def note(name, who, why, told, until=None, owner=None, tasks=_tasks, since=None):
    off, values, _ = look(tasks)
    notes = _load("off_notes.json")
    if until:
        datetime.date.fromisoformat(until)
        if not owner:
            raise ValueError("an end date needs an owner: who looks again then?")
    n = {"who": who, "why": why, "told": told, "since": datetime.date.today().isoformat()}
    if name in off and off[name]:
        n["since"] = datetime.date.fromtimestamp(off[name]).isoformat()
    if since:
        n["since"] = datetime.date.fromisoformat(since).isoformat()
    if until:
        n.update(until=until, owner=owner)
    if name not in off:
        n["value"] = values.get(name, "absent")
        n["off"] = not n["value"] or n["value"] == "absent"
    if name in notes:                                              # the note before stays, under this one
        n["before"] = notes[name]
    notes[name] = n
    _save("off_notes.json", notes)
    return n


def main(argv=None):
    p = argparse.ArgumentParser(description="what is switched off on this machine")
    s = p.add_subparsers(dest="do")
    q = s.add_parser("note")
    q.add_argument("name")
    for f in ("who", "why", "told"):
        q.add_argument("--" + f, required=True)
    q.add_argument("--since")
    q.add_argument("--until")
    q.add_argument("--owner")
    a = p.parse_args(argv)
    if a.do == "note":
        print(json.dumps(note(a.name, a.who, a.why, a.told, a.until, a.owner, since=a.since), ensure_ascii=False))
        return 0
    b = board()
    print("\n".join(["OFF:"] + (b["off"] or ["nothing"]) + ["TO EXPLAIN:"] + (list(b["flags"].values()) or ["nothing"])))
    return 1 if b["flags"] else 0


if __name__ == "__main__":
    sys.exit(main())

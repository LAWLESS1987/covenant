#!/usr/bin/env python3
"""covenant_desk.py -- when the phone is not collecting his messages, put them on the PC's screen.

HIS WORDS, 2026-10-13: "if it's trying to communicate something, tell it to just put it in a notepad and make
that pop up", then "sure fix the phone though".

WHY. The direct line (covenant_contact) delivers through the phone: the phone checks in every ten minutes and
takes what waits. When the phone is off the network -- 2026-10-08 for 53 hours (A329), and again from
2026-10-12 06:48 -- every message for him waits unread: Tetsu's questions, a nightly that was NOT GREEN. The
road shows phone_silent on the orbs, but nothing reaches HIM.

WHAT IT DOES. A message the phone has not collected within STUCK_S is stuck. When there is a stuck message the
desk has not shown before, every stuck message is written to logs/FOR_YOU.txt (newest last, who wrote it and
why) and that file is opened in Notepad -- once per new message, never on a timer, so a quiet line opens
nothing. It changes nothing on the line: the phone still collects every message when it comes back (the desk
does not mark them seen), and what the desk showed is kept in logs/desk_state.json.

NO POP-UP ANY MORE (A517, 2026-12-02). His words: "I don't want these notes to pop up on my screen anymore
either. The notebook pops up too often." The 10-13 ask above is kept as written; it is superseded, not erased.
Measured that night: the desk had opened Notepad 192 times (logs/watchdog.log), because 401 messages back to
2026-09-21 counted as uncollected while the phone was checking in every ten minutes -- so every new message
opened a window. The desk still WRITES logs/FOR_YOU.txt and still remembers what it has written, so nothing is
lost and nothing changes on the line; it opens Notepad only when asked by hand (--open) or when POPUP is set
True again by him. Why the phone leaves messages uncollected is a separate defect (A517 names it, not fixed here).
A594 (2026-12-24) found it: the phone had shown them, and the PC had dropped their marks. Fixed in covenant_contact.

WHO CALLS IT. The watchdog, every DESK_EVERY rounds, and only as the daemon (its persist flag) -- a suite
that imports the watchdog can never open a window on his screen (the A235 lesson). Tests pass open_fn.

  python covenant_desk.py            # what the desk would show now, without opening anything
  python covenant_desk.py --open     # write and open it now, by hand
  python covenant_desk.py --selftest
"""
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DESK_FILE = os.path.join(HERE, "logs", "FOR_YOU.txt")
DESK_STATE = os.path.join(HERE, "logs", "desk_state.json")
STUCK_S = 1800          # three missed ten-minute check-ins
DESK_EVERY = 10         # watchdog rounds (60 s each)
POPUP = False           # A517, his words 2026-12-02: no pop-up. The file is still written; --open opens it by hand.


def _open_notepad(path):
    # A GUI program: NO_WINDOW (covenant_quiet) hides only CONSOLES, so this window shows, as he asked.
    subprocess.Popen(["notepad.exe", path], close_fds=True)


def stuck(outbox=None, state_path=None, now=None):
    """Messages on the line that the phone has not collected within STUCK_S, oldest first."""
    # pending() hands the phone a trimmed row (no "at", no "kind") and only one answer's worth, so read the line's own
    # rows through the test pending() uses; the first version read pending() and could never find a message old enough.
    # What a summary stands in for (A594) is not stuck: the summary is.
    import covenant_contact as C
    now = time.time() if now is None else now
    return [r for r in C.waiting(C._rows(outbox), C._state(state_path)) if now - float(r.get("at") or now) >= STUCK_S]


def render(rows, now=None):
    now = time.time() if now is None else now
    out = ["FOR YOU -- messages the phone has not collected",
           "Written %s. Your phone has not picked these up, so they are here instead." % time.strftime("%Y-%m-%d %H:%M", time.localtime(now)),
           "They stay on the phone's line too, and the phone gets them when it checks in again.", ""]
    for r in rows:
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(r.get("at") or now)))
        out.append("%s  from %s%s" % (when, r.get("actor", "?"), "  (a question for you)" if r.get("kind") == "question" else ""))
        out.append("  why: %s" % r.get("why", ""))
        out.append("  %s" % r.get("text", ""))
        out.append("")
    return "\n".join(out)


def _desk_state(path):
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def notice(outbox=None, state_path=None, desk_file=None, desk_state=None, open_fn=None, now=None, popup=None):
    """Write stuck messages to the desk file when one is new; open it in Notepad only if `popup` (default POPUP,
    False since A517). Returns {"stuck": n, "new": n, "written": bool, "opened": bool}."""
    desk_file = desk_file or DESK_FILE
    desk_state = desk_state or DESK_STATE
    open_fn = open_fn or _open_notepad
    popup = POPUP if popup is None else bool(popup)
    now = time.time() if now is None else now
    rows = stuck(outbox, state_path, now)
    st = _desk_state(desk_state)
    shown = set(st.get("shown") or [])
    new = [r for r in rows if r.get("id") not in shown]
    res = {"stuck": len(rows), "new": len(new), "written": False, "opened": False}
    if not new:
        return res
    os.makedirs(os.path.dirname(desk_file), exist_ok=True)
    tmp = desk_file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(render(rows, now))
    os.replace(tmp, desk_file)
    # A594: this kept 2,000 ids, so with more stuck than that some always looked new and the file was rewritten every
    # time. What was shown matters only while it is stuck, so exactly those are kept.
    st["shown"] = sorted(r["id"] for r in rows)
    st["last_written"] = now
    if popup:
        st["last_opened"] = now
    tmp = desk_state + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    os.replace(tmp, desk_state)
    res["written"] = True
    if popup:
        open_fn(desk_file)
        res["opened"] = True
    return res


def selftest():
    ok = []

    def check(name, cond):
        ok.append(bool(cond))
        print("%s  %s" % ("ok  " if cond else "FAIL", name))

    d = tempfile.mkdtemp()
    outbox, cstate = os.path.join(d, "outbox.jsonl"), os.path.join(d, "contact_state.json")
    dfile, dstate = os.path.join(d, "FOR_YOU.txt"), os.path.join(d, "desk_state.json")
    import covenant_contact as C
    now = time.time()
    old = C.say("the nightly pass was NOT GREEN", "nightly: not green", actor="nightly", outbox=outbox)
    with open(outbox, encoding="utf-8") as fh:       # age that row past STUCK_S
        rows = [json.loads(l) for l in fh]
    rows[0]["at"] = now - STUCK_S - 60
    with open(outbox, "w", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(r) + "\n" for r in rows))
    fresh = C.say("a fresh message", "test", actor="tester", outbox=outbox)
    # A517: by default (his words 2026-12-02) the desk writes the file and opens NOTHING. Checked on a copy of
    # the line first, so the opt-in path below still starts from a desk that has shown nothing.
    d0 = tempfile.mkdtemp()
    import shutil
    shutil.copy(outbox, os.path.join(d0, "outbox.jsonl"))
    silent = []
    r0 = notice(outbox=os.path.join(d0, "outbox.jsonl"), state_path=os.path.join(d0, "contact_state.json"),
                desk_file=os.path.join(d0, "FOR_YOU.txt"), desk_state=os.path.join(d0, "desk_state.json"),
                open_fn=silent.append, now=now)
    check("D7 by default a stuck message is WRITTEN to the file and nothing is opened (A517)",
          r0 == {"stuck": 1, "new": 1, "written": True, "opened": False} and silent == []
          and "NOT GREEN" in open(os.path.join(d0, "FOR_YOU.txt"), encoding="utf-8").read())
    check("D8 the module's default is no pop-up (A517, his words 2026-12-02)", POPUP is False)
    opened = []
    kw = dict(outbox=outbox, state_path=cstate, desk_file=dfile, desk_state=dstate, open_fn=opened.append, now=now,
              popup=True)
    r = notice(**kw)
    check("D1 (popup=True) a message the phone left for 30+ min is shown and opened once",
          r == {"stuck": 1, "new": 1, "written": True, "opened": True} and opened == [dfile])
    text = open(dfile, encoding="utf-8").read()
    check("D2 the file says who wrote it, why, and the text; the fresh one is not there yet",
          "from nightly" in text and "nightly: not green" in text and "NOT GREEN" in text and "a fresh message" not in text)
    r = notice(**kw)
    check("D3 the same stuck message does not open Notepad again", r["opened"] is False and len(opened) == 1)
    r = notice(**dict(kw, now=now + STUCK_S + 5))
    check("D4 when the fresh one is stuck too, it opens again, with both",
          r == {"stuck": 2, "new": 1, "written": True, "opened": True}
          and len(opened) == 2 and "a fresh message" in open(dfile, encoding="utf-8").read())
    check("D6 the desk does not mark the line seen: the phone is still handed both",
          not (C._state(cstate).get("seen") or {}) and len(C.pending(outbox, cstate)) == 2)
    C.mark_seen([old["id"], fresh["id"]], state_path=cstate)
    r = notice(**dict(kw, now=now + 2 * STUCK_S))
    check("D5 once the phone has collected them, nothing is stuck and nothing opens",
          r == {"stuck": 0, "new": 0, "written": False, "opened": False} and len(opened) == 2)
    print("\nDESK: %d/%d passed" % (sum(ok), len(ok)))
    return 0 if all(ok) else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        raise SystemExit(selftest())
    if "--open" in sys.argv:
        print(notice(popup=True))
    else:
        rows = stuck()
        print("%d stuck message(s); the desk would show:\n" % len(rows))
        print(render(rows))

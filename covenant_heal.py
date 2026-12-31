#!/usr/bin/env python3
"""covenant_heal.py -- one press, and the machine repairs what it can and names
what it cannot. The PC can press it for the phone; the phone can press it for
the PC.

HIS WORDS, 2026-09-21: "I need to be able to have the system fix itself for any
issues that arise" -- "Give me a one click self heal button on the pc and phone
apps that can fix eachother".

WHAT THIS IS, AND WHAT IT IS NOT. It is not a new repair engine. Everything it
runs is `covenant_highway` (A100 onward): its detectors (31 as of 2026-10-29,
including the two ALARM-only takeover guards -- head_commitment_broken and
consent_chain_broken -- which have NO remedy by design) and the remedies
already classed AUTO_REVERSIBLE, each one already bounded, already recorded in
ops/highway.jsonl, already refusing to act while the highway is paused. What
was missing was a HANDLE -- the repairs ran only on the watchdog's own schedule,
so when he saw something wrong there was nothing to press.

"ANY ISSUES" IS NOT A PROMISE ANYONE CAN KEEP, and this module does not make
it. It repairs the conditions that have a remedy, and for everything else it
returns the condition, what was measured, and the reason there is no automatic
fix -- because a repair invented on the spot for a condition nobody has seen is
how a monitor takes a chain down. `summary()` says both halves out loud: fixed,
and still needs a person.

THE TWO DIRECTIONS (his "fix eachother"):
  heal()                  this machine repairs itself.
  heal_peer(host, port)   ask the machine at the other end of the wire to
                          repair ITSELF and report back. The caller never
                          reaches into the peer: it presses the peer's own
                          button, through the peer's own gate, and the peer
                          decides. That is the only shape that is safe in both
                          directions -- the phone cannot be made to run the
                          PC's remedies, nor the PC the phone's.
LICENCE: public domain.
"""
from __future__ import annotations

import importlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

LEDGER = os.path.join(HERE, "ops", "heal.jsonl")
PEER_TIMEOUT_S = 90


def _record(row, path=None):
    p = path or os.environ.get("COVENANT_HEAL_LEDGER") or LEDGER
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(row, t=time.strftime("%Y-%m-%dT%H:%M:%S%z")), ensure_ascii=False) + "\n")
    except OSError:
        pass
    return row


def confirmed_absences(conditions):
    """Names explicitly observed clear. A skipped detector has no new evidence."""
    if not isinstance(conditions, dict):
        return []
    out = []
    for name, row in conditions.items():
        if not isinstance(name, str) or not isinstance(row, dict) or row.get("state") != "ABSENT":
            continue
        measured = row.get("measured")
        if isinstance(measured, dict) and measured.get("applies_here", True) is not True:
            continue
        out.append(name)
    return sorted(out)


def heal(dry_run=False, who="button", ledger_path=None, run=None, sense=None):
    """One press. Returns
    {"ok", "fixed": [...], "still_needs_a_person": [...], "confirmed_absent": [...], "looked_at": n,
     "paused": bool, "summary": str}. Never raises: a button that throws is
    not a button."""
    out = {"ok": False, "fixed": [], "still_needs_a_person": [], "confirmed_absent": [], "looked_at": 0,
           "paused": False, "dry_run": bool(dry_run), "who": str(who)[:40]}
    try:
        import covenant_highway as HW
        # The machine this press runs on (HW.machine_profile): what does not describe it is reported as not
        # applicable, and where the highway does not repair, a press repairs nothing and says so.
        here = HW.machine_profile()
        out["acts_here"] = bool(here["acts_here"])
        if sense is None:
            sense = lambda: HW.sense(machine=here)                # noqa: E731
        if run is None:
            run = lambda **kw: HW.run_once(machine=here, **kw)    # noqa: E731
        conditions = (sense or HW.sense)()
        out["looked_at"] = len(conditions)
        present = {k: v for k, v in conditions.items() if v.get("state") == HW.PRESENT}
        try:
            import covenant_pause as _p
            out["paused"], _why = _p.paused("highway")
        except Exception:                                         # noqa: BLE001
            out["paused"], _why = False, ""
        # A PERSON PRESSED IT, so the hour-long noise cooldown does not apply:
        # cooldown_s=0 is the highway's own word for "a person typed --repair,
        # do not make them wait an hour for a line they have already read".
        # Measured before this was passed: a real press repaired NOTHING and
        # reported six conditions as needing a person, when five of them had a
        # remedy that was merely inside its cooldown. A button that does nothing
        # and blames the person is worse than no button.
        # It does NOT wave away a remedy's own declared budget (the build
        # runner's day stays a day) -- the highway keeps the larger of the two.
        alerts, infos = (run or HW.run_once)(dry_run=dry_run, cooldown_s=0)
        # HEAL-CONFIRMATION-2026-12-21. Keep the initial evidence on a failed read.
        # A later observation can show recovery without attributing it to a remedy.
        try:
            after = (sense or HW.sense)()
            if not isinstance(after, dict):
                raise ValueError("missing follow-up snapshot")
        except Exception as e:                                    # noqa: BLE001
            after = {}
            out["error"] = "%s: %s" % (type(e).__name__, str(e)[:200])
        out["confirmed_absent"] = confirmed_absences(after)
        for name in sorted(present):
            gone = name in out["confirmed_absent"]
            row = after.get(name)
            unconfirmed = not gone and not (isinstance(row, dict) and row.get("state") == HW.PRESENT)
            item = {
                "condition": name,
                "measured": present[name].get("measured"),
                "why_no_fix": "" if gone else ("dry run: nothing was repaired, this is what a real press would face"
                                               if dry_run else (present[name].get("note") or _no_remedy_reason(HW, name))),
            }
            if not gone:
                if unconfirmed:
                    item["unconfirmed"] = True
                    prefix = item["why_no_fix"] + ". " if dry_run else ""
                    item["why_no_fix"] = prefix + "Recovery unconfirmed. Check the condition again before acting."
                # A420 (his words, 2026-11-10: "I often get there's nothing here to fix it on the phone. I want
                # you to have something there that can fix it"). The reason alone stopped where he needed it to
                # go on. Every condition left now carries its card -- the next step, whose it is, the gain and
                # the cost -- and the step rides in why_no_fix, which is the field the phone already shows.
                c = _fix_card(HW, name)
                if c:
                    item["fix"] = c
                    item["why_no_fix"] = (item["why_no_fix"] + "  " + c["line"]).strip()
            (out["fixed"] if gone else out["still_needs_a_person"]).append(item)
        out["ok"] = "error" not in out
        out["lines"] = [str(x)[:300] for x in (list(alerts) + list(infos))][:40]
    except Exception as e:                                        # noqa: BLE001
        out["error"] = "%s: %s" % (type(e).__name__, str(e)[:200])
    # A218 (his words: "Incorporate the antvirus take it over and use it to
    # protect the entire system"): one press also says what the defence is
    # doing, what it found and whether our own files are still ours. Said, not
    # acted on -- a failure to read it never fails the heal.
    try:
        out["defence"] = importlib.import_module("covenant_immune").state()
    except Exception as e:                                        # noqa: BLE001
        out["defence"] = {"ok": False, "says": "the defence could not be read (%s)" % type(e).__name__}
    out["summary"] = summary(out)
    _record(dict(out, kind="heal"), ledger_path)
    return out


def _fix_card(HW, name):
    """The card for a condition the heal left (covenant_fixplan), or None. By name, lazily: a heal never fails
    because the card could not be read, and the launcher's import closure does not grow."""
    try:
        FP = importlib.import_module("covenant_fixplan")
        c = FP.card(HW, name)
        return dict(c, line=FP.line(c), short=FP.short(c))
    except Exception:                                             # noqa: BLE001
        return None


def _told_path(path=None):
    return path or os.environ.get("COVENANT_HEAL_TOLD") or os.path.join(HERE, "ops", "heal_told.json")


def tell_left(out, tell, who="", state_path=None):
    """Put what a heal left for a person on his line, only when that set CHANGED. A336 (2026-10-12), his choice:
    "Tetsu tells you what's left" -- after a heal that leaves red, what still needs him reaches his phone through
    the direct line (A169), instead of waiting to be read. His standing words, 2026-09-27: Tetsu checks and tells
    only when needed. So the same set twice is said once, and a set that clears is said once ("nothing left").

    `tell(text, why)` is the line; there is no default here, so nothing reaches it unless a caller passes one.
    Nothing is said for a dry run, a heal that could not run, or a paused highway (that pause is his). The set is
    remembered only once the line took the message. New reports include confirmed_absent.
    A previously reported name stays pending until a later applicable reading clears it.
    Older callers supplying just the outstanding set keep their original contract.
    Returns the row the line returned, or None."""
    if not tell or not out or out.get("dry_run") or not out.get("ok") or out.get("paused"):
        return None
    left = [x for x in (out.get("still_needs_a_person") or []) if x.get("condition")]
    now = sorted(x["condition"] for x in left)
    path = _told_path(state_path)
    try:
        with open(path, encoding="utf-8") as fh:
            prev = json.load(fh).get("left") or []
    except (OSError, ValueError, AttributeError):
        prev = []
    if "confirmed_absent" in out and isinstance(prev, list):
        cleared = out["confirmed_absent"]
        cleared = cleared if isinstance(cleared, list) else []
        for name in prev:
            if isinstance(name, str) and name and name not in now and name not in cleared:
                left.append({"condition": name, "unconfirmed": True})
                now.append(name)
        now.sort()
    if now == prev:              # the same set again, or nothing left and nothing said before
        return None
    if now:
        bits = []
        for x in left[:6]:
            if x.get("unconfirmed"):
                bits.append("%s -- recovery unconfirmed. Check again before acting." % x["condition"])
                continue
            m = x.get("measured") if isinstance(x.get("measured"), dict) else {}
            reason = str(m.get("why") or x.get("why_no_fix") or "").replace("\n", " ")
            # A420: what was measured, then the step. A reason with no step is what he asked to stop getting.
            step = str((x.get("fix") or {}).get("short") or "")
            if step:
                reason = str(m.get("why") or "").replace("\n", " ")
                bits.append("%s%s. Next: %s" % (x["condition"], (" -- " + reason[:100]) if reason else "", step))
            else:
                bits.append("%s -- %s" % (x["condition"], reason[:140]))
        text = "After the heal (%s), %d still need you: %s" % (who or "a press", len(now), "; ".join(bits))
    else:
        text = "After the heal (%s), nothing is left for you: %s cleared." % (who or "a press", ", ".join(prev))
    try:
        row = tell(text, "heal: what still needs you")
    except Exception:                                             # noqa: BLE001 -- a message is never a reason to fail
        row = None
    if row:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"left": now, "who": str(who)[:40], "t": time.strftime("%Y-%m-%dT%H:%M:%S%z")}, fh)
            os.replace(tmp, path)
        except OSError:
            pass
    return row


def remedies_for(HW, name):
    """The remedy names registered for a condition. HW.REMEDIES is keyed by
    remedy name, each entry carrying the conditions it is 'for'."""
    out = []
    try:
        for rname, r in (HW.REMEDIES or {}).items():
            if name in list((r or {}).get("for") or []):
                out.append(rname)
    except Exception:                                             # noqa: BLE001
        pass
    return sorted(out)


def _no_remedy_reason(HW, name):
    """Why this one is still here -- the honest distinction between 'nothing
    can repair it' and 'a repair ran and did not settle it'."""
    got = remedies_for(HW, name)
    if not got:
        return ("no automatic remedy exists for this one: it is reported for a person, "
                "never repaired by the machine")
    return "the remedy (%s) ran and the condition is still present" % ", ".join(got)


def summary(out):
    """One line a person can read without opening anything."""
    if out.get("error"):
        return "the heal could not run: %s" % out["error"]
    if out.get("paused"):
        return ("looked at %d condition(s); the highway is PAUSED so nothing was repaired -- "
                "resume it with: python covenant_pause.py --resume highway" % out.get("looked_at", 0))
    f, n = len(out.get("fixed", [])), len(out.get("still_needs_a_person", []))
    if not f and not n:
        base = "looked at %d condition(s); nothing was wrong" % out.get("looked_at", 0)
        d0 = out.get("defence") or {}
        return base + (". Defence: " + d0["says"] if d0.get("says") else "")
    bits = []
    if f:
        bits.append("fixed %d (%s)" % (f, ", ".join(x["condition"] for x in out["fixed"][:4])))
    if n:
        bits.append("%d still needs a person (%s)" % (n, ", ".join(x["condition"] for x in out["still_needs_a_person"][:4])))
    line = "looked at %d condition(s); %s" % (out.get("looked_at", 0), "; ".join(bits))
    d = out.get("defence") or {}
    if d.get("says"):
        line += ". Defence: " + d["says"]
    return line


def heal_peer(host, port, dry_run=False, timeout=PEER_TIMEOUT_S, ledger_path=None, post=None):
    """Press the OTHER machine's button. It repairs itself and reports; nothing
    here reaches into it. Returns its answer, or an error row that says why."""
    row = {"kind": "heal_peer", "host": str(host)[:60], "port": int(port), "dry_run": bool(dry_run)}
    try:
        if post is None:
            post = _post_signed
        code, body = post(host, port, "/m/heal", {"dry_run": bool(dry_run)}, timeout)
        row["code"] = code
        try:
            row["answer"] = json.loads(body) if isinstance(body, (str, bytes)) else body
        except ValueError:
            row["answer"] = {"raw": str(body)[:400]}
        row["ok"] = code == 200 and bool((row.get("answer") or {}).get("ok"))
        row["summary"] = (row.get("answer") or {}).get("summary") or ("the peer answered %s" % code)
    except Exception as e:                                        # noqa: BLE001
        row["ok"] = False
        row["summary"] = "the peer could not be reached: %s: %s" % (type(e).__name__, str(e)[:160])
    _record(row, ledger_path)
    return row


def _post_signed(host, port, path, payload, timeout):
    """The operator-request signature the mesh already uses, so the peer's own
    gate admits this exactly as it admits the check-in."""
    import covenant_daily_plan as DP
    body = json.dumps(payload).encode("utf-8")
    headers = DP.sign_request(body) if hasattr(DP, "sign_request") else {}
    import urllib.request
    req = urllib.request.Request("http://%s:%d%s" % (host, int(port), path), data=body,
                                 headers=dict(headers, **{"Content-Type": "application/json"}))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return getattr(r, "status", 200), r.read().decode("utf-8", "replace")


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="one press: repair what can be repaired, name what cannot")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--peer", metavar="HOST:PORT", help="press the other machine's button instead")
    a = ap.parse_args(argv)
    if a.peer:
        h, _, p = a.peer.partition(":")
        out = heal_peer(h, int(p or 5000), dry_run=a.dry_run)
    else:
        out = heal(dry_run=a.dry_run, who="cli")
    print(out.get("summary", ""))
    for x in out.get("fixed", []):
        print("  fixed            %s" % x["condition"])
    for x in out.get("still_needs_a_person", []):
        print("  needs a person   %-26s %s" % (x["condition"], str(x.get("why_no_fix"))[:90]))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())

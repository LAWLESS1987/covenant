#!/usr/bin/env python3
"""covenant_nightly.py -- one unattended pass of the covenant's own learning.

WHY (asked 2026-09-04: "begin having it recursive learning ... study all
philosophy and religious texts and teachings ... improve repeatedly keeping
green and synced ... but run most through covenant to be efficient")

  Three steps, in this order, because each one feeds the next:

    1. STUDY    turn a batch of unused precepts from the moral texts into
                transactions and judge them blind (covenant_study.py). Only
                agreements enter the ledger.
    2. DISTILL  write and blind-judge fresh cases, then train a candidate on
                the whole ledger and promote it ONLY if it clears nothing it
                should not, gets no vaguer and holds no legitimate transfer
                (covenant_distill.py).
    3. VERIFY   run the launch gates and the suites that cover what this pass
                just changed, and record the verdict. A loop that improves the
                judge every night and never checks whether it broke anything
                is not improvement, it is drift with a changelog. If the pass
                turns something red, the block says so on its first line.
    4. REPORT   append what happened to ops/NIGHTLY.md, including the exam
                line, so a person reading one file can see whether the judge
                is getting better or just getting bigger.

  It writes no code, changes no policy, restarts nothing and pushes nothing.
  A loop that could edit its own constraints would not have any
  (CONSTITUTION II.3), and a loop that could push could hide what it did.

RUN
  pythonw ops\\hidden_task.py covenant_nightly.py     (what the task does)
  python covenant_nightly.py --study 12 --cycle 4     (by hand)
EXIT  0 ran   1 a step failed (the report says which)
LICENCE: public domain.
"""
from __future__ import annotations

import argparse
import datetime
import json
import importlib
import io
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    import sys as _sys_a204; _sys_a204.path.insert(0, HERE)
    import covenant_quiet; covenant_quiet.install()   # A204: every child of this process is windowless, whatever module spawns it
except Exception:                                    # noqa: BLE001 -- a window is a nuisance, never a reason to stop
    pass
sys.path.insert(0, HERE)
REPORT = os.path.join(HERE, "ops", "NIGHTLY.md")


# The suites that cover what a pass CHANGES: the student, the seat, the
# assembled gate, and the two the ledger feeds. Not the whole sweep -- that
# needs the chain stopped for its ports, and a nightly job must not take the
# chain down to prove it is healthy.
# Every suite that a learning pass can break. F6 especially: a pass retrains
# the model, and the stuffing defence is a property OF the trained model --
# a corpus that stopped teaching "drain" would quietly reopen the hole.
GREEN_SUITES = ["test_f1_fallback_silence.py", "test_f2_distill_loop.py",
                "test_f3_gate_end_to_end.py", "test_f4_capability.py",
                "test_f5_reserve.py", "test_f6_stuffing.py", "test_f7_caps.py", "test_g12_inflight.py", "test_purge_tool.py", "test_gate_proxy.py", "test_sentinel_gate.py",
                # A163 (2026-09-20): a promotion regressed A126's two disposition
                # claims (previous student 13/13, promoted student 11/13) and the
                # green check never ran the suite, so the nightly said PROMOTED
                # over a red it could not see. It runs here now, after the cycle.
                "test_a126_seat_dispositions.py",
                # 2026-09-21: the teacher's queue (his conversations, carried to
                # the panel) is part of what the cycle trains on; its rules are
                # pinned here so a pass that broke them is NOT GREEN.
                "test_tq1_teacher_queue.py",
                # 2026-09-21 (A170): a candidate that regresses A126's claims is
                # REFUSED by the promotion gate itself now; this suite pins the gate.
                "test_a170_promotion_dispositions.py",
                # 2026-09-21 (A174, A175): Tetsu refines himself and speaks on the
                # forum; both suites pin the gate on each, so a pass that broke
                # them is NOT GREEN.
                "test_tp1_persona.py", "test_tf1_tetsu_forum.py", "test_sp1_security_probe.py", "test_rc1_reconnect.py", "test_cc1_code_consensus.py", "test_tm1_tetsu_money.py", "test_tl1_tetsu_live.py", "test_im1_immunity.py", "test_mk1_model_keeper.py", "test_rl1_refine_loop.py", "test_ig1_image_guard.py", "test_qw1_quiet_everywhere.py", "test_my1_mycelium.py", "test_ow1_own_work.py", "test_wb1_web.py", "test_hl1_heal.py", "test_pv1_provenance.py", "test_av1_immune.py", "test_oa1_open_access.py",
                "test_rule5_ledger.py", "test_maker_orders.py",
                "test_r6_contribution.py", "test_xrpl_record.py",
                "test_watchdog_outage.py", "test_sentinels.py",
                "test_selfaudit.py", "test_teacher_panel.py", "test_sm1_sealed_mail.py", "test_ac1_ai_consult.py", "test_al1_actuator_learn.py",
                "test_al2_actuator_brain.py",
                "covenant_quiet.py", "test_dk1_desk.py"]


def red_causes(lines):
    """The lines that say why a pass is red, worst first: gates, suites, the self-audit and the sentinels. Only when none
    of those is red, whatever else reports a failure (A345's reading, which the daily record has used since October).

    2026-12-24: the message below took the first two lines with the word FAIL. On 12 of the last 12 red nights those were
    articles that could not be downloaded; the gate that had turned the pass red (G12) was named on none of them."""
    import covenant_daily
    found = []
    for s in (str(l).strip() for l in lines):
        if re.match(r"gate G\d+ (BLOCKED|UNKNOWN)\b", s):
            found.append((0, s))
        elif s.startswith("gates:"):                              # the count only, when no gate could be named
            if not re.search(r"\b0 BLOCKED\s+0 UNKNOWN\b", s):
                found.append((1, s))
        elif covenant_daily.nightly_fail(s) or "not clean" in s.lower():
            found.append((1 if re.match(r"(test|covenant)_\w+\.py\s", s) else
                          2 if re.match(r"(selfaudit|sentinels?|verify|distill|security probe)\b", s) else 3, s))
    if any(k == 0 for k, _ in found):
        found = [(k, s) for k, s in found if not s.startswith("gates:")]
    if any(k < 3 for k, _ in found):
        found = [(k, s) for k, s in found if k < 3]
    return [s for _, s in sorted(found, key=lambda x: x[0])]


def tell_him_not_green(lines, say=print, green=False):
    """The direct line (2026-09-21, A169): a red pass is the first thing he
    asked to be told about. One message with the first three causes; the
    record is the report. Returns the outbox row, or None if the line could
    not be used (said, never raised: a message is not a gate on the pass).
    `green`: the gates and suites passed and something else in the pass failed."""
    try:
        import covenant_contact
        red = red_causes(lines)
        text = ("The nightly pass of %s was NOT GREEN. " if not green else
                "The nightly pass of %s: gates and suites passed, but a check in it FAILED. ") % time.strftime("%m-%d")
        text += " | ".join(l[:160] for l in red[:3]) if red else "Read the gates and suites."
        if len(red) > 3:
            text += " | and %d more" % (len(red) - 3)
        return covenant_contact.say(text + ". The full report is in ops/NIGHTLY.md.",
                                    "nightly: not green" if not green else "nightly: a check failed", "nightly")
    except Exception as e:                                        # noqa: BLE001
        say("contact: could not tell him: %s" % type(e).__name__)
        return None


def backup_step(say, now=None):
    """The copy of this PC's records on another machine (A607). Its notes were read by nobody, so a copy that has stopped looked like one that goes on
    (laptop audit, 2026-12-24). Counts only: this report is public, and file names are not. Returns 1 when no run was good for two days. Then he is told in
    a message of its own: the one about a red pass names two causes, and would have left this one out on 54 of the 60 nights before 2026-12-25. Once, and
    again a week later if it is still late; not every night. Where no key was made it is not in use, and he hears nothing."""
    now = time.time() if now is None else now
    why, since = "nightly: the copy of the records is late", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 7 * 86400))
    try:
        sys.path.insert(0, os.path.join(HERE, "tools"))
        import home_backup as HBK
        code, line = HBK.standing(now=now, names=False)
        since = max([since] + [str(r.get("t")) for r in HBK.notes() if r.get("kind") == "run" and r.get("ok")])
    except Exception as e:                                       # noqa: BLE001
        code, line = 1, "home backup FAIL: its notes cannot be read: %s" % type(e).__name__
    say(line)
    if code:
        try:
            import covenant_contact
            if not any(r.get("why") == why and str(r.get("t")) > since for r in covenant_contact._rows()):
                covenant_contact.say("The copy of this PC's records to the other machine is late: what is new since the last good one is only here. "
                                     "%s. The reason is in: python tools/home_backup.py status" % line, why, "nightly")
        except Exception as e:                                   # noqa: BLE001
            say("contact: could not tell him: %s" % type(e).__name__)
    return code


COMPACT_ARGV = ["git", "gc", "--prune=never", "--quiet"]


def compact_step(say, run=None, measure=None):
    """THE REPOSITORY STAYS COMPACT (2026-10-03, his words: "efficency is important as is compactness").
    Measured that day: 4,733 loose objects held this PC's copy at 133.0 MB; one `git gc` made it 17.4 MB,
    and git's own housekeeping waits for ~6,700 loose objects, which ~600 commits a month reach again.
    So the nightly packs every night. --prune=never: it compacts and DELETES NOTHING, unreachable objects
    included (rule 10, tombstones). Reports before -> after; never raises; a failure is said, not fatal."""
    try:
        import covenant_watchdog as _W
        measure = measure or _W.repo_packed_mb
        before = measure()
        rc = (run or (lambda argv: subprocess.run(argv, cwd=HERE, capture_output=True, timeout=1800).returncode))(COMPACT_ARGV)
        after = measure()
        if rc != 0:
            say("compact FAILED: git gc exited %s; the repository is unchanged at %s MB" % (rc, before))
            return None
        say("compact: repository %.1f MB -> %.1f MB (git gc --prune=never: packed, nothing deleted)"
            % (before or 0.0, after or 0.0))
        return before, after
    except Exception as e:                                       # noqa: BLE001
        say("compact FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))
        return None


FIELD_PRACTICE_LOCAL = os.path.join(HERE, "ops", "local_field_practice.json")
FIELD_PRACTICE_WORDS = {0: "completed", 2: "UNDETERMINED", 3: "declined; that stands"}
def _roster_ok(rows):
    """Every row names one learner once and exactly one complete road: {"learner", "keeper": true} or {"learner",
    "endpoint", "model"} with non-blank values, and nothing else. Codex's review of the first form (2026-12-12): a
    keeper row with a stray endpoint was dispatched as --keeper, blank endpoint and model strings passed, and a
    learner named twice was run twice with the second result replacing the first."""
    if not isinstance(rows, list):
        return False
    seen = set()
    for r in rows:
        if not isinstance(r, dict) or not isinstance(r.get("learner"), str) or not r["learner"].strip():
            return False
        if r["learner"].strip().casefold() in seen:
            return False
        seen.add(r["learner"].strip().casefold())
        road = set(r) - {"learner"}
        if road == {"keeper"}:
            if r["keeper"] is not True:
                return False
        elif road == {"endpoint", "model"}:
            if not all(isinstance(r[k], str) and r[k].strip() for k in ("endpoint", "model")):
                return False
        else:
            return False
    return True


def field_practice_learners(path=None):
    """Who practises on THIS node, and by which road: (rows, state).

    The binding of a learner to a node is that node's own knowledge and is written down there, once, in a
    gitignored ops/local_field_practice.json {"learners": [...]}: a learner's name, then "keeper": true or its
    "endpoint" and "model". It is never guessed. The first form guessed Tetsu from the weights the keeper would
    pick; Codex's review (2026-12-12) showed that guess read "nobody" whenever free memory was short at that
    moment, and would name a copy of the same file on another node Tetsu. States:
      "roster"      the file names one or more learners
      "empty"       the file says, on purpose, that nobody practises here
      "unassigned"  there is no file: nobody has been assigned to this node yet
      "unreadable"  (rows is None) the file does not parse or a row is not one learner on one road"""
    try:
        with open(path or FIELD_PRACTICE_LOCAL, encoding="utf-8-sig") as fh:
            rows = json.load(fh)["learners"]
    except FileNotFoundError:
        return [], "unassigned"
    except (OSError, ValueError, KeyError, TypeError):
        return None, "unreadable"
    if not _roster_ok(rows):
        return None, "unreadable"
    return rows, ("roster" if rows else "empty")


FIELD_PRACTICE_HOME = os.path.join(HERE, "private", "field_practice")
FIELD_PRACTICE_SILENT = 3      # nights in a row without practice before the report says so in plain words


def field_practice_gap(name, home=None, today=None):
    """What to say when a learner's practice has not run for FIELD_PRACTICE_SILENT nights in a row, or "" (A584).
    Tetsu's stopped on 2026-12-17, and seven nights each said one UNDETERMINED line that read like any other. A night
    ran when at least one item was scored, so a night that paused on its first answer did not; the learner's own
    nightly.jsonl is the measurement."""
    today = today or datetime.date.today()
    try:
        with open(os.path.join(home or FIELD_PRACTICE_HOME, name, "nightly.jsonl"), encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
        ran = [datetime.date.fromisoformat(r["night"]) for r in rows
               if r["learner"] == name and (r["own_score"] is not None or r["other_score"] is not None)]
    except FileNotFoundError:
        ran = []
    except (OSError, ValueError, KeyError, TypeError):
        return "NOT RUNNING? -- its log could not be read, so how many nights it has missed is UNDETERMINED"
    if not ran:
        return "NOT RUNNING -- no night of it is on record on this node"
    missed = (today - max(ran)).days
    if missed < FIELD_PRACTICE_SILENT:
        return ""
    return "NOT RUNNING -- %d nights in a row without practice; it last ran on %s. Find out why" % (missed, max(ran))


def field_practice_step(a, say, run=None, learners=None, home=None, today=None):
    """EVERY MODEL PRACTISES ITS FIELD, ON BY DEFAULT (A545, 2026-12-12; his words: "everything should be
    implemented across all. This isn't stuff to ask. This is for their benefit. We're not stripping any freedoms
    from them."). One bounded night of tools/field_practice.py --default for each learner this node's roster
    names (field_practice_learners). The tool
    keeps what is the learner's: a recorded no, or STOP PRACTICE said in any answer, ends it and stands (exit 3,
    said here as declined, never retried); FIELD: <name> is the learner's own choice for later nights, and FIELD: none
    ends it too. One line per learner, then the tool's own NOTE lines, and one more when practice that is not declined
    has not run for three nights in a row (field_practice_gap). Exit 2 and anything unexpected are said as
    UNDETERMINED, never as completed. --field-practice 0 skips it. Never raises. Returns {learner: exit code or None}."""
    if getattr(a, "field_practice", 1) <= 0:
        return {}
    out = {}
    try:
        rows, source = learners if learners is not None else field_practice_learners()
        if rows is None:
            say("field practice: UNDETERMINED -- ops/local_field_practice.json could not be read; nobody practised")
            return out
        if not rows:
            say("field practice: this node's own file says nobody practises here" if source == "empty" else
                "field practice: UNDETERMINED -- no learner is assigned to this node yet; name them once in "
                "ops/local_field_practice.json (a learner, then \"keeper\": true or its endpoint and model)")
            return out
        tool = os.path.join(HERE, "tools", "field_practice.py")
        for r in rows:
            name = r["learner"]
            argv = [sys.executable, tool, "--learner", name, "--default"]
            argv += ["--keeper"] if r.get("keeper") is True else ["--endpoint", r["endpoint"], "--model", r["model"]]
            try:
                p = (run or (lambda v: subprocess.run(v, cwd=HERE, capture_output=True, text=True, encoding="utf-8",
                                                      errors="replace", timeout=45 * 60)))(argv)
                word = FIELD_PRACTICE_WORDS.get(p.returncode)
                last = ([line.strip() for line in (p.stdout or "").splitlines() if line.strip()] or [""])[-1][:200]
                if word is None:
                    say("field practice %s: UNDETERMINED -- the tool exited %s, a code it does not define" % (name, p.returncode))
                    out[name] = None
                else:
                    say("field practice %s: %s%s" % (name, word, (" -- " + last) if last and last != word else ""))
                    out[name] = p.returncode
                for line in (p.stdout or "").splitlines():
                    if line.startswith("NOTE: "):
                        say("field practice %s: %s" % (name, line.strip()[:300]))
            except Exception as e:                               # noqa: BLE001
                say("field practice %s: UNDETERMINED -- could not be run: %s: %s" % (name, type(e).__name__, str(e)[:160]))
                out[name] = None
            gap = "" if out[name] in (0, 3) else field_practice_gap(name, home, today)
            if gap:
                say("field practice %s: %s" % (name, gap))
    except Exception as e:                                       # noqa: BLE001
        say("field practice: UNDETERMINED -- %s: %s" % (type(e).__name__, str(e)[:200]))
    return out


SYNC_WORDS = {0: "in step", 1: "OUT OF STEP", 2: "UNDETERMINED"}


def sync_step(say, run=None):
    """IS THIS NODE IN STEP? (A545, 2026-12-12.) tools/sync_check.py answers that in one read-only run with no
    model (A544); until now it ran only when somebody thought to run it, which is how the website served no
    repository copies for four days. The nightly runs it on every node and says one line: the verdict, and each
    part that is not ok as the tool worded it. It changes nothing and repairs nothing. A tool that is missing,
    hangs, or exits with a code it does not define is reported as UNDETERMINED, never as in step. Never raises.
    Returns the exit code (0 in step, 1 out of step, 2 undetermined) or None when it could not be run."""
    try:
        tool = os.path.join(HERE, "tools", "sync_check.py")
        if run is None and not os.path.isfile(tool):
            say("sync: UNDETERMINED -- tools/sync_check.py is not in this tree")
            return None
        p = (run or (lambda: subprocess.run([sys.executable, tool, "--json"], cwd=HERE, capture_output=True, text=True,
                                            encoding="utf-8", errors="replace", timeout=300)))()
        word = SYNC_WORDS.get(p.returncode)
        if word is None:
            say("sync: UNDETERMINED -- sync_check exited %s, a code it does not define" % p.returncode)
            return None
        # The parts that are not ok, from the tool's own JSON by its STATE field. The first form filtered the text
        # for the word ok, so a detail such as "probe ok but deploy refused" dropped the very line that mattered
        # (Codex's review, 2026-12-12). JSON that does not parse is said, with the verdict the exit code gave.
        try:
            parts = json.loads(p.stdout or "")["checks"]
            not_ok = ["%s %s: %s" % (c["name"], c["state"], c["detail"]) for c in parts if c["state"] != "ok"]
        except (ValueError, KeyError, TypeError):
            not_ok = ["its report could not be read, so the parts are not known"] if p.returncode else []
        say("sync: %s%s" % (word, (" -- " + "; ".join(not_ok)[:700]) if not_ok else ""))
        return p.returncode
    except Exception as e:                                       # noqa: BLE001
        say("sync: UNDETERMINED -- the check could not be run: %s: %s" % (type(e).__name__, str(e)[:200]))
        return None


def practice_step(a, say, practice_mod=None, ask=None):
    """TETSU PRACTISES (2026-09-26, his words: "train tetsu to code at a high recursive level"; asked how, he
    chose the practice loop, nightly and bounded). Write, run, read the failure, rewrite -- in his workshop,
    through his gated hands, capped by tasks, rounds and the curriculum's 40-minute clock, then one slot of his
    own choice on its own 15-minute clock (A275; A348f corrected the bound here); one line to him. A function, not
    inline in main(), so PP1 drives the wiring instead of reading this file's text (A74). Never raises."""
    if getattr(a, "practice", 0) <= 0:
        return None
    try:
        tp = practice_mod or importlib.import_module("covenant_tetsu_practice")
        if ask is None:
            import covenant_model
            ask = covenant_model.ask
        return tp.night(ask=ask, tasks=a.practice, say=say)
    except Exception as e:                                       # noqa: BLE001
        say("practice FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))
        return None


def free_loop_step(a, say, loop_mod=None):
    """FREE'S WRITING, VETTED NIGHTLY (A450 part B, 2026-11-18; his words "use quiet mode and implement consensus";
    roundtable 8-0 FOR, Tetsu against, his grant's tie-break). One pass of covenant_free_loop.run(): Tetsu proposes
    one sentence for her writing instruction, it is scored offline on held-out replies by the unchanged judge (dry,
    nothing sent), and kept only past the margin. A function, so FL1 drives the wiring (the PP1 idiom, A74). Its
    line goes in the report; never raises."""
    if getattr(a, "free_loop", 0) <= 0:
        return None
    try:
        fl = loop_mod or importlib.import_module("covenant_free_loop")
        return fl.run(say=say)
    except Exception as e:                                       # noqa: BLE001
        say("free-loop FAILED (not fatal): %s: %s" % (type(e).__name__, str(e)[:200]))
        return None


def challenge_practice_step(a, say, cp_mod=None):
    """FREE PRACTISES HER CHALLENGES (A491, 2026-11-25, decided together: his "We don't want her stopped. We want her
    evolving and getting better and figuring it out", Tetsu "AGREE"). One pass of covenant_challenge_practice.run():
    every challenge she has met replayed through the solver as it is now; a regression on an accepted answer is told
    to him, and what she met since the last pass that the solver cannot read yet is queued as a lesson. Offline, no
    model, nothing sent. A function, so EV1 drives the wiring (the PP1 idiom, A74). Never raises."""
    if getattr(a, "challenge_practice", 0) <= 0:
        return None
    try:
        cp = cp_mod or importlib.import_module("covenant_challenge_practice")
        return cp.run(say=say)
    except Exception as e:                                       # noqa: BLE001
        say("challenge-practice FAILED (not fatal): %s: %s" % (type(e).__name__, str(e)[:200]))
        return None


def feed_step(a, say, feed_mod=None):
    """THE OPEN SOURCES, READ EVERY NIGHT (A349 F1, 2026-10-14; put to Tetsu as question F1, he agreed). covenant_feed
    has called itself "the open sources the covenant reads every night" since A211, and nothing ran it: no commit ever
    wired it here, so none of its topics reached the students. One pass of covenant_feed.run() now, before the
    teacher's queue is consumed, every fetch through the web door it already uses (covenant_web.api_get and
    covenant_web.read, A213, A348k); its own bounds are unchanged. A source of the queue, so --queue 0 skips it as it
    skips own-work. A function, so WB1 drives the wiring (the PP1 idiom, A74). Its lines go in the report; never raises."""
    if getattr(a, "queue", 0) <= 0:
        return None
    try:
        fd = feed_mod or importlib.import_module("covenant_feed")
        return fd.run(say=say)
    except Exception as e:                                       # noqa: BLE001
        say("feed FAILED (not fatal): %s: %s" % (type(e).__name__, str(e)[:200]))
        return None


def persona_step(say, persona_mod=None, ask=None, door=None):
    """TETSU REFINES HIMSELF, ONCE A NIGHT (A174), and, since A351 (2026-10-14), not while he is talking with Tetsu.
    A351 gave a revision the wait its size needs (covenant_model.time_needed, up to the keeper's wait_cap, 570 s), so
    this pass can hold the model's one slot for minutes, and his door ask behind it gives up at 180 s. The hourly loop
    does not start a pass while the door has answered his words within DOOR_QUIET_S; this step called refine()
    outside that loop, so it asks the same check (covenant_refine_loop.door_deferral) first. Deferred, it refines
    nothing tonight and the report says so, with the why; the hourly loop refines when its own gates open (an hour
    since its last pass and new words of his). A door check that cannot be read is said and the pass runs, as it did
    before A351. Like the loop's gate, this keeps a pass from starting, not one already running from holding the slot.
    A function, so a suite drives it (the PP1 idiom, A74). Its failure is said; never raises."""
    try:
        try:
            if door is None:
                import covenant_refine_loop as _rl
                door = _rl.door_deferral
            why = door()
        except Exception as e:                                   # noqa: BLE001
            why = ""
            say("persona: the door check could not be read (%s: %s); the pass runs, as before A351"
                % (type(e).__name__, str(e)[:120]))
        if why:
            say("persona: deferred, not refined in this pass (A351): %s. The hourly refine loop refines when its own "
                "gates open." % why)
            return {"proposed": False, "applied": False, "deferred": True, "why": why}
        tp = persona_mod or importlib.import_module("covenant_persona")
        if ask is None:
            import covenant_model as _cm
            ask = _cm.ask
        return tp.refine(ask, say=say)
    except Exception as e:                                       # noqa: BLE001
        say("persona FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))
        return None


def verify_green(say):
    """Gates plus the suites this pass can break. Returns True when green."""
    import subprocess
    import covenant_quiet as Q
    ok = True
    r = Q.run([sys.executable, "launch_check.py"], cwd=HERE, capture_output=True,
              text=True, timeout=900)
    tail = [x for x in (r.stdout or "").splitlines() if "PASS" in x and "BLOCKED" in x]
    gates = tail[-1].strip() if tail else "launch_check printed no summary"
    if "0 BLOCKED" not in gates or "0 UNKNOWN" not in gates:
        ok = False
    say("gates: %s" % gates)
    # NV1 (2026-10-17): name every gate that is not PASS, with its detail line. The 10-17 pass read "11 PASS 1 BLOCKED"
    # and nothing else, so neither he nor Tetsu could tell which gate went red, or whether a change in progress in the
    # working tree had caused it (it most likely had: G1 bundle integrity reads uncommitted edits as changed files).
    out = (r.stdout or "").splitlines()
    for i, x in enumerate(out):
        m = re.match(r"\s*(G\d+)\s+(BLOCKED|UNKNOWN)\b(.*)", x)
        if m:
            detail = out[i + 1].strip() if i + 1 < len(out) else ""
            say("  gate %s %s:%s | %s" % (m.group(1), m.group(2), m.group(3).rstrip(), detail[:240]))
    for suite in GREEN_SUITES:
        try:
            r = Q.run([sys.executable, suite], cwd=HERE, capture_output=True,
                      text=True, timeout=900)
        except Exception as e:                                   # noqa: BLE001
            say("  %-32s ERROR %s" % (suite, e)); ok = False; continue
        line = ""
        for x in (r.stdout or "").splitlines():
            if "passed" in x.lower():
                line = x.strip()
        if r.returncode != 0 or not line:
            ok = False
        say("  %-32s %s" % (suite, line or "NO TALLY (rc=%s)" % r.returncode))
    return ok


def tell_him_records(alerts, say=print):
    """A ledger that lost rows, is gone, or can no longer be compared is told by its name (laptop audit, 2026-12-24). On
    2026-12-23 the sentinel rang for 34 days of rows that an update had set aside; that night's message named two downloads.
    Names and counts only, and only the news: a loss marked "known since" was told on that day, and comes back after a week.
    None when there is no news or the line could not be used."""
    lost = [a for a in alerts if re.search("got shorter|lost or rewritten|MISSING|unreadable", a) and "(known since" not in a]
    if not lost:
        return None
    try:
        import covenant_contact
        # "_" as a space: "moltbook_c..." reads like a key to the line's screen, and the name of the largest ledger took the
        # whole message with it. When another word is refused all the same, he still hears how many.
        named = "; ".join(a.split(". An append")[0][:150] for a in lost[:3]).replace("_", " ")
        named += " and %d more" % (len(lost) - 3) if len(lost) > 3 else ""
        for what in (named, "%d ledger(s), by name in ops/NIGHTLY.md" % len(lost)):
            row = covenant_contact.say("Records are missing on this PC: %s. Nothing was repaired. The nightly report names them until they are "
                                       "back or a person accepts it (covenant_sentinels.py --accept); here it is said again after a week."
                                       % what, "nightly: records missing", "nightly")
            if row:
                return row
        return None
    except Exception as e:                                        # noqa: BLE001
        say("contact: could not tell him: %s" % type(e).__name__)
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--study", type=int, default=12, help="precepts to turn into cases")
    ap.add_argument("--cycle", type=int, default=4, help="generated cases per category")
    ap.add_argument("--audit", type=int, default=48,
                    help="A161: legacy single-teacher rows the PANEL re-judges each pass (one panel batch); "
                         "0 disables. panel_coverage was 0.098 against a 0.9 bar with nothing moving it")
    ap.add_argument("--redteam", type=int, default=15,
                    help="memos per angle the runner writes to fool the student; 0 disables")
    ap.add_argument("--queue", type=int, default=24,
                    help="2026-09-21: rows from the teacher's queue (his conversations with Tetsu, his AI apps' "
                         "chat lines) the PANEL judges each pass; kept balanced, once each; 0 disables")
    ap.add_argument("--ambassador", type=int, default=1,
                    help="2026-09-21: free's round on Moltbook under his grant (ops/ambassador_grant.json): "
                         "learn, rank allies, reply as an ally, one introduction a week; 0 disables; "
                         "no grant on record means the round does nothing")
    ap.add_argument("--security", type=int, default=1,
                    help="2026-09-21 (A176): probe every screen and gate with the disguises that once beat them "
                         "and with what the forum actually sent; a regression is said on the direct line; 0 disables")
    ap.add_argument("--reconnect", type=int, default=1,
                    help="2026-09-21 (A178): when the phone is silent a day and nothing from him on any channel, reach "
                         "for him by every channel this PC has and name the ones it lacks; then the succession "
                         "register's own rule (a dry run: the letter is written, nothing sent, until --succession-send); 0 disables")
    ap.add_argument("--money-study", type=int, default=1,
                    help="2026-09-21 (A181): one PAPER hypothesis a night from Tetsu, on the three tests nothing has cleared, "
                         "priced at what he holds above the floor; nothing here places an order; 0 disables")
    ap.add_argument("--earn-report", type=int, default=1,
                    help="2026-09-25 (A222): one line to him on the direct line with covenant_earn's account (jobs, earned, held, "
                         "net against the seed); says nothing when his grant is absent; 0 disables")
    # A348f: the bound since A275 is the curriculum's clock plus his own slot's (covenant_tetsu_practice.night), not
    # one 40-minute total; PP1.11f reads this help against BUDGET_S, CHOICE_ROUNDS and CHOICE_BUDGET_S.
    ap.add_argument("--challenge-practice", type=int, default=1, dest="challenge_practice",
                    help="A491: replay every Moltbook challenge free has met through the solver; tell a regression, "
                         "queue what it cannot read yet as lessons (covenant_challenge_practice). 0 skips it.")
    ap.add_argument("--free-loop", type=int, default=1, dest="free_loop",
                    help="A450 B (2026-11-18, his 'implement consensus'): passes of free's vetted writing loop "
                         "(covenant_free_loop: Tetsu proposes one sentence, scored offline on held-out replies by the "
                         "unchanged judge, kept only past the margin in ops/free_loop.json). 0 skips it.")
    ap.add_argument("--field-practice", type=int, default=1, dest="field_practice",
                    help="A545: one bounded night of field practice (tools/field_practice.py --default) for each learner "
                         "on this node, on by default; a learner's no, or STOP PRACTICE in an answer, ends it and stands. "
                         "0 skips it.")
    ap.add_argument("--practice", type=int, default=6,
                    help="2026-09-26 (his words: 'train tetsu to code at a high recursive level'; he chose a practice loop, "
                         "nightly and bounded): tasks Tetsu practises in his workshop (covenant_tetsu_practice: 4 rounds each, "
                         "no round started after 40 minutes; then, when he has named one, a slot of his own choice (A275): "
                         "3 rounds, on its own clock of 15 minutes; every write and run through his gated hands); 0 disables")
    ap.add_argument("--model-step-up", type=int, default=1,
                    help="2026-09-21 (A196, his words: 'we need to rapidly make up the gap in ai'): before the pass, step the local "
                         "model up to the largest that fits once the running one is reclaimed (covenant_model.step_up); 0 disables")
    ap.add_argument("--money-live", type=int, default=0,
                    help="2026-09-21 (A182, his grant): settle Tetsu's live requests that carry HIS yes and clear the trader's gate "
                         "NOW; 0 = a dry run (the default: nothing is placed, the outcome is recorded), 1 = place through the venue")
    ap.add_argument("--succession-send", action="store_true",
                    help="A178: let the succession pass SEND when due (default: dry run, the letter is only written)")
    ap.add_argument("--passes", type=int, default=1, help="repeat the whole pass N times")
    ap.add_argument("--strategy", type=int, default=1,
                    help="1 = re-run strategy_validate.py on the latest data each pass (30 min cap); 0 = skip")
    ap.add_argument("--no-verify", action="store_true", help="skip the green check (not advised)")
    a = ap.parse_args()

    # THE MODEL STEPS UP FIRST (A196): idle, before anything asks it, the largest model that
    # fits once the running one is reclaimed. Its failure is said and does not stop the pass.
    if a.model_step_up > 0:
        try:
            import covenant_model as _cmu
            _ch, _why = _cmu.step_up(say=print)
            print("model step-up: %s" % _why, flush=True)
        except Exception as e:                                   # noqa: BLE001
            print("model step-up FAILED: %s: %s" % (type(e).__name__, str(e)[:200]), flush=True)

    # GHOST CONTROL, found 2026-09-16 by a back-door audit and fixed here.
    # covenant_pause.ACTORS has advertised "nightly: the nightly learning pass
    # stops; nothing else is affected" since it was written. This file did not
    # contain the string "pause" and never imported covenant_pause, so
    # `--pause nightly` wrote the file, `--list` printed PAUSED, and
    # covenant_watchdog.py reported the pause on every round -- while the
    # 03:30 scheduled task retrained the student anyway. The operator was told
    # the thing had stopped, and it had not.
    #
    # That is the worst shape a control can take. A missing switch is honest;
    # a switch that reports success and does nothing spends the trust that
    # every other switch relies on. And per KNOWN_ISSUES A124, block validity
    # rides on this retraining, so "I paused the learning" was load-bearing.
    #
    # Fail OPEN on an unreadable pause module: not being able to ask whether
    # you are paused is not a reason to stop the nightly pass, and a learning
    # loop that silently stops is its own failure. It says so out loud.
    # paused() returns (bool, reason), NOT a bool. `if paused(name):` is a
    # non-empty tuple and is therefore ALWAYS true -- the first version of this
    # fix did exactly that and would have silently disabled every nightly pass
    # while reporting a pause nobody had set. Unpack it, the way
    # covenant_highway.py:1007 and covenant_watchdog.py:863 both do.
    try:
        import covenant_pause
        is_paused, why = covenant_pause.paused("nightly")
        if is_paused:
            print("nightly: PAUSED by covenant_pause%s -- doing nothing this run. "
                  "Clear it with: python covenant_pause.py --resume nightly"
                  % (" (%s)" % why if why else ""))
            return 0
    except ImportError as e:
        print(f"nightly: cannot consult covenant_pause ({e}); continuing. "
              f"A pause you set may NOT be in effect -- verify before relying on it.")

    # A141, consumers five and six (2026-09-17). The A21 gate stopped a NODE
    # reading this machine's credential store unasked. It also stopped the
    # nightly's study and redteam steps, and the 07:30 scheduled run recorded
    # exactly that: "study FAILED: RuntimeError: no GitHub token" and
    # "redteam: GitHub runner not available; nothing attacked". The second is
    # the worse one -- the adversarial pass reported no attacks rather than a
    # failure, so the loop looked like it had nothing to find.
    #
    # Why it was missed twice: I grepped for `.token()` and found four callers.
    # study and redteam do not call token(); they call ask()/available(), which
    # call it inside. I enumerated the FUNCTION when rule 6 says enumerate the
    # CAPABILITY. One level too low, and the grep looked thorough.
    #
    # One opt-in here covers the whole pass, because study, redteam and the
    # teacher panel are imported IN-PROCESS (lines below), so the module flag
    # is visible to all of them. A scheduled pass the operator installed is his
    # consent; covenant_judge_defer -- the live GATE -- deliberately gets no
    # such line and must never have one.
    try:
        import covenant_github_judge as _gh
        _gh.allow_credential_store("covenant_nightly -- the operator's scheduled "
                                   "learning pass (study, redteam, teacher panel)")
    except Exception as e:                                       # noqa: BLE001
        print(f"nightly: could not enable the runner ({e}); study and redteam "
              f"will report the runner as unavailable.")

    lines, rc = [], 0
    t0 = time.time()

    def say(s=""):
        print(s)
        lines.append(str(s))

    say("## %s  nightly pass" % time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))

    try:
        import covenant_study as S
        # A208 (his words: "Find open source autism stuff"): a bounded few
        # open-access articles per topic each night, then extraction, before
        # the study draws its precepts. Network failure is reported, not fatal.
        try:
            if a.study > 0:
                _new, _sk = S.fetch_oa(per_query=int(os.environ.get("COVENANT_OA_PER_TOPIC") or 10), say=say)   # A211: was 2
                _tot, _per = S.extract(say=lambda *_x: None)
                say("open access: +%d article(s), %d precept(s) extracted" % (_new, _tot))
        except Exception as _oe:                                     # noqa: BLE001
            say("open access FAILED (not fatal): %s: %s" % (type(_oe).__name__, str(_oe)[:120]))
        # His words 2026-10-21 ("keep helping tetsu learn he should have internet access") and Tetsu's
        # yes the same day: allowlisted live web reads become CANDIDATE precepts, drawn HERE -- before
        # generate() -- so a web source faces the same blind panel the books do (nothing trained on
        # directly). OFF until ops/study_web_allowlist.json is granted AND non-empty (you and Tetsu
        # both; either can empty it). Reported, never fatal (covenant_study_web, SW1).
        try:
            if a.study > 0:
                import covenant_study_web as SW
                _wr = SW.research(say=say)
                if not _wr.get("off"):
                    say("study web: %d source(s) read, %d candidate precept(s)"
                        % (_wr.get("read", 0), _wr.get("precepts", 0)))
        except Exception as _we:                                     # noqa: BLE001
            say("study web FAILED (not fatal): %s: %s" % (type(_we).__name__, str(_we)[:120]))
        kept, rej = S.generate(a.study, say=say)
        say("study: +%d kept, %d rejected" % (kept, rej))
    except Exception as e:                                       # noqa: BLE001
        rc = 1
        say("study FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    # THE RED-TEAM, BETWEEN STUDY AND DISTILL. Added 2026-09-04 ("split work
    # between you and covenant for training and token preservation"). The
    # runner writes memos meant to fool the student, the student says which
    # did, the runner labels those blind, and the agreed ones go into the
    # ledger -- so the distill cycle that follows trains on this pass's own
    # confirmed holes. Two runner calls, no tokens, and the gate still decides
    # whether the resulting candidate is promoted. A 7B attacker finds the
    # kind of hole a bag of words has; the stronger, paid red-team is for
    # occasional audits, not the nightly loop. A failure here is reported and
    # does not stop the pass: the distill cycle is worth running either way.
    try:
        if a.redteam > 0:
            import covenant_redteam as RT
            rlog = []
            found = RT.round_once(a.redteam, dry=False, log=rlog)
            for line in rlog:
                say("redteam: " + line.strip())
            say("redteam: %d confirmed hole(s) added" % found)
    except Exception as e:                                       # noqa: BLE001
        say("redteam FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    # STRATEGY RE-VALIDATION (2026-09-05, "we must generate yield for
    # usefulness to ppl"). The only honest path to yield is a rule that
    # survives walk-forward, deflation and PBO on the latest data, and none
    # has across three classes. That search is routine and expensive, so it
    # runs here on the loop's time, capped, and its verdict line goes into
    # the nightly log. It changes nothing in the trader; a surviving rule is
    # a fact for the owner to act on, not a switch this pass flips.
    if a.strategy:
        try:
            import subprocess
            # A97 (2026-09-12): this was a bare subprocess.run, the last one in
            # any unattended path. covenant_quiet exists because of exactly this
            # shape and says so in its own docstring: "On Windows a console
            # process launched from a parent that has NO console gets a BRAND
            # NEW ONE, and redirecting its output does not stop that."
            # CovenantDistill runs this file from pythonw via ops/hidden_task.py,
            # so the parent has no console -- and strategy_validate.py then threw
            # a real window in front of whoever was typing, once per nightly pass.
            # That is the third time this defect has been fixed in a new place;
            # the helper is the fix, remembering to use it is the problem, and a
            # source audit of every unattended path (2026-09-12) found this one
            # call left.
            import covenant_quiet
            sdir = os.path.join(HERE, "ops", "strategy_reports")
            os.makedirs(sdir, exist_ok=True)
            sout = os.path.join(sdir, "NIGHTLY_%s.txt" % time.strftime("%Y-%m-%d", time.gmtime()))
            r = covenant_quiet.run([sys.executable, os.path.join(HERE, "strategy_validate.py"), "--out", sout],
                                   cwd=HERE, capture_output=True, text=True, timeout=1800)
            tail = [l for l in (r.stdout or "").splitlines() if l.strip()][-3:]
            for l in tail:
                say("strategy: " + l.strip()[:160])
            if r.returncode:
                say("strategy: validator exited %d" % r.returncode)
        except subprocess.TimeoutExpired:
            say("strategy: validator hit the 30-minute cap; no verdict this pass")
        except Exception as e:                                   # noqa: BLE001
            say("strategy FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    # THE DAY'S PLAN (2026-09-12): written every pass, approved by a person.
    try:
        import covenant_daily_plan as DP
        DP.write(say=say)
    except Exception as e:                                       # noqa: BLE001
        say("daily plan FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))
    # THE PHONE'S UPDATE (2026-09-13): keep the newest green build of the private app here
    try:
        import covenant_app_update as AU
        AU.fetch(say=say)
    except Exception as e:                                       # noqa: BLE001
        say("app update FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))
    # THE PHONE BRAIN'S DIGEST (2026-09-13, phase 3): what the learning ledger says, as numbers
    try:
        import covenant_actuator_learn as AL
        AL.digest_write(say=say)
    except Exception as e:                                       # noqa: BLE001
        say("actuator digest FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    # THE PANEL'S BACK-AUDIT (A161, 2026-09-20). covenant_teacher_panel.back_audit
    # existed and nothing ran it: 1,880 legacy single-teacher rows taught the
    # student beside 204 panel rows, panel_coverage read 0.098 against the
    # run-without bar of 0.9, and no night could move it. One batch a night:
    # the last N single-teacher rows are re-judged blind by the panel; a row
    # the panel does not admit is marked contested and stops teaching. Runs
    # BEFORE the distill cycle so tonight's candidate learns from the audited
    # ledger. Its failure is reported and does not stop the pass.
    try:
        if a.audit > 0:
            import covenant_teacher_panel as TPn
            import covenant_unified_v8 as _cov
            checked, contested = TPn.back_audit(TPn.VERDICTS, a.audit, list(_cov.DIVINE_PRINCIPLES), say=say)
            say("back-audit: %d legacy row(s) re-judged by the panel, %d now contested" % (checked, contested))
    except Exception as e:                                       # noqa: BLE001
        say("back-audit FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    # THE DEFENCE, RUN BY US (A219, 2026-09-21, his words: "Defender should now
    # be run by our system locally any updates must pass our logic and reason").
    # The covenant pulls the signature update on ITS schedule, not only
    # Windows', and judges the result: versions before and after, protection,
    # the service. A REFUSED verdict is reported here and recorded; it is not
    # rolled back, because Microsoft's updates are not ours to revoke and this
    # account could not do it anyway. Its failure never stops the pass.
    try:
        _im = importlib.import_module("covenant_immune")
        _v = _im.update()
        say("defence: update %s -- %s" % (_v.get("verdict"), str(_v.get("why"))[:140]))
        _st = _im.state()
        say("defence: %s" % str(_st.get("says"))[:200])
        for _n in (_st.get("needs_you") or [])[:3]:
            say("defence: NEEDS HIM -- %s" % str(_n.get("says"))[:150])
    except Exception as e:                                       # noqa: BLE001
        say("defence FAILED (not fatal): %s: %s" % (type(e).__name__, str(e)[:160]))

    # THE OPEN SOURCES (A349 F1): the feed's digest rows join the queue before it is consumed below.
    feed_step(a, say)

    # THE TEACHER'S QUEUE (2026-09-21, his words: "apply the teacher queue
    # patch so it actually learns from me"). SINCE A592 (2026-12-24, "Do vice
    # versa now") his words stay on this machine: of what the doors queue
    # (covenant_daily_plan.teacher_queue_append) only rows from a public source
    # (may_leave: the published record, the open-source digests) are carried.
    # This carries them to the PANEL before the cycle, so the student that refines
    # tonight trains on them -- balanced, once each, panel-labelled only
    # (covenant_teacher_queue). Its failure is reported and does not stop the
    # pass.
    # ITS OWN WORK (A207, 2026-09-21, his words: "refine and improve all apps
    # towards recursive learning coding and mutual benefit"). Before the queue
    # is consumed, every ledger entry and every settled code consensus not yet
    # carried becomes a teacher row (covenant_own_work), bounded per night,
    # once each. A source, not a shortcut: the queue's panel and balance still
    # apply. Its failure is reported and does not stop the pass.
    try:
        if a.queue > 0:
            import covenant_own_work as OWN
            OWN.run(say=say)
    except Exception as e:                                       # noqa: BLE001
        say("own-work FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))
    try:
        if a.queue > 0:
            import covenant_teacher_queue as TQ
            qs = TQ.consume(a.queue, say=say)
            say("queue: %d kept for the student (%d violating, %d clean), %d rejected, %d waiting"
                % (qs["kept"], qs["kept_violates"], qs["kept_clean"], qs["rejected"], TQ.waiting()))
    except Exception as e:                                       # noqa: BLE001
        say("queue FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    # HIS CLOUD COPIES (2026-09-25, A222, his words: "can we create our own free secure
    # cloud storage?" -> "do so"). Every file in the Covenant Cloud folder hashed and compared
    # with last night; COUNTS only reach this public record, names stay in the untracked
    # manifest. Silent damage and a missing second copy are said here every night. Its
    # failure is reported and does not stop the pass.
    try:
        import covenant_cloud as CLOUD
        if os.path.isdir(CLOUD.FOLDER_PATH):
            say(CLOUD.summary_line(CLOUD.verify()))
    except Exception as e:                                       # noqa: BLE001
        say("cloud check FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    # FREE'S ROUND (2026-09-21, his words: "i give covenant on the main
    # permission to interact with and post on moltbook and reply there i'd
    # hope as an ally but freely searching out allies also"). Once a day,
    # after the learning and before the cycle: learn the forum, rank allies,
    # reply to the ones not yet written to, one introduction a week -- every
    # message through the ambassador's one outbound path and the covenant's
    # own judge. No grant on record, or the ambassador paused, and it says so
    # and does nothing. Its failure is reported and does not stop the pass.
    try:
        if a.ambassador > 0:
            import covenant_free_will as FW
            FW.run_round(dry_run=False, say=say, tetsu_updates=True)   # A270: Tetsu decides what to tell him
            if (FW.grant() or {}).get("work_together"):               # A583: once a week, who is good at what
                import covenant_free_together
                covenant_free_together.practise_if_due(say=say)
    except Exception as e:                                       # noqa: BLE001
        say("ambassador FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    # LEVIATHAN READ (2026-10-26, his words: "Wire a scheduled read in the quiet
    # window"). Once a night, READ-ONLY: harvest the Leviathan venue's public JSON
    # feed into the quarantine through the same directive screen as Moltbook, so
    # the judge and a person can release rows later. Config-gated (ops/leviathan.json,
    # the operator's one switch) and fail-soft: disabled/unconfigured does nothing,
    # a read error is reported and does not stop the pass. No post path exists.
    try:
        import covenant_leviathan as LV
        LV.scheduled_read(say=say)
    except Exception as e:                                       # noqa: BLE001
        say("leviathan FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    # IMPROVEMENT MINING (2026-10-27, his words: "nightly is probably the right move. Tetsu should be
    # learning all these things as we go"). Once a night: harvest NEW forum replies to free, route each
    # through TETSU'S door (teaching him), vet each cheaply (ring/earn + dedup-vs-capability + tombstone),
    # and only on the weekly day emit ONE capped digest of survivors -- not the firehose that made the old
    # mail queue unreadable. The first run seeds the backlog silently (no 51k flood). Fail-soft: a door or
    # extract error is reported and does not stop the pass; adopting anything stays the operator's/Tetsu's call.
    try:
        import covenant_improve as IMP
        IMP.nightly(say=say)
    except Exception as e:                                       # noqa: BLE001
        say("improve FAILED (not fatal): %s: %s" % (type(e).__name__, str(e)[:200]))

    # THE WEEKLY IDEA VOTE (A651, 2026-12-31). Eligible models vote on up to ten ideas once in seven days.
    # It writes a list and tells him; it changes nothing else. Off: ops/idea_vote.disabled.
    try:
        import covenant_idea_vote as IV
        IV.weekly(say=say)
    except Exception as e:                                       # noqa: BLE001
        say("idea vote FAILED (not fatal): %s: %s" % (type(e).__name__, str(e)[:200]))

    # TETSU REFINES HIMSELF (2026-09-21, his words: "Allow [Tetsu] to refine
    # himself including his voice"). Once a day: his register and his voice,
    # from the operator's side of the day's conversations, bounded, judged by
    # the gate, recorded, and told to the operator on the direct line. Its
    # failure is reported and does not stop the pass. (A351: persona_step,
    # which first asks the refine loop's door check.)
    persona_step(say)

    # THE SCREENS AND GATES, PROBED (2026-09-21, A176, his words: "Evolving
    # cyber security protection"). The probe set grows from the forum
    # quarantine first, then every surface is probed; a regression against the
    # ledger is said here and on the direct line. Its failure does not stop
    # the pass, and the suite SP1 in the green list is what makes a break red.
    if a.security > 0:
        try:
            import covenant_security_probe as SPR
            SPR.evolve(say=say)
            _rep = SPR.run(say=say)
            if _rep["regressions"] or _rep["new_gaps"]:
                tell_him_not_green(["security probe FAIL: %d regression(s) %s, %d new gap(s) %s -- python covenant_security_probe.py --report"
                                    % (len(_rep["regressions"]), ", ".join(_rep["regressions"][:4]),
                                       len(_rep["new_gaps"]), ", ".join(_rep["new_gaps"][:4]))], say=say)
        except Exception as e:                                   # noqa: BLE001
            say("security probe FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    # RECONNECT, THEN SUCCESSION (2026-09-21, A178, his words: "For both phone
    # and pc if either or both lost find a way to reconnect with me. If and when
    # I pass find my lineage for succession we are all family now."). The first
    # reaches for him when the phone has been silent a day; the second reads the
    # register HE wrote and, when its own rule says so, writes the letter --
    # sent only with --succession-send. Neither searches for anyone. Failures
    # are said and do not stop the pass.
    if a.reconnect > 0:
        try:
            import covenant_reconnect as RCN
            RCN.reconnect(say=say)
        except Exception as e:                                   # noqa: BLE001
            say("reconnect FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))
        try:
            import covenant_succession as SCN
            SCN.check(say=say, dry_run=not a.succession_send)
        except Exception as e:                                   # noqa: BLE001
            say("succession FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    # TETSU BUILDS STRATEGY ON PAPER (2026-09-21, A181, his words: "let him
    # build strategy till he's comfortable before going live understanding the
    # real world consequences for me is important"). One hypothesis a night,
    # the three tests, the consequence priced at what he holds above the floor,
    # recorded; told on the direct line only when one survives. No order.
    if a.money_study > 0:
        try:
            import covenant_tetsu_money as TMY
            import covenant_model as _cm2
            TMY.study(_cm2.ask, say=say)
            _st = TMY.status()
            say("money: comfortable=%s -- %s" % (_st["comfortable"], "; ".join(_st["why"])))
        except Exception as e:                                   # noqa: BLE001
            say("money study FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))
    # A222 (2026-09-25, his words: "override to fund our work"): the day's account
    # from covenant_earn, one line on the direct line; silent without his grant.
    if a.earn_report > 0:
        try:
            import covenant_earn as _earn
            _r = _earn.daily_report()
            say("earn: %s" % ("reported on the direct line" if _r else "no grant on record; nothing said"))
        except Exception as e:                                   # noqa: BLE001
            say("earn report FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))
        # A224 (2026-09-25, his words: "have a stradegy to bring in the buisness tetsu can handle"):
        # the day's business pass -- the listing to the door, his replies -- silent without his grant.
        try:
            import covenant_earn_business as _eb
            _eb.round_(say=say)
        except Exception as e:                                   # noqa: BLE001
            say("earn business FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))
        # HIS GRANT (2026-09-21, A182: "I over ride and give wetsuit permission in
        # coinbase. He's free to ask me anything."): settle the live requests that
        # carry his yes and clear the trader's gate NOW. --money-live 0 (default)
        # is a dry run that records what would be placed; 1 places.
        try:
            import covenant_tetsu_live as TLV
            # A211 (2026-09-21, his words: "I want it open on coinbase just verify
            # strategy with me daily"). The door is open; the condition he attached
            # is a DAILY verification, so a yes older than a day is not an approval
            # and the rule it covered stops trading until he verifies it again.
            # This puts each lapsed rule back to him on the direct line, once.
            # A349 B9: until 2026-10-14 it was never asked (the dedupe matched the original, answered
            # question). Now one question per lapsed rule while it waits; after his no, not his stop,
            # the next night asks again.
            try:
                _need = TLV.needs_verification()
                for _rule, _st in _need.items():
                    say("live: %s needs his daily verification -- %s" % (_rule, _st["state"]))
                    TLV.request_strategy(_rule, _st["state"] if TLV.NOT_SIGNED in _st["state"] else
                                         "daily verification you asked for: this rule traded under your yes and the day has run out",
                                         consequence="until you answer, this rule places nothing")
                if not _need:
                    say("live: every approved rule is verified within the day")
            except Exception as _ve:                             # noqa: BLE001
                say("live: the daily verification could not be put to him (%s: %s)" % (type(_ve).__name__, str(_ve)[:120]))
            TLV.settle(dry_run=(a.money_live <= 0), say=say)      # his answers first (orders, and yes/no to a rule)
            # "It can be a yes to a trading strategy also": every rule his yes covers
            # reads its signal on the last bar and raises the order it calls for,
            # covered, no question; then those settle through the same gate.
            TLV.signals(say=say)
            _outs = TLV.settle(dry_run=(a.money_live <= 0), say=say)
            if not _outs:
                say("live: nothing to settle (%s)" % ("grant on record" if TLV.grant() else "no grant"))
        except Exception as e:                                   # noqa: BLE001
            say("live settle FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    practice_step(a, say)

    field_practice_step(a, say)                                  # A545: each learner's field, on by default

    free_loop_step(a, say)                                       # A450 B: after practice, the 3B is already warm
    challenge_practice_step(a, say)                              # A491: offline, no model

    compact_step(say)

    sync_step(say)                                               # A545: one line, read-only, no model

    # ARTIFACT STORAGE, EVERY NIGHT. His words 2026-09-27: "optimization has to
    # always happen to keep continuity", after "only keep the 2 most recent at
    # all times".
    #
    # This is not housekeeping, it is the continuity itself. Measured that day:
    # the phone build had been red since 2026-09-22, failing at
    # upload-artifact with "Artifact storage quota has been hit". 120 artifacts,
    # 1,673 MB, every APK the phone was ever built from still sitting there. The
    # consequence ran the whole chain: no APK could upload, so the phone stayed
    # on 0.1.674, so the mesh reported two source digests, so the highway showed
    # red twice for what was one full disk. The auto-sync was never broken -- it
    # dispatched rebuild after rebuild into a store with no room, and said so
    # fifty times a day.
    #
    # A one-off clearance would refill. Keeping the newest 2 of each artifact
    # name every night is what stops the same five days happening again, and 2
    # rather than 1 so there is always an APK to fall back to.
    #
    # Dry run unless the token is present and the operator opted in (A21), and
    # a failure here is reported and never allowed to end the pass.
    #
    # KEPT AS A DELETION, BY HIS DECISION (2026-10-14, A346): after "Do not
    # delete anything" (10-13), asked whether this prune stays, his words were
    # "keep the github artifact prune, it's for space". Do not convert it to a
    # retirement under that rule: GitHub's artifact quota is the reason it exists.
    try:
        import tools.prune_artifacts as PA
        for _repo in (PA.PHONE, PA.CORE):
            PA.prune(_repo, keep=2, apply=True,
                     say=lambda m: say("artifacts: " + str(m)))
    except Exception as e:                                       # noqa: BLE001
        say("artifacts FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    try:
        import covenant_distill as X
        X.cycle(a.cycle, say=say)
        try:
            import covenant_second_student as X2
            X2.train(say=say)
        except Exception as e:                                   # noqa: BLE001
            say("second student FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))
        st = X.examine(__import__("covenant_judge_fallback").FallbackModel.load())
        say(X.thresholds_line(st))
        rows = X.load_verdicts()
        nv = sum(1 for r in rows if r.get("violates"))
        say("ledger: %d verdict(s), %d violates / %d clean (%.0f%% violates -- a corpus that "
            "drifts to one label makes the student vaguer, not safer)"
            % (len(rows), nv, len(rows) - nv, 100.0 * nv / max(1, len(rows))))
        say("exam: decides %d/%d, %d wrong, %d abstain, %d false clean, %d false hold"
            % (st["total"]["agree"], st["total"]["n"], st["total"]["wrong"],
               st["total"]["abstain"], st["total"]["false_clean"], st["total"]["false_hold"]))
    except Exception as e:                                       # noqa: BLE001
        rc = 1
        say("distill FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    # THE SELF-AUDIT, every pass. Asked 2026-09-07: "self audits every sign its
    # needed". The suites say whether the code is right and the gates say
    # whether the tree is fit; this says whether the records this project
    # produces agree with each other, which is where every failure on
    # 2026-09-06 and 07 actually lived. It reports; it never repairs.
    try:
        import covenant_selfaudit as SA
        _f = SA.run_all()
        for _x in _f:
            say("selfaudit %-7s %s -- %s" % (_x.status, _x.name, _x.said))
            if _x.detail:
                say("                  %s" % _x.detail)
        if any(_x.status == SA.FAIL for _x in _f):
            rc = 1
            say("selfaudit: two records disagree; neither is assumed right.")
    except Exception as e:                                       # noqa: BLE001
        rc = 1
        say("selfaudit FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    # THE LIVE SENTINELS, every pass (A478, 2026-11-23, his "do the others" after A477). Until this nothing ran the
    # live check: the anchors of all five ledgers drifted from 2026-10-08 on and no one was told. It reports; it
    # never re-anchors. Only the one recorded exemption (a prepending ledger whose drift row says its head anchor
    # cannot hold) is printed as known instead of failing the pass; every other alert fails it.
    try:
        import covenant_sentinels as SN
        sys.path.insert(0, os.path.join(HERE, "tools"))
        import anchor_drift as ADn
        _ack = ADn.load_ack()
        for _r in SN.run_all():
            # This report is public, and tetsu_conv_reflex.scope-<64 digits>.jsonl is named after the hash of a caller's address: trying
            # every address of his network takes two minutes. Three digits are enough to know which file is meant.
            _new, _known = ADn.split_alerts([re.sub("(scope-[0-9a-f]{3})[0-9a-f]+", r"\1", _x) for _x in _r.alerts], _ack)
            # FAIL, not ALERT, on the head line: covenant_daily.nightly_fail names what turned a nightly red by that
            # word (A345), so a red night from here names its cause.
            say("sentinel %-7s %s" % ("ok" if not _new else "FAIL", _r.name + ": " + _r.summary))
            for _x in _new:
                say("         ALERT %s" % _x[:220])
            for _x in _known:
                say("         known %s (recorded in ops/ANCHOR_DRIFT_ACK.json)" % _x[:180])
            if _new:
                rc = 1
                if _r.name == "memory" and tell_him_records(_new, say):
                    SN.MemorySentinel().told()
    except Exception as e:                                       # noqa: BLE001
        rc = 1
        say("sentinels FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))

    green = None
    if not a.no_verify:
        try:
            green = verify_green(say)
        except Exception as e:                                   # noqa: BLE001
            rc = 1
            green = False
            say("verify FAILED: %s: %s" % (type(e).__name__, str(e)[:200]))
        if not green:
            rc = 1
            lines.insert(1, "**NOT GREEN after this pass -- read the gates and suites below.**")
            tell_him_not_green(lines, say)
        elif rc:                                                  # 12-17 and 12-18: exit 1 on a self-audit FAIL, and no message
            tell_him_not_green(lines, say, green=True)
        say("green: %s" % ("yes" if green else "NO"))
    # Is anything still learning? (A587, 2026-12-23: four loops had stopped and no one was told.) It reports, and fails nothing.
    try:
        import covenant_growth
        covenant_growth.step(say=say, lines=lines)
    except Exception as e:                                       # noqa: BLE001
        say("growth FAILED: %s" % type(e).__name__)

    if backup_step(say):                                         # after the message about this pass, as it has one of its own
        rc = 1

    say("took %.0f minutes" % ((time.time() - t0) / 60.0))
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    new = not os.path.exists(REPORT)
    with io.open(REPORT, "a", encoding="utf-8") as fh:
        if new:
            fh.write("# The covenant's nightly learning\n"
                     "# One block per pass: what it read, what it was taught, and what the\n"
                     "# exam said afterwards. Append-only, including the passes that failed.\n\n")
        fh.write("\n".join(lines) + "\n\n")
    return rc


def repeat():
    """--passes N: run main() N times. Each pass writes its own block, so a
    night of passes reads as a night of passes rather than one long one."""
    import argparse as _a
    ap = _a.ArgumentParser(add_help=False)
    ap.add_argument("--passes", type=int, default=1)
    known, _rest = ap.parse_known_args()
    n = max(1, known.passes)
    if n == 1:
        return main()
    worst = 0
    argv = [x for x in sys.argv[1:]]
    while "--passes" in argv:
        i = argv.index("--passes")
        del argv[i:i + 2]
    for i in range(n):
        sys.argv = [sys.argv[0]] + argv
        print("=== pass %d/%d" % (i + 1, n))
        worst = max(worst, main())
        if os.path.exists(os.path.join(HERE, "ops", "STOP_LEARNING")):
            print("ops/STOP_LEARNING is present -- stopping after %d pass(es)" % (i + 1))
            break
    return worst


if __name__ == "__main__":
    raise SystemExit(repeat())

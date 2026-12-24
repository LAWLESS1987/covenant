#!/usr/bin/env python3
"""covenant_daily_plan.py -- the day's plan, the operator's signed approval,
and the trader's seventh gate.

ASKED 2026-09-12: "i'll have to daily approve of the strategy it lays out".
The operator is the hand; the trader is the only executor; no order goes
live without a signed approval of THAT day's plan, matching its hash.

THE PLAN (ops/daily_plan/<date>.json, written by the nightly pass or
`--write`): money posture as money_posture.py prints it, the Rule 5 record
(signal_ledger.summary), the caps and switches from trader_config.json, the
trader's own proposed orders for the day (covenant_trader.run_once with
plan_only=True -- it reads balances and plans; it sends no order), and the reason there is
nothing to do when there is nothing to do. Its sha256 is over the canonical
JSON without the sha field. It is NOT investment advice: it is the covenant's
measured posture and its own validated rules, of which -- 2026-09-12 -- none
has cleared walk-forward, deflation and PBO, so the plans read "hold".

THE APPROVAL (ops/daily_approvals.jsonl): one line per decision, approve or
decline, with a note, signed by a REGISTERED signer (ops/daily_plan_signers.json:
name -> public key PEM; the phone node's key, the PC node's key). The
signature is the core's own operator-request scheme (sign_operator_request /
verify_operator_signature: method, path, body hash, nonce, timestamp), so a
decision cannot be forged, replayed or moved to another day's plan. The LAST
decision for a plan wins: an approve can be withdrawn by a later decline.

THE GATE (guards.preconditions, reason 7): no approved decision for today's
plan -> "no approved daily plan for <date>". cfg "daily_plan_required" true by
default; the trader, the sentinel's seal path and daily.py all ask
guards.preconditions, so one rule.

PRIVACY. The plan carries the money posture. It lives on this PC, gitignored;
the node serves it ONLY to a signed GET from a registered signer, and the
phone shows it only to the person holding the phone.

USE
  python covenant_daily_plan.py --write            # write today's plan (the nightly does this)
  python covenant_daily_plan.py --show             # today's plan and its decision
  python covenant_daily_plan.py --approve [--note "..."]   # sign with this PC's node key (--key)
  python covenant_daily_plan.py --decline [--note "..."]
  python covenant_daily_plan.py --pubkey           # the PEM of --key, to register it
  python covenant_daily_plan.py --register-signer NAME FILE.pem
LICENCE: public domain.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import math
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

PLAN_DIR = os.path.join(HERE, "ops", "daily_plan")
APPROVALS = os.path.join(HERE, "ops", "daily_approvals.jsonl")
SIGNERS = os.path.join(HERE, "ops", "daily_plan_signers.json")
DEFAULT_KEY = os.path.join(HERE, "nodeA_prod.db.key")
APPROVE_PATH = "/daily_plan/approve"
PLAN_PATH = "/daily_plan"
WINDOW_S = 300           # a signed request older or newer than this is refused

# A444 (2026-11-18): the nonce store is DURABLE and shared across the processes of one checkout. Before this the
# seen-nonces were a module-level set, so a signed request was replay-protected only inside the ONE process that
# first saw it: on a host running A, B and C from one checkout a captured request replayed once per node inside
# WINDOW_S, and a restart wiped the set (nootxlm, Hugging Face 180706 #44: two processes on one store both
# accepted a receipt). The store is pairstore_excl.ExclPairStore -- one file per (signer, nonce) pair created by
# os.link, so check-and-record is one atomic step across processes; race-tested both ways on Windows and WSL.
# Cross-HOST replay (node D against the laptop) is NOT closed here; that needs the node bound into the signed
# request (A444's recorded follow-up). COVENANT_NONCE_STORE relocates the store (tests use a temp dir).
NONCE_STORE = os.environ.get("COVENANT_NONCE_STORE") or os.path.join(HERE, "ops", "operator_nonces")
_nonce_store_obj = None
_last_prune = 0.0


def _nonce_store():
    global _nonce_store_obj
    want = os.path.abspath(NONCE_STORE) + ".pairs"
    if _nonce_store_obj is None or getattr(_nonce_store_obj, "dir", "") != want:
        import pairstore_excl
        _nonce_store_obj = pairstore_excl.ExclPairStore(NONCE_STORE)
    return _nonce_store_obj


def _pubkey_fp(pem):
    return hashlib.sha256(_norm(pem).encode()).hexdigest()          # full digest (quorum: never truncate a key id)


def nonce_check_and_record(pubkey_pem, nonce, ts, seen=None, now=None):
    """One check-and-record of (signer, nonce). With `seen` (a set, for tests and callers that keep their own
    scope) it keeps the old in-process semantics. With seen=None it uses the durable cross-process store, so the
    same nonce presented to another process of this checkout, or after a restart, is refused. True if fresh and
    now recorded; False if missing or reused. Expired pairs are pruned at most once a minute."""
    global _last_prune
    if not nonce:
        return False
    if seen is not None:
        if nonce in seen:
            return False
        seen.add(nonce)
        return True
    store = _nonce_store()
    t = now if now is not None else time.time()
    if t - _last_prune > 60:
        _last_prune = t
        try:
            store.prune(t, WINDOW_S)
        except Exception:                                        # noqa: BLE001 -- pruning never blocks a verify
            pass
    if not store.check_and_record(_pubkey_fp(pubkey_pem), nonce, int(float(ts)) + WINDOW_S):
        return False
    # Quorum (2026-11-18): a request SUSPENDED between its window check and this record could land after prune
    # removed the original pair. So re-check freshness against a FRESH clock after recording; a request whose
    # timestamp is by now outside the window is refused even though its pair was just recorded (fail closed).
    if abs(time.time() - float(ts)) > WINDOW_S:
        return False
    return True

_seen_nonces = set()


def today(now=None):
    return time.strftime("%Y-%m-%d", time.localtime(now if now is not None else time.time()))


def canonical(d):
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def plan_sha(plan):
    return hashlib.sha256(canonical({k: v for k, v in plan.items() if k != "sha256"}).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- gathering

def _run(cmd, timeout, cwd=None):
    try:
        p = subprocess.run([sys.executable] + cmd, cwd=cwd or HERE, capture_output=True, text=True, timeout=timeout)
        return (p.stdout or "") + (p.stderr or "")
    except Exception as e:                                       # noqa: BLE001
        return "(%s: %s)" % (type(e).__name__, e)


CAP_KEYS = ("max_order_usd", "max_daily_notional_usd", "max_orders_per_day",
            "min_cash_pct", "max_position_pct", "seal_required", "min_sealed_signals")

# THE PLAN IS WRITTEN BY THE TRADER THAT TRADES (2026-10-06). The trading layer
# was copied to Sentinel-Witness (docs/SENTINEL_WITNESS.md), and on 2026-10-06
# the operator opened its rules ("build on and edit the rules for all bur the 3
# we mentioned to begin operation"). From then on THIS file's planner -- the
# trader in this folder -- no longer described what would execute: it read
# "no orders" while the Sentinel-Witness trader planned two sells. An approval of
# that plan would approve a strategy that is not the one carried out, which is
# the opposite of "i'll have to daily approve of the strategy it lays out".
#
# So when trader_config.json names an `executor_home` (the Sentinel-Witness
# trader/ folder, or env COVENANT_EXECUTOR_HOME), the plan's orders, caps, armed
# flag and halt come from THAT trader, asked in its own folder. If it cannot be
# asked, the plan says NOT ASKED -- it never falls back to this folder's trader,
# which would put the old rules in front of the operator as if they were today's.
_EXECUTOR_SCRIPT = r"""
import contextlib, io, json, os, sys
sys.path.insert(0, ".")
import covenant_trader as T
cfg = T.load_config()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    results = T.run_once(cfg, plan_only=True)
report = buf.getvalue()
print(json.dumps({
    "ran": results is not None and "REFUSING THIS CYCLE" not in report,
    "results": [{k: r.get(k) for k in ("sym", "side", "usd", "status", "detail", "rule") if k in r}
                for r in (results or [])],
    "armed": bool(cfg.get("armed")),
    "halt": os.path.exists(T.HALT),
    "caps": {k: cfg.get(k) for k in %r},
    "tail": report.strip().splitlines()[-3:],
}, default=str))
""" % (CAP_KEYS,)


def executor_home(cfg):
    """The executing trader's folder, or None when this folder's trader executes."""
    home = os.environ.get("COVENANT_EXECUTOR_HOME") or (cfg or {}).get("executor_home")
    return os.path.abspath(home) if home else None


def ask_executor(home, runner=None):
    """The executing trader's plan-only answer, asked in its folder. Raises
    RuntimeError with the reason when it cannot be asked or did not run."""
    for f in ("covenant_trader.py", "witness.py"):
        if not os.path.isfile(os.path.join(home, f)):
            raise RuntimeError("executor_home %s has no %s" % (home, f))
    if runner is None:
        try:
            p = subprocess.run([sys.executable, "-c", _EXECUTOR_SCRIPT], cwd=home,
                               capture_output=True, text=True, timeout=1500)
        except subprocess.TimeoutExpired:
            raise RuntimeError("the executing trader did not answer within 1500 s")
        lines = [l for l in (p.stdout or "").splitlines() if l.strip()]
        if p.returncode != 0 or not lines:
            tail = ((p.stderr or "").strip().splitlines() or ["no output"])[-1]
            raise RuntimeError("the executing trader exited %s: %s" % (p.returncode, tail[:160]))
        try:
            out = json.loads(lines[-1])
        except ValueError:
            raise RuntimeError("the executing trader's answer was not JSON")
    else:
        out = runner(home)
    if not isinstance(out, dict) or not out.get("ran"):
        tail = " | ".join((out or {}).get("tail") or []) if isinstance(out, dict) else ""
        raise RuntimeError("the executing trader refused or did not plan: %s" % (tail[:200] or "no reason"))
    return out


def gather(say=print, cfg=None, runner=None):
    """Everything the plan is made of, from the checkers, never from memory."""
    import guards
    import signal_ledger
    cfg = (guards.load_config() or {}) if cfg is None else cfg
    st = guards.load_trader_state() or {}
    r5 = signal_ledger.summary(min_signals=cfg.get("min_sealed_signals", 30))
    home = executor_home(cfg)
    armed, halt = bool(cfg.get("armed")), bool(guards.halt_file())
    caps = {k: cfg.get(k) for k in CAP_KEYS}
    proposed, planner = [], ""
    if home:
        # The posture the operator reads is the EXECUTOR's: its own
        # money_posture.py, in its folder, against its own config.
        posture = _run(["money_posture.py"], 120, cwd=home) if runner is None else ""
        try:
            out = ask_executor(home, runner=runner)
            proposed = list(out.get("results") or [])
            armed, caps = bool(out.get("armed")), dict(out.get("caps") or {})
            halt = bool(out.get("halt")) or halt          # a halt in either folder stops it
            planner = "sentinel-witness covenant_trader.run_once(plan_only=True) in %s" % home
        except Exception as e:                                   # noqa: BLE001
            planner = "planner unavailable: %s: %s" % (type(e).__name__, str(e)[:160])
    else:
        posture = _run(["money_posture.py"], 120)
        try:
            import covenant_trader as T
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                results = T.run_once(cfg, plan_only=True) or []
            for r in results:
                proposed.append({k: r.get(k) for k in ("sym", "side", "usd", "status", "detail") if k in r})
            planner = "covenant_trader.run_once(plan_only=True)"
        except Exception as e:                                   # noqa: BLE001
            planner = "planner unavailable: %s: %s" % (type(e).__name__, str(e)[:160])
    return {
        "posture": "\n".join(posture.strip().splitlines()[-40:]),
        "rule5": r5,
        "armed": armed,
        "halt": halt,
        "caps": caps,
        "orders_placed_today": len(st.get("orders_today", []) or []),
        "proposed_orders": proposed,
        "planner": planner,
    }


def write(day=None, say=print, plan_dir=None, gatherer=None):
    """Write the day's plan; returns it. Atomic (tmp + replace)."""
    plan_dir = plan_dir or PLAN_DIR
    day = day or today()
    g = (gatherer or gather)(say=say)
    live = [o for o in g.get("proposed_orders", []) if o.get("status") not in ("NO VENUE",)]
    why = ""
    if not live:
        # THREE ANSWERS, NOT TWO (2026-09-14). An empty order list means one of
        # two completely different things: the planner ran and proposed nothing,
        # or the planner could not be asked at all. gather() already records the
        # difference in `planner`, and this line ignored it -- so a crashed
        # planner produced the calm sentence "no order proposed", which is the
        # one a person reads on their phone before approving. Every morning it
        # failed would look exactly like every morning it had nothing to do.
        # "Could not determine" is its own answer and has to be said out loud.
        planner = str(g.get("planner") or "")
        if planner.startswith("planner unavailable") or not planner:
            why = ("NOT ASKED -- the planner did not run, so this is NOT "
                   "'nothing to do': %s" % (planner or "no planner recorded"))
        else:
            why = "no order proposed"
        if not g.get("rule5", {}).get("clears"):
            why += "; Rule 5 does not clear: " + str(g.get("rule5", {}).get("why", ""))
        if not g.get("armed"):
            why += "; trader disarmed"
        if g.get("halt"):
            why += "; TRADER_HALT present"
    plan = {"date": day, "written": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "no_action_reason": why,
            "rules": "MY_STRATEGY.md: hold-only floor, the reserve, the caps below; nothing here is advice"}
    plan.update(g)
    plan["sha256"] = plan_sha(plan)
    os.makedirs(plan_dir, exist_ok=True)
    p = os.path.join(plan_dir, day + ".json")
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(plan, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, p)
    say("daily plan %s: %d proposed order(s)%s; sha %s" % (day, len(live), "" if live else " -- " + why, plan["sha256"][:12]))
    return plan


def load(day=None, plan_dir=None):
    p = os.path.join(plan_dir or PLAN_DIR, (day or today()) + ".json")
    try:
        with open(p, encoding="utf-8") as fh:
            plan = json.load(fh)
        if plan.get("sha256") != plan_sha(plan):
            return None                                          # a plan whose bytes moved is no plan
        return plan
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------- signers and decisions

def _norm(pem):
    return "".join(str(pem).split())


def signers(path=None):
    try:
        with open(path or SIGNERS, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def register_signer(name, pem, path=None):
    path = path or SIGNERS
    d = {}
    if os.path.exists(path):
        # A601: signers() reads a damaged file as "nobody", which is right for checking a signature and wrong here --
        # the write below then left only the new name.
        try:
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError) as e:
            raise ValueError("NOT registered: %s is there and cannot be read (%s). It is kept as it is; repair it first"
                             % (path, type(e).__name__)) from e
        if not isinstance(d, dict):
            raise ValueError("NOT registered: %s does not hold a list of signers by name. It is kept as it is" % path)
    d[name] = pem
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1)
    os.replace(tmp, path)


def signer_name(pubkey_pem, path=None):
    n = _norm(pubkey_pem)
    for name, pem in signers(path).items():
        if _norm(pem) == n:
            return name
    return None


def verify_signed(pubkey_pem, method, path, body, nonce, timestamp, signature_b64, signers_path=None, now=None, seen=None):
    """(ok, signer name or reason). The core's operator-request scheme, plus:
    the key must be registered, the timestamp inside WINDOW_S, the nonce unseen."""
    import covenant_unified_v8 as cov
    who = signer_name(pubkey_pem, signers_path)
    if not who:
        return False, "key is not a registered daily-plan signer"
    try:
        ts = float(timestamp)
    except (TypeError, ValueError):
        return False, "bad timestamp"
    if not math.isfinite(ts):
        # A439: a NON-FINITE timestamp slips the freshness window -- abs(now - nan)
        # > WINDOW_S is False, so a nan is never rejected as stale, and because the
        # nonce store (_seen_nonces) is in-memory and resets on restart, a captured
        # nan-stamped request replays after a restart. Reject non-finite at the
        # ingress, the way every amount is (test_security_audit's U invariant).
        return False, "bad timestamp"
    if abs((now if now is not None else time.time()) - ts) > WINDOW_S:
        return False, "signature outside the %d s window" % WINDOW_S
    if not nonce:
        return False, "nonce reused or missing"
    if not cov.verify_operator_signature(pubkey_pem, method, path, body or b"", nonce, ts, signature_b64 or ""):
        return False, "signature does not verify"
    # A444: verify FIRST (an unverified request never consumes a nonce), then ONE atomic check-and-record in a
    # store that is durable and shared across this checkout's processes; a reused nonce is refused here.
    if not nonce_check_and_record(pubkey_pem, nonce, ts, seen=seen, now=now):
        return False, "nonce reused or missing"
    return True, who


def record_decision(day, plan_sha256, decision, note, signer, pubkey_pem, path=None):
    row = {"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "date": day, "plan_sha256": plan_sha256,
           "decision": decision, "note": (note or "")[:500], "signer": signer,
           "pubkey_sha256": hashlib.sha256(_norm(pubkey_pem).encode()).hexdigest()[:16]}
    path = path or APPROVALS
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # A579: a decision written after a torn line joined that line and was lost, and a lost decline leaves the approval
    # before it standing. The line starts on its own, and is read back before anyone is told it is on record.
    line = json.dumps(row, ensure_ascii=False)
    with open(path, "ab+") as fh:
        fh.seek(0, os.SEEK_END)
        if fh.tell():
            fh.seek(-1, os.SEEK_END)
            if fh.read(1) != b"\n":
                line = "\n" + line
        fh.write((line + "\n").encode("utf-8"))
        fh.flush()
        os.fsync(fh.fileno())
    with open(path, "rb") as fh:
        if line.strip().encode("utf-8") not in (ln.strip() for ln in fh):
            raise OSError("the decision was written and does not read back")
    return row


def decision(day, plan_sha256, path=None):
    """The LAST decision recorded for this plan: ('approve'|'decline'|None, row|None)."""
    last = None
    try:
        with open(path or APPROVALS, encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("date") == day and r.get("plan_sha256") == plan_sha256 and r.get("decision") in ("approve", "decline"):
                    last = r
    except OSError:
        pass
    return (last["decision"], last) if last else (None, None)


def handle_decision(body_bytes, who, pubkey_pem, plan_dir=None, approvals=None):
    """The route's logic, testable without a server: (http status, payload)."""
    try:
        data = json.loads(body_bytes.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return 400, {"status": "error", "message": "body is not JSON"}
    day, sha, dec = str(data.get("date", "")), str(data.get("plan_sha256", "")), str(data.get("decision", ""))
    if dec not in ("approve", "decline"):
        return 400, {"status": "error", "message": "decision must be approve or decline"}
    plan = load(day, plan_dir)
    if not plan:
        return 404, {"status": "error", "message": "no plan for %s" % day}
    if plan["sha256"] != sha:
        return 409, {"status": "error", "message": "the plan changed since it was read; read it again"}
    try:
        row = record_decision(day, sha, dec, data.get("note", ""), who, pubkey_pem, approvals)
    except OSError as e:
        return 500, {"status": "error", "message": "NOT recorded (%s): send it again" % str(e)[:120]}
    return 200, {"status": "success", "decision": row}


def approved(day=None, plan_dir=None, approvals=None):
    day = day or today()
    plan = load(day, plan_dir)
    if not plan:
        return False, "no plan written for %s" % day
    d, row = decision(day, plan["sha256"], approvals)
    if d == "approve":
        return True, "approved by %s at %s" % (row.get("signer"), row.get("t"))
    if d == "decline":
        return False, "declined by %s at %s%s" % (row.get("signer"), row.get("t"), (": " + row["note"]) if row.get("note") else "")
    return False, "no decision recorded for today's plan (%s)" % plan["sha256"][:12]


def gate_reasons(now=None, plan_dir=None, approvals=None):
    ok, why = approved(today(now), plan_dir, approvals)
    return [] if ok else ["no approved daily plan for %s: %s (ops/daily_plan; python covenant_daily_plan.py --approve)" % (today(now), why)]


# ---------------------------------------------------------------- the phone's heartbeat (2026-09-12)

CHECKINS = os.path.join(HERE, "ops", "phone_checkins.jsonl")
SILENT_AFTER_S = 3600          # a phone that reported within a day and then went quiet this long is an alert


# ---------------------------------------------------------------- his AI apps, and the teacher's queue (2026-09-19)
#
# "give access to all my ai apps to learn from each. Have the phone app cross
# reference all of them for student training" / "train students on all
# you've learned in our relationship together". Two files, both under ops/
# and both gitignored -- this repository is public, and nothing personal is
# ever tracked (his standing line):
#   ops/chat/phone/<pkg>.jsonl  -- the phone's AI-app chat lines, as memory
#   ops/teacher_queue.jsonl     -- texts waiting for the TEACHER to label
# The queue is the honest path to the students: their own verdicts are not
# labels (A159), the teacher's are. Consuming the queue in the nightly is the
# next pass; this writes it. Both paths take COVENANT_* overrides for tests.
CHATS_DIR = os.path.join(HERE, "ops", "chat", "phone")
TEACHER_QUEUE = os.path.join(HERE, "ops", "teacher_queue.jsonl")
AI_CHATS_MAX_LINES, AI_CHATS_LINE_CAP = 200, 600
# NO ROW CAP (2026-09-25). This writer counted every line ever written, consumed or
# not, and stopped appending at 5,000. The nightly consumes by line offset
# (covenant_teacher_queue: 96 consumed of 5,000 on 2026-09-25), so the cap closed the
# queue for good the moment the 5,000th line landed -- 11:13:47 that day -- and every
# lesson after it was dropped while the queue still held 4,904 rows waiting. His words
# the same morning: "finish this without adding any new restrictions" and "ensure we
# using pc tetsu for as much as we can so he learns". The file is gitignored and grows
# by the size of what is said to Tetsu; nothing here drops a row.


# HIS WORDS STAY HERE (A592, 2026-12-24, his words: "we were trying to train them off the phone. Do vice
# versa now"). The code is public; his personal data and private chats stay on his own machines. So:
#   * a phone's chat lines are kept in CHATS_DIR and no longer reach the queue (record_ai_chats);
#   * only a row whose source is on PUBLIC_SOURCES is ever carried to the teacher (covenant_teacher_queue).
#     Every other source is private, an unknown or missing one too: a new writer has to be added here, by
#     someone who has checked that everything it writes is already public.
# This replaces, for what leaves, the A166 and A263 rule that unmarked rows ride to the panel.
PUBLIC_SOURCES = re.compile(r"own-work:A\d+[a-z]?"            # entries of docs/KNOWN_ISSUES.md, which is published
                            r"|feed:[a-z0-9-]+", re.ASCII)    # digests of open sources (covenant_feed.TOPICS)


def may_leave(row):
    """Whether a queue row may be carried off this machine: not marked private, and from a source known to be public."""
    return (isinstance(row, dict) and not is_private(row)
            and PUBLIC_SOURCES.fullmatch(str(row.get("source") or "")) is not None)


# WHERE THE TEACHER IS (A263, 2026-10-05). The queue is read by covenant_teacher_queue.consume,
# which hands each row's text to covenant_teacher_panel.panel_judge -> covenant_github_judge: a
# workflow_dispatch input on the PUBLIC repository, whose judge.yml writes the model's answer to
# the job summary, which a public repository renders publicly. That is the A128 route. A row a
# caller marks private ({"private": True}, exactly True) is therefore never written to the queue:
# it goes to the queue's local twin, <queue>.withheld.jsonl -- gitignored, read by nothing that
# sends -- with the reason, so it is recorded and never silently dropped. Releasing one to the
# teacher is a person moving that line into the queue by hand. Unmarked rows are queued as before,
# and may_leave (A592, above) decides which of them the consumer may carry.
PRIVATE_REASON = "private: answered on this machine; withheld from the teacher panel, which runs on the public repository's runner (A263)"


def is_private(row):
    """A row is private only when it says so with an explicit True. One predicate for the writer and the consumer."""
    return isinstance(row, dict) and row.get("private") is True


def teacher_withheld_path(queue_path=None):
    """The withheld twin of a queue path: beside it, so a suite that redirects the queue redirects this too."""
    q = queue_path or os.environ.get("COVENANT_TEACHER_QUEUE") or TEACHER_QUEUE
    return os.path.splitext(q)[0] + ".withheld.jsonl"


def teacher_withhold(rows, reason=PRIVATE_REASON, queue_path=None):
    """Record rows that are NOT carried to the teacher, each with the reason. Returns how many."""
    path = teacher_withheld_path(queue_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    n = 0
    with open(path, "a", encoding="utf-8") as fh:
        for r in rows:
            text = str(r.get("text", ""))[:4000].strip()
            if not text:
                continue
            fh.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "text": text,
                                 "source": str(r.get("source", ""))[:80], "withheld": str(reason)[:240]},
                                ensure_ascii=False) + "\n")
            n += 1
    return n


def teacher_queue_append(rows, path=None):
    """Append (text, source) rows for the teacher. Every row is kept; none is dropped.
    A row marked {"private": True} is recorded in the withheld twin instead (A263).
    Returns the number QUEUED."""
    path = path or os.environ.get("COVENANT_TEACHER_QUEUE") or TEACHER_QUEUE
    held = [r for r in rows if is_private(r)]
    if held:
        teacher_withhold(held, queue_path=path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    kept = 0
    with open(path, "a", encoding="utf-8") as fh:
        for r in rows:
            if is_private(r):
                continue
            text = str(r.get("text", ""))[:4000].strip()
            if not text:
                continue
            fh.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "text": text,
                                 "source": str(r.get("source", ""))[:80]}, ensure_ascii=False) + "\n")
            kept += 1
    return kept


# SCREEN CLUTTER (2026-09-26, his words: "filter the screen clutter too"). Measured over the
# 5,709 lines captured by then: 94 status lines ("Generating...", "Tinkering...", "· still
# thinking…") and 7 input prompts ("Type / for commands", "Ask anything") -- furniture, not
# anything a person said -- and 7 % of lines repeated, the same chat re-rendered each time an
# app was reopened. Status and prompt lines are dropped; a line already recorded for that app
# is not recorded or queued again (the first copy stays, so nothing new is lost).
_CLUTTER_STATUS = re.compile(r"^[·•\s]*[A-Za-z][A-Za-z '\-]{0,38}(\.\.\.|…)$")
_CLUTTER_PROMPT = re.compile(r"(?i)^(type / for commands|queue a message…?|message \w+|ask anything|"
                             r"reply to \w+…?|write a message|send a message)\W*$")


def is_screen_clutter(text):
    t = str(text or "").strip()
    return bool((_CLUTTER_STATUS.match(t) and len(t.split()) <= 4) or _CLUTTER_PROMPT.match(t))


def _recorded_texts(path):
    seen = set()
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    seen.add(json.loads(line).get("text", ""))
                except ValueError:
                    continue
    except OSError:
        pass
    return seen


def record_ai_chats(body_bytes, who, chats_dir=None):
    """A signed batch of AI-app chat lines from a phone. Only the named fields are
    kept, capped; the batch is bounded; everything else is dropped unread. Screen
    clutter and lines already recorded for that app are skipped and counted. They
    are kept on this machine only: not queued for the teacher (A592)."""
    try:
        data = json.loads(body_bytes.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return 400, {"status": "error", "message": "body is not JSON"}
    if not isinstance(data, dict) or not isinstance(data.get("lines"), list):
        return 400, {"status": "error", "message": "body needs a lines list"}
    chats_dir = chats_dir or os.environ.get("COVENANT_CHATS_DIR") or CHATS_DIR
    os.makedirs(chats_dir, exist_ok=True)
    recorded, per_file, seen, skipped = 0, {}, {}, {"clutter": 0, "repeat": 0}
    for r in data["lines"][:AI_CHATS_MAX_LINES]:
        if not isinstance(r, dict):
            continue
        text = str(r.get("text", ""))[:AI_CHATS_LINE_CAP].strip()
        pkg = "".join(ch for ch in str(r.get("pkg", ""))[:80] if ch.isalnum() or ch in "._-") or "unknown"
        if not text:
            continue
        if is_screen_clutter(text):
            skipped["clutter"] += 1
            continue
        if pkg not in seen:
            seen[pkg] = _recorded_texts(os.path.join(chats_dir, pkg + ".jsonl"))
        if text in seen[pkg]:
            skipped["repeat"] += 1
            continue
        seen[pkg].add(text)
        row = {"t": r.get("t") if isinstance(r.get("t"), (int, float)) else 0, "signer": who, "pkg": pkg, "text": text}
        per_file.setdefault(pkg, []).append(row)
        recorded += 1
    for pkg, rows in per_file.items():
        with open(os.path.join(chats_dir, pkg + ".jsonl"), "a", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return 200, {"status": "success", "recorded": recorded, "queued": 0, "apps": sorted(per_file),
                 "skipped_clutter": skipped["clutter"], "skipped_repeat": skipped["repeat"]}


def record_checkin(body_bytes, who, path=None):
    """One signed line from a phone: what its node says about itself. Only the
    named fields are kept; anything else in the body is dropped unread."""
    try:
        data = json.loads(body_bytes.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return 400, {"status": "error", "message": "body is not JSON"}
    if not isinstance(data, dict):
        return 400, {"status": "error", "message": "body is not an object"}
    row = {"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "at": round(time.time(), 1), "signer": who}
    for k in ("node_id", "chain_height", "peers", "app", "battery", "when"):
        if k in data:
            row[k] = data[k] if isinstance(data[k], (int, float, bool)) else str(data[k])[:80]
    # `update` (2026-09-19): the updater's last word about itself, carried from
    # the phone's actions.log. Its own cap, because 80 characters cuts the one
    # line whose whole value is the reason at the end of it -- and it was the
    # missing field when a build with a working updater was downloaded whole
    # three times and never installed, with nothing here able to say why
    # (A147). Still whitelisted, still capped, still a string: a phone cannot
    # write anything into this ledger that is not one of these keys.
    if "update" in data:
        # 600 since 2026-09-19: the phone sends its last FIVE pc-channel lines
        # joined with " || ", because the one line that found the cause of
        # every failed auto-update was also the only line, and the history
        # that would have explained the earlier failures was overwritten.
        row["update"] = str(data["update"])[:600]
    # `build` (2026-09-19): the app repository's commit, BuildConfig.GIT_SHA.
    # versionName is 0.1.<count of public-core commits>+<core sha7>, so two
    # builds of the app against one core share a versionName -- measured the
    # same day: 2068c8f and a0fd2a1 both report "0.1.597+7ffa73b". A guard
    # comparing that string cannot tell them apart; this can.
    if "build" in data:
        row["build"] = str(data["build"])[:40]
    # `installer` (2026-09-19): the package that installed this app, from
    # PackageManager.getInstallSourceInfo. Android's no-tap rule applies only
    # when the installer is updating ITSELF, so a build the browser put on
    # must ask once and the build after it should not. This field is how that
    # prediction gets checked against the phone instead of against a comment.
    if "installer" in data:
        row["installer"] = str(data["installer"])[:80]
    # tip / genesis (2026-09-28, his directive: "Verify the nodes can communicate and synchronize
    # correctly"): the phone node's last block hash and first block hash, so the daily cycle can say
    # "synchronization verified" by comparing hashes, not heights. Hex only, 64 at most; anything
    # else is dropped, never stored.
    for k in ("tip", "genesis"):
        v = data.get(k)
        if isinstance(v, str) and re.fullmatch(r"[0-9a-f]{8,64}", v):
            row[k] = v
    # cpu_ms / up_ms (2026-09-26): the app's own CPU time and uptime, so its share of the
    # battery can be measured before anything on the phone is cut. Integers only.
    for k in ("cpu_ms", "up_ms"):
        if k in data:
            try:
                row[k] = int(data[k])
            except (TypeError, ValueError):
                pass
    # pc_witness (A375 Amendment 1, 2026-10-19): the phone's OWN spiking reading of whether the PC has been
    # answering it, beside NodeService's fixed consecutive-count. The PC cannot see its own degraded link; the phone
    # can. Only a bounded, type-safe scalar subset is kept, so the phone can write nothing into this ledger but
    # these numbers. `agree=False` is the finding the /pc display surfaces.
    w = data.get("pc_witness")
    if isinstance(w, dict):
        keep = {}
        for k, caster in (("charge", float), ("theta", float), ("beats", int), ("fixed_missed", int),
                          ("spiking_silent", bool), ("fixed_silent", bool), ("agree", bool)):
            if k in w:
                try:
                    keep[k] = caster(w[k])
                except (TypeError, ValueError):
                    pass
        if keep:
            row["pc_witness"] = keep
    path = path or CHECKINS
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    out = {"status": "success", "recorded": row}
    # THE DIRECT LINE (2026-09-21, his words: "add a way to contact me direct
    # through the phone app"). The check-in's answer carries what the PC has
    # for him, and the phone's `contact_seen` marks what it has shown. A line
    # that cannot be read (module missing, state unreadable) is said and the
    # check-in still answers: the heartbeat never fails over a message.
    try:
        import covenant_contact
        out.update(covenant_contact.checkin_fields(data))
    except Exception as e:                                        # noqa: BLE001
        print("contact: the line could not be read on this check-in: %s: %s" % (type(e).__name__, str(e)[:120]), flush=True)
    # TETSU'S VOICE (2026-09-21, A174): the pitch and rate the phone should speak
    # him with ride the same answer, so a revision he makes on the PC reaches the
    # phone within a check-in. Unreadable persona: the phone keeps its last.
    try:
        import covenant_persona
        out.update(covenant_persona.checkin_fields())
    except Exception as e:                                        # noqa: BLE001
        print("persona: the voice could not be read on this check-in: %s" % type(e).__name__, flush=True)
    # THE MONEY COMFORT (2026-09-21, A187, his words: "It's not observe only,
    # it's observed till comfortable generating a profit"): whether Tetsu's
    # paper rules have reached the measured bar rides the answer, so the phone
    # can open the Coinbase app to acting only then. Unreadable: not comfortable.
    try:
        import covenant_tetsu_money
        _st = covenant_tetsu_money.status()
        out["money"] = {"comfortable": bool(_st.get("comfortable")), "why": "; ".join(_st.get("why") or [])[:200]}
    except Exception as e:                                        # noqa: BLE001
        out["money"] = {"comfortable": False, "why": "the money status could not be read: %s" % type(e).__name__}
    # THE SECOND ROAD (2026-09-21, A200, his words: "create our own native tailnet like
    # mycellium connection incase tail net goes down"): the PC's address on its local
    # network rides the answer, so the phone knows where to sign its calls to when the
    # tailnet is down. None when it cannot be read; never invented.
    try:
        import covenant_mycelium
        out["lan"] = covenant_mycelium.lan_address(5000)
    except Exception:                                             # noqa: BLE001
        out["lan"] = None
    return 200, out


def last_checkins(path=None):
    """{signer: last row} from the ledger."""
    out = {}
    try:
        with open(path or CHECKINS, encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("signer"):
                    out[r["signer"]] = r
    except OSError:
        pass
    return out


# ------------------------------------------------- the phone's BUILD (2026-09-16)
#
# The heartbeat above has always carried `app` -- the build the phone is running --
# and nothing has ever read it. That is how the phone sat on 0.1.421+70c6200 for
# two days while a newer build waited in ops/app/: the PC knew both numbers and
# never compared them. Worse, the gap is not self-closing. 70c6200 predates the
# in-app updater, so that build has never asked /app/latest and never will --
# auto-update cannot bootstrap itself, and the one install that fixes it needs a
# person and a browser. A condition only a person can clear has to be SAID, or it
# is not being managed; it is being forgotten.
#
# The alert text is deliberately stable while the facts are (A60/M-rule: the
# watchdog keys on the first 80 characters, so a changing number inside an alert
# makes every round "news"). It names the two builds and the URL to open, and it
# goes away by itself the moment the phone reports the sha it was handed.

LATEST_BUILD = os.path.join(HERE, "ops", "app", "latest.json")


def newest_build(path=None):
    """The build covenant_app_update.py last fetched, or {} if there is none."""
    try:
        with open(path or LATEST_BUILD, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) and d.get("sha7") else {}
    except (OSError, ValueError):
        return {}


def pc_tailnet_address():
    """This PC's Tailscale address, read from its own interfaces.

    Not hardcoded: the operator is told to open this URL on a phone, and a URL
    that silently rots into someone else's address is worse than no URL. Falls
    back to the hostname, which is what MagicDNS resolves anyway.
    """
    import ipaddress
    import socket
    try:
        cgnat = ipaddress.ip_network("100.64.0.0/10")
        for fam, _t, _p, _c, sa in socket.getaddrinfo(socket.gethostname(), None):
            if fam == socket.AF_INET:
                try:
                    if ipaddress.ip_address(sa[0]) in cgnat:
                        return sa[0]
                except ValueError:
                    continue
    except OSError:
        pass
    return socket.gethostname().lower()


def _core_time(sha):
    """When the public core commit `sha` was made, or None if it is not here."""
    import subprocess
    if not sha:
        return None
    try:
        p = subprocess.run(["git", "log", "-1", "--format=%cI", sha], cwd=HERE,
                           capture_output=True, text=True, timeout=60)
        if p.returncode != 0 or not (p.stdout or "").strip():
            return None
        import datetime
        return datetime.datetime.fromisoformat(p.stdout.strip()).timestamp()
    except Exception:                                            # noqa: BLE001
        return None


def build_gap(row, build=None, port=5000):
    """(alert, note): is this phone behind the newest build this PC holds?

    IT COMPARED TWO DIFFERENT REPOSITORIES (found 2026-09-16, after the install
    it nagged through). The phone reports its versionName -- "0.1.475+13b946a",
    carrying the PUBLIC core sha. This asked whether that string contained
    `sha7` from latest.json, which is the head commit of the PRIVATE app repo:
    `c0de384` is not a commit in this repository at all. Two namespaces that
    never intersect, so the answer could never be "up to date", not one second
    after a perfect install. It looked correct all morning only because the
    phone really was behind.

    My own test passed it, which is the part worth remembering: M6g's fixture
    said the phone reported "0.1.500+6953f6d" -- a version string I invented,
    containing a private-repo sha no phone has ever emitted. The fixture
    encoded the same misunderstanding as the code and confirmed it.

    Now it compares the build's OWN versionName, read out of the APK, against
    what the phone says it is running. Equal is equal. When they differ, the
    two core shas are put in commit order from this repository, and a phone
    running something NEWER than the build on disk is not behind -- it is
    ahead, which is what happens for the hour between an install and the next
    fetch. When the order cannot be established, it says so and alerts on
    nothing: an unknown is not a finding.
    """
    build = newest_build() if build is None else build
    have = str(row.get("app", "") or "")
    if not build:
        return None, "app %s (no build fetched on this PC)" % (have or "?")
    try:
        import covenant_app_update as AU
        version, core = AU.latest_version(build)
    except Exception:                                            # noqa: BLE001
        version, core = build.get("version"), build.get("core")
    sha7 = build.get("sha7", "")
    if not have:
        return None, "app unknown (newest fetched %s)" % (version or sha7)
    if not version:
        return None, ("app %s (the build on disk does not declare a version; "
                      "nothing to compare it to)" % have)
    if have == version:
        return None, "app %s -- the build this PC holds" % have

    mine = have.split("+", 1)[1] if "+" in have else ""
    t_phone, t_build = _core_time(mine), _core_time(core)
    if t_phone is None or t_build is None:
        return None, ("app %s vs build %s -- neither core can be placed in this "
                      "repository's history, so which is newer is unknown" % (have, version))
    if t_phone >= t_build:
        return None, ("app %s -- AHEAD of the build on disk (%s); the PC is what needs "
                      "to catch up, not the phone" % (have, version))
    url = "http://%s:%d/m" % (pc_tailnet_address(), port)
    behind_h = round((t_build - t_phone) / 3600.0, 1)
    return ("phone %s: running %s, and build %s is here and newer by %.1f h -- "
            "open %s on the phone and tap install"
            % (row.get("node_id") or row.get("signer") or "?", have, version, behind_h, url),
            "app %s, %s waiting (%s)" % (have, version, url))


def checkin_report(now=None, path=None):
    """(alerts, infos) for the watchdog: one info line per phone that has ever
    reported, and an ALERT for a phone that reported within a day and has
    been silent for SILENT_AFTER_S."""
    now = now if now is not None else time.time()
    alerts, infos = [], []
    for who, r in sorted(last_checkins(path).items()):
        age = now - float(r.get("at", 0))
        _gap, build_note = build_gap(r)
        line = "phone %s last seen %d min ago: height %s, peers %s, battery %s, %s" % (
            who, int(age // 60), r.get("chain_height", "?"), r.get("peers", "?"),
            r.get("battery", "?"), build_note)
        if SILENT_AFTER_S < age < 86400:
            # THE ALERT NAMES WHEN, NOT HOW LONG (2026-09-14). The watchdog keys an alert on
            # its first 80 characters and prints it again whenever that text changes, so a
            # minute count inside it made every single round "news": measured live, this one
            # line alerted and CLEARED once a minute for five hours while the phone was
            # simply switched off. That is A60's lesson exactly -- a reworded warning turning
            # a documented non-event into permanent noise. The moment the phone went quiet
            # does not change while it stays quiet, so the alert is printed once, rolled up
            # every 30 rounds, and CLEARED once when the phone comes back. The changing
            # minute count still exists, in the INFO line above, which is a heartbeat.
            alerts.append("phone %s: SILENT since %s (last: height %s) -- the node or the app stopped, or the Wi-Fi did" % (
                who, time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(float(r.get("at", 0)))), r.get("chain_height", "?")))
        else:
            infos.append(line)
    return alerts, infos


def build_report(now=None, path=None):
    """(alerts, infos): the phones whose installed build is not the newest fetched.

    Deliberately NOT part of checkin_report. That function answers one question --
    is this phone still reporting -- and D20/D20b pin its alert list exactly so a
    heartbeat cannot become a second source of noise. "You are holding a build
    older than the one on the PC" is a different question with a different life:
    it is true while the phone is switched off, it is cleared by a person rather
    than by time, and it must not stand beside a SILENT alert for the same phone.
    Two questions, two functions, two alert lists.
    """
    now = now if now is not None else time.time()
    alerts, infos = [], []
    build = newest_build()
    for who, r in sorted(last_checkins(path).items()):
        age = now - float(r.get("at", 0))
        gap, note = build_gap(r, build=build)
        if gap and age <= SILENT_AFTER_S:
            alerts.append(gap)
        elif gap:
            infos.append("phone %s is on an older build but is not reporting; nothing to do until it is back (%s)" % (who, note))
        else:
            infos.append("phone %s: %s" % (who, note))
    return alerts, infos


# ---------------------------------------------------------------- signing on this PC

def load_key(path=None):
    import covenant_unified_v8 as cov
    return cov.CovenantUnifiedMaster._load_or_create_identity(path or DEFAULT_KEY)


def pubkey_pem(key):
    from cryptography.hazmat.primitives import serialization
    return key.public_key().public_bytes(serialization.Encoding.PEM,
                                         serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def sign_headers(key, method, path, body):
    import covenant_unified_v8 as cov
    return cov.sign_operator_request(key, pubkey_pem(key), method, path, body)


def sign_json_request(key, method, path, payload, run_sha256=None):
    """Return (body bytes, headers) together, optionally authorising one script.

    A430: run_sha256 is the SHA-256 of the approved file's raw bytes, supplied
    by the operator before signing. Send the returned bytes unchanged (including
    through mycelium or spore); do not re-serialise or append a hash afterward.
    The phone signer needs the same field in its JSON before making its headers.
    Omitting the hash keeps ordinary requests unchanged; it cannot authorise RUN.
    """
    data = dict(payload)
    if run_sha256 is not None:
        if "run_sha256" in data and data["run_sha256"] != run_sha256:
            raise ValueError("conflicting run_sha256 values")
        data["run_sha256"] = run_sha256
    if "run_sha256" in data:
        digest = data["run_sha256"]
        if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise ValueError("run_sha256 must be 64 lowercase hexadecimal characters")
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    headers = sign_headers(key, method, path, body)
    headers["Content-Type"] = "application/json"
    return body, headers


def decide_locally(decision_word, note="", key_path=None, plan_dir=None, approvals=None, signers_path=None, now=None):
    """Approve or decline today's plan with this PC's node key, through the
    same verification the route applies -- one ledger, one shape."""
    import base64
    plan = load(today(now), plan_dir)
    if not plan:
        return 404, {"status": "error", "message": "no plan written for today; run --write first"}
    key = load_key(key_path)
    body = json.dumps({"date": plan["date"], "plan_sha256": plan["sha256"], "decision": decision_word, "note": note}).encode("utf-8")
    h = sign_headers(key, "POST", APPROVE_PATH, body)
    pem = base64.b64decode(h["X-Operator-Pubkey"]).decode()
    ok, who = verify_signed(pem, "POST", APPROVE_PATH, body, h["X-Operator-Nonce"], h["X-Operator-Timestamp"],
                            h["X-Operator-Signature"], signers_path, now)
    if not ok:
        return 403, {"status": "error", "message": who}
    return handle_decision(body, who, pem, plan_dir, approvals)


def main():
    import argparse
    ap = argparse.ArgumentParser(description="the day's plan, the operator's signed approval, the trader's seventh gate")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--write", action="store_true")
    g.add_argument("--show", action="store_true")
    g.add_argument("--approve", action="store_true")
    g.add_argument("--decline", action="store_true")
    g.add_argument("--pubkey", action="store_true", help="print the public key of --key, to register it")
    g.add_argument("--register-signer", nargs=2, metavar=("NAME", "PEMFILE"))
    ap.add_argument("--note", default="")
    ap.add_argument("--key", default=DEFAULT_KEY, help="the node identity key that signs (default nodeA_prod.db.key)")
    a = ap.parse_args()
    if a.write:
        write(); return 0
    if a.register_signer:
        name, f = a.register_signer
        try:
            register_signer(name, open(f, encoding="utf-8").read())
        except (OSError, ValueError) as e:
            print(e); return 2
        print("registered signer %r (%s)" % (name, SIGNERS)); return 0
    if a.pubkey:
        print(pubkey_pem(load_key(a.key)), end=""); return 0
    if a.approve or a.decline:
        code, out = decide_locally("approve" if a.approve else "decline", a.note, a.key)
        print(json.dumps(out, indent=1)); return 0 if code == 200 else 2
    plan = load()
    if not plan:
        print("no plan for today (%s); python covenant_daily_plan.py --write" % today()); return 2
    ok, why = approved()
    print(json.dumps({k: plan[k] for k in ("date", "written", "no_action_reason", "proposed_orders", "rule5", "armed", "halt", "caps", "sha256")}, indent=1))
    print("decision:", "APPROVED" if ok else "NOT APPROVED", "--", why)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

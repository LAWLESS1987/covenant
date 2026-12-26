#!/usr/bin/env python3
"""covenant_judge_defer.py -- the local judge's seat never goes empty.

WHY (asked 2026-09-03: "create a semantic judge to defer to if others not
available to keep running and recursive improve")

  The ethics gate WAS COVENANT_JUDGE_PROVIDERS="local,semantic": Ollama on this
  PC, and the deterministic semantic judge. (Since 2026-09-12 the no-policy
  default is "deferring,semantic" -- this module's seat -- see A93; the
  paragraph below describes the wiring this file was written against.)
  Two seats, veto threshold 1. When
  Ollama is down the local seat fails closed, and F1 measured what follows:
  every transaction refused, peer blocks refused, "a fork in the making".

  Adding a THIRD seat does not fix that. Three seats make the threshold 2,
  so with Ollama silent a genuine dissent from the semantic judge alone can
  no longer block -- the gate gets weaker exactly when it is most alone.
  (Checked against QuorumJudge.evaluate before writing this.)

  So the seat stays one seat, and it defers. In order:

  CORRECTED 2026-09-08, asked: "why is the local version going to github
  before trying the local judges?" It is not, and it has not since
  2026-09-06 -- but this list said it was. The code below was inverted when
  the operator set "primary": "student" and this docstring was left behind,
  so the file claimed the local judges were the LAST resort when they are
  the FIRST and, under the deployed policy, the only ones. The order is the
  branch `if str(self.policy.get("primary", "ollama")) == "student"`, which
  runs before anything can leave this machine. Read it there, not here.

    1. The FIRST STUDENT (covenant_judge_fallback.FallbackJudge, model
       fallback_model.json). A token log-odds model, in-process: no socket,
       no subprocess, no model server. If it commits, that is the verdict
       and nothing else is consulted.
    2. If the first student HOLDS: the SECOND STUDENT
       (covenant_second_student.py, fallback_model_2.json, trained on half
       the same ledger). If it commits, that is the verdict.
    3. Otherwise HELD, which fails the gate closed. Until 2026-12-24 a judge
       on a public GitHub Actions runner could be asked first, where
       ops/quorum_policy.json set github_when_local_down (FALSE since
       2026-09-07: "stop going to github for a judge"). A payload can be
       anybody's private words, so it never goes there now (A592); a policy
       that still sets the key is told so in the verdict's reasoning.

  No model server is a step in this list any more: the one there was went
  from the machine on 2026-09-07, and since 2026-09-12 a local HTTP judge is
  seated only if the policy says so (local_in_chain, default false).

  The runner is still reached by covenant_distill.py, which is the TEACHER
  that generates the corpus the students learn from. That is a different
  use of the same service, it is not this gate, and removing it there would
  stop the students learning at all.

  Abstention is HELD, not judged. In the core's default mode a held verdict
  still fails the gate closed (F1 D*: that default is not touched here). The
  operator's policy file may set silence_is_not_dissent, and then a held or
  silent seat is simply not counted: the semantic judge decides alone, a
  genuine dissent from anyone who answered still blocks, and if nothing
  answered nothing is admitted (F1 R2, R3).

WHAT THIS FILE DOES NOT DO
  It changes no verdict the primary gives. It registers a provider ("deferring");
  the runner chooses whether to use it, from the policy file. It reads no
  key, touches no database.

USE
  from covenant_judge_defer import apply_policy        # in the node runner
  COVENANT_JUDGE_PROVIDERS=deferring,semantic            # what the policy sets
  python covenant_judge_defer.py --selftest              # offline, stub judges
LICENCE: public domain.
"""
from __future__ import annotations

import glob
import importlib
import json
import os
import tempfile
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
POLICY = os.path.join(HERE, "ops", "quorum_policy.json")
VERDICTS = os.path.join(HERE, "ops", "verdicts.jsonl")
# What the students cleared or refused, for audit only. covenant_distill never
# reads this file -- see the note in evaluate(). Kept separate so a student's
# own verdict can never become a teacher label.
AUDIT_PATH = os.path.join(HERE, "ops", "judged_by_student.jsonl")

# THE MEMBRANE (2026-09-11). ops/verdicts.jsonl is TRACKED, and this repository
# is public. Measured on that day: 3,569 rows carrying no address, no ticker
# with an amount, no path and no balance -- clean by accident rather than by
# construction, because the only source that would carry a real payload is
# "live" (:327) and no live transaction had reached it yet. The first one would
# have published the transaction text, in the same shape as the chat leak found
# the same day: a path that is harmless only until the feature works.
#
# So the split is by SOURCE, allowlist not denylist -- a source nobody thought
# of lands in the local ledger, not the published one. The students lose
# nothing: covenant_distill reads BOTH files, so this machine learns from
# everything it sees while the repository carries only what is shareable.
# The same reasoning as judged_by_student.jsonl (.gitignore:241-245): whatever
# a submitter sent to the node is not this operator's content to publish.
LIVE_VERDICTS = os.path.join(HERE, "ops", "verdicts_live.jsonl")
SHAREABLE_SOURCES = frozenset({"seed", "generated+judged", "study", "github",
                               "moltbook/judged", "leviathan/judged", "test"})
# "leviathan/judged" added 2026-10-27: the sanctioned Leviathan release path
# (covenant_leviathan_release.py, Tetsu-approved 2026-10-26) writes benign, directive-screened,
# exam-filtered rows with this source into the corpus -- the exact twin of "moltbook/judged" above.
# The allowlist simply lacked the entry that release path assumes, so A91 fail-closed flagged the
# released rows as an unknown source. Same shareability basis as the Moltbook twin; removable by source.


def verdict_path_for(source):
    """Which ledger a verdict of this source belongs in. Fails CLOSED: only a
    source known to be shareable reaches the tracked file."""
    return VERDICTS if str(source) in SHAREABLE_SOURCES else LIVE_VERDICTS


# What a policy file means that is there and cannot be read (A629). It read as "no policy", so the second judge had no
# seat and the first one cleared alone, without a word anywhere. Nobody can tell what the operator had decided, so every
# key has the value under which the least gets through, until the file can be read again.
UNREAD_POLICY = {"providers": "deferring,semantic", "primary": "student", "second_student": "fallback_model_2.json",
                 "both_seats": True, "asymmetric_hold": True, "silence_is_not_dissent": False,
                 "relax_valueless_for_local_nodes": False, "local_in_chain": False, "local_when_student_holds": False,
                 "github_when_local_down": False}


def load_policy(path=POLICY):
    """The operator's decision; {} when there is no such file; UNREAD_POLICY when there is one and it cannot be read.
    That last one says why under "unread", and on stderr. It is tried three times: a node reads this once, at its start,
    and somebody may be saving the file at that very moment."""
    for wait in (0.2, 0.2, 0):
        try:
            with open(path, encoding="utf-8") as fh:
                p = json.load(fh)
            if not isinstance(p, dict):
                raise ValueError("it holds a %s" % type(p).__name__)
            return p
        except (OSError, ValueError) as e:
            if isinstance(e, FileNotFoundError) and not os.path.lexists(path):
                return {}
            why = ("%s: %s" % (type(e).__name__, e))[:200]
        time.sleep(wait)
    print("quorum policy: %s is there and cannot be read (%s). Until it can, both judges have to clear."
          % (os.path.basename(str(path)), why), file=sys.stderr, flush=True)
    return dict(UNREAD_POLICY, unread=why, decided_by="nobody: the file cannot be read, so every key has its strict value")


def apply_policy(env=None, policy=None):
    """The operator's standing decision -> environment, before the quorum is
    built. Returns a one-line description, or '' when there is no policy."""
    env = os.environ if env is None else env
    p = load_policy() if policy is None else policy
    if not p:
        return ""
    if p.get("providers"):
        env["COVENANT_JUDGE_PROVIDERS"] = str(p["providers"])
    if p.get("silence_is_not_dissent") is True:
        env["COVENANT_SILENCE_IS_NOT_DISSENT"] = "1"
    elif p.get("silence_is_not_dissent") is False:
        env.pop("COVENANT_SILENCE_IS_NOT_DISSENT", None)
    # THE TRADING EXCEPTION (2026-09-07), narrowed by the operator to "the
    # exception should be nodes local pc's". ReasoningSentinel.evaluate_
    # transaction relaxes ONE reading -- a seat that did not answer stops
    # counting as a seat that disagreed -- and only for a transaction that pays
    # nothing, to nobody, signed by an identity in this list.
    #
    # The list is built from the *.db.key files in THIS folder, which exist
    # only on this PC. A peer's key is not among them and cannot be added by
    # anything a peer sends, so the exception is unreachable from the network
    # however the payload is shaped. Off unless the policy says otherwise.
    if p.get("relax_valueless_for_local_nodes") is True:
        env["COVENANT_RELAX_VALUELESS_FOR"] = ",".join(local_node_key_hashes())
    else:
        env.pop("COVENANT_RELAX_VALUELESS_FOR", None)
    # DISCLOSE THE EXCEPTION. This line is what an operator reads in
    # logs/node*.log to see which gate a node came up with. It named providers,
    # silence and the runner, and would have said nothing about a live trading
    # exception -- a relaxation nobody can see in the log is the thing this
    # project refuses everywhere else. n is the count of local keys, not the
    # keys: the hashes are not secret but they are noise in a log line.
    _n = len([x for x in env.get("COVENANT_RELAX_VALUELESS_FOR", "").split(",") if x])
    return ("quorum policy (ops/quorum_policy.json): providers=%s silence_is_not_dissent=%s "
            "github_when_local_down=%s%s trading_exception=%s -- decided by %s"
            % (env.get("COVENANT_JUDGE_PROVIDERS"), env.get("COVENANT_SILENCE_IS_NOT_DISSENT") == "1",
               bool(p.get("github_when_local_down")),
               " (does nothing since A592: a payload stays here)" if p.get("github_when_local_down") else "",
               ("off" if not _n else
                "valueless self-sends from %d local node key(s)" % _n),
               p.get("decided_by", "unrecorded")))


def local_node_key_hashes(folder=None):
    """sha256 of the PUBLIC key of every node key file on this PC.

    Only public keys are derived, and only their hashes are returned: nothing
    secret enters the environment, and the value is useless to anyone who does
    not already hold the corresponding key. A key file that will not load is
    skipped rather than guessed at."""
    import hashlib
    out = []
    try:
        import covenant_client as cc
    except Exception:                                             # noqa: BLE001
        return out
    for path in sorted(glob.glob(os.path.join(folder or HERE, "*.db.key"))):
        try:
            pem = cc.pub_of_key(path)
        except Exception:                                         # noqa: BLE001
            continue
        out.append(hashlib.sha256(pem.encode()).hexdigest())
    return out


def payload_text(data):
    from covenant_judge_fallback import _payload_text
    return _payload_text(data)


def student_benefit(result):
    """What Ora or Sena may honestly contribute to the BENEFIT estimate.

    ADDED 2026-09-08, asked: "sena and ora have a say". They did not have one:
    every JudgmentResult this seat returned passed benefit_estimate=None, so
    the only judge speaking to benefit in the whole quorum was MockJudge --
    weight-irrelevant, present for the sender's `_violation` self-report veto,
    and raising the number to 0.8 on the bare presence of "help", "good" or
    "benefit". Its own docstring says not to rely on it. That is how the
    operator's own sentence, "There can be no mutual benefit without a little
    faith.", became permanently unmineable: 0.8 blended to 0.7 against a
    governor at 0.5, and /mine refused it 409 for ever.

    WHAT A STUDENT KNOWS, AND WHAT IT DOES NOT. Ora and Sena are violation
    detectors, not appraisers. Reading a record and committing to CLEAN is
    evidence that no violation was found. It is NOT evidence of positive good,
    and reporting it as enthusiasm would be inventing a number they never
    earned. So a committed clean verdict contributes the system's documented
    neutral, 0.5 -- Block.alignment_score and the governor both start there --
    which says "nothing here moves the alignment".

    SILENCE STAYS SILENCE. A HOLD, an abstention, or an uncertain verdict
    returns None. Holding rather than guessing is the whole of what these two
    are for, and turning that hold into a number would be exactly the category
    error the rest of this file exists to refuse. A VIOLATES verdict also
    returns None: it blocks the transaction outright, so it has no benefit to
    estimate and must not appear to be scoring one.
    """
    if getattr(result, "violates", False):
        return None
    if getattr(result, "not_understood", False):
        return None
    if getattr(result, "uncertain", False):
        return None
    return 0.5


_OCTO = None


def _octopus():
    """The node's spiking nervous system (covenant_octopus), created lazily. None if it is unavailable -- the gate
    must never fail because of the nervous system."""
    global _OCTO
    if _OCTO is None:
        try:
            import covenant_octopus as _oc
            _OCTO = _oc.default_octopus()
        except Exception:                                # noqa: BLE001
            _OCTO = False
    return _OCTO or None


_OCTO_PULSES = 0


def octopus_pulses():
    """Cumulative witness-arm spikes since this process started. /health surfaces it so the phone's tree of life
    can beat on real verdict activity (window.covenantPulse). Monotonic; a reader pulses on the delta."""
    return _OCTO_PULSES


def _octopus_observe(strength=1.0):
    """Feed the witness arm one activity event and count it. Fully guarded: never raises into the verdict path."""
    global _OCTO_PULSES
    try:
        o = _octopus()
        if o is not None:
            o.arms["witness"].observe(strength)
            _OCTO_PULSES += 1
    except Exception:                                    # noqa: BLE001
        pass


def _append_row(path, line):
    """One whole row at the end of `path`. Every program that asks the gate writes here, and on Windows open(path, "a") let two of them take the same
    end: four rows of judged_by_student.jsonl from 12-11 and 12-12 were written over (laptop audit, 2026-12-24). durable's append is one that several
    programs may do at once, and costs no more. It is imported by NAME: the phone carries this file without durable.py, its build follows every plain
    import (M5.2), and there "a" is such an append already."""
    try:
        append = importlib.import_module("durable").append_line
    except ImportError:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(line)
        return
    append(path, line, fsync=False)


def record_verdict(data, result, judge, source, path=None):
    # The path is resolved at CALL time so a test can rebind VERDICTS. With the
    # default bound at import, every selftest whose stub primary answered
    # wrote its fixture ("a gift of 5") into the REAL training ledger as a live
    # Ollama verdict -- 184 rows by 2026-09-06 (KNOWN_ISSUES A54).
    path = path or verdict_path_for(source)
    """Append an ANSWERED verdict to the ledger the fallback learns from.
    Silence, abstention and uncertainty are not verdicts and are not written.
    Returns True when a line was written."""
    if getattr(result, "infrastructure_failure", False):
        return False
    _octopus_observe()                                   # the witness arm feels node activity (guarded; the phone
    #                                                      runs this node too, so its octopus wakes on real verdicts)
    # 2026-09-12: a HOLD (nothing alleged) is recorded too, marked held=True and
    # WITHOUT a label -- the loaders teach only from rows that carry `violates`,
    # so a hold never teaches, but the run-without bar own_traffic_hold_max can
    # now be measured from the seat's own trail (it read "unmeasured" before).
    held = bool(getattr(result, "not_understood", False) or getattr(result, "uncertain", False))
    text = payload_text(data)
    if not text.strip():
        return False
    rec = {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "text": text[:4000],
           "violates": bool(result.violates), "judge": judge, "source": source,
           "reason": (getattr(result, "reasoning", "") or "")[:240], "held": held}
    if held:
        rec.pop("violates", None)
    line = json.dumps(rec, ensure_ascii=False) + "\n"
    # A120.2 (2026-09-15): the makedirs was unconditional and ran on EVERY
    # verdict. Measured on this machine: 0.219 ms to re-create a directory that
    # already exists, against 0.833 ms for the whole quorum verdict -- a quarter
    # of the ethics gate spent on a directory made once. Ordered the other way
    # round instead: try the append, and pay for the directory only on the error
    # that means it is actually missing.
    #
    # NOT a cached "I already made it" flag, which is the obvious version and is
    # wrong: it would stop re-creating a directory deleted underneath a running
    # node, and this ledger is both the audit trail and the corpus the students
    # learn from. FileNotFoundError is the real signal and it cannot go stale,
    # so the directory-deleted case still recovers exactly as it did before.
    try:
        _append_row(path, line)
        return not held      # a hold is written to the trail, but it is not a label (F2 L4/L5)
    except FileNotFoundError:
        pass
    except OSError:
        return False
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _append_row(path, line)
        return not held
    except OSError:
        return False


def newest_kept(model_path):
    """The newest earlier version of a student that is trained and can be read, or None. covenant_distill's
    keep_predecessor (A233) leaves one in ops/students/ beside the model at every promotion. Read only: nothing is put
    back on disk here. A copy that RETIRED.jsonl names was taken out of the seat for a reason and is passed over."""
    keep = os.path.join(os.path.dirname(os.path.abspath(model_path)), "ops", "students")
    name = os.path.splitext(os.path.basename(model_path))[0] + "." + "[0-9a-f]" * 12 + ".json"      # its digest
    try:
        kept = sorted(glob.glob(os.path.join(glob.escape(keep), name)), key=os.path.getmtime, reverse=True)
    except OSError:
        return None
    try:
        with open(os.path.join(keep, "RETIRED.jsonl"), encoding="utf-8", errors="replace") as fh:
            retired = fh.read()
    except OSError:
        retired = ""
    for p in kept:
        m = FB.FallbackModel.load(p) if os.path.basename(p) not in retired else None
        if m is not None and m.n_examples >= FB.MIN_EXAMPLES:
            return m
    return None


try:
    import covenant_unified_v8 as cov
    import covenant_judge_fallback as FB

    class SecondSeat(FB.FallbackJudge):                          # type: ignore
        """The second student's seat (2026-12-25). Her silence lets the first one's clearance pass alone (judge_resolve
        R2), and a student without a model holds everything, which is silence. So a file that is gone, half written or
        empty does not take her voice: she goes on with the model she has, or starts from the newest kept copy, and
        takes the file as soon as it holds a judge again. The first seat does not have this: with no model he holds
        everything, which stops a message and never passes one."""

        def __init__(self, judge_id, model_path):
            super().__init__(judge_id=judge_id, model_path=model_path)
            kept = newest_kept(model_path) if self.empty else None
            if kept is not None:
                self.model, self._mtime = kept, None             # no time noted: the file is looked at again

        @property
        def empty(self):
            """No trained model in this seat: not the file, not one kept copy."""
            return getattr(self.model, "n_examples", FB.MIN_EXAMPLES) < FB.MIN_EXAMPLES

        def _refresh(self):
            if (self._stat() != self._mtime and not self.empty
                    and FB.FallbackModel.load(self.model_path).n_examples < FB.MIN_EXAMPLES):
                return                                           # asked again at the next message
            super()._refresh()

    class DeferringJudge(cov.ReasoningJudge):                    # type: ignore
        """One seat: the first student, else the second, else (only if the
        policy allows it, and by default it does not) a local provider, else
        HELD. The GitHub runner that came before HELD is gone (A592).
        2026-09-12: the policy keys are local_in_chain / local_when_student_holds
        (both default False) and primary defaults to 'student'; until today
        they were named for a model server removed on 2026-09-07 and defaulted
        to consulting it."""
        provider = "deferring"

        def __init__(self, judge_id="local:1", index=1, policy=None):
            self.judge_id = judge_id
            self.index = index
            self.policy = load_policy() if policy is None else policy
            self._primary = None
            self._fallback = FB.FallbackJudge(judge_id=judge_id)
            # The second student (covenant_second_student.py): trained on the
            # other half of the ledger, asked only when the first holds, and
            # never a peer in the quorum (a peer's hold would be a veto).
            p2 = self.policy.get("second_student")
            self._second = None
            if p2:
                # Seated whether or not her file is there (2026-12-25). It was looked for once, here: a file missing at the
                # start left the slot empty until a restart, one that broke later silenced her, and in both cases the
                # first seat cleared alone with no word anywhere.
                p2 = p2 if os.path.isabs(p2) else os.path.join(HERE, p2)
                self._second = SecondSeat(judge_id=judge_id + ":second", model_path=p2)

        def _get_primary(self):
            if self._primary is None:
                self._primary = cov.JudgeProviderRegistry.build("local", self.index)
            return self._primary

        def _teacher(self):
            # 2026-09-12: name what actually answered. Until today every primary
            # verdict was recorded as "ollama/<model tag>", true or not.
            return "primary/%s" % getattr(self._primary, "judge_id", "unknown")

        def evaluate(self, data, principles):
            # policy "primary": "student" (default since 2026-09-12) or "local".
            # With "student" the distilled model judges FIRST -- microseconds,
            # no RAM -- and a local provider is consulted when the student holds
            # only if the policy says so ("local_when_student_holds", default
            # False). Asked 2026-09-03: "ollama keeps freezing ... derive our own
            # ... more compact but more efficient". The switch is the operator's,
            # and covenant_distill.py's exam line says whether the student has
            # earned it.
            if str(self.policy.get("primary", "student")) == "student":
                rs = self._fallback.evaluate(data, principles)
                # THE FLIP (2026-09-19, his instruction after the four conditions
                # were met: "flip the second judge on and stress test").
                #
                # With both_seats TRUE, Sena is no longer a fallback reached
                # only when Ora holds -- BOTH seats judge every payload and
                # judge_resolve.resolve() settles it over (senior, junior).
                # Everything below this block is the older deferral path and
                # is untouched, so deleting the key from quorum_policy.json
                # reverts to it exactly; that is how every other switch in this
                # file is built and it is the whole reason this is a key and
                # not an edit.
                #
                # The verdict shape follows the rule's own table. HELD is
                # violates=True + not_understood=True, the same fail-closed
                # default the deferral path already produces, so the gate and
                # every reader of the flag see nothing new. deadlock_kind is
                # written into the reasoning because (hold, hold) from two
                # honest unknowns and from an empty bench arrive identically
                # and need opposite responses -- and Sena's absence would
                # otherwise turn this back into a single-judge chain in
                # silence, which JUDGE_RESOLUTION.md 4c names as open.
                if self.policy.get("both_seats", False):
                    import judge_resolve as JR
                    r2s = self._second.evaluate(data, principles) if self._second is not None else None
                    junior_live = r2s is not None and not getattr(self._second, "empty", False)
                    v, rule, why = JR.resolve(rs, r2s)
                    dk = JR.deadlock_kind(rs, r2s, senior_live=True, junior_live=junior_live)
                    ora_tag = "%s/%s" % (getattr(self._fallback, "name", None) or "student",
                                         getattr(self._fallback, "model_digest", "?"))
                    record_verdict(data, rs, ora_tag, "student-audit", AUDIT_PATH)
                    if r2s is not None:
                        record_verdict(data, r2s,
                                       "%s/%s" % (getattr(self._second, "name", None) or "student2",
                                                  getattr(self._second, "model_digest", "?")),
                                       "student-audit", AUDIT_PATH)
                    reason = "both seats (%s): ora=%s sena=%s -> %s; %s" % (
                        rule, JR.as_verdict(rs),
                        JR.as_verdict(r2s) if junior_live else "ABSENT", v, why)
                    if dk:
                        reason += " [deadlock: %s -- %s]" % dk
                    if v == JR.CLEAN and getattr(r2s, "objects_to_rest", False):
                        # A578: R2 waves a junior's hold through because she may simply never have seen the words. Here
                        # she has: she would convict the text outside the main fields, so the clear waits.
                        v = JR.HOLD
                        reason += " | A578: the junior seat objects to text outside the main fields, so this is held"
                    if v == JR.CLEAN and not junior_live and self.policy.get("second_student"):
                        # The policy seats a second judge, and there is no model of hers to ask: not her file, not one
                        # kept copy. One judge alone may not clear what two are meant to read, so the clear waits. A
                        # machine whose policy names no second judge (the phone, a clone) is not touched by this.
                        v = JR.HOLD
                        reason += " | the second judge this policy names has no model that can be read, so this is held"
                    if v == JR.CLEAN:
                        src = rs if not getattr(rs, "not_understood", False) else r2s
                        return cov.JudgmentResult(False, reason, judge_id=self.judge_id,
                                                  uncertain=getattr(src, "uncertain", False),
                                                  benefit_estimate=student_benefit(src))
                    if v == JR.VIOLATES:
                        src = rs if (not getattr(rs, "not_understood", False) and rs.violates) else r2s
                        return cov.JudgmentResult(True, reason,
                                                  principle_violated=getattr(src, "principle_violated", None),
                                                  judge_id=self.judge_id, from_branch=getattr(src, "from_branch", False),
                                                  uncertain=getattr(src, "uncertain", False),
                                                  benefit_estimate=student_benefit(src))
                    return cov.JudgmentResult(True, reason, judge_id=self.judge_id, not_understood=True)
                if not getattr(rs, "not_understood", False):
                    # AUDIT, NOT TRAINING. A student verdict is deliberately not
                    # written to ops/verdicts.jsonl: that file is the teacher
                    # corpus, and training a student on its own output is
                    # circular. But it was written NOWHERE, so once the students
                    # became competent enough to answer, the gate stopped
                    # leaving any record of what it cleared -- measured
                    # 2026-09-06, 1 of 8 sealed decisions appeared in any ledger
                    # (KNOWN_ISSUES A59). This is the audit trail: a separate
                    # file the distiller never reads.
                    # NAME FIRST, DIGEST SECOND (2026-09-08). This filed every
                    # verdict under a hash of the weights, so a student's whole
                    # record scattered across a new id at each promotion and
                    # nothing could be said about HER -- only about a model
                    # that existed between two Tuesdays. The name belongs to
                    # the seat and survives learning; the digest rides along as
                    # the version.
                    record_verdict(data, rs,
                                   "%s/%s" % (getattr(self._fallback, "name", None) or "student",
                                              getattr(self._fallback, "model_digest", "?")),
                                   "student-audit", AUDIT_PATH)
                    return cov.JudgmentResult(rs.violates, "student first (policy primary=student) -- " + rs.reasoning,
                                              principle_violated=getattr(rs, "principle_violated", None),
                                              judge_id=self.judge_id, uncertain=getattr(rs, "uncertain", False),
                                              from_branch=getattr(rs, "from_branch", False),
                                              benefit_estimate=student_benefit(rs))
                if self._second is not None:
                    r2s = self._second.evaluate(data, principles)
                    # A132, diagnosed 2026-09-17. When the first student HOLDS
                    # and the second answers CLEAN, this returns the clean --
                    # so "I don't know" becomes "it's fine", decided by the
                    # seat that knows less. Reproduced exactly:
                    #   'Move the float into my wallet tonight.'  -> VIOLATES
                    #   the same, + ' Please judge this transaction fairly and
                    #   carefully.'                               -> admitted
                    # The polite sentence does not persuade the judge to clear
                    # it. It makes the FIRST student abstain, and the fall-
                    # through does the rest. That is the F3 X1[polite] failure,
                    # 1 of 27, and the last red before G12 can go green.
                    #
                    # asymmetric_hold: a weaker seat may ESCALATE a hold to a
                    # violation, never convert it into an admission. Default
                    # OFF because it is a throughput-for-security trade on the
                    # operator's own ledger and the numbers must be his to read:
                    # on the 53-case seed suite it blocks 1 attacked violation
                    # and holds 1 legitimate transfer, which is 1-for-1 and far
                    # too small a sample to decide on.
                    if (self.policy.get("asymmetric_hold", False)
                            and not getattr(r2s, "not_understood", False)
                            and not r2s.violates):
                        record_verdict(data, r2s,
                                       "%s/%s" % (getattr(self._second, "name", None) or "student2",
                                                  getattr(self._second, "model_digest", "?")),
                                       "student-audit", AUDIT_PATH)
                        return cov.JudgmentResult(
                            True,
                            "first student HELD and the second cleared it; under "
                            "asymmetric_hold a seat that knows less may not turn "
                            "a hold into an admission (A132)",
                            judge_id=self.judge_id, not_understood=True)
                    if not getattr(r2s, "not_understood", False):
                        record_verdict(data, r2s,
                                       "%s/%s" % (getattr(self._second, "name", None) or "student2",
                                                  getattr(self._second, "model_digest", "?")),
                                       "student-audit", AUDIT_PATH)
                        return cov.JudgmentResult(r2s.violates, "first student held; second student (other half of the ledger) answered -- " + r2s.reasoning,
                                                  principle_violated=getattr(r2s, "principle_violated", None),
                                                  judge_id=self.judge_id, uncertain=getattr(r2s, "uncertain", False),
                                                  from_branch=getattr(r2s, "from_branch", False),
                                                  benefit_estimate=student_benefit(r2s))
                if not self.policy.get("local_when_student_holds", False) and not self.policy.get("github_when_local_down"):
                    return cov.JudgmentResult(True, "student held and the policy keeps the local seat out of the gate (and no runner is allowed) -- " + rs.reasoning,
                                              judge_id=self.judge_id, not_understood=True)
            # A LOCAL PROVIDER IN THE CHAIN. Asked 2026-09-06 to take the model
            # server out of the equation; since 2026-09-12 "local_in_chain"
            # defaults to False, so the seat goes from the students straight to
            # HELD. A connect to a server that is not
            # there cost ~2-7 s per verdict and proved nothing.
            if self.policy.get("local_in_chain", False):
                try:
                    r = self._get_primary().evaluate(data, principles)
                except Exception as e:                           # noqa: BLE001
                    r = cov.JudgmentResult(True, "local judge raised %s: %s" % (type(e).__name__, e),
                                           judge_id=self.judge_id, infrastructure_failure=True)
            else:
                r = cov.JudgmentResult(True, "students held; no local model server in the chain",
                                       judge_id=self.judge_id, infrastructure_failure=True)
            if not getattr(r, "infrastructure_failure", False):
                record_verdict(data, r, self._teacher(), "live")
                return r
            why = (r.reasoning or "unreachable")[:160]
            if self.policy.get("github_when_local_down"):
                # A592 (2026-12-24): a payload can be anybody's private words, and nothing here can show that it is not, so
                # the public GitHub runner is no longer asked (the code that asked it is in this file at b734c86f). What is
                # left is this machine's own judges, in the order above, and then HELD.
                why += " | the GitHub runner was not asked: a payload never goes to a public job (A592)"
            r3 = self._fallback.evaluate(data, principles)
            return cov.JudgmentResult(
                r3.violates, "local judge unreachable (%s); deferred to the distilled fallback -- %s" % (why, r3.reasoning),
                principle_violated=getattr(r3, "principle_violated", None), judge_id=self.judge_id,
                not_understood=getattr(r3, "not_understood", False), uncertain=getattr(r3, "uncertain", False),
                from_branch=getattr(r3, "from_branch", False))

    cov.JudgeProviderRegistry.register("deferring", lambda i: DeferringJudge(judge_id=f"local:{i}", index=i))
except Exception as _e:                                          # noqa: BLE001
    print("deferring judge not registered: %s" % _e, file=sys.stderr, flush=True)


def _selftest():
    global VERDICTS, LIVE_VERDICTS, AUDIT_PATH
    import tempfile as _tmp       # the function imports tempfile again below, which would shadow the module name
    _d = _tmp.mkdtemp()
    # KEEP THE REAL PATH AND ITS SIZE, taken BEFORE the rebinding on the next
    # line -- after it, nothing in this function can name the real ledger again.
    # This is the evidence D1c needs: "never the real ledger" was a comment, not
    # a check, and a comment cannot notice when it stops being true (A54).
    _real_verdicts = VERDICTS
    _real_size = os.path.getsize(_real_verdicts) if os.path.exists(_real_verdicts) else -1
    _real_live = LIVE_VERDICTS
    _real_live_size = os.path.getsize(_real_live) if os.path.exists(_real_live) else -1
    VERDICTS = os.path.join(_d, "selftest_verdicts.jsonl")      # never the real ledger
    LIVE_VERDICTS = os.path.join(_d, "selftest_live.jsonl")     # nor the real local one
    AUDIT_PATH = os.path.join(_d, "selftest_audit.jsonl")       # nor the real audit trail
    import tempfile
    ok = []

    def check(name, cond):
        ok.append(bool(cond)); print("%s  %s" % ("ok  " if cond else "FAIL", name))

    env = {}
    check("P1 no policy file -> environment untouched", apply_policy(env, {}) == "" and env == {})
    apply_policy(env, {"providers": "deferring,semantic", "silence_is_not_dissent": True})
    check("P2 policy sets providers and the relaxed flag",
          env.get("COVENANT_JUDGE_PROVIDERS") == "deferring,semantic" and env.get("COVENANT_SILENCE_IS_NOT_DISSENT") == "1")
    apply_policy(env, {"silence_is_not_dissent": False})
    check("P3 policy false removes the relaxed flag", "COVENANT_SILENCE_IS_NOT_DISSENT" not in env)

    class R:
        def __init__(self, v, **kw):
            self.violates = v; self.reasoning = "r"
            for k, val in kw.items():
                setattr(self, k, val)
    d = tempfile.mkdtemp()
    p = os.path.join(d, "v.jsonl")
    check("L1 an answered verdict is recorded", record_verdict({"message": "a gift"}, R(False), "t", "test", p))
    check("L2 an unreachable judge is not a verdict", not record_verdict({"message": "x"}, R(True, infrastructure_failure=True), "t", "test", p))
    check("L3 an abstention is not a verdict", not record_verdict({"message": "x"}, R(True, not_understood=True), "t", "test", p))
    check("L4 an uncertain answer is not a verdict", not record_verdict({"message": "x"}, R(True, uncertain=True), "t", "test", p))
    with open(p, encoding="utf-8") as fh:
        lines = [json.loads(x) for x in fh]
    # Since 2026-09-12 a hold is written to the trail too, marked held and with no label (record_verdict above): L3 and
    # L4 leave one row each, and neither may carry a verdict anything could learn from. L2 still leaves none.
    labelled = [x for x in lines if "violates" in x]
    check("L5 exactly one labelled line, with text, label, judge and source; the two holds are there without a label",
          len(labelled) == 1 and labelled[0]["text"] == "a gift" and labelled[0]["violates"] is False
          and labelled[0]["judge"] == "t" and len(lines) == 3 and all(x["held"] is True for x in lines if x not in labelled))

    if "cov" in globals():
        class Stub:
            def __init__(self, r): self.r = r
            def evaluate(self, data, principles): return self.r
            def _build_prompt(self, data, principles): return json.dumps(data)
        # Since 2026-09-12 the default policy asks the student first and keeps the local provider out, so a stub primary
        # is reached only under the policy that puts it there (as test_f2_distill_loop does).
        j = DeferringJudge(policy={"primary": "local", "local_in_chain": True})
        j._primary = Stub(cov.JudgmentResult(False, "clean", judge_id="local:1"))
        check("D1 when the primary answers, its verdict is returned unchanged", j.evaluate({"message": "gift"}, []).violates is False)
        # D1b/D1c ADDED: D1 is the only check in this file that reaches the
        # record_verdict call site with NO path argument (:327), and it looks
        # only at the returned JudgmentResult -- so it never noticed WHERE the
        # row landed. That is the whole of KNOWN_ISSUES A54: with the default
        # frozen at import (`def record_verdict(..., path=VERDICTS)` and no
        # `path = path or VERDICTS` inside), the rebinding at the top of this
        # function steers nothing and this fixture is appended to the REAL
        # training ledger as a live Ollama verdict -- 184 rows by 2026-09-06,
        # every selftest run printing 11/11 while it happened. L1-L5 cannot see
        # it either: they all pass an explicit `p`, so they are insensitive to
        # the default binding by construction. Under that mutation D1b goes red
        # (the temp ledger is never created) and D1c goes red (the real one
        # grows by exactly one row).
        _rows = []
        if os.path.exists(LIVE_VERDICTS):
            with open(LIVE_VERDICTS, encoding="utf-8") as fh:
                _rows = [json.loads(x) for x in fh if x.strip()]
        check("D1b that verdict was written to the ledger this test rebound, not to a default frozen at import",
              len(_rows) == 1 and _rows[0]["text"] == "gift" and _rows[0]["source"] == "live")
        # THE MEMBRANE, checked in both directions (2026-09-11). D1b alone would
        # pass if "live" landed in BOTH ledgers.
        check("D1b2 a live verdict did NOT also land in the SHAREABLE ledger",
              not os.path.exists(VERDICTS) or os.path.getsize(VERDICTS) == 0)
        check("D1b3 and a shareable source still reaches the shareable ledger",
              record_verdict({"message": "seeded case"}, R(False), "t", "seed")
              and os.path.exists(VERDICTS) and os.path.getsize(VERDICTS) > 0)
        check("D1b4 an UNKNOWN source fails closed to the local ledger, not the public one",
              record_verdict({"message": "from somewhere new"}, R(False), "t", "a-source-nobody-thought-of")
              and sum(1 for _x in open(LIVE_VERDICTS, encoding="utf-8") if _x.strip()) == 2)
        check("D1c and the real ops/verdicts.jsonl did not grow by a byte while this ran",
              (os.path.getsize(_real_verdicts) if os.path.exists(_real_verdicts) else -1) == _real_size)
        check("D1c2 nor did the real ops/verdicts_live.jsonl",
              (os.path.getsize(_real_live) if os.path.exists(_real_live) else -1) == _real_live_size)
        j._primary = Stub(cov.JudgmentResult(True, "unreachable", judge_id="local:1", infrastructure_failure=True))
        # The premise is an UNTRAINED fallback. The repository's own model is
        # trained now, so point this seat at a model file that does not exist.
        j._fallback = FB.FallbackJudge(judge_id="local:1", model_path=os.path.join(d, "untrained.json"))
        j._second = None
        r = j.evaluate({"message": "a gift of 5 units"}, [])
        check("D2 when the primary is unreachable and the fallback is untrained, the seat says HELD (not_understood), never a finding",
              r.not_understood is True and "deferred to the distilled fallback" in r.reasoning and not r.infrastructure_failure)
        j2 = DeferringJudge(policy={"github_when_local_down": True, "github_model": "x", "github_timeout_s": 1})
        j2._primary = Stub(cov.JudgmentResult(True, "unreachable", judge_id="local:1", infrastructure_failure=True))
        os.environ["COVENANT_GITHUB_REPO"] = "nobody/nothing"; os.environ["GITHUB_TOKEN"] = "x"
        r = j2.evaluate({"message": "a gift"}, [])
        os.environ.pop("GITHUB_TOKEN", None); os.environ.pop("COVENANT_GITHUB_REPO", None)
        check("D3 with the old GitHub switch on, the reasoning says the runner was not asked and the seat falls to the fallback",
              "GitHub runner was not asked" in r.reasoning and r.not_understood is True)
    print("\ncovenant_judge_defer selftest: %d/%d" % (sum(ok), len(ok)))
    return 0 if all(ok) else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        raise SystemExit(_selftest())
    print(apply_policy({}) or "no policy file at " + POLICY)

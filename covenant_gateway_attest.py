#!/usr/bin/env python3
"""covenant_gateway_attest.py -- A475 (2026-11-23): is the model behind the RTX gateway the one he agreed to?

Lawrence: "find a solution to protect the RTX gateway." The gateway on TETSU sends X-Leg-Manifest naming the sha256 of
the file it serves, and A470/A472/A474 check that name exactly against a pin approved in the tracked
ops/leg_policy.json. What that cannot see (A470's recorded limit, Codex's audit #1) is a compromised gateway that
NAMES the approved file and serves another model. This module measures the model itself, from its behaviour:

  - CANARIES. A pool of short prompts kept in private/gateway_canaries.json (untracked, so the public repository does
    not publish them). Each check samples up to PER_PASS, prioritizing pending recovery challenges,
    at temperature 0 with logprobs on.
  - FINGERPRINTS. At pin time `--record` stores, per approved manifest, each canary's greedy tokens, their logprobs
    and the top alternatives, keyed by the prompt's sha256 -- in the TRACKED ops/leg_fingerprints.json (no prompt
    text, no address), so git and the head commitment bind it beside the pin.
  - COMPARE. Same greedy tokens, each chosen token's logprob within the pin's tolerance, and at least 2 of the first
    token's top 3 alternatives the same. The tolerance is CALIBRATED per pin at record time: every canary is asked
    RECORD_RUNS times, one whose greedy tokens wobble is dropped, and tol = max(0.05, 4 x the largest run-to-run
    logprob drift), capped at 0.3. Why calibrated: the first live check (2026-11-23) held PHI on a 0.081-nat drift
    with a fixed 0.05 -- PHI had not changed; Phi-4-mini on TETSU's CPU is not bit-repeatable. That false hold is
    retired in .trash/ with its note.
  - HOLD. A mismatch is re-asked CONFIRM times; only if every re-ask mismatches too is the pin put in
    ops/gateway_attest_state.json "holds", and covenant_leg.approved() then refuses it, so the leg and that limb VOID
    before a consult is sent. An actual match on a re-ask is "unsteady". A missing reply cannot establish a match.
    Recovery requires a clean batch covering the failed challenge for the same target and fingerprint. Older holds
    without challenge identity need full coverage over bounded passes. A new pin has its own independent status.
    Unavailable probes add no new hold and cannot lift an existing one. While each target still owes recovery,
    local state keeps its first observed confirmed mismatch even when a later pass times out. The command-line
    summary excludes challenge traces and recovery identifiers. See GATEWAY-RETRY-2026-12-18.
  - ALARM. covenant_highway's detector gateway_impostor is PRESENT on any mismatch. Alarm only, no remedy: a model
    swap is a person's call (re-pin and re-record, or investigate), and auto-healing would erase the evidence.

WHAT IT CANNOT SEE. A gateway that recognises the canaries and sends only those to the real model. The pool is
private and sampled, which raises the cost, but every canary crosses TETSU, so a patient attacker there can learn
them. An independent measurement needs a key the gateway's user cannot read (a second OS account on TETSU, the
security plan's C2 -- his decision) or a reference copy of each model on another machine. Stdlib only.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_leg as LEG      # noqa: E402

FINGERPRINTS = os.path.join(HERE, "ops", "leg_fingerprints.json")
CANARIES = os.path.join(HERE, "private", "gateway_canaries.json")
STATE = LEG.ATTEST_STATE
TOL = 0.05                  # the floor; each pin's own tolerance is calibrated at record time (below)
TOL_CAP = 0.3               # over this a pin's noise is too large for logprobs to say much; tokens still decide
TIE_ASKS = 2                # A649: other questions that must match in full after one near tie
NOISE_FACTOR = 4            # tolerance = max(TOL, NOISE_FACTOR x the largest run-to-run drift seen at record time)
RECORD_RUNS = 3             # each canary asked this many times at record time; one whose tokens wobble is dropped
CONFIRM = 2                 # a mismatch is re-asked this many times; held only if every re-ask mismatches too
MAX_TOKENS = 8
TOP = 3
PER_PASS = 2
MIN_INTERVAL_S = 900
TIMEOUT_S = 60
MAX_FILE = 1 << 20


def _sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _load(path, default):
    try:
        if os.path.getsize(path) > MAX_FILE:
            return default
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, type(default)) else default
    except (OSError, ValueError):
        return default


def _save(path, obj, *, state=False):
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".attest_", dir=d)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1, sort_keys=True)
        fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())
    if state:
        LEG._attest_io(lambda: os.replace(tmp, path))
    else:
        os.replace(tmp, path)


def canaries(path=None):
    """The private prompt pool: a JSON list of strings. [] when absent."""
    raw = _load(path or CANARIES, [])
    return [p for p in raw if isinstance(p, str) and p.strip()]


def targets():
    """[(name, url, pin, model)] for every REMOTE pinned model: the leg when it is not on loopback, and each limb."""
    out = []
    if not LEG._host_is_loopback(LEG.LEG_HOST):
        out.append(("LEG", "http://%s:%d/v1/chat/completions" % (LEG.LEG_HOST, LEG.LEG_PORT), LEG._leg_pin(), None))
    try:
        import covenant_limbs as LM
        for name, c in sorted(LM.load_config().items()):
            out.append((name, c["url"], c["manifest_sha256"], c["model"] or None))
    except Exception:                                        # noqa: BLE001 -- no limbs configured is not an error
        pass
    return [t for t in out if len(t[2]) == 64]


def probe(url, pin, model, prompt, opener=None, timeout=TIMEOUT_S):
    """One canary, greedy, logprobs on. -> list of [token, logprob, [top alternatives]], or None when the gateway does
    not name PIN (nothing of that reply is read). Raises on transport errors (the caller reports unreachable)."""
    payload = {"messages": [{"role": "user", "content": prompt}], "max_tokens": MAX_TOKENS, "temperature": 0.0,
               "seed": 7, "logprobs": True, "top_logprobs": TOP, "chat_template_kwargs": {"enable_thinking": False}}
    if model:
        payload["model"] = model
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    op = opener or LEG._no_redirect
    deadline = time.monotonic() + timeout
    with op.open(req, timeout=timeout) as r:
        if LEG.manifest_hex(str(r.headers.get("X-Leg-Manifest") or "")) != pin:
            return None
        raw = LEG.read_bounded(r, deadline)
    if raw is None or len(raw) > LEG.MAX_HTTP_BYTES:
        raise TimeoutError("reply incomplete or oversize")
    d = json.loads(raw.decode("utf-8", "replace"))
    toks = (((d.get("choices") or [{}])[0].get("logprobs") or {}).get("content")) or []
    return [[str(t.get("token")), float(t.get("logprob", 0.0)),
             [str(a.get("token")) for a in (t.get("top_logprobs") or [])][:TOP]] for t in toks]


def compare(want, got, tol=TOL):
    """-> (ok, why). Same greedy tokens; each logprob within tol; first token's top alternatives overlap >= 2."""
    if not want or not got:
        return False, "empty fingerprint or reply"
    if [w[0] for w in want] != [g[0] for g in got]:
        return False, "greedy tokens differ"
    worst = max(abs(w[1] - g[1]) for w, g in zip(want, got))
    if worst > tol:
        return False, "logprob moved %.3f nats (tolerance %.2f)" % (worst, tol)
    if len(set(want[0][2]) & set(got[0][2])) < min(2, len(want[0][2])):
        return False, "first token's top alternatives differ"
    return True, "match (max logprob difference %.4f)" % worst


def record(names=None, opener=None, path=None, pool=None):
    """Store fingerprints for every canary, for each target's CURRENT pin (pin time; a person or session runs this
    beside a re-pin). Only pins the tracked policy approves are recorded. -> {name: count or error}."""
    pool = pool if pool is not None else canaries()
    if not pool:
        return {"error": "no canaries in %s" % CANARIES}
    fps = _load(path or FINGERPRINTS, {})
    fps.setdefault("note", "A475: behavioural fingerprints of the models behind the TETSU gateway, per approved "
                           "manifest. Keys are sha256 of private canary prompts; no prompt text, no address. Re-record "
                           "beside every re-pin (python covenant_gateway_attest.py --record).")
    pins = fps.setdefault("pins", {})
    report = {}
    for name, url, pin, model in targets():
        if names and name not in names:
            continue
        kind = "leg" if name == "LEG" else "limb"
        if not LEG.approved(kind, pin, name):
            report[name] = "pin not approved (or held); not recorded"
            continue
        got, noise, dropped, failed = {}, 0.0, 0, None
        for p in pool:
            runs = []
            for _ in range(RECORD_RUNS):
                try:
                    fp = probe(url, pin, model, p, opener=opener)
                except Exception as e:                       # noqa: BLE001
                    failed = "unreachable (%s)" % type(e).__name__
                    break
                if fp is None:
                    failed = "gateway does not name the pin"
                    break
                runs.append(fp)
            if failed:
                break
            if not runs[0] or any([t[0] for t in r] != [t[0] for t in runs[0]] for r in runs[1:]):
                dropped += 1                                 # its greedy tokens wobble on the real model: no use
                continue
            noise = max([noise] + [abs(a[1] - b[1]) for r in runs[1:] for a, b in zip(runs[0], r)])
            got[_sha(p)] = runs[0]
        if failed:
            report[name] = failed
            continue
        tol = min(TOL_CAP, max(TOL, round(NOISE_FACTOR * noise, 4)))
        pins[pin] = {"target": name, "recorded": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                     "runs": RECORD_RUNS, "noise": round(noise, 4), "tol": tol, "dropped_unsteady": dropped,
                     "canaries": got}
        report[name] = {"canaries": len(got), "dropped_unsteady": dropped, "noise": round(noise, 4), "tol": tol}
    _save(path or FINGERPRINTS, fps)
    return report


def near_tie(want, got, tol=TOL):
    """A649: do two replies part at a coin toss? The same words up to there within tolerance, at least one of them; then
    two words that are each among the other's top alternatives, with probabilities within the same tolerance. It proves
    nothing by itself: check() then wants two other questions answered without any difference."""
    k = next((i for i, (w, g) in enumerate(zip(want or [], got or [])) if w[0] != g[0]), 0)
    if k < 1 or any(abs(w[1] - g[1]) > tol for w, g in zip(want[:k + 1], got[:k + 1])):
        return False
    if len(set(want[0][2]) & set(got[0][2])) < min(2, len(want[0][2])):
        return False
    return want[k][0] in got[k][2] and got[k][0] in want[k][2]


def _challenge(pin, digest):
    # Opaque, pin-scoped identity. Never put prompt text, tokens or a raw prompt hash into runtime state.
    return _sha("challenge-v1:" + pin + ":" + digest)


def _reference(rec):
    return _sha(json.dumps(rec, sort_keys=True, separators=(",", ":")))


def _measure(url, pin, model, prompt, opener, want, tol, attempt):
    try:
        got = probe(url, pin, model, prompt, opener=opener)
        if got is None:
            outcome, why = "not_named", "the gateway did not name the pin"
        else:
            ok, why = compare(want, got, tol)
            outcome = "match" if ok else "near_tie" if near_tie(want, got, tol) else "mismatch"
            if outcome == "near_tie":
                why = "a near tie at one word"
    except Exception:                                    # a transport failure is not a comparison
        outcome, why = "unreachable", "probe unavailable"
    attempt["outcomes"].append(outcome)
    attempt["reasons"].append(why)
    return outcome, why


def _recovery(hold, reference, ids):
    """Pending challenge IDs by target, even when several targets share one pin.

    A pre-upgrade hold has no failed challenge recorded. Require complete coverage of the recorded
    fingerprint, in bounded batches. Missing inputs cannot be counted as successes.
    """
    if hold is None:
        return {}
    if "recovery" not in hold:
        return {hold.get("target") or "": {"reference": reference, "pending": sorted(ids)}}
    return hold["recovery"]


def check(opener=None, rng=None, now=None, force=False, pool=None, fp_path=None, state_path=None):
    """Return per-target measurements and holds. Only one sampler may publish a state at a time.

    A concurrent caller cannot overwrite a hold with evidence gathered before it. Contention is
    reported to the detector as unavailable. The OS drops this lock even if the sampler dies.
    """
    from covenant_oslock import _os_lock, _os_unlock
    path = os.path.realpath(state_path or STATE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".lock", "a+b") as fh:
        _os_lock(fh)
        try:
            return _check_locked(opener, rng, now, force, pool, fp_path, path)
        finally:
            _os_unlock(fh)


def _check_locked(opener, rng, now, force, pool, fp_path, state_path):
    # A read error is not evidence that no hold exists. Only a missing file starts a new history.
    try:
        with open(state_path, encoding="utf-8") as fh:
            if os.fstat(fh.fileno()).st_size > MAX_FILE:
                raise ValueError("oversize gateway state")
            st = json.load(fh)
    except FileNotFoundError:
        st = {}
    if not isinstance(st, dict) or not isinstance(st.get("holds", {}), dict):
        raise ValueError("invalid gateway state")
    now = time.time() if now is None else now
    if not force and st.get("at_epoch") and now - float(st["at_epoch"]) < MIN_INTERVAL_S:
        return st
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
    pool = pool if pool is not None else canaries()
    by_sha = {_sha(p): p for p in pool}
    pins = _load(fp_path or FINGERPRINTS, {}).get("pins") or {}
    holds = st.get("holds") if isinstance(st.get("holds"), dict) else {}
    rng = rng or random.SystemRandom()
    results = {}
    for name, url, pin, model in targets():
        rec = pins.get(pin) or {}
        fp = rec.get("canaries") or {}
        try:
            tol = min(TOL_CAP, max(TOL, float(rec.get("tol", TOL))))
        except (TypeError, ValueError):
            tol = TOL
        usable = [h for h in fp if h in by_sha]
        if not usable:
            results[name] = {"pin": pin, "status": "no_fingerprint",
                             "why": "no recorded fingerprint for this pin with a canary in the private pool"}
            continue
        reference = _reference(rec)
        ids = {_challenge(pin, h): h for h in fp}
        hold = holds.get(pin)
        recovery = _recovery(hold, reference, ids)
        prior = recovery.get(name)
        pending = set(prior["pending"]) if prior else set()
        if prior and (prior["reference"] != reference or not pending or
                      any(ids.get(key) not in usable for key in pending)):
            results[name] = {"pin": pin, "status": "no_fingerprint",
                             "why": "held challenge unavailable or reference changed; review required"}
            continue
        # Use the same budget. Prioritize challenges still owed, then fill any spare slots at random.
        owed = [ids[key] for key in sorted(pending)]
        selected = rng.sample(owed, min(PER_PASS, len(owed))) if owed else []
        rest = [h for h in usable if h not in selected]
        if len(selected) < PER_PASS and rest:
            selected.extend(rng.sample(rest, min(PER_PASS - len(selected), len(rest))))
        res = {"pin": pin, "status": "ok", "why": "", "attempts": [], "reference": reference}
        ties = 0
        for h in selected:                                       # grows once, by the questions a near tie asks for
            challenge = _challenge(pin, h)
            attempt = {"challenge": challenge, "outcomes": [], "reasons": []}
            res["attempts"].append(attempt)
            args = (url, pin, model, by_sha[h], opener, fp[h], tol, attempt)
            outcome, why = _measure(*args)
            res["why"] = why
            if outcome == "near_tie":
                # A649: PHI was held on and off for weeks over the last word of one question, recorded at log
                # probability -2.01 and answered at -2.06, while its ten others matched every time. One near tie asks
                # for TIE_ASKS other questions; a pin already held owes every other question. All must match in full.
                ties += 1
                left = [x for x in usable if x not in selected]
                need = len(left) if prior else TIE_ASKS
                if ties == 1 and len(left) >= need and len(usable) > TIE_ASKS:
                    selected.extend(rng.sample(left, need))
                    continue
            if outcome in ("mismatch", "near_tie"):
                again = [outcome == "near_tie" or _measure(*args)[0] in ("mismatch", "near_tie") for _ in range(CONFIRM)]
                if all(again):
                    res["status"] = "mismatch"
                    res["why"] = ("a second near tie, or too few other questions to settle the first" if outcome == "near_tie"
                                  else "%s, and on %d re-asks" % (why, CONFIRM))
                    pending.add(challenge)
                    entry = recovery.setdefault(name, {"reference": reference})
                    entry["pending"] = sorted(pending)
                    entry.setdefault("first_mismatch", {"at": stamp, "attempt": attempt})
                    holds[pin] = {"target": name, "since": (hold or {}).get("since") or stamp,
                                  "why": res["why"], "recovery": recovery}
                elif "match" in attempt["outcomes"]:
                    res["status"] = "unsteady"
                    res["why"] = "%s once; a re-ask matched" % why
                else:
                    res["status"] = "not_named" if "not_named" in attempt["outcomes"] else "unreachable"
                    res["why"] = "%s; recheck inconclusive" % why
                break
            if outcome != "match":
                res["status"] = outcome
                break
        if ties:
            res["near_ties"] = ties
            seen = st.setdefault("near_ties", {})
            seen[pin] = int(seen.get(pin) or 0) + ties
            if res["status"] == "ok":
                res["why"] = "a near tie at one word; the other questions matched in full"
        # Only a wholly clean batch earns recovery credit. Never transfer it between targets.
        if res["status"] == "ok" and prior:
            pending.difference_update(a["challenge"] for a in res["attempts"])
            if pending:
                prior["pending"] = sorted(pending)
            else:
                del recovery[name]
            if recovery:
                holds[pin]["recovery"] = recovery
            else:
                del holds[pin]
        results[name] = res
    for res in results.values():
        if res["status"] == "ok" and res["pin"] in holds:
            res.update(status="pending", why="pin still held; recovery checks incomplete")
    st = {"at": stamp, "at_epoch": now, "results": results, "holds": holds, "near_ties": st.get("near_ties") or {}}
    # Respect the smaller limit of the permission reader. Never replace a readable hold with oversized state.
    if len((json.dumps(st, indent=1, sort_keys=True) + "\n").replace("\n", os.linesep).encode()) > 262144:
        raise ValueError("gateway attestation exceeds the permission reader's size limit")
    _save(state_path, st, state=True)
    return st


def public_summary(state):
    """Keep the existing command's fields. Diagnostic trace IDs stay in the local checker state."""
    def fields(group, names):
        return {key: {k: row[k] for k in names if k in row} for key, row in state[group].items()}

    return {"at": state["at"], "results": fields("results", ("pin", "status", "why")),
            "holds": fields("holds", ("target", "since", "why"))}


if __name__ == "__main__":
    if "--record" in sys.argv:
        print(json.dumps(record([a for a in sys.argv[2:] if not a.startswith("-")] or None), indent=1))
    else:
        out = check(force="--force" in sys.argv)
        print(json.dumps(public_summary(out), indent=1))

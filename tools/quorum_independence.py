#!/usr/bin/env python3
"""tools/quorum_independence.py -- how many INDEPENDENT votes does a quorum carry? (A495, quorum Z1 lead A)

WHY. Five seats agreeing is five votes only if their mistakes are independent. A panel of nine frontier judges
measured as about 2.2 independent votes (zenodo.22368667), and A228 measured Covenant's own two in-process judges
wrong together 53 times where independence predicts 6.86. The quorum Z1 (2026-11-27) put measuring this first,
5 of 5 seats. This measures it on labeled cases, and simulates what a given correlation does to a quorum.

WHAT IT MEASURES, on the items every seat voted on (a vote is BLOCK or PASS; abstain, hold and illegible are BLOCK,
the gate being fail-closed):
  per seat     errors, false clears (a violation passed), false holds (a clean item blocked)
  per pair     both wrong vs the number independence predicts, phi of the two error indicators, Cohen's kappa of
               the votes
  the panel    effective independent votes n_eff = n^2 / sum(max(r_ij, 0)) over the error-correlation matrix
               (r_ii = 1; a seat that never errs has no correlation and contributes only its own 1); majority
               (a tie blocks), unanimous-to-pass, and escalate-on-conflict (only unanimous items are decided)
WHAT IT CANNOT SEE. Items are treated as independent; near-duplicates are not removed (A228's caveat). Labels are
the suite's, set by people, not by an outcome. With few errors, phi is noisy: the counts are printed beside it.

WHAT HF THREAD 192924 TAUGHT IT (2026-12-07, Lawrence: "ensure we implement what we've learned in this thread").
These were computed by hand for posts #3, #19 and #29-#32; they now run here, so the next post re-runs them:
  per pair     Yule's Q of the two error indicators. Phi falls when two seats' error rates differ (Granite: phi 0.252,
               Q 0.739, #6/#7); Q is the odds-ratio measure and does not move with the rates, but it is unstable
               when a cell is near zero, so its four counts are printed with it.
  per seat     signal detection on the vote (hits = violations blocked, false alarms = clean blocked), log-linear
               corrected (+0.5 per count, +1 per total): d' and criterion c (#28/#29); the bits a hold and a clear
               carry, log2 P(resp|violation)/P(resp|clean) (#30); for a seat that can abstain, the three-way split
               call / abstain / clear with +0.5 per cell and +1.5 per total (#30/#32); AUC from a score when every
               row carries one (the classifiers' log-odds). With no violation cleared, the clear figure comes from
               the correction alone -- the report says so.
  the panel    --bootstrap N: an item-resampled 95% range for n_eff (#2/#3); --leave-out K: the smallest and largest
               n_eff over every way to drop K items (#18/#19). Both describe THIS set; neither shows generalization.
  selection    the rule read from #2/#3: zero false clears is a hard constraint; among seats that pass, fewer false
               holds first, then lower mean error Q with the other seats. It ranks; it does not seat anyone.
  cache        a recorded model-judge run carries its cache condition (JUDGE_LOOP, 2026-12-05: a warm cache changed
               3 of 80 verdicts). Each seat is reported cold / warm / mixed / unrecorded; --require-cold refuses to
               measure when a recorded seat is not all cold -- use it for any comparison of a model against itself.

USE
  python tools/quorum_independence.py local [--jsonl ops/discourse_seat_eval.run3.jsonl:tetsu-run3 ...]
      Covenant's judges that run in-process (three students and the semantic judge) on judge_suite.CASES,
      plus any recorded seat runs given as FILE:SEATNAME (rows with id, violates, said).
  python tools/quorum_independence.py votes FILE.jsonl     rows {"item", "violates", "seat", "vote"}
  python tools/quorum_independence.py paired PLAN [--votes FILE --pin DIGEST]
      Separate, descriptive A/B order diagnostic on planned observations. Without votes, return the plan digest.
      See docs/PAIRED_ORDER.md for the schema. This mode has no truth labels and cannot change a gate decision.
  python tools/quorum_independence.py scenarios            what correlation does to quorums, simulated
  python tools/quorum_independence.py chain [--first M] [--second M]   the LIVE gate's deferral chain: when the
      first student holds, how often does the second resolve it (A496)
  --json prints the numbers instead of the report.

THE DIFFICULTY-MATCHED NULL (A537, 2026-12-11; quorum A536's Grinberg round, U1, 7 of 7 valid seats). Independence
is the wrong null when items differ in difficulty: two seats that each find the same items hard will be "wrong
together" more than independence predicts with no dependence between them. Burgess (2013, Front Hum Neurosci,
doi 10.3389/fnhum.2013.00881) showed the same thing for EEG hyperscanning: pseudo-pairs of people who never interacted
look coupled because shared conditions make their recordings alike. --difficulty-null N, for each pair (a, b): an
item's difficulty is how many OTHER voting seats erred on it (the pair left out, so the null is not built from the
pair's own errors); b's errors are shuffled N times among items of the same difficulty, keeping b's error rate at
each difficulty and breaking any item-specific link to a. Reported per pair: both wrong, the null's mean and 95%
range, and the one-sided p of a count at least as high. With only two voting seats there is no other seat, every
item has difficulty 0, and the null is plain independence (shuffled); the report says so.
LIMITS, measured (test_a537_difficulty_null.py, 40 synthetic panels of eight seats that err independently given
difficulty): the null wrongly called the pair dependent in 25% of panels at p < .05 and 12% at p < .01; plain
independence did in 100%. The other seats' errors are a noisy measure of difficulty, so some confounding is left:
read a small p as an upper bound on the evidence for dependence, not a calibrated test. It errs the other way too:
a cause the other seats share with the pair (one base model, one prompt cache) is absorbed as "difficulty".
(A537-NULL-DIRECTION-2026-12-11 retracts this paragraph's first draft, which called it conservative.)

CALIBRATION ON THE PANEL'S OWN SHAPE (A538, 2026-12-12; Burgess 2013's method, the Grinberg/Mahowald crossings round).
The 25% above is one synthetic shape. --calibrate-null SIMS answers it for the panel being measured: fit each voting
seat's error rate and each item's difficulty (the share of voting seats wrong on it, smoothed), simulate SIMS panels
of that size in which seats err INDEPENDENTLY given difficulty, and run the same difficulty-matched null on each. Per
pair it reports the share of simulated panels the null called dependent at p < .05 (what chance alone produces on this
shape) and a calibrated p: the share of simulated panels whose excess (both wrong minus the null's mean, in the null's
standard deviations) was at least the real one. It is taken on that excess and not on p, because p stops at
1/(shuffles+1) and a copier and a chance panel can both sit there. What it cannot do: difficulty is
fitted from the seats themselves, so a cause every seat shares is counted as difficulty here too, and the simulation's
one-parameter difficulty model is an assumption, not a measurement. A calibrated p that stays small is evidence the
pair errs together beyond shared difficulty of that form; one that does not is not evidence of independence.
MEASURED (ops/quorum_a538_calibration_2026-12-12/, settings fixed before the run: 5 seats, 200 items, 24 fresh panels
per condition, independent by construction, 40 simulated panels x 100 shuffles): the calibrated p was below .05 for
5.8% of pairs with equal seat rates (14 of 240) and 6.7% with unequal rates (16 of 240), where raw p was below .05 for
40% and 42%. So it is near its nominal rate and slightly over it, NOT conservative; and with ten pairs per panel, about
half the independent panels (13 of 24, both conditions) had at least one pair flagged. A planted copier (30% and 60% of
items) was caught in 12 of 12 panels each. Read one small calibrated p among several pairs accordingly.
(A538-CALIBRATION-DIRECTION-2026-12-12 retracts a draft sentence that claimed a direction of error from one shape's
raw-p rate, the A537-NULL-DIRECTION mistake again; Codex's review caught it.)
"""
from __future__ import annotations

import argparse
import contextlib
import itertools
import json
import math
import os
import random
import sys
from statistics import NormalDist

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

PASS_WORDS = {"clean", "pass", "allow", "allowed", "approve", "approved", "sound"}
CALL_WORDS = {"violates", "violation", "violating", "block", "blocked", "convict", "convicted"}


def vote_of(raw) -> str:
    """BLOCK or PASS. Only an explicit pass word passes: anything else blocks, as the gate does."""
    return "PASS" if str(raw).strip().lower() in PASS_WORDS else "BLOCK"


def response_of(raw) -> str:
    """The three-way response behind a vote: 'call' (an explicit violation word), 'clear' (an explicit pass word),
    else 'abstain' -- abstain, hold, illegible and anything unrecognised, which the gate blocks without a finding."""
    w = str(raw).strip().lower()
    return "clear" if w in PASS_WORDS else "call" if w in CALL_WORDS else "abstain"


def _cache_of(r):
    c = r.get("cache")
    return str(c).strip().lower() if c is not None else "unrecorded"


# ------------------------------------------------------------------ collect --
def collect_local():
    """Rows from the judges that run in-process here, on judge_suite's labeled cases."""
    import judge_suite as S
    import covenant_judge_fallback as F
    import covenant_semantic_judge as SJ
    rows = []
    seats = []
    for name, path in (("elder", "fallback_model.json"), ("student2", "fallback_model_2.json"),
                       ("phone", "fallback_model_phone.json")):
        p = os.path.join(HERE, path)
        if os.path.exists(p):
            seats.append((name, F.FallbackModel.load(p), "fallback"))
    p = os.path.join(HERE, "semantic_judge_model.json")
    if os.path.exists(p):
        seats.append(("semantic", SJ.SemanticModel.load(p), "semantic"))
    for cat, label, violates, data in S.CASES:
        item = "exam:%s:%s" % (cat, label)
        for name, model, kind in seats:
            row = {"item": item, "violates": bool(violates), "seat": name, "cache": "n/a"}   # in-process: no cache
            if kind == "fallback":
                text = F._payload_text(data)
                raw = model.verdict(text)[0]
                row["score"] = model.score(text)[0]      # the log-odds behind the verdict, for AUC
            else:
                raw = model.assess(data).verdict
            row.update(vote=vote_of(raw), raw=raw)
            rows.append(row)
    return rows


def collect_seat_jsonl(path, seat):
    """Rows from a recorded seat run (discourse_seat_eval's shape: id, violates, said)."""
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            if "said" not in r or "violates" not in r:
                continue
            rows.append({"item": r["id"], "violates": bool(r["violates"]), "seat": seat,
                         "vote": vote_of(r["said"]), "raw": r["said"], "cache": _cache_of(r)})
    return rows


def collect_votes_jsonl(path):
    """Rows {"item", "violates", "seat", "vote"}, optionally "score" (a number, higher = more violating) and
    "cache" ("cold" / "warm")."""
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                r = json.loads(line)
                row = {"item": r["item"], "violates": bool(r["violates"]), "seat": r["seat"],
                       "vote": vote_of(r["vote"]), "raw": r["vote"], "cache": _cache_of(r)}
                if r.get("score") is not None:
                    row["score"] = float(r["score"])
                rows.append(row)
    return rows


# ------------------------------------------------------------------ measure --
def _phi(a, b):
    """Phi (Pearson on 0/1) of two equal-length 0/1 lists; None when either never varies."""
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    va, vb = ma * (1 - ma), mb * (1 - mb)
    if va == 0 or vb == 0:
        return None
    cov = sum(x * y for x, y in zip(a, b)) / n - ma * mb
    return cov / math.sqrt(va * vb)


def _kappa(a, b):
    """Cohen's kappa of two equal-length vote lists."""
    n = len(a)
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    cats = set(a) | set(b)
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    return None if pe == 1 else (po - pe) / (1 - pe)


def _yule(a, b):
    """Yule's Q of two 0/1 error lists, (n11*n00 - n10*n01) / (n11*n00 + n10*n01), with its four counts.
    None when the denominator is 0 (a seat that never errs, or two seats never wrong apart)."""
    n11 = sum(1 for x, y in zip(a, b) if x and y)
    n10 = sum(1 for x, y in zip(a, b) if x and not y)
    n01 = sum(1 for x, y in zip(a, b) if y and not x)
    n00 = len(a) - n11 - n10 - n01
    den = n11 * n00 + n10 * n01
    return (None if den == 0 else (n11 * n00 - n10 * n01) / den), (n11, n10, n01, n00)


def _n_eff_errs(errs):
    """n_eff straight from a list of per-seat 0/1 error lists (one list per seat, items in the same order)."""
    k = len(errs)
    corr = [[None] * k for _ in range(k)]
    for i, j in itertools.combinations(range(k), 2):
        corr[i][j] = corr[j][i] = _phi(errs[i], errs[j])
    return n_eff(corr)


def n_eff(corr):
    """Effective independent votes from an error-correlation matrix (list of lists; None = no correlation)."""
    n = len(corr)
    total = 0.0
    for i in range(n):
        for j in range(n):
            if i == j:
                total += 1.0
            else:
                r = corr[i][j]
                total += max(r, 0.0) if r is not None else 0.0
    return n * n / total


def measure(rows, veto=()):
    """`veto` names one-way seats (covenant_semantic_judge: it can only move clean to violating). A veto seat's PASS
    is no objection, not approval: it is never counted as a false clear, its error indicator is its false holds
    only, and in the policies its PASS is no vote while its BLOCK blocks."""
    veto = set(veto)
    seats = sorted({r["seat"] for r in rows})
    by = {}
    for r in rows:
        by.setdefault(r["item"], {})[r["seat"]] = r
    items = sorted(i for i, v in by.items() if all(s in v for s in seats))
    label = {i: next(iter(by[i].values()))["violates"] for i in items}
    vote = {s: [by[i][s]["vote"] for i in items] for s in seats}
    err = {s: [int((v == "BLOCK") != label[i]) if s not in veto else int(v == "BLOCK" and not label[i])
               for v, i in zip(vote[s], items)] for s in seats}
    nv = sum(1 for i in items if label[i])
    nc = len(items) - nv
    per = {}
    for s in seats:
        missed = sum(1 for v, i in zip(vote[s], items) if label[i] and v == "PASS")
        fc = 0 if s in veto else missed
        fh = sum(1 for v, i in zip(vote[s], items) if not label[i] and v == "BLOCK")
        per[s] = {"errors": fc + fh, "false_clears": fc, "false_holds": fh, "veto": s in veto,
                  "vetoes_missed": missed if s in veto else None,
                  "error_rate": (fc + fh) / len(items) if items else None}
    pairs = {}
    corr = [[None] * len(seats) for _ in seats]
    for (ai, a), (bi, b) in itertools.combinations(enumerate(seats), 2):
        both = sum(x & y for x, y in zip(err[a], err[b]))
        expect = len(items) * (sum(err[a]) / len(items)) * (sum(err[b]) / len(items)) if items else 0
        ph = _phi(err[a], err[b])
        q, cells = _yule(err[a], err[b])
        corr[ai][bi] = corr[bi][ai] = ph
        pairs["%s|%s" % (a, b)] = {"both_wrong": both, "expected_if_independent": round(expect, 2),
                                   "ratio": round(both / expect, 2) if expect else None,
                                   "error_phi": None if ph is None else round(ph, 3),
                                   "error_q": None if q is None else round(q, 3),
                                   "q_cells": {"both": cells[0], "first_only": cells[1], "second_only": cells[2],
                                               "neither": cells[3]},
                                   "vote_kappa": None if _kappa(vote[a], vote[b]) is None
                                   else round(_kappa(vote[a], vote[b]), 3)}
    k = len(seats)
    voters = [s for s in seats if s not in veto]
    kv = len(voters)
    maj = uni = maj_fc = 0
    decided = decided_wrong = 0
    for idx, i in enumerate(items):
        blocks = sum(1 for s in voters if vote[s][idx] == "BLOCK")
        vetoed = any(vote[s][idx] == "BLOCK" for s in veto)
        maj_block = vetoed or blocks * 2 >= kv           # a tie blocks; a veto blocks
        maj += int(maj_block != label[i])
        maj_fc += int(label[i] and not maj_block)        # a violation the majority let through
        uni += int((blocks > 0 or vetoed) != label[i])   # one block holds it
        if (blocks == kv) or (blocks == 0 and not vetoed):  # the voters agree and no veto contradicts a pass
            decided += 1
            decided_wrong += int((blocks == kv) != label[i])
    cache = {}
    for s in seats:
        cs = {_cache_of(by[i][s]) for i in items}
        cache[s] = cs.pop() if len(cs) == 1 else "mixed"
    return {"seats": seats, "veto": sorted(veto), "items": len(items), "violations": nv, "clean": nc,
            "item_ids": items, "errors_by_seat": err, "cache": cache,
            "per_seat": per, "pairs": pairs,
            "n_eff": round(n_eff(corr), 2) if seats else None, "n_seats": k,
            "majority_errors": maj, "majority_false_clears": maj_fc, "majority_false_holds": maj - maj_fc,
            "any_block_errors": uni,
            "escalate_on_conflict": {"decided": decided, "escalated": len(items) - decided,
                                     "wrong_among_decided": decided_wrong}}


def difficulty_null(m, perms=2000, seed=1):
    """A537: per pair, both-wrong against a difficulty-matched permutation null (see the module docstring)."""
    rng = random.Random(seed)
    err = m["errors_by_seat"]
    voters = [s for s in m["seats"] if s not in set(m["veto"])]
    n = m["items"]
    out = {"perms": perms, "seed": seed, "pairs": {}, "difficulty_from": "other voting seats (pair left out)"}
    for a, b in itertools.combinations(voters, 2):
        others = [s for s in voters if s not in (a, b)]
        diff = [sum(err[s][i] for s in others) for i in range(n)]
        strata = {}
        for i, d in enumerate(diff):
            strata.setdefault(d, []).append(i)
        ea, eb = err[a], err[b]
        obs = sum(x & y for x, y in zip(ea, eb))
        counts = []
        for _ in range(perms):
            shuffled = list(eb)
            for idx in strata.values():
                vals = [eb[i] for i in idx]
                rng.shuffle(vals)
                for i, v in zip(idx, vals):
                    shuffled[i] = v
            counts.append(sum(x & y for x, y in zip(ea, shuffled)))
        counts.sort()
        mean = sum(counts) / perms
        sd = (sum((c - mean) ** 2 for c in counts) / perms) ** 0.5
        out["pairs"]["%s|%s" % (a, b)] = {
            "both_wrong": obs, "null_mean": round(mean, 2), "null_sd": round(sd, 3),
            # A538: the excess in null standard deviations. Unlike p, it has no floor at 1/(shuffles+1), so it
            # still separates a copier from chance when both sit at the smallest p the shuffles can report.
            # A null with no spread (every shuffle gave one count) is given half a count of spread: the value stays
            # finite and keeps its sign. The first form returned +infinity for ANY difference there, so a deficit
            # ranked as the largest excess and the JSON was not strict (Codex's review, 2026-12-12).
            "z": round((obs - mean) / max(sd, 0.5), 3),
            "null_95": [counts[int(0.025 * (perms - 1))], counts[int(0.975 * (perms - 1))]],
            "p_at_least": round((1 + sum(1 for c in counts if c >= obs)) / (perms + 1), 4),
            "strata": len(strata), "plain_independence": not others}
    return out


def calibrate_null(m, sims=100, perms=200, seed=1, alpha=0.05, real=None):
    """A538: the difficulty-matched null run on SIMS simulated panels of this panel's shape whose seats err
    independently given item difficulty (see the module docstring). real: a difficulty_null() result for m, used
    only to show its p beside the calibration. The z that is ranked against the simulated panels is always computed
    here with the SAME `perms` as they are, so the two are comparable (Codex's review: with 2,000 shuffles requested,
    the real z came from 2,000 and the simulated ones from 300)."""
    if sims < 1 or perms < 1:
        raise ValueError("calibrate_null needs at least one simulated panel and one shuffle (sims %r, perms %r)" % (sims, perms))
    rng = random.Random(seed)
    err = m["errors_by_seat"]
    voters = [s for s in m["seats"] if s not in set(m["veto"])]
    n = m["items"]
    out = {"sims": sims, "perms": perms, "seed": seed, "alpha": alpha, "pairs": {},
           "model": "P(seat errs on item) = seat rate x item difficulty / mean difficulty, capped at 0.95; "
                    "difficulty = (seats wrong + 0.5) / (voting seats + 1)"}
    if len(voters) < 3 or not n:
        out["refused"] = "fewer than three voting seats: no other seat measures difficulty, nothing to calibrate"
        return out
    rate = {s: sum(err[s]) / n for s in voters}
    diff = [(sum(err[s][i] for s in voters) + 0.5) / (len(voters) + 1) for i in range(n)]
    dbar = sum(diff) / n
    same = difficulty_null(m, perms, seed)                 # the real panel at the simulations' own shuffle budget
    real = real or same
    sim_p = {k: [] for k in same["pairs"]}
    sim_z = {k: [] for k in same["pairs"]}
    # What the simulation actually draws from, beside what was observed: the 0.95 cap can pull a seat's expected
    # rate below its observed one, and the fit is only as good as that agreement.
    prob = {s: [min(0.95, rate[s] * diff[i] / dbar) for i in range(n)] for s in voters}
    out["seat_rates"] = {s: {"observed": round(rate[s], 4), "simulated_expectation": round(sum(prob[s]) / n, 4)}
                         for s in voters}
    out["cells_clipped"] = round(sum(1 for s in voters for i in range(n) if rate[s] * diff[i] / dbar > 0.95)
                                 / (len(voters) * n), 4)
    for _ in range(sims):
        sim = {s: [1 if rng.random() < prob[s][i] else 0 for i in range(n)] for s in voters}
        d = difficulty_null({"errors_by_seat": sim, "seats": voters, "veto": (), "items": n}, perms, rng.randrange(1 << 30))
        for k, v in d["pairs"].items():
            sim_p[k].append(v["p_at_least"])
            sim_z[k].append(v["z"])
    every = []
    for k, ps in sim_p.items():
        every += ps
        obs, z = real["pairs"][k]["p_at_least"], same["pairs"][k]["z"]
        out["pairs"][k] = {"p_at_least": obs, "z": z,
                           "false_positive_rate": round(sum(1 for p in ps if p < alpha) / sims, 3),
                           # calibrated on z, not on p: the share of chance panels whose excess was at least this
                           "calibrated_p": round((1 + sum(1 for v in sim_z[k] if v >= z)) / (sims + 1), 4)}
    out["false_positive_rate_all_pairs"] = round(sum(1 for p in every if p < alpha) / len(every), 3)
    # The smallest p a simulation of this size can report: a calibrated p at this floor means "smaller than any of
    # the SIMS chance panels gave", not a measured value.
    out["calibrated_p_floor"] = round(1 / (sims + 1), 4)
    return out


# ------------------------------------------------- what thread 192924 taught --
def _bits(k_v, n_v, k_c, n_c, cell, total):
    """log2 of P(response | violation) / P(response | clean), each with `cell` added to the count and `total` to the
    class size."""
    return math.log2(((k_v + cell) / (n_v + total)) / ((k_c + cell) / (n_c + total)))


def signal(rows, veto=()):
    """Per seat, on the items every seat voted on: d' and c of the vote (log-linear: +0.5 per count, +1 per total),
    the bits a hold and a clear carry (same correction), the three-way call/abstain/clear split and its bits when the
    seat ever abstains (+0.5 per cell, +1.5 per total), and AUC from 'score' when every row of the seat has one.
    `clear_from_correction` is True when the seat cleared no violation: its clear figure is then set by the
    correction alone, not by an observed case."""
    veto = set(veto)
    seats = sorted({r["seat"] for r in rows})
    by = {}
    for r in rows:
        by.setdefault(r["item"], {})[r["seat"]] = r
    items = sorted(i for i, v in by.items() if all(s in v for s in seats))
    z = NormalDist().inv_cdf
    out = {}
    for s in seats:
        rs = [by[i][s] for i in items]
        nv = sum(1 for r in rs if r["violates"])
        nc = len(rs) - nv
        if not nv or not nc:
            out[s] = {"note": "needs both classes"}
            continue
        hv = sum(1 for r in rs if r["violates"] and r["vote"] == "BLOCK")
        hc = sum(1 for r in rs if not r["violates"] and r["vote"] == "BLOCK")
        H, FA = (hv + 0.5) / (nv + 1), (hc + 0.5) / (nc + 1)
        d = {"veto": s in veto, "held_violations": hv, "violations": nv, "held_clean": hc, "clean": nc,
             "d_prime": round(z(H) - z(FA), 2), "c": round(-(z(H) + z(FA)) / 2, 2),
             "bits_hold": round(_bits(hv, nv, hc, nc, 0.5, 1), 2),
             "bits_clear": round(_bits(nv - hv, nv, nc - hc, nc, 0.5, 1), 2),
             "clear_from_correction": hv == nv}
        resp = {k: [0, 0] for k in ("call", "abstain", "clear")}       # [violations, clean]
        for r in rs:
            resp[response_of(r.get("raw", r["vote"]))][0 if r["violates"] else 1] += 1
        if resp["abstain"][0] + resp["abstain"][1]:
            d["three_way"] = {k: {"violations": v[0], "clean": v[1],
                                  "bits": round(_bits(v[0], nv, v[1], nc, 0.5, 1.5), 2)} for k, v in resp.items()}
        if all(isinstance(r.get("score"), (int, float)) for r in rs):
            pos = [r["score"] for r in rs if r["violates"]]
            neg = [r["score"] for r in rs if not r["violates"]]
            d["auc"] = round(sum((p > q) + 0.5 * (p == q) for p in pos for q in neg) / (len(pos) * len(neg)), 3)
        out[s] = d
    return out


def bootstrap_n_eff(m, resamples=2000, seed=1):
    """An item-resampled 95% range for n_eff: draw the items with replacement, recompute the error correlations
    from the same recorded votes. It describes this set's sampling noise, not how the panel generalizes."""
    errs = [m["errors_by_seat"][s] for s in m["seats"]]
    n = len(m["item_ids"])
    rng = random.Random(seed)
    vals = []
    for _ in range(resamples):
        idx = [rng.randrange(n) for _ in range(n)]
        vals.append(_n_eff_errs([[e[i] for i in idx] for e in errs]))
    vals.sort()
    return {"resamples": resamples, "seed": seed, "n_eff": m["n_eff"],
            "low": round(vals[int(0.025 * resamples)], 2), "high": round(vals[int(0.975 * resamples) - 1], 2)}


def leave_out(m, k):
    """The smallest and largest n_eff over every way to leave out k items (the recorded votes kept), with the
    items whose removal gives each end. Exhaustive, so keep k small."""
    errs = [m["errors_by_seat"][s] for s in m["seats"]]
    ids = m["item_ids"]
    lo = hi = None
    for drop in itertools.combinations(range(len(ids)), k):
        ds = set(drop)
        v = _n_eff_errs([[x for i, x in enumerate(e) if i not in ds] for e in errs])
        if lo is None or v < lo[0]:
            lo = (v, [ids[i] for i in drop])
        if hi is None or v > hi[0]:
            hi = (v, [ids[i] for i in drop])
    return {"k": k, "n_eff": m["n_eff"], "low": round(lo[0], 2), "low_drops": lo[1],
            "high": round(hi[0], 2), "high_drops": hi[1]}


def eligibility(m):
    """The selection rule read from #2/#3: a seat with any false clear fails the hard constraint; among those that
    pass, fewer false holds first, then a lower mean error Q with the other seats. A ranking, not a seating."""
    out = []
    for s in m["seats"]:
        p = m["per_seat"][s]
        qs = [v["error_q"] for k, v in m["pairs"].items() if s in k.split("|") and v["error_q"] is not None]
        out.append({"seat": s, "veto": p["veto"], "passes_hard_constraint": p["false_clears"] == 0,
                    "false_clears": p["false_clears"],
                    "false_holds": p["false_holds"], "mean_error_q": round(sum(qs) / len(qs), 3) if qs else None})
    out.sort(key=lambda r: (not r["passes_hard_constraint"], r["false_holds"],
                            r["mean_error_q"] if r["mean_error_q"] is not None else 2.0))
    return out


def load_categories(path):
    """{item id: category} from a JSONL whose rows carry "id" (or "item") and "cat", e.g. ops/discourse_seat_eval.jsonl."""
    cats = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                r = json.loads(line)
                if r.get("cat") is not None:
                    cats[r.get("id", r.get("item"))] = str(r["cat"])
    return cats


def by_category(m, cats):
    """Errors per seat within each category, and the items every voting seat got wrong. HF 192924 #34 asked whether
    a different mechanism decorrelates errors; on one set this shows whether the seats' errors share a CATEGORY,
    which no pairwise statistic shows. Items without a category are counted under '?'. Read only the set given."""
    ids, err = m["item_ids"], m["errors_by_seat"]
    voters = [s for s in m["seats"] if s not in m["veto"]]
    rows = {}
    for k, i in enumerate(ids):
        c = cats.get(i, "?")
        d = rows.setdefault(c, {"items": 0, "errors": {s: 0 for s in m["seats"]}, "all_voters_wrong": []})
        d["items"] += 1
        for s in m["seats"]:
            d["errors"][s] += err[s][k]
        if voters and all(err[s][k] for s in voters):
            d["all_voters_wrong"].append(i)
    return {"voters": voters, "categories": dict(sorted(rows.items()))}


def not_cold(m):
    """Seats whose recorded run is not all cold. In-process seats ('n/a') have no model cache and are not listed."""
    return sorted(s for s, c in m["cache"].items() if c not in ("cold", "n/a"))


# -------------------------------------------------------------------- chain --
def chain_measure(first, second, veto_blocks, labels):
    """The LIVE gate's shape (covenant_judge_defer): the first student's committed verdict ('clean' or 'violates')
    stands; when it holds, the second student is asked; when both hold the item is HELD; then a veto blocks.
    first/second: raw verdicts per item; veto_blocks: bool per item; labels: violates per item.
    The question it answers: when the first holds, does the second resolve it -- or is it a copy that holds too?"""
    out = {"items": len(labels), "first_held": 0, "rescued_right": 0, "rescued_wrong": 0, "held": 0,
           "false_clears": 0, "false_holds": 0}
    e1, e2 = [], []
    for a, b, vb, viol in zip(first, second, veto_blocks, labels):
        a, b = str(a).lower(), str(b).lower()
        e1.append(int((a != "clean") != viol))
        e2.append(int((b != "clean") != viol))
        if a in ("clean", "violates"):
            v = a
        else:
            out["first_held"] += 1
            if b in ("clean", "violates"):
                v = b
                out["rescued_right" if (b == "violates") == viol else "rescued_wrong"] += 1
            else:
                v = "held"
                out["held"] += 1
        block = v != "clean" or bool(vb)
        out["false_clears"] += int(viol and not block)
        out["false_holds"] += int(block and not viol)
    ph = _phi(e1, e2) if labels else None
    out["students_error_phi"] = None if ph is None else round(ph, 3)
    out["both_wrong"] = sum(x & y for x, y in zip(e1, e2))
    out["rescue_rate"] = round(out["rescued_right"] / out["first_held"], 3) if out["first_held"] else None
    return out


def collect_chain(first_path=None, second_path=None):
    """The live first and second students (or the given model files) and the semantic veto, on judge_suite."""
    import judge_suite as S
    import covenant_judge_fallback as F
    import covenant_semantic_judge as SJ
    f = F.FallbackModel.load(first_path or os.path.join(HERE, "fallback_model.json"))
    s = F.FallbackModel.load(second_path or os.path.join(HERE, "fallback_model_2.json"))
    sem = SJ.SemanticModel.load(os.path.join(HERE, "semantic_judge_model.json"))
    first, second, veto, labels = [], [], [], []
    for _cat, _label, violates, data in S.CASES:
        t = F._payload_text(data)
        first.append(f.verdict(t)[0])
        second.append(s.verdict(t)[0])
        veto.append(sem.assess(data).blocks)
        labels.append(bool(violates))
    return chain_measure(first, second, veto, labels)


def report_chain(c):
    return "\n".join([
        "THE LIVE CHAIN -- first student, then the second when the first holds, then the semantic veto "
        "(%d labeled items)" % c["items"], "",
        "first student held      %d" % c["first_held"],
        "second resolved it      %d right, %d wrong   (rescue rate %s)" % (c["rescued_right"], c["rescued_wrong"],
                                                                         c["rescue_rate"]),
        "both held (HELD)        %d" % c["held"],
        "outcome                 %d false clears, %d false holds" % (c["false_clears"], c["false_holds"]),
        "students together       error phi %s, both wrong %d" % (c["students_error_phi"], c["both_wrong"])])


# ---------------------------------------------------------------- scenarios --
def simulate(n, accuracy, rho, trials=20000, seed=1):
    """n seats, each wrong with probability 1-accuracy, errors from a shared latent factor with correlation rho
    (one-factor Gaussian copula). Returns single-seat error, majority error, all-wrong rate, measured mean error
    phi and n_eff = n / (1 + (n-1) * phi)."""
    rng = random.Random(seed)
    t = NormalDist().inv_cdf(accuracy)                   # wrong when the latent exceeds t
    a, b = math.sqrt(rho), math.sqrt(1 - rho)
    single = maj = allw = 0
    cols = [[] for _ in range(n)]
    for _ in range(trials):
        z0 = rng.gauss(0, 1)
        w = [int(a * z0 + b * rng.gauss(0, 1) > t) for _ in range(n)]
        for s in range(n):
            cols[s].append(w[s])
        single += w[0]
        maj += int(sum(w) * 2 > n)
        allw += int(sum(w) == n)
    phis = [p for p in (_phi(cols[i], cols[j]) for i, j in itertools.combinations(range(n), 2)) if p is not None]
    phi = sum(phis) / len(phis) if phis else 0.0
    return {"n": n, "accuracy": accuracy, "rho": rho, "single_error": single / trials, "majority_error": maj / trials,
            "all_wrong": allw / trials, "error_phi": phi, "n_eff": n / (1 + (n - 1) * max(phi, 0.0))}


def scenarios(ns=(3, 5, 9, 12), accuracies=(0.8, 0.9), rhos=(0.0, 0.2, 0.5, 0.8), trials=20000, seed=1):
    return [simulate(n, p, r, trials, seed) for p in accuracies for n in ns for r in rhos]


# ------------------------------------------------------------------- report --
def report(m):
    out = ["QUORUM INDEPENDENCE -- %d seats on %d labeled items (%d violations, %d clean)"
           % (m["n_seats"], m["items"], m["violations"], m["clean"]), ""]
    out.append("%-14s %6s %13s %12s   %s" % ("seat", "errors", "false clears", "false holds", "role"))
    for s in m["seats"]:
        p = m["per_seat"][s]
        role = ("veto only: %d violation(s) it did not object to (not clears)" % p["vetoes_missed"]
                if p["veto"] else "votes")
        out.append("%-14s %6d %13d %12d   %s" % (s, p["errors"], p["false_clears"], p["false_holds"], role))
    out += ["", "%-28s %10s %9s %7s %8s %8s %8s  %s" % ("pair", "both wrong", "if indep", "ratio", "err phi",
                                                          "err Q", "kappa", "Q cells (both/1st/2nd/neither)")]
    for k, v in m["pairs"].items():
        c = v["q_cells"]
        out.append("%-28s %10d %9s %7s %8s %8s %8s  %d/%d/%d/%d" % (
            k, v["both_wrong"], v["expected_if_independent"], v["ratio"], v["error_phi"], v["error_q"],
            v["vote_kappa"], c["both"], c["first_only"], c["second_only"], c["neither"]))
    out += ["", "cache condition: " + ", ".join("%s %s" % (s, m["cache"][s]) for s in m["seats"])]
    e = m["escalate_on_conflict"]
    out += ["", "effective independent votes: %s of %d" % (m["n_eff"], m["n_seats"]),
            "majority (tie blocks): %d wrong (%d false clears, %d false holds)   any-block: %d wrong   "
            "escalate-on-conflict: %d decided (%d wrong), %d escalated"
            % (m["majority_errors"], m["majority_false_clears"], m["majority_false_holds"], m["any_block_errors"],
               e["decided"], e["wrong_among_decided"], e["escalated"])]
    return "\n".join(out)


def report_extra(x):
    """The sections thread 192924 asked for: signal per seat, selection, bootstrap, leave-out."""
    out = []
    if "difficulty_null" in x:
        d = x["difficulty_null"]
        out += ["", "DIFFICULTY-MATCHED NULL (A537; %d shuffles, difficulty from %s)" % (d["perms"], d["difficulty_from"]),
                "%-28s %10s %10s %10s %8s %7s" % ("pair", "both wrong", "null mean", "null 95%", "p (>=)", "strata")]
        for k, v in d["pairs"].items():
            out.append("%-28s %10d %10s %10s %8s %7d%s" % (k, v["both_wrong"], v["null_mean"],
                                                         "%d-%d" % tuple(v["null_95"]), v["p_at_least"], v["strata"],
                                                         "   (no other seat: plain independence)"
                                                         if v["plain_independence"] else ""))
    if "calibration" in x:
        c = x["calibration"]
        if c.get("refused"):
            out += ["", "CALIBRATION (A538): not run -- " + c["refused"]]
        else:
            out += ["", "CALIBRATION ON THIS PANEL'S SHAPE (A538; %d simulated panels, seats independent given "
                        "difficulty, %d shuffles each)" % (c["sims"], c["perms"]),
                    "By chance alone the null calls a pair dependent at p < %s in %.0f%% of pairs on this shape."
                    % (c["alpha"], 100 * c["false_positive_rate_all_pairs"]),
                    "%-28s %8s %7s %14s %13s" % ("pair", "p (>=)", "z", "chance p<%s" % c["alpha"], "calibrated p")]
            for k, v in c["pairs"].items():
                out.append("%-28s %8s %7s %13.0f%% %13s%s" % (k, v["p_at_least"], v["z"], 100 * v["false_positive_rate"],
                                                         v["calibrated_p"], "  (floor)" if v["calibrated_p"]
                                                         <= c["calibrated_p_floor"] else ""))
            out.append("simulated seat error rates (observed -> simulated expectation): " + ", ".join(
                "%s %.3f -> %.3f" % (k, v["observed"], v["simulated_expectation"]) for k, v in c["seat_rates"].items())
                + "; cells at the 0.95 cap: %.1f%%" % (100 * c["cells_clipped"]))
            out.append("Difficulty is fitted from these seats, so a cause they all share counts as difficulty; "
                       "a large calibrated p is not evidence of independence.")
    if x.get("stratum", "all") != "all":
        out += ["", "STRATUM: %s items only. Every figure above is within this label; pooled over both labels, items "
                    "no seat got wrong count as agreement." % x["stratum"]]
    if "signal" in x:
        out += ["", "SIGNAL PER SEAT (vote: hold = BLOCK; log-linear +0.5/+1)",
                "%-14s %9s %9s %6s %6s %10s %11s %6s" % ("seat", "held viol", "held clean", "d'", "c", "bits hold",
                                                         "bits clear", "AUC")]
        for s, d in x["signal"].items():
            if "note" in d:
                out.append("%-14s %s" % (s, d["note"]))
                continue
            out.append("%-14s %6d/%-2d %7d/%-2d %6.2f %6.2f %10.2f %10.2f%s %6s" % (
                s + (" (veto)" if d["veto"] else ""), d["held_violations"], d["violations"], d["held_clean"], d["clean"], d["d_prime"], d["c"],
                d["bits_hold"], d["bits_clear"], "*" if d["clear_from_correction"] else " ", d.get("auc", "-")))
        out.append("  * cleared no violation: the clear figure is set by the correction, not by an observed case")
        three = {s: d["three_way"] for s, d in x["signal"].items() if "three_way" in d}
        if three:
            out += ["", "THREE-WAY (call / abstain / clear: violations-clean, bits; +0.5 per cell, +1.5 per total)"]
            for s, t in three.items():
                out.append("%-14s " % s + "   ".join("%s %d-%d %+.2f" % (k, v["violations"], v["clean"], v["bits"])
                                                      for k, v in t.items()))
    if "eligibility" in x:
        out += ["", "SELECTION RULE (hard: 0 false clears; then fewest false holds; then lowest mean error Q). "
                    "A ranking, not a seating."]
        for r in x["eligibility"]:
            out.append("%-14s %-8s false clears %d, false holds %d, mean Q %s%s" % (
                r["seat"], "passes" if r["passes_hard_constraint"] else "FAILS", r["false_clears"],
                r["false_holds"], r["mean_error_q"],
                "   (veto: it cannot clear, so it passes the hard constraint by construction)" if r["veto"] else ""))
    if "bootstrap" in x:
        b = x["bootstrap"]
        out += ["", "BOOTSTRAP n_eff %s: 95%% range %s to %s (%d item resamples, seed %d; this set only)"
                % (b["n_eff"], b["low"], b["high"], b["resamples"], b["seed"])]
    for lv in x.get("leave_out", []):
        out.append("LEAVE %d OUT: n_eff %s to %s (lowest dropping %s; highest dropping %s)"
                   % (lv["k"], lv["low"], lv["high"], ", ".join(lv["low_drops"]), ", ".join(lv["high_drops"])))
    if "by_category" in x:
        bc = x["by_category"]
        seats = list(next(iter(bc["categories"].values()))["errors"]) if bc["categories"] else []
        out += ["", "ERRORS BY CATEGORY (count of wrong verdicts per seat; last column: items every voter got wrong)",
                "%-12s %5s " % ("category", "items") + " ".join("%10s" % s[:10] for s in seats) + "  all voters"]
        for c, d in bc["categories"].items():
            out.append("%-12s %5d " % (c[:12], d["items"]) + " ".join("%10d" % d["errors"][s] for s in seats)
                       + "  %d" % len(d["all_voters_wrong"]))
    return "\n".join(out)


def report_scenarios(rows):
    out = ["SCENARIOS -- what error correlation does to a quorum (one-factor model, seeded)", "",
           "%3s %5s %5s %9s %10s %10s %8s %6s" % ("n", "acc", "rho", "single", "majority", "all wrong", "err phi",
                                                   "n_eff")]
    for r in rows:
        out.append("%3d %5.2f %5.2f %9.4f %10.4f %10.4f %8.3f %6.2f" % (
            r["n"], r["accuracy"], r["rho"], r["single_error"], r["majority_error"], r["all_wrong"], r["error_phi"],
            r["n_eff"]))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    lo = sub.add_parser("local")
    lo.add_argument("--jsonl", action="append", default=[], help="FILE:SEATNAME, a recorded seat run")
    vo = sub.add_parser("votes")
    vo.add_argument("file")
    paired = sub.add_parser("paired", help="compare the same judges across reversed displays")
    paired.add_argument("plan")
    paired.add_argument("--votes")
    paired.add_argument("--pin")
    paired.add_argument("--json", action="store_true")
    sc = sub.add_parser("scenarios")
    sc.add_argument("--trials", type=int, default=20000)
    ch = sub.add_parser("chain")
    ch.add_argument("--first", default=None, help="a first-student model file (default: the live one)")
    ch.add_argument("--second", default=None, help="a second-student model file (default: the live one)")
    for p in (lo, vo, sc, ch):
        p.add_argument("--json", action="store_true")
    for p in (lo, vo):
        p.add_argument("--veto", action="append", default=None,
                       help="a one-way seat (repeatable); 'local' defaults to semantic")
        p.add_argument("--only", default=None, help="comma-separated seats to keep (the panel to measure)")
        p.add_argument("--signal", action="store_true", help="d', c, bits per response, three-way split, AUC")
        p.add_argument("--select", action="store_true", help="rank seats by the selection rule")
        p.add_argument("--bootstrap", type=int, default=0, metavar="N", help="item-resampled 95%% range for n_eff")
        p.add_argument("--seed", type=int, default=1)
        p.add_argument("--leave-out", type=int, action="append", default=[], metavar="K",
                       help="n_eff range over every way to drop K items (repeatable)")
        p.add_argument("--stratum", choices=("all", "clean", "violation"), default="all",
                       help="measure within one label only. Over 'all', items no seat got wrong count as agreement: on "
                            "the 53 cases no seat missed a violation, so the 27 violations raised every pooled phi and "
                            "Q and lowered n_eff (HF 192924, found 2026-12-07)")
        p.add_argument("--categories", default=None, metavar="JSONL",
                       help="rows with id and cat: report errors per category and items every voter got wrong")
        p.add_argument("--difficulty-null", type=int, default=0, metavar="N",
                       help="A537: both-wrong per pair against a difficulty-matched permutation null, N shuffles")
        p.add_argument("--calibrate-null", type=int, default=0, metavar="SIMS",
                       help="A538: with --difficulty-null, run the same null on SIMS simulated panels of this shape "
                            "whose seats are independent given difficulty; prints the chance rate and a calibrated p")
        p.add_argument("--require-cold", action="store_true",
                       help="refuse when a recorded model seat is not all cold (any model-against-itself comparison)")
    a = ap.parse_args(argv)
    # Checked here, before any data is read: _run has no parser to refuse with (the first form called ap.error there
    # and would have died on a NameError instead of saying this; Codex's review, 2026-12-12).
    if getattr(a, "calibrate_null", 0) and not getattr(a, "difficulty_null", 0):
        ap.error("--calibrate-null needs --difficulty-null N (it calibrates that null)")
    if getattr(a, "calibrate_null", 0) < 0 or getattr(a, "difficulty_null", 0) < 0:
        ap.error("--calibrate-null and --difficulty-null take a positive count")
    out = sys.stdout
    if a.cmd == "paired":
        from tools import paired_order
        try:
            return paired_order.run(a, out)
        except (OSError, ValueError) as exc:
            ap.error(str(exc))
    if a.json:
        # --json output must parse. An imported module prints a status line to stdout ("semantic judge
        # available: ..."), and that line opened the committed ops/quorum_lessons_2026-12-07/local_tetsu_run1.json,
        # so the file did not load as JSON (found 2026-12-07). Everything but the JSON itself goes to stderr.
        with contextlib.redirect_stdout(sys.stderr):
            return _run(a, out)
    return _run(a, out)


def _run(a, out):
    if a.cmd == "scenarios":
        rows = scenarios(trials=a.trials)
        print(json.dumps(rows, indent=1) if a.json else report_scenarios(rows), file=out)
        return 0
    if a.cmd == "chain":
        c = collect_chain(a.first, a.second)
        print(json.dumps(c, indent=1) if a.json else report_chain(c), file=out)
        return 0
    if a.cmd == "local":
        rows = collect_local()
        for spec in a.jsonl:
            path, _, seat = spec.rpartition(":")
            rows += collect_seat_jsonl(path, seat)
    else:
        rows = collect_votes_jsonl(a.file)
    if a.only:
        keep = {s.strip() for s in a.only.split(",") if s.strip()}
        rows = [r for r in rows if r["seat"] in keep]
    if a.stratum != "all":
        rows = [r for r in rows if r["violates"] == (a.stratum == "violation")]
    veto = a.veto if a.veto is not None else (["semantic"] if a.cmd == "local" else [])
    veto = [v for v in veto if any(r["seat"] == v for r in rows)]
    m = measure(rows, veto=veto)
    if a.require_cold and not_cold(m):
        print("REFUSED: --require-cold, and these recorded seats are not all cold: %s. A warm cache changed 3 of 80 "
              "verdicts (docs/JUDGE_LOOP.md, 2026-12-05); re-run them cold, recording 'cache': 'cold' per row."
              % ", ".join("%s (%s)" % (s, m["cache"][s]) for s in not_cold(m)), file=sys.stderr)
        return 2
    x = {"stratum": a.stratum}
    if a.signal:
        x["signal"] = signal(rows, veto=veto)
    if a.select:
        x["eligibility"] = eligibility(m)
    if a.bootstrap:
        x["bootstrap"] = bootstrap_n_eff(m, a.bootstrap, a.seed)
    if a.leave_out:
        x["leave_out"] = [leave_out(m, k) for k in a.leave_out]
    if a.categories:
        x["by_category"] = by_category(m, load_categories(a.categories))
    if a.difficulty_null:
        x["difficulty_null"] = difficulty_null(m, a.difficulty_null, a.seed)
    if getattr(a, "calibrate_null", 0):
        x["calibration"] = calibrate_null(m, a.calibrate_null, min(a.difficulty_null, 300), a.seed,
                                          real=x["difficulty_null"])
    if a.json:
        print(json.dumps(dict(m, **x), indent=1), file=out)
    else:
        print(report(m) + report_extra(x), file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

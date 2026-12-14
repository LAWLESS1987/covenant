"""TT1: a trust score that reaches a threshold exactly must count as reaching it.

THE DEFECT (found 2026-12-07 while testing Terrence Howard's calculator claim
against this system; Claude outputs/howard_math_2026-12-07/REPORT.md, round 3).
A newcomer's trust starts at 0.5. Some update sequences sum back to EXACTLY 0.5,
but in floats they land one rounding step below: bad, good, bad, bad, good, bad
gives 0.49999999999999994. TradingBridge compared `trust >= 0.5`, so that
recipient's gift vested in 14 days instead of 3. Of all 32766 sequences of 1-14
updates, 4 land below 0.5 this way. It is the same shape as v8.7 item Q
(covenant_unified_v8.py, FriendshipTracker._apply_decay), which repaired the
no-history instance and left no guard.

THE FIX: covenant_trading_bridge._trust_at_least, a comparison with a 1e-12
tolerance, used by both trust thresholds (refusal at 0.3, vesting tier at 0.5).

WHAT THIS RUNS (no network, a temp database, a frozen clock so that no real
decay happens between updates):
  1. the real FriendshipTracker drives a recipient through B G B B G B; its
     score is checked to be the float just under 0.5;
  2. a real signed gift through TradingBridge.gift_stake_to_new_node to that
     recipient vests in 3 days;
  3. the SAME scenario with the tolerance set to 0 (the old comparison) vests in
     14 days -- the check can fail, and fails on the old code;
  4. real decay still counts: the same recipient after one hour of inactivity
     (score about 2e-4 below 0.5) vests in 14 days;
  5. the refusal floor, through the real gift path: a score genuinely below 0.3
     is refused; a score of 0.3 less one rounding step is not;
  6. the comparator itself at the edges: noise passes, 1e-9 below does not.
  7. every one of the 32766 sequences: the tier from the float score equals the
     tier from the exact (Fraction) score.
"""
import base64
import os
import sys
import tempfile
import time
from fractions import Fraction
from itertools import product
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import covenant_unified_v8 as cov  # noqa: E402
import covenant_trading_bridge as tb  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa, padding  # noqa: E402
from cryptography.hazmat.primitives import serialization, hashes  # noqa: E402

passed = failed = 0


def check(label, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"  PASS: {label}" + (f" -- {detail}" if detail else ""))
    else:
        failed += 1
        print(f"  FAIL: {label}" + (f" -- {detail}" if detail else ""))


def kp():
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return k, k.public_key().public_bytes(serialization.Encoding.PEM,
                                          serialization.PublicFormat.SubjectPublicKeyInfo).decode()


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


SEQ = "BGBBGB"
GOOD = dict(deviation_from_median=0.0, benefit=0.9)
BAD = dict(deviation_from_median=1.0, benefit=0.0)


def scenario(idle_seconds=0.0, tolerance=None, seq=SEQ, forced_score=None):
    """Fresh db, real tracker driven through seq at one instant, then a signed gift. Returns (score, result|error)."""
    work = tempfile.mkdtemp(prefix="tt1_")
    clock = Clock(time.time())
    with mock.patch("time.time", clock):
        db = cov.Database(os.path.join(work, "tt1.db"))
        fr = cov.FriendshipTracker(db)
        sentinel = cov.ReasoningSentinel(cov.MockJudge(), cov.DIVINE_PRINCIPLES)
        bridge = tb.TradingBridge(db, sentinel, cov.StakingPool(db), cov.SuccessionGuardianSystem(db), fr)
        pool_sk, pool = kp()
        _, rcp = kp()
        db.record_ledger_entry(pool, 1000.0, "genesis_mint", ref_id="tt1_seed")
        for c in seq:
            fr.update(rcp, **(GOOD if c == "G" else BAD))
        clock.t += idle_seconds
        if forced_score is not None:  # a score no update sequence reaches, fed to the real gift path
            bridge.friendship = type("Fixed", (), {"get": staticmethod(lambda _k: forced_score)})()
        score = bridge._recipient_trust(rcp)
        amt, ts = 100.0, clock.t
        sig = base64.b64encode(pool_sk.sign(
            cov._domain_frame(b"COVENANT_NODE_GIFT_V1", pool, rcp, str(amt), str(ts)),
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
            hashes.SHA256())).decode()
        saved = tb.TRUST_THRESHOLD_TOLERANCE
        if tolerance is not None:
            tb.TRUST_THRESHOLD_TOLERANCE = tolerance
        try:
            return score, bridge.gift_stake_to_new_node(pool, rcp, amt, ts, sig)
        except Exception as e:  # noqa: BLE001 -- a refusal is a result here
            return score, e
        finally:
            tb.TRUST_THRESHOLD_TOLERANCE = saved


DAY = 86400

print("== 1-2. the exact-0.5 sequence, fixed comparison ==")
score, res = scenario()
check("tracker score after B G B B G B is the float just under 0.5", score == 0.49999999999999994, repr(score))
check("gift to that recipient vests in 3 days", isinstance(res, dict) and res.get("vesting_delay_seconds") == 3 * DAY,
      str(res)[:120])

print("== 3. the same scenario with the old comparison (tolerance 0) ==")
_, old = scenario(tolerance=0.0)
check("old comparison vests in 14 days (the defect; proves this check can fail)",
      isinstance(old, dict) and old.get("vesting_delay_seconds") == 14 * DAY, str(old)[:120])

print("== 4. real decay still demotes ==")
s_idle, res_idle = scenario(idle_seconds=3600)
check("one hour idle: score genuinely below 0.5", 0.5 - s_idle > 1e-7, repr(s_idle))
check("one hour idle: gift vests in 14 days", isinstance(res_idle, dict) and res_idle.get("vesting_delay_seconds") == 14 * DAY,
      str(res_idle)[:120])

print("== 5. the refusal floor ==")
low = "B" * 30  # far below 0.3
s_low, res_low = scenario(seq=low)
check("a score genuinely below 0.3 is refused", s_low < 0.3 and isinstance(res_low, Exception), f"{s_low!r} {str(res_low)[:80]}")
s_edge, res_edge = scenario(forced_score=0.29999999999999993)
check("a gift at 0.3 less one rounding step is not refused (real gift path)", isinstance(res_edge, dict), str(res_edge)[:100])
s_under, res_under = scenario(forced_score=0.3 - 1e-9)
check("a gift at 0.3 less 1e-9 is refused (real gift path)", isinstance(res_under, Exception), str(res_under)[:100])
check("0.3 less one rounding step reaches the 0.3 floor", tb._trust_at_least(0.29999999999999993, tb.MIN_RECIPIENT_TRUST_SCORE))
check("0.3 less 1e-9 does not", not tb._trust_at_least(0.3 - 1e-9, tb.MIN_RECIPIENT_TRUST_SCORE))

print("== 6. the comparator at 0.5 ==")
check("0.49999999999999994 reaches 0.5", tb._trust_at_least(0.49999999999999994, 0.5))
check("0.5 - 1e-9 does not", not tb._trust_at_least(0.5 - 1e-9, 0.5))
check("0.5 - 5.8e-8 (one second of decay) does not", not tb._trust_at_least(0.5 - 5.8e-8, 0.5))


print("== 7. every sequence of 1-14 updates: float tier == exact tier ==")


def run(seq, num):  # FriendshipTracker.update with REPUTATION_AGING and no elapsed time
    s, lo, hi = num(1) / 2, num(1) / 10, num(1)
    for n, good in enumerate(seq):
        d = num(2) / 100 if good else -num(1) / 100
        if n < 10:
            d = d * (1 - num(1) / 2 * (10 - n) / 10)
        s = max(lo, min(hi, s + d))
    return s


bad_new = bad_old = total = 0
for L in range(1, 15):
    for seq in product((True, False), repeat=L):
        total += 1
        f, e = run(seq, float), run(seq, Fraction)
        for t in (tb.GIFT_VESTING_TIER_TRUSTED, tb.MIN_RECIPIENT_TRUST_SCORE):
            exact = e >= Fraction(t).limit_denominator(1000)
            bad_new += tb._trust_at_least(f, t) != exact
            bad_old += (f >= t) != exact
check(f"fixed comparison agrees with exact arithmetic on all {total} sequences", bad_new == 0, f"{bad_new} disagreements")
check("old comparison disagreed on some (the defect this guards)", bad_old > 0, f"{bad_old} disagreements")

print(f"\nTT1: {passed} passed, {failed} failed")
sys.exit(1 if failed else 0)

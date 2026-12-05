#!/usr/bin/env python3
"""test_dsr_per_period.py -- the deflated Sharpe and the minimum track record length work in PER-PERIOD units.

    python test_dsr_per_period.py   -> "DSR1: n/n passed"

Until 2026-12-04 (docs/KNOWN_ISSUES.md, DSR-ANNUALIZED-2026-12-04) both took the ANNUALIZED Sharpe into
formulas that count observations, and compared it with a selection benchmark left in standard-normal units.
That failed both ways: with one trial, noise read "credible"; with many trials, no real edge could pass.
Each check below would go red on the old code. Synthetic, seeded returns only; no data, no network.
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
R = []


def check(name, ok, detail=""):
    R.append(bool(ok))
    print("  %s  %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "  -- %r" % (detail,)))


def result(B, rets, trials=1):
    return B.BacktestResult(trades=[], equity=[1.0], returns=list(rets), start_equity=1.0, end_equity=1.0,
                            n_bars=len(rets), strategies_tried=trials)


def checks(B, where):
    rn = random.Random(7)
    noise = [rn.gauss(0.0005, 0.02) for _ in range(200)]                      # per-period Sharpe ~0.04
    d, m = B.deflated_sharpe(result(B, noise)), B.min_track_record_length(result(B, noise))
    check("%s: 200 periods of noise, one trial, is NOT credible (old code: DSR 1.000)" % where,
          d["deflated_sharpe"] < 0.95, d["deflated_sharpe"])
    check("%s: ...and its track record is NOT sufficient (old code: 9 observations enough)" % where,
          not m["sufficient"] and m["need"] > 1000, m["need"])

    r = random.Random(11)
    edge = [r.gauss(0.0024, 0.02) for _ in range(2000)]                       # per-period Sharpe ~0.12
    d = B.deflated_sharpe(result(B, edge, trials=720))
    check("%s: a real edge found in a 720-trial search CAN pass (old code: DSR 0.000)" % where,
          d["deflated_sharpe"] >= 0.95, d)
    d_short = B.deflated_sharpe(result(B, edge[:300], trials=720))
    check("%s: ...while the same edge over 300 periods does not (the benchmark still bites)" % where,
          d_short["deflated_sharpe"] < 0.95, d_short["deflated_sharpe"])

    a = B.deflated_sharpe(result(B, edge[:500], trials=50), periods_per_year=365.0)
    b = B.deflated_sharpe(result(B, edge[:500], trials=50), periods_per_year=8760.0)
    check("%s: periods_per_year changes the displayed Sharpe, never the test" % where,
          abs(a["deflated_sharpe"] - b["deflated_sharpe"]) < 1e-12 and a["sharpe"] != b["sharpe"],
          (a["deflated_sharpe"], b["deflated_sharpe"]))

    rr, disagree = random.Random(3), 0
    for _ in range(300):
        n = rr.randint(10, 400)
        rets = [rr.gauss(rr.uniform(0.0, 0.01), 0.02) for _ in range(n)]
        res = result(B, rets)
        if res.sharpe() <= 0:
            continue
        if B.min_track_record_length(res)["sufficient"] != (B.deflated_sharpe(res)["deflated_sharpe"] >= 0.95):
            disagree += 1
    check("%s: with one trial, enough observations <=> deflated Sharpe >= 0.95 (300 random cases)" % where,
          disagree == 0, disagree)


def main():
    print("DSR1 -- deflated Sharpe and minimum track record length are per-period, both ways\n")
    import importlib.util
    for rel in ("covenant_backtest.py", os.path.join("quant", "covenant_backtest.py")):
        spec = importlib.util.spec_from_file_location("cb_" + rel.replace(os.sep, "_"), os.path.join(HERE, rel))
        B = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = B            # dataclasses resolve their module through sys.modules
        spec.loader.exec_module(B)
        checks(B, rel.replace(os.sep, "/"))
    print("\nDSR1: %d/%d passed" % (sum(R), len(R)))
    return 0 if all(R) else 1


if __name__ == "__main__":
    sys.exit(main())

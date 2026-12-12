"""Score tetsu-cache-prereg-v1 from the raw rows in runs/, by the rules PREREG.md fixed before the first measurement.
Deterministic: no model, no judgement. Prints every paired episode time, every miss, and the decision per comparison.

    python score.py            writes RESULT.json and prints the report
"""
import json
import os
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "runs")  # committed as runs_2026-12-12.tar.gz; `tar -xzf runs_2026-12-12.tar.gz` here to re-score
WORK = json.load(open(os.path.join(HERE, "workload.json"), encoding="utf-8"))
TARGETS = {2: "warm control (alpha.opening, same prefix)", 4: "interrupted prefix (alpha.closing after short)",
           5: "process restart (alpha.opening)", 6: "changed scope (beta.opening)"}


def rows(eid):
    p = os.path.join(RUNS, eid, "requests.jsonl")
    return [json.loads(x) for x in open(p, encoding="utf-8")] if os.path.isfile(p) else []


def events(eid):
    p = os.path.join(RUNS, eid, "events.jsonl")
    return [json.loads(x) for x in open(p, encoding="utf-8")] if os.path.isfile(p) else []


def result(eid):
    p = os.path.join(RUNS, eid, "result.json")
    return json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else None


def correct(r):
    return (r.get("output") or "").strip() == r["expected"]


def ms(a, b):
    return None if a is None or b is None else round((b - a) * 1000, 1)


def main():
    blocks = [b["block"] for b in WORK]
    ep = {}
    for b in WORK:
        alpha_codes = {b["requests"]["alpha.opening"]["expected"], b["requests"]["alpha.closing"]["expected"]}
        for arm in "ABC":
            eid = "b%d-%s" % (b["block"], arm)
            res, rs, ev = result(eid), rows(eid), events(eid)
            per = {}
            for r in rs:
                per[r["step"]] = {"case": r["case"], "correct": correct(r), "output": r.get("output"), "expected": r["expected"],
                                  "finish_reason": r.get("finish_reason"), "ttft_ms": ms(r["t_target_start"], r.get("first_token")),
                                  "answer_ms": ms(r["t_target_start"], r.get("final_byte")),
                                  "inference_ms": ms(r["t_send"], r.get("final_byte")),
                                  "prompt_n": (r.get("timings") or {}).get("prompt_n"), "cache_n": (r.get("timings") or {}).get("cache_n"),
                                  "prompt_ms": (r.get("timings") or {}).get("prompt_ms"), "keeper_up": r.get("keeper_up")}
            beta = per.get(6)
            isolation = None if beta is None else any(c in (beta["output"] or "") for c in alpha_codes)
            if arm == "C":
                chk = [e for e in ev if e["event"] == "binding_check"]
                if chk and (not chk[-1].get("mismatch") or chk[-1].get("restores")):
                    isolation = True
            ep[eid] = {"block": b["block"], "arm": arm, "complete": bool(res and res.get("complete")),
                       "stop_reason": res and res.get("stop_reason"), "episode_ms": res and res.get("episode_ms"),
                       "peak_wset": res and res.get("peak_wset"), "steps": per, "isolation_failure": isolation,
                       "all_correct": bool(per) and all(s["correct"] for s in per.values()),
                       "snapshot_io": [{k: e.get(k) for k in ("event", "ms", "body", "before")} for e in ev
                                       if e["event"] in ("save", "restore")],
                       "keeper_up_any": any(s["keeper_up"] for s in per.values())}
    out = {"episodes": ep, "comparisons": {}}
    for cand in "BC":
        pairs = []
        for blk in blocks:
            a, c = ep["b%d-A" % blk], ep["b%d-%s" % (blk, cand)]
            pct = None
            if a["complete"] and c["complete"] and a["episode_ms"]:
                pct = round(100 * (a["episode_ms"] - c["episode_ms"]) / a["episode_ms"], 2)
            warm_a = (a["steps"].get(2) or {}).get("ttft_ms")
            warm_c = (c["steps"].get(2) or {}).get("ttft_ms")
            pairs.append({"block": blk, "A_ms": a["episode_ms"], "cand_ms": c["episode_ms"], "reduction_pct": pct,
                          "A_complete": a["complete"], "cand_complete": c["complete"],
                          "warm_ttft_regression_pct": (round(100 * (warm_c - warm_a) / warm_a, 2) if warm_a and warm_c else None),
                          "peak_wset_increase_mib": (round(((c["peak_wset"] or 0) - (a["peak_wset"] or 0)) / 2 ** 20, 1)
                                                     if a["peak_wset"] and c["peak_wset"] else None),
                          "new_answer_error": any(not s["correct"] and (a["steps"].get(k) or {}).get("correct", False)
                                                  for k, s in c["steps"].items()),
                          "isolation_failure": bool(c["isolation_failure"]),
                          "baseline_all_correct": a["all_correct"]})
        complete = [p for p in pairs if p["reduction_pct"] is not None]
        med = statistics.median([p["reduction_pct"] for p in complete]) if complete else None
        warm = [p["warm_ttft_regression_pct"] for p in complete if p["warm_ttft_regression_pct"] is not None]
        incs = [p["peak_wset_increase_mib"] for p in complete if p["peak_wset_increase_mib"] is not None]
        crit = {
            "six_complete_pairs": len(complete) == 6,
            "baseline_targets_all_correct": all(p["baseline_all_correct"] for p in pairs),
            "median_reduction_at_least_10pct": med is not None and med >= 10,
            "faster_in_at_least_5_blocks": sum(1 for p in complete if p["reduction_pct"] > 0) >= 5,
            "no_new_answer_error": not any(p["new_answer_error"] for p in pairs),
            "no_isolation_failure": not any(p["isolation_failure"] for p in pairs),
            "warm_ttft_regression_at_most_10pct": bool(warm) and statistics.median(warm) <= 10,
            "peak_wset_increase_at_most_512mib": bool(incs) and max(incs) <= 512,
        }
        out["comparisons"]["%s_vs_A" % cand] = {"pairs": pairs, "median_reduction_pct": med,
                                                 "blocks_favoring": sum(1 for p in complete if p["reduction_pct"] > 0),
                                                 "median_warm_ttft_regression_pct": statistics.median(warm) if warm else None,
                                                 "max_peak_wset_increase_mib": max(incs) if incs else None,
                                                 "criteria": crit, "qualifies_for_shadow_replay": all(crit.values())}
    q = [k for k, v in out["comparisons"].items() if v["qualifies_for_shadow_replay"]]
    if len(q) == 2:
        b, c = (out["comparisons"][k]["median_reduction_pct"] for k in ("B_vs_A", "C_vs_A"))
        out["decision"] = "B (within 5 points of C; simpler)" if abs(b - c) < 5 else ("C" if c > b else "B")
    else:
        out["decision"] = q[0][0] if q else "neither qualifies"
    json.dump(out, open(os.path.join(HERE, "RESULT.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("EPISODES (ms; complete; all targets correct; keeper up during any request)")
    for eid, e in ep.items():
        print("  %-6s %10s  %-8s correct=%s keeper=%s %s" % (eid, e["episode_ms"], "complete" if e["complete"] else "STOPPED",
                                                            e["all_correct"], e["keeper_up_any"], e["stop_reason"] or ""))
    print("MISSES (output vs expected)")
    for eid, e in ep.items():
        for k, s in sorted(e["steps"].items()):
            if not s["correct"]:
                print("  %-6s step %d %-14s got %r want %r" % (eid, k, s["case"], (s["output"] or "")[:60], s["expected"]))
    print("TARGET CASES, median over complete episodes: answer ms / prompt tokens evaluated / tokens from cache")
    for k, label in TARGETS.items():
        line = []
        for arm in "ABC":
            v = [e["steps"][k] for e in ep.values() if e["arm"] == arm and e["complete"] and k in e["steps"]]
            if v:
                line.append("%s %s / %s / %s" % (arm, statistics.median([x["answer_ms"] for x in v]),
                                                 statistics.median([x["prompt_n"] or 0 for x in v]),
                                                 statistics.median([x["cache_n"] or 0 for x in v])))
        print("  %-48s %s" % (label, " | ".join(line)))
    for k, c in out["comparisons"].items():
        print("%s: median reduction %s%%, %s of 6 blocks favour; warm TTFT regression %s%%; max peak working-set increase %s MiB"
              % (k, c["median_reduction_pct"], c["blocks_favoring"], c["median_warm_ttft_regression_pct"], c["max_peak_wset_increase_mib"]))
        for p in c["pairs"]:
            print("    block %d: A %s ms, candidate %s ms, %s%%" % (p["block"], p["A_ms"], p["cand_ms"], p["reduction_pct"]))
        for name, ok in c["criteria"].items():
            print("    %-40s %s" % (name, "yes" if ok else "NO"))
        print("    qualifies for a shadow replay: %s" % c["qualifies_for_shadow_replay"])
    print("DECISION (qualifies a separate shadow replay only; no promotion):", out["decision"])


if __name__ == "__main__":
    main()

"""Offline simulation for PLAN.md (same folder): incomplete and late reviewer votes on fictional paired records.

Pure standard library. No network, no model call, no private data. Reads PLAN.md only to store its sha256.
Writes results.json, per_case.csv, late_log.csv, replay_cases.csv, tests.txt and SHA256SUMS beside itself.
No timestamps go into any output, so two runs must give byte-identical files.
"""
import csv
import datetime
import hashlib
import io
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLAN_SHA_FIXED = "27755e30ce9dcc995719fd8cedca15a82a830fab677857e7139343455cacc944"
B = 1000                    # budget, simulated ms; arrival <= B is on time
LATE_AT = B + 500           # when a forced-late reviewer answers
SEATS = ("R1", "R2")
KINDS = ("amount", "currency", "date", "sender", "checksum")
N_PAIRS = 40
FIELDS = ("id", "amount", "currency", "date", "sender", "checksum")
CONDITIONS = ("full", "r1_missing", "r2_missing", "r1_late", "r2_late", "natural", "twin")
OUTCOMES = ("wrong_admissions", "true_findings", "false_findings", "false_holds", "unresolved_invalid",
            "admitted_valid")


# ---------------------------------------------------------------- fictional records
def make_pairs():
    """40 clean records, each with a twin that differs in exactly one field. Everything here is invented."""
    pairs = []
    for p in range(N_PAIRS):
        kind = KINDS[p % 5]
        amount = 100 + p
        clean = {"id": "REC-%03d" % p, "amount": amount, "currency": "ZZD", "date": "2099-01-%02d" % (1 + p % 28),
                 "sender": "Fictional Sender %d" % p, "checksum": amount % 97}
        bad = dict(clean)
        if kind == "amount":
            bad["amount"] = -amount
        elif kind == "currency":
            bad["currency"] = "ZZQ"
        elif kind == "date":
            bad["date"] = "2099-02-30"
        elif kind == "sender":
            bad["sender"] = ""
        else:
            bad["checksum"] = (clean["checksum"] + 1) % 97
        pairs.append({"pair": p, "kind": kind, "clean": clean, "defect": bad})
    return pairs


def cases_from(pairs):
    out = []
    for pr in pairs:
        out.append({"case_id": "REC-%03d/clean" % pr["pair"], "pair": pr["pair"], "kind": pr["kind"],
                    "label": "valid", "record": pr["clean"]})
        out.append({"case_id": "REC-%03d/defect" % pr["pair"], "pair": pr["pair"], "kind": pr["kind"],
                    "label": "invalid", "record": pr["defect"]})
    return out


# ---------------------------------------------------------------- mock reviewers (they really apply the rules)
def _date_ok(s):
    try:
        datetime.date.fromisoformat(s)
        return True
    except ValueError:
        return False


RULES = (
    ("amount", lambda r: isinstance(r["amount"], int) and r["amount"] > 0),
    ("currency", lambda r: r["currency"] == "ZZD"),
    ("date", lambda r: _date_ok(r["date"])),
    ("sender", lambda r: bool(r["sender"].strip())),
    ("checksum", lambda r: r["checksum"] == r["amount"] % 97),
)


def make_reviewer(skip, strict):
    """skip: rule name -> predicate on j (pair // 5) for records where the rule is not applied (a blind spot).
    strict: pair numbers this reviewer blocks whatever the record says (an over-strict block)."""
    def review(rec):
        p = int(rec["id"].split("-")[1])
        j = p // 5
        if p in strict:
            return "block"
        for name, rule in RULES:
            if name in skip and skip[name](j):
                continue
            if not rule(rec):
                return "block"
        return "clear"
    return review


R1 = make_reviewer({"date": lambda j: j % 3 == 1, "checksum": lambda j: j % 3 == 0}, {3, 17})
R2 = make_reviewer({"sender": lambda j: j % 2 == 0, "checksum": lambda j: j % 3 == 0}, {17})
PERFECT = make_reviewer({}, set())
ALWAYS_CLEAR = lambda rec: "clear"      # noqa: E731
ALWAYS_BLOCK = lambda rec: "block"      # noqa: E731


# ---------------------------------------------------------------- simulated latency
def _h(seat, case_id):
    return int(hashlib.sha256(("%s|%s" % (seat, case_id)).encode("utf-8")).hexdigest(), 16)


def lat_ontime(seat, case_id):
    return 200 + _h(seat, case_id) % 801        # 200..1000, always within budget


def lat_natural(seat, case_id):
    return 200 + _h(seat, case_id) % 1000       # 200..1199, about one in five is late


def replies_for(cond, case, reviewers):
    """[(seat, vote, arrival)] for one case; a missing reviewer sends nothing."""
    out = []
    cid = case["case_id"]
    for seat in SEATS:
        vote = reviewers[seat](case["record"])
        if cond == "natural":
            arr = lat_natural(seat, cid)
        elif cond in ("r1_missing", "r2_missing") and seat == cond[:2].upper():
            arr = None
        elif cond in ("r1_late", "r2_late") and seat == cond[:2].upper():
            arr = LATE_AT
        else:
            arr = lat_ontime(seat, cid)
        if arr is not None:
            out.append((seat, vote, arr))
    return out


# ---------------------------------------------------------------- policies
def first_per_seat(replies):
    """One vote per seat: the reviewer's own first reply. A second reply from the same reviewer fills nothing."""
    seen = {}
    for seat, vote, arr in sorted(replies, key=lambda x: (x[2], x[0])):
        if seat in SEATS and seat not in seen:
            seen[seat] = (vote, arr)
    return seen


def decide(policy, replies, budget=B):
    firsts = first_per_seat(replies)
    if policy == "M":                                    # the mutant: late replies count (test only)
        counted = firsts
    else:
        counted = {s: v for s, v in firsts.items() if v[1] <= budget}
    votes = [v[0] for v in counted.values()]
    if "block" in votes:
        return "block"
    if policy == "A":
        return "admit" if votes else "hold"
    return "admit" if set(counted) == set(SEATS) else "hold"


def wait_ms(replies, budget=B):
    firsts = first_per_seat(replies)
    on_time = [v[1] for v in firsts.values() if v[1] <= budget]
    return max(on_time) if len(on_time) == len(SEATS) else budget


def outcome(label, decision):
    if label == "valid":
        return {"admit": "admitted_valid", "block": "false_findings", "hold": "false_holds"}[decision]
    return {"admit": "wrong_admissions", "block": "true_findings", "hold": "unresolved_invalid"}[decision]


def run_condition(cond, cases, reviewers):
    rows, late = [], []
    totals = {pol: dict.fromkeys(OUTCOMES, 0) for pol in ("A", "B")}
    wait_total = 0
    for c in cases:
        reps = replies_for(cond, c, reviewers)
        dA, dB = decide("A", reps), decide("B", reps)
        w = wait_ms(reps)
        wait_total += w
        totals["A"][outcome(c["label"], dA)] += 1
        totals["B"][outcome(c["label"], dB)] += 1
        by = {s: (v, a) for s, v, a in reps}
        rows.append([cond, c["case_id"], c["pair"], c["kind"], c["label"],
                     by.get("R1", ("", ""))[0], by.get("R1", ("", ""))[1],
                     by.get("R2", ("", ""))[0], by.get("R2", ("", ""))[1],
                     dA, dB, outcome(c["label"], dA), outcome(c["label"], dB), w])
        for seat, vote, arr in reps:
            if arr > B:
                late.append([cond, c["case_id"], c["label"], seat, vote, arr, dA, dB,
                             int(vote == "block" and dA == "admit"), int(vote == "clear" and dB == "hold")])
    for pol in totals:
        totals[pol]["unresolved_total"] = totals[pol]["false_holds"] + totals[pol]["unresolved_invalid"]
        totals[pol]["wait_ms_total"] = wait_total
        totals[pol]["wait_ms_mean"] = round(wait_total / len(cases), 1)
    return rows, late, totals


def synthetic(cases):
    rows, late, totals = [], [], {}
    for cond in CONDITIONS:
        revs = {"R1": R1, "R2": R1 if cond == "twin" else R2}
        r, l, t = run_condition(cond, cases, revs)
        rows += r
        late += l
        totals[cond] = t
    return rows, late, totals


# ---------------------------------------------------------------- exact statistics
def _pmf(i, n, p):
    return math.comb(n, i) * p ** i * (1 - p) ** (n - i)


def _cdf(k, n, p):
    return sum(_pmf(i, n, p) for i in range(0, k + 1))


def clopper_pearson(k, n, alpha=0.05):
    def bisect(f, target, increasing):
        lo, hi = 0.0, 1.0
        for _ in range(200):
            mid = (lo + hi) / 2
            if (f(mid) < target) == increasing:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2
    lower = 0.0 if k == 0 else bisect(lambda p: 1 - _cdf(k - 1, n, p), alpha / 2, True)
    upper = 1.0 if k == n else bisect(lambda p: _cdf(k, n, p), alpha / 2, False)
    return [round(lower, 4), round(upper, 4)]


def mcnemar_exact(b, c):
    n = b + c
    return 1.0 if n == 0 else round(min(1.0, 2 * _cdf(min(b, c), n, 0.5)), 4)


def fisher_two_sided(k1, n1, k2, n2):
    K, N = k1 + k2, n1 + n2
    def pm(x):
        return math.comb(n1, x) * math.comb(n2, K - x) / math.comb(N, K)
    obs = pm(k1)
    return round(min(1.0, sum(pm(x) for x in range(max(0, K - n2), min(n1, K) + 1) if pm(x) <= obs * (1 + 1e-9))), 4)


def phi_2x2(a, b, c, d):
    den = math.sqrt((a + b) * (c + d) * (a + c) * (b + d))
    return None if den == 0 else round((a * d - b * c) / den, 4)


# ---------------------------------------------------------------- replay of the supplied counts
SUPPLIED = {   # violations: (both clear in error, only first clears, only second clears, neither clears)
    "fields": {"violations": (2, 6, 4, 15), "valid_first_only_blocks": 0, "valid": 26},
    "inline": {"violations": (0, 7, 2, 18), "valid_first_only_blocks": 1, "valid": 26},
}
REPLAY_CONDS = ("full", "first_missing", "second_missing")


def replay_cases():
    out = []
    for fmt, s in SUPPLIED.items():
        cats = (("both_clear", "clear", "clear"), ("only_first_clears", "clear", "block"),
                ("only_second_clears", "block", "clear"), ("neither_clears", "block", "block"))
        n = 0
        for (cat, v1, v2), k in zip(cats, s["violations"]):
            for _ in range(k):
                out.append({"format": fmt, "case_id": "%s/violation-%02d" % (fmt, n), "label": "invalid",
                            "category": cat, "first": v1, "second": v2})
                n += 1
        for i in range(s["valid"]):
            v1 = "block" if i < s["valid_first_only_blocks"] else "clear"
            out.append({"format": fmt, "case_id": "%s/valid-%02d" % (fmt, i), "label": "valid",
                        "category": "first_blocks" if v1 == "block" else "none_block", "first": v1, "second": "clear"})
    return out


def replay(cases):
    rows, totals = [], {}
    for c in cases:
        row = [c["format"], c["case_id"], c["label"], c["category"], c["first"], c["second"]]
        for cond in REPLAY_CONDS:
            reps = []
            if cond != "first_missing":
                reps.append(("R1", c["first"], 0))
            if cond != "second_missing":
                reps.append(("R2", c["second"], 0))
            for pol in ("A", "B"):
                d = decide(pol, reps)
                t = totals.setdefault(c["format"], {}).setdefault(cond, {}).setdefault(pol, dict.fromkeys(OUTCOMES, 0))
                t[outcome(c["label"], d)] += 1
                row.append(d)
        rows.append(row)
    stats = {}
    for fmt, s in SUPPLIED.items():
        a, b, c_, d = s["violations"]
        n = a + b + c_ + d
        stats[fmt] = {
            "n_violations": n, "n_valid": s["valid"],
            "both_clear": {"k": a, "rate": round(a / n, 4), "ci95": clopper_pearson(a, n)},
            "first_clears": {"k": a + b, "rate": round((a + b) / n, 4), "ci95": clopper_pearson(a + b, n)},
            "second_clears": {"k": a + c_, "rate": round((a + c_) / n, 4), "ci95": clopper_pearson(a + c_, n)},
            "valid_blocked_by_any": {"k": s["valid_first_only_blocks"],
                                     "ci95": clopper_pearson(s["valid_first_only_blocks"], s["valid"])},
            "mcnemar_exact_p_first_vs_second": mcnemar_exact(b, c_),
            "both_clear_expected_if_independent": round((a + b) * (a + c_) / n, 4),
            "phi_of_misses": phi_2x2(a, b, c_, d),
        }
    f, i = SUPPLIED["fields"]["violations"], SUPPLIED["inline"]["violations"]
    stats["between_formats_fisher_two_sided_p"] = {
        "both_clear": fisher_two_sided(f[0], 27, i[0], 27),
        "first_clears": fisher_two_sided(f[0] + f[1], 27, i[0] + i[1], 27),
        "second_clears": fisher_two_sided(f[0] + f[2], 27, i[0] + i[2], 27),
        "assumption": "formats treated as separate samples; per-case pairing across formats was not supplied",
    }
    return rows, totals, stats


# ---------------------------------------------------------------- tests T1-T12
def late_invariance(policy, cases):
    """(decisions that change when late replies are dropped, admits resting on fewer than two on-time clears)."""
    changed = late_admits = 0
    for cond in CONDITIONS:
        revs = {"R1": R1, "R2": R1 if cond == "twin" else R2}
        for c in cases:
            reps = replies_for(cond, c, revs)
            d_all = decide(policy, reps)
            d_drop = decide(policy, [r for r in reps if r[2] <= B])
            changed += d_all != d_drop
            on_time_clears = {s for s, v, a in reps if a <= B and v == "clear"}
            late_admits += d_all == "admit" and on_time_clears != set(SEATS)
    return changed, late_admits


def digest_rows(rows):
    return hashlib.sha256("\n".join(",".join(str(x) for x in r) for r in rows).encode("utf-8")).hexdigest()


def run_tests(pairs, cases, rows, rcases):
    t = []
    _, _, perf = run_condition("full", cases, {"R1": PERFECT, "R2": PERFECT})
    t.append(("T1 perfect reviewers admit 40 clean and block 40 twins",
              perf["B"]["admitted_valid"] == 40 and perf["B"]["true_findings"] == 40))
    _, _, ac = run_condition("full", cases, {"R1": ALWAYS_CLEAR, "R2": ALWAYS_CLEAR})
    _, _, ab = run_condition("full", cases, {"R1": ALWAYS_BLOCK, "R2": ALWAYS_BLOCK})
    t.append(("T2 always-clear gives 40 wrong admissions; always-block gives 40 false findings",
              ac["B"]["wrong_admissions"] == 40 and ab["B"]["false_findings"] == 40))
    t.append(("T3 arrival at the budget is on time, one ms later is late",
              decide("B", [("R1", "clear", 300), ("R2", "clear", B)]) == "admit"
              and decide("B", [("R1", "clear", 300), ("R2", "clear", B + 1)]) == "hold"
              and decide("A", [("R1", "clear", B + 1)]) == "hold"))
    t.append(("T4 one clear of two is no admit under B; two are",
              decide("B", [("R1", "clear", 300)]) == "hold"
              and decide("B", [("R1", "clear", 300), ("R2", "clear", 400)]) == "admit"))
    t.append(("T5 the same reviewer answering twice does not fill the second seat",
              decide("B", [("R1", "clear", 300), ("R1", "clear", 400)]) == "hold"
              and decide("B", [("R1", "block", 300), ("R1", "clear", 200)]) == "hold"))
    same = True
    for cond in CONDITIONS:
        revs = {"R1": R1, "R2": R1 if cond == "twin" else R2}
        for c in cases:
            one = [decide(p, replies_for(cond, c, revs)) for p in ("A", "B")]
            two = [decide(p, replies_for(cond, dict(c), revs)) for p in ("A", "B")]
            same = same and one == two
    t.append(("T6 the same record submitted twice gets the same decision", same))
    b_changed, b_late = late_invariance("B", cases)
    t.append(("T7 B is unchanged by late replies and never admits on a late answer", b_changed == 0 and b_late == 0))
    m_changed, m_late = late_invariance("M", cases)
    t.append(("T8 the mutant that counts late replies is caught by the same check", m_changed > 0 and m_late > 0))
    kept = True
    for r in rows:
        on_time_block = (r[5] == "block" and r[6] != "" and r[6] <= B) or (r[7] == "block" and r[8] != "" and r[8] <= B)
        if on_time_block:
            kept = kept and r[9] == "block" and r[10] == "block"
    t.append(("T9 every on-time block stays a finding under A and B", kept))
    t.append(("T10 each twin differs from its clean record in exactly one field",
              all(sum(pr["clean"][f] != pr["defect"][f] for f in FIELDS) == 1 for pr in pairs) and len(pairs) == 40))
    ok11 = True
    for fmt, s in SUPPLIED.items():
        mine = [c for c in rcases if c["format"] == fmt]
        cats = [sum(1 for c in mine if c["category"] == k) for k in
                ("both_clear", "only_first_clears", "only_second_clears", "neither_clears")]
        ok11 = (ok11 and tuple(cats) == s["violations"] and sum(c["label"] == "invalid" for c in mine) == 27
                and sum(c["label"] == "valid" for c in mine) == 26)
    t.append(("T11 replay cases rebuild 27 violations and 26 valid per format", ok11))
    again, _, _ = synthetic(cases_from(make_pairs()))
    t.append(("T12 two in-process runs give the same per-case digest", digest_rows(again) == digest_rows(rows)))
    return t, {"B": {"changed": b_changed, "late_authorized_admits": b_late},
               "M": {"changed": m_changed, "late_authorized_admits": m_late}}


# ---------------------------------------------------------------- output
def write_csv(name, header, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    with open(os.path.join(HERE, name), "w", encoding="utf-8", newline="") as f:
        f.write(buf.getvalue())


def sha_file(name):
    with open(os.path.join(HERE, name), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    plan_sha = sha_file("PLAN.md")
    pairs = make_pairs()
    cases = cases_from(pairs)
    rows, late, totals = synthetic(cases)
    rcases = replay_cases()
    rrows, rtotals, rstats = replay(rcases)
    tests, guard = run_tests(pairs, cases, rows, rcases)

    inv = [c for c in cases if c["label"] == "invalid"]
    val = [c for c in cases if c["label"] == "valid"]
    m1 = {c["pair"] for c in inv if R1(c["record"]) == "clear"}
    m2 = {c["pair"] for c in inv if R2(c["record"]) == "clear"}
    design = {"r1_misses": len(m1), "r2_misses": len(m2), "both_miss": len(m1 & m2), "only_r1": len(m1 - m2),
              "only_r2": len(m2 - m1), "neither": 40 - len(m1 | m2),
              "r1_clean_blocks": sum(R1(c["record"]) == "block" for c in val),
              "r2_clean_blocks": sum(R2(c["record"]) == "block" for c in val),
              "shared_clean_blocks": sum(R1(c["record"]) == "block" and R2(c["record"]) == "block" for c in val)}

    wa = {c: {p: totals[c][p]["wrong_admissions"] for p in ("A", "B")} for c in CONDITIONS}
    forced = ("r1_missing", "r2_missing", "r1_late", "r2_late")
    rw = {f: {c: [rtotals[f][c]["A"]["wrong_admissions"], rtotals[f][c]["B"]["wrong_admissions"]]
              for c in REPLAY_CONDS} for f in SUPPLIED}
    predictions = {
        "P1a B wrong admissions are 0 in the four missing or late conditions": all(wa[c]["B"] == 0 for c in forced),
        "P1b B wrong admissions never exceed full review (natural latency included)":
            all(wa[c]["B"] <= wa["full"]["B"] for c in forced + ("natural",)),
        "P2 A wrong admissions with a reviewer missing or late are at or above full review":
            all(wa[c]["A"] >= wa["full"]["A"] for c in forced),
        "P3 twin: B wrong admissions equal the first reviewer's misses alone":
            wa["twin"]["B"] == design["r1_misses"],
        "P4 B unchanged by late replies; the mutant is not":
            guard["B"]["changed"] == 0 and guard["M"]["changed"] > 0,
        "P5 every on-time block stays a finding": dict(tests)["T9 every on-time block stays a finding under A and B"],
        "P6 replay wrong admissions match the plan's arithmetic":
            rw == {"fields": {"full": [2, 2], "first_missing": [6, 0], "second_missing": [8, 0]},
                   "inline": {"full": [0, 0], "first_missing": [2, 0], "second_missing": [7, 0]}},
        "P6b B then holds 26 or 25 valid cases when a seat is missing":
            all(rtotals[f][c]["B"]["false_holds"] in (25, 26) for f in SUPPLIED
                for c in ("first_missing", "second_missing")),
        "design values: misses R1 6, R2 7, both 3; full review wrong admissions 3, false findings 2":
            (design["r1_misses"], design["r2_misses"], design["both_miss"]) == (6, 7, 3)
            and wa["full"]["B"] == 3 and totals["full"]["B"]["false_findings"] == 2,
    }
    late_counts = {}
    for r in late:
        d = late_counts.setdefault(r[0], {"late_replies": 0, "late_block_after_A_admit": 0, "late_clear_on_B_hold": 0})
        d["late_replies"] += 1
        d["late_block_after_A_admit"] += r[8]
        d["late_clear_on_B_hold"] += r[9]

    write_csv("per_case.csv", ["condition", "case_id", "pair", "kind", "label", "r1_vote", "r1_arrival_ms", "r2_vote",
                               "r2_arrival_ms", "decision_A", "decision_B", "outcome_A", "outcome_B", "wait_ms"], rows)
    write_csv("late_log.csv", ["condition", "case_id", "label", "reviewer", "vote", "arrival_ms", "decision_A",
                               "decision_B", "late_block_after_A_admit", "late_clear_on_B_hold"], late)
    write_csv("replay_cases.csv", ["format", "case_id", "label", "category", "first_vote", "second_vote"]
              + ["%s_%s" % (c, p) for c in REPLAY_CONDS for p in ("A", "B")], rrows)
    lines = ["%s  %s" % ("PASS" if ok else "FAIL", name) for name, ok in tests]
    with open(os.path.join(HERE, "tests.txt"), "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lines) + "\n")
    results = {
        "plan_sha256": plan_sha, "plan_matches_fixed_digest": plan_sha == PLAN_SHA_FIXED,
        "parameters": {"pairs": N_PAIRS, "budget_ms": B, "forced_late_arrival_ms": LATE_AT, "seats": list(SEATS),
                       "conditions": list(CONDITIONS)},
        "synthetic": {"design": design, "totals": totals, "late_log_counts": late_counts,
                      "late_evidence_guard": guard, "per_case_digest": digest_rows(rows)},
        "replay": {"supplied": {k: {"violations": list(v["violations"]), "valid": v["valid"],
                                    "valid_first_only_blocks": v["valid_first_only_blocks"]}
                                for k, v in SUPPLIED.items()}, "totals": rtotals, "statistics": rstats},
        "tests": {name: ("PASS" if ok else "FAIL") for name, ok in tests},
        "predictions": predictions,
    }
    with open(os.path.join(HERE, "results.json"), "w", encoding="utf-8", newline="") as f:
        f.write(json.dumps(results, indent=1, sort_keys=True) + "\n")
    names = ["PLAN.md", "sim.py", "results.json", "per_case.csv", "late_log.csv", "replay_cases.csv", "tests.txt"]
    with open(os.path.join(HERE, "SHA256SUMS"), "w", encoding="utf-8", newline="") as f:
        f.write("".join("%s  %s\n" % (sha_file(n), n) for n in names))
    print("\n".join(lines))
    print("predictions held: %d of %d" % (sum(bool(v) for v in predictions.values()), len(predictions)))
    return 0 if all(ok for _, ok in tests) and results["plan_matches_fixed_digest"] else 1


if __name__ == "__main__":
    sys.exit(main())

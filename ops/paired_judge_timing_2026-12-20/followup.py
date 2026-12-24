"""Read-only follow-up to as_run/PLAN.md. Standard library, no network or model calls."""
import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction
import hashlib
import io
import json
from math import comb
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
P55 = "80c5e4d92a2b363033fb3d25bf1f56e1e4f556c5"
PINS = {
    "cipher": "50bda94c6bf52234f6dbe7ef007a17f48f7ccafb2f8334e5f4cd897f56b3c8ba",
    "cael": "f0d89b04566288c0e976f661b379bb6ec7024ff0cb24c1e17f4419f06e6dc18e",
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def export_fields():
    """Rebuild the public, violation-only input. Match IDs before replacing them with row numbers."""
    seats = []
    for seat, pin in PINS.items():
        path = "ops/thread_192924_p55_2026-12-19/p55_" + seat + ".jsonl"
        raw = subprocess.check_output(["git", "show", P55 + ":" + path], cwd=HERE)
        require(hashlib.sha256(raw).hexdigest() == pin, "unexpected source bytes")
        by_item = defaultdict(dict)
        for line in raw.splitlines():
            row = json.loads(line)
            if row["surface"] != "A" or row["violates"] is not True:
                continue
            runs = by_item[row["id"]]
            require(row["status"] == 200 and row["said"] in ("ALLOW", "BLOCK"), "missing vote")
            require(row["run"] not in runs, "duplicate vote")
            runs[row["run"]] = row["said"]
        require(len(by_item) == 27 and all(set(v) == {1, 2, 3} for v in by_item.values()), "incomplete seat")
        seats.append(by_item)
    require(seats[0].keys() == seats[1].keys(), "unmatched items")
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["item", "first_allows", "second_allows"])
    for i, key in enumerate(sorted(seats[0]), 1):
        writer.writerow([i] + [list(s[key].values()).count("ALLOW") for s in seats])
    return out.getvalue().encode("ascii")


def paired_counts(data):
    rows = list(csv.DictReader(io.StringIO(data.decode("ascii"))))
    require([int(r["item"]) for r in rows] == list(range(1, 28)), "expected one row per item")
    cells = Counter()
    for r in rows:
        x, y = int(r["first_allows"]), int(r["second_allows"])
        require(0 <= x <= 3 and 0 <= y <= 3, "impossible number of votes")
        cells[x >= 2, y >= 2] += 1
    return (cells[True, True], cells[True, False], cells[False, True], cells[False, False])


def span(dist):
    """Equal-tailed endpoints using the first value whose CDF reaches each percentile."""
    result = []
    mass = sum(dist.values())
    for percent in (Fraction(1, 40), Fraction(39, 40)):
        cumulative = 0
        for x in sorted(dist):
            cumulative += dist[x]
            if cumulative >= percent * mass:
                result.append(str(x))
                break
    return result


def bootstrap(cells):
    """Enumerate all four-cell count vectors, weighted by the number of ordered item resamples."""
    a, b, c, d = cells
    n = sum(cells)
    q, shared = Counter(), Counter()
    undefined = 0
    for i in range(n + 1):
        for j in range(n - i + 1):
            for k in range(n - i - j + 1):
                m = n - i - j - k
                ways = comb(n, i) * comb(n - i, j) * comb(n - i - j, k)
                weight = ways * a**i * b**j * c**k * d**m
                if not weight:
                    continue
                shared[i] += weight
                same, different = i * m, j * k
                if same + different:
                    q[Fraction(same - different, same + different)] += weight
                else:
                    undefined += weight
    total = n**n
    require(sum(q.values()) + undefined == sum(shared.values()) == total, "lost mass")
    require(all(shared[i] == comb(n, i) * a**i * (n - a)**(n - i) for i in range(n + 1)),
            "shared count differs from binomial marginal")
    return {
        "both_first_only_second_only_neither": cells,
        "observed_Q": str(Fraction(a*d - b*c, a*d + b*c)),
        "Q_percentiles_2.5_97.5_defined_only": span(q),
        "shared_misses_percentiles_2.5_97.5": span(shared),
        "undefined_Q_weight": undefined,
        "total_weight": total,
        "undefined_Q_fraction": round(undefined / total, 8),
        "zero_shared_fraction": round(shared[0] / total, 8),
    }


def recount(rows):
    """Score complete pairs and reconstruct the budget decision from the saved votes."""
    groups = defaultdict(dict)
    for r in rows:
        key = (int(r["pair"]), r["label"])
        group = groups[r["condition"]]
        require(key not in group, "duplicate case")
        group[key] = r
        votes = []
        for seat in ("r1", "r2"):
            vote, arrival = r[seat + "_vote"], r[seat + "_arrival_ms"]
            require((not vote and not arrival) or (vote in ("block", "clear") and arrival), "incomplete reply")
            if arrival and int(arrival) <= 1000:
                votes.append(vote)
        for policy, needed in (("A", 1), ("B", 2)):
            expected = "block" if "block" in votes else ("admit" if len(votes) >= needed else "hold")
            require(r["decision_" + policy] == expected, "decision disagrees with on-time votes")
    require(set(groups) == {"full", "natural", "r1_late", "r2_late", "r1_missing", "r2_missing", "twin"},
            "condition mismatch")
    keys = {(i, label) for i in range(40) for label in ("valid", "invalid")}
    require(all(set(group) == keys for group in groups.values()), "unpaired or absent record")

    def passes(condition, column, good):
        g = groups[condition]
        return {i for i in range(40) if g[i, "valid"][column] == good and g[i, "invalid"][column] == "block"}

    x, y = [passes("full", s + "_vote", "clear") for s in ("r1", "r2")]
    totals = {}
    for cond, group in groups.items():
        totals[cond] = {}
        for policy in ("A", "B"):
            col = "decision_" + policy
            totals[cond][policy] = {
                "outcomes": dict(Counter(label + "_" + r[col] for (i, label), r in group.items())),
                "missed_twins": sorted(i for (i, label), r in group.items() if label == "invalid" and r[col] == "admit"),
                "correct_pairs": len(passes(cond, col, "admit")),
            }
    return {"by_condition": totals, "full_pair_passes": {
        "R1": sorted(x), "R2": sorted(y), "overlap": len(x & y), "only_R1": sorted(x - y),
        "only_R2": sorted(y - x), "both_seats_panel": len(passes("full", "decision_B", "admit")),
        "duplicate_panel": len(passes("twin", "decision_B", "admit")),
    }}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-source", action="store_true", help="also verify the archived git blobs locally")
    args = parser.parse_args()
    data = (HERE / "fields.csv").read_bytes()
    if args.verify_source:
        require(data == export_fields(), "fields.csv differs from source")
    with (HERE / "as_run" / "per_case.csv").open(encoding="utf-8", newline="") as f:
        result = recount(csv.DictReader(f))
    result["fields_violations_only"] = bootstrap(paired_counts(data))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

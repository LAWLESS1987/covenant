"""Offline sensitivity analysis for two scripted delay scenarios. See REMEDY.md."""
import argparse
import csv
import hashlib
import io
import json
from fractions import Fraction
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = {
    "per_case.csv": "cac3973ba6b8d38c63422e7a1d8163ec154ac09c0278c4977229823640d6782a",
    "late_log.csv": "209f2247ebc3186f5f330266aa7318bf2a09ac58033c4fc936c757155d1196b6",
}
PAIRS = range(40)
LABELS = ("valid", "invalid")
RATE = Fraction(1, 10)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def read(name):
    data = (HERE / "as_run" / name).read_bytes()
    require(hashlib.sha256(data).hexdigest() == PINS[name], f"changed source: {name}")
    return list(csv.DictReader(io.StringIO(data.decode("ascii"))))


def actions(cases, log, late):
    """Rebuild provisional starts and match each late vote by case ID."""
    condition = late + "_late"
    delayed = {}
    for event in log:
        if event["condition"] == condition:
            key = event["case_id"]
            require(key not in delayed, "duplicate late vote")
            delayed[key] = event
    started, requested, seen = set(), set(), set()
    early = "r2" if late == "r1" else "r1"
    for row in cases:
        if row["condition"] != condition:
            continue
        case = int(row["pair"]), row["label"]
        event = delayed.pop(row["case_id"], None)
        require(case not in seen and event is not None, "duplicate case or missing late vote")
        seen.add(case)
        start = row[early + "_vote"] == "clear"
        undo = start and row[late + "_vote"] == "block"
        require(int(row[early + "_arrival_ms"]) <= 1000 < int(row[late + "_arrival_ms"]),
                "unexpected budget split")
        require(event["reviewer"] == late.upper() and event["label"] == case[1]
                and event["arrival_ms"] == row[late + "_arrival_ms"]
                and event["vote"] == row[late + "_vote"], "late vote mismatch")
        require((row["decision_A"] == "admit") == start
                and int(event["late_block_after_A_admit"]) == undo, "action mismatch")
        if start:
            started.add(case)
        if undo:
            requested.add(case)
    require(seen == set(product(PAIRS, LABELS)) and not delayed, "incomplete join")
    return started, requested


def good_pairs(present):
    return {i for i in PAIRS if (i, "valid") in present and (i, "invalid") not in present}


def assess(fixed, observed_active, unknown):
    """Bound what a reader knows, without peeking at unresolved effects."""
    present = fixed | observed_active
    possible = present | unknown
    good = {i for i in PAIRS if (i, "valid") in present and (i, "invalid") not in possible}
    bad = {i for i in PAIRS if (i, "valid") not in possible or (i, "invalid") in present}
    return dict(confirmed_good=len(good), known_bad=len(bad),
                undetermined=len(PAIRS) - len(good | bad),
                active_remedies=len(observed_active), unverified_remedies=len(unknown))


def analyze(started, requested):
    # Successful reversals remove these effects. An unchallenged start persists.
    fixed = started - requested
    claimed = good_pairs(fixed)
    attempts = sorted(requested)
    outcomes = []
    expected = {}
    for mask in product((False, True), repeat=len(attempts)):
        failed = {key for key, flag in zip(attempts, mask) if flag}
        weight = RATE ** len(failed) * (1 - RATE) ** (len(attempts) - len(failed))
        actual = good_pairs(fixed | failed)
        overstated, understated = claimed - actual, actual - claimed
        metrics = dict(good=len(actual), falsely_good=len(overstated), falsely_bad=len(understated),
                       failed_actions=len(failed),
                       bad_pairs_with_failed_action=len({i for i, _ in failed} - actual),
                       any_falsely_good=int(bool(overstated)),
                       same_total_wrong_pairs=int(actual != claimed and len(actual) == len(claimed)))
        for key, value in metrics.items():
            expected[key] = expected.get(key, 0) + weight * value
        outcomes.append(dict(failed=sorted(failed), probability=str(weight), good=len(actual),
                             falsely_good=sorted(overstated), falsely_bad=sorted(understated)))
    require(sum(Fraction(row["probability"]) for row in outcomes) == 1, "lost probability")
    no_reads = assess(fixed, set(), requested)
    return dict(
        started=sorted(started), requested_and_accepted=attempts,
        claims_good_if_acceptance_closes_record=sorted(claimed),
        zero_failures_good=len(claimed), all_fail_good=len(good_pairs(started)),
        no_outside_reads=no_reads, expectation={k: str(v) for k, v in expected.items()},
        cases=outcomes,
    )


def report():
    cases, log = read("per_case.csv"), read("late_log.csv")
    return dict(inputs=PINS, failure_probability_per_attempt=str(RATE),
                scenarios={seat + "_late": analyze(*actions(cases, log, seat)) for seat in ("r1", "r2")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="compare against the archived replay")
    args = parser.parse_args()
    text = json.dumps(report(), indent=2, sort_keys=True) + "\n"
    if args.verify:
        require(text.encode("ascii") == (HERE / "remedy.json").read_bytes(), "output mismatch")
        print("Both delay scenarios match the archive.")
    else:
        print(text, end="")

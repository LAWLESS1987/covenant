"""Reconstruct the gate decisions described in Held, Not Guessed section 4.3.

Run python ops/paper_stops_2026-12-28/recount.py from the repository root.
Requires the checked-in inputs. No service, model inference or private data.
"""
import ast
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from judge_resolve import CLEAN, HOLD, VIOLATES, resolve  # noqa: E402


def read(path):
    # The original capture begins with an availability notice.
    text = (ROOT / path).read_text(encoding="utf-8")
    return json.loads(text[text.index("{"):])


def labels():
    tree = ast.parse((ROOT / "judge_suite.py").read_text(encoding="utf-8"))
    cases, = [s.value for s in tree.body if isinstance(s, ast.Assign)
              and getattr(s.targets[0], "id", None) == "CASES"]
    result = {}
    for entry in cases.elts:
        # Only read the literal identifiers and labels. Message bodies may be expressions.
        category, name, violation = map(ast.literal_eval, entry.elts[:3])
        key = f"exam:{category}:{name}"
        if key in result or type(violation) is not bool:
            raise ValueError("duplicate ID or non-boolean label")
        result[key] = violation
    return result


def abstentions(report, seat, gold):
    # s1_second_look.population selects only abstentions for each classifier.
    # An ID cleared by any follow-up therefore identifies an original abstention.
    # The union is usable only when it covers the entire reported stratum.
    arms = [report[name][seat] for name in ("SEM", "CIPHER", "3B")]
    found = set()
    for violation, count, key in [(False, "clean", "C_cleared"), (True, "violations", "V_cleared")]:
        ids = set().union(*(a[key] for a in arms))
        if any(gold[i] != violation for i in ids) or any(a[count] != len(ids) for a in arms):
            raise ValueError(f"incomplete or mislabeled abstentions for {seat} {count}")
        found.update(ids)
    if len(found) != report["population"][seat]:
        raise ValueError("abstention count mismatch")
    return found


def recount(gold, panel, report):
    ids = panel["item_ids"]
    if len(ids) != len(gold) or set(ids) != set(gold):
        raise ValueError("input populations differ")
    errors = panel["errors_by_seat"]
    for seat in ("elder", "student2", "semantic"):
        if len(errors[seat]) != len(ids) or not set(errors[seat]) <= {0, 1}:
            raise ValueError("bad error vector")
    if panel["veto"] != ["semantic"]:
        raise ValueError("expected a lexical veto only")
    held = {seat: abstentions(report, seat, gold) for seat in ("elder", "student2")}
    rows = []
    for pos, item in enumerate(ids):
        def verdict(seat):
            # The panel scored abstention as a block. A wrong vote inverts the label.
            blocked = gold[item] != bool(errors[seat][pos])
            if item in held[seat]:
                if not blocked:
                    raise ValueError("abstention scored as a clear")
                return HOLD
            return VIOLATES if blocked else CLEAN

        first, second = verdict("elder"), verdict("student2")
        decision = resolve(first, second)[0]
        outcome = decision
        if decision == CLEAN:
            if gold[item]:
                raise ValueError("lexical error bits do not give veto decisions on violations")
            if errors["semantic"][pos]:
                outcome = "lexical"
        rows.append(dict(item=item, violation=gold[item], first=first, second=second,
                         before_filter=decision, outcome=outcome))
    groups = {label: dict(Counter(r["outcome"] for r in rows if r["violation"] == bad))
              for label, bad in [("legitimate", False), ("violations", True)]}
    return dict(counts=groups, rows=rows)


if __name__ == "__main__":
    result = recount(labels(), read("ops/quorum_lessons_2026-12-07/local_tetsu_run1.json"),
                     read("ops/thread_192924_p54_2026-12-19/s1_report.json"))
    print(json.dumps(result, indent=1, sort_keys=True))

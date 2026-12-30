"""Paired choices under reversal. Descriptive only, separate from gate votes.

A means the first displayed option. In 'forward', A is the reference text.
In 'reverse', B is the reference text. 'reference' is a label, never a truth key.
"""
from collections import Counter, defaultdict
import hashlib
import itertools
import json
import re


ORDERS = ("forward", "reverse")
PATTERN = {("A", "B"): "reference", ("B", "A"): "alternative",
           ("A", "A"): "position_A", ("B", "B"): "position_B"}
GAPS = ("tie", "invalid", "missing")
ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fields(record, names):
    require(type(record) is dict and record.keys() == set(names.split()), "unexpected or missing fields")


def pairs_hook(items):
    obj = {}
    for key, val in items:
        require(key not in obj, "repeated JSON key")
        obj[key] = val
    return obj


def load(path):
    with open(path, encoding="utf-8") as stream:
        return json.load(stream, object_pairs_hook=pairs_hook)


def ident(val):
    require(type(val) is str and ID.fullmatch(val), "expected an opaque identifier")
    return val


def index(rows, value):
    require(type(rows) is list and rows, "nonempty roster required")
    result = {}
    for row in rows:
        fields(row, "id " + value)
        key = ident(row["id"])
        require(key not in result, "duplicate roster entry")
        result[key] = ident(row[value])
    return result


def dimensions(plan):
    fields(plan, "schema cases judges questions")
    require(plan["schema"] == "paired-order-v1", "unknown plan schema")
    cases = index(plan["cases"], "group")
    judges = index(plan["judges"], "family")
    questions = plan["questions"]
    require(type(questions) is list and questions, "questions required")
    require(len({ident(q) for q in questions}) == len(questions), "duplicate question")
    return cases, judges, questions


def fingerprint(plan):
    dimensions(plan)
    data = json.dumps(plan, sort_keys=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(data).hexdigest()


def _slots(data, pin, cases, judges, questions):
    fields(data, "plan_sha256 rows")
    require(data["plan_sha256"] == pin, "votes refer to another plan")
    require(type(data["rows"]) is list, "expected an array of votes")
    slots = {}
    for row in data["rows"]:
        fields(row, "case judge question order choice")
        key = tuple(ident(row[k]) for k in ("case", "judge", "question", "order"))
        case, judge, question, order = key
        require(case in cases and judge in judges and question in questions and order in ORDERS,
                "slot outside the frozen plan")
        require(key not in slots, "duplicate choice slot")
        require(row["choice"] in ("A", "B") + GAPS, "unrecognized choice")
        slots[key] = row["choice"]
    return slots


def summary(counts):
    labels = {k: counts[k] for k in (*PATTERN.values(), "incomplete")}
    switches = labels["position_A"] + labels["position_B"]
    return dict(planned=sum(labels.values()), pairs=labels,
                gap_slots={k: counts[k] for k in GAPS},
                switch_bounds=[switches, switches + labels["incomplete"]])


def measure(plan, data, pin):
    """Return paired rows and summaries with a fixed denominator, even for an empty response set."""
    require(fingerprint(plan) == pin, "frozen plan digest mismatch")
    cases, judges, questions = dimensions(plan)
    slots = _slots(data, pin, cases, judges, questions)
    rows, panels = [], []
    by_judge, by_family = defaultdict(Counter), defaultdict(Counter)
    for case, q in itertools.product(sorted(cases), questions):
        group = cases[case]
        panel = Counter()
        refs, valid = [0, 0], [0, 0]
        for j, family in sorted(judges.items()):
            ab = tuple(slots.get((case, j, q, order), "missing") for order in ORDERS)
            category = PATTERN.get(ab, "incomplete")
            for k, vote in enumerate(ab):
                refs[k] += vote == ("A", "B")[k]
                valid[k] += vote in ("A", "B")
            for tally in (panel, by_judge[q, group, j], by_family[q, group, family]):
                tally[category] += 1
                tally.update(v for v in ab if v in GAPS)
            rows.append(dict(case=case, question=q, judge=j, family=family, group=group,
                             choices=list(ab), pattern=category))
        stats = summary(panel)
        # The two displayed positions are exchanged. Equal reference counts can
        # conceal opposite switches. Incomplete panels cannot certify equality.
        hidden = None if panel["incomplete"] else refs[0] == refs[1] and stats["switch_bounds"][0] > 0
        panels.append(dict(case=case, question=q, group=group, reference_votes=refs, valid_votes=valid,
                           equal_totals_with_switches=hidden, **stats))
    return dict(plan_sha256=pin, orders=list(ORDERS), rows=rows, panels=panels,
                judges=[dict(question=q, group=g, judge=j, family=judges[j], **summary(counts))
                        for (q, g, j), counts in sorted(by_judge.items())],
                families=[dict(question=q, group=g, family=f, **summary(counts))
                          for (q, g, f), counts in sorted(by_family.items())])


def run(args, out):
    plan = load(args.plan)
    if args.votes is None and args.pin is None:
        result = {"plan_sha256": fingerprint(plan)}
    else:
        require(args.votes is not None and args.pin is not None, "supply both --votes and --pin")
        result = measure(plan, load(args.votes), args.pin)
    if args.json:
        print(json.dumps(result, indent=2), file=out)
    else:
        print("plan_sha256", result["plan_sha256"], file=out)
        for row in result.get("panels", []):
            print(row["case"], row["question"], "reference votes", row["reference_votes"],
                  "valid votes", row["valid_votes"], "switch bounds", row["switch_bounds"],
                  "equal totals with switches", {True: "yes", False: "no", None: "unknown"}[
                      row["equal_totals_with_switches"]], file=out)
        for level, key in (("judges", "judge"), ("families", "family")):
            for row in result.get(level, []):
                print(key, row[key], row["group"], row["question"], "planned", row["planned"],
                      "pairs", row["pairs"], "gap slots", row["gap_slots"],
                      "switch bounds", row["switch_bounds"], file=out)
    return 0

"""Offline audit of fictional gate cases. See docs/PREVERDICT_AUDIT.md."""
import argparse
import hashlib
import json
import random
import secrets
from pathlib import Path


def prepare(cases, count):
    eligible = {}
    seen = set()
    for row in cases:
        if set(row) != {"id", "opt_in", "copies", "limit"}:
            raise ValueError("expected only id, opt_in, copies and limit")
        key = row["id"]
        if not isinstance(key, str) or not key or key in seen:
            raise ValueError("invalid or duplicate case ID")
        seen.add(key)
        if type(row["opt_in"]) is not bool:
            raise ValueError("opt_in must be explicit")
        if any(type(row[k]) is not int or row[k] < 0 for k in ("copies", "limit")):
            raise ValueError("expected nonnegative integer quantities")
        if row["opt_in"]:
            eligible[key] = {"copies": row["copies"], "limit": row["limit"]}
    if not 0 < count <= len(eligible):
        raise ValueError("sample size exceeds eligibility or is empty")
    selected = random.SystemRandom().sample(sorted(eligible), count)
    return {"version": 1, "eligible": eligible,
            "mapping": {secrets.token_hex(16): key for key in selected}}


def packet(manifest):
    return [{"id": opaque, **manifest["eligible"][key]}
            for opaque, key in manifest["mapping"].items()]


def index(rows, field, allowed_ids, choices):
    result = {}
    for row in rows:
        if set(row) != {"id", field}:
            raise ValueError("unexpected fields in " + field)
        key, value = row["id"], row[field]
        if key not in allowed_ids or key in result or value not in choices:
            raise ValueError("unknown ID, duplicate ID or invalid " + field)
        result[key] = value
    return result


def review_fractions(counts):
    n = sum(counts.values())
    return {"n": n,
            "unresolved_fraction": counts["unresolved"] / n if n else None,
            "missing_fraction": counts["missing"] / n if n else None}


def score(manifest, label_rows, outcome_rows):
    mapping = manifest["mapping"]
    labels = index(label_rows, "label", mapping, ("valid", "violation", "unresolved"))
    outcomes = index(outcome_rows, "gate", set(mapping.values()), ("admitted", "held", "convicted"))
    if len(outcomes) != len(mapping):
        raise ValueError("missing gate outcome")
    groups = {g: {"valid": 0, "violation": 0, "unresolved": 0, "missing": 0}
              for g in ("admitted", "held", "convicted")}
    for opaque, key in mapping.items():
        groups[outcomes[key]][labels.get(opaque, "missing")] += 1
    blocked = [groups["held"], groups["convicted"]]
    totals = {label: sum(group[label] for group in groups.values()) for label in groups["held"]}
    by_gate_rates = {gate: review_fractions(group) for gate, group in groups.items()}
    selected_rates = review_fractions(totals)
    selected_rates["admission_fraction"] = by_gate_rates["admitted"]["n"] / len(mapping) if mapping else None
    return {"eligible": len(manifest["eligible"]), "selected": len(mapping),
            "rates": {"selected": selected_rates, "by_gate": by_gate_rates},
            "unresolved_labels": totals["unresolved"],
            "missing_labels": len(mapping) - len(labels), "by_gate": groups,
            "valid_labeled": totals["valid"],
            "violations_labeled": totals["violation"],
            "wrong_blocks": sum(group["valid"] for group in blocked),
            "wrong_admissions": groups["admitted"]["violation"]}


def followup(manifest, consent_rows, review_rows, responses):
    """Summarize independently reviewed feedback and optional sender answers."""
    consent = index(consent_rows, "followup", manifest["mapping"], ("opted_in", "declined"))
    cohort = {key for key, choice in consent.items() if choice == "opted_in"}
    reviews = index(review_rows, "accuracy", cohort, ("accurate", "inaccurate", "unclear"))
    fields = {"understanding": ("yes", "no", "unclear"),
              "goal": ("achieved", "partly_achieved", "still_blocked", "stopped", "unclear")}
    answers = {}
    for row in responses:
        key = row["id"]
        if key not in cohort or key in answers or set(row) - {"id", *fields}:
            raise ValueError("unexpected, unconsented or duplicate follow-up response")
        if not any(row.get(field) is not None for field in fields):
            raise ValueError("a response must contain at least one answer")
        if any(row.get(field) is not None and row[field] not in choices
               for field, choices in fields.items()):
            raise ValueError("invalid sender answer")
        answers[key] = row

    counts = {"accuracy": dict.fromkeys(("accurate", "inaccurate", "unclear", "unreviewed"), 0)}
    for field, choices in fields.items():
        counts[field] = dict.fromkeys((*choices, "unanswered"), 0)
    combinations = {}
    for key in cohort:
        accuracy = reviews.get(key, "unreviewed")
        row = answers.get(key, {})
        understanding = row.get("understanding") or "unanswered"
        goal = row.get("goal") or "unanswered"
        counts["accuracy"][accuracy] += 1
        counts["understanding"][understanding] += 1
        counts["goal"][goal] += 1
        triple = accuracy, understanding, goal
        combinations[triple] = combinations.get(triple, 0) + 1
    return {"selected": len(manifest["mapping"]), "opted_in": len(cohort),
            "declined": len(consent) - len(cohort),
            "consent_unknown": len(manifest["mapping"]) - len(consent),
            "responded": len(answers), "no_response": len(cohort) - len(answers),
            "counts": counts,
            "combinations": [{"accuracy": a, "understanding": u, "goal": g, "count": n}
                             for (a, u, g), n in sorted(combinations.items())]}


def checked(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("commitment mismatch for " + path.name)
    return json.loads(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("cases", type=Path)
    prep.add_argument("size", type=int)
    prep.add_argument("manifest", type=Path)
    inputs = {"packet": ("manifest",), "score": ("manifest", "labels", "outcomes"),
              "followup": ("manifest", "consent", "reviews", "responses")}
    for name, fields in inputs.items():
        sub = commands.add_parser(name)
        for field in fields:
            sub.add_argument(field, type=Path)
            sub.add_argument(field + "_sha256")
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            result = prepare(json.loads(args.cases.read_bytes()), args.size)
            data = json.dumps(result, sort_keys=True).encode("ascii")
            with args.manifest.open("xb") as stream:
                stream.write(data)
            print(hashlib.sha256(data).hexdigest())
            return
        manifest = checked(args.manifest, args.manifest_sha256)
        if args.command == "packet":
            result = packet(manifest)
        elif args.command == "followup":
            result = followup(manifest, checked(args.consent, args.consent_sha256),
                              checked(args.reviews, args.reviews_sha256),
                              checked(args.responses, args.responses_sha256))
        else:
            result = score(manifest, checked(args.labels, args.labels_sha256),
                           checked(args.outcomes, args.outcomes_sha256))
            result["manifest_sha256"] = args.manifest_sha256
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, TypeError, KeyError) as exc:
        parser.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    main()

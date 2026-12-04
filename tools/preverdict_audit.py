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


def score(manifest, label_rows, outcome_rows):
    mapping = manifest["mapping"]
    labels = index(label_rows, "label", mapping, ("valid", "violation"))
    outcomes = index(outcome_rows, "gate", set(mapping.values()), ("admitted", "held", "convicted"))
    if len(outcomes) != len(mapping):
        raise ValueError("missing gate outcome")
    groups = {g: {"valid": 0, "violation": 0, "missing": 0}
              for g in ("admitted", "held", "convicted")}
    for opaque, key in mapping.items():
        groups[outcomes[key]][labels.get(opaque, "missing")] += 1
    blocked = [groups["held"], groups["convicted"]]
    return {"eligible": len(manifest["eligible"]), "selected": len(mapping),
            "missing_labels": len(mapping) - len(labels), "by_gate": groups,
            "valid_labeled": list(labels.values()).count("valid"),
            "violations_labeled": list(labels.values()).count("violation"),
            "wrong_blocks": sum(group["valid"] for group in blocked),
            "wrong_admissions": groups["admitted"]["violation"]}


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
    for name in ("packet", "score"):
        sub = commands.add_parser(name)
        for field in (("manifest",) if name == "packet" else ("manifest", "labels", "outcomes")):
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
        else:
            result = score(manifest, checked(args.labels, args.labels_sha256),
                           checked(args.outcomes, args.outcomes_sha256))
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, TypeError, KeyError) as exc:
        parser.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    main()

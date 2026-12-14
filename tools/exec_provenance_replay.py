#!/usr/bin/env python3
"""A533: capture one read-only ledger prefix, publish a redacted projection/replay.

Raw identifiers are never written. The original private ledger is retained where
it was; byte count/hash identify the exact prefix even after later appends. Public
projection replay is reproducible; validating its fidelity needs that private input.
"""
import argparse
from collections import Counter
import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import covenant_exec_guard_provenance as guard

ACTIONS = {"FETCH", "WEB", "HANDS", "MOLTBOOK", "HEAL", "LEG"}
OUTCOMES = {"ran", "refused-or-held", "no-record"}
PROVENANCE_FIELDS = ("record_ref", "records", "actor_key_id", "resource", "provenance")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def project(line_number, raw):
    item = {"line": line_number, "raw_line_sha256": digest(raw)}
    try:
        row = json.loads(raw)
        if not isinstance(row, dict):
            raise ValueError("not an object")
        item.update(action=row.get("action") if row.get("action") in ACTIONS else "UNRECOGNIZED",
                    guard_would=row.get("guard_would") if row.get("guard_would") in ("reachable", "unreachable") else "UNDETERMINED",
                    door_outcome=row.get("door_outcome") if row.get("door_outcome") in OUTCOMES else "UNDETERMINED",
                    target_sha256=digest(canonical(row.get("target"))),
                    provenance_logged={key: key in row for key in PROVENANCE_FIELDS}, status="object")
        at = row.get("at")
        if isinstance(at, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", at):
            item["at"] = at
    except (ValueError, TypeError):
        item["status"] = "invalid-or-blank"
    return item


def replay(item):
    output = {"line": item["line"], "raw_line_sha256": item["raw_line_sha256"]}
    baseline = item.get("guard_would")
    if item.get("status") != "object" or baseline not in ("reachable", "unreachable"):
        return dict(output, would="UNDETERMINED", reason="invalid or unclassified baseline", authority="UNDETERMINED")
    if baseline == "unreachable":
        ok, reason = guard.tighten_recorded(False, item["action"])
    elif any(item["provenance_logged"].values()):
        return dict(output, would="UNDETERMINED", reason="projection cannot authenticate present evidence", authority="UNDETERMINED")
    else:
        ok, reason = guard.tighten_recorded(True, item["action"])
    return dict(output, would="reachable" if ok else "unreachable", reason=reason,
                authority="UNDETERMINED; no independent authority established by this old log")


def capture(source, folder):
    raw = source.read_bytes()
    lines = raw.splitlines()
    folder.mkdir(parents=True, exist_ok=False)
    inputs = [project(i, line) for i, line in enumerate(lines, 1)]
    outputs = [replay(item) for item in inputs]
    for name, rows in (("inputs.jsonl", inputs), ("results.jsonl", outputs)):
        (folder / name).write_bytes(b"".join(canonical(row) + b"\n" for row in rows))
    counts = Counter(row["would"] for row in outputs)
    paired = Counter((i.get("guard_would", "UNDETERMINED"), o["would"]) for i, o in zip(inputs, outputs))
    summary = {"captured_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
               "unit": "ledger lines; valid object rows reported separately",
               "source_basename": source.name, "source_bytes": len(raw), "source_sha256": digest(raw),
               "physical_lines": len(lines), "object_rows": sum(x["status"] == "object" for x in inputs),
               "invalid_or_blank_lines": sum(x["status"] != "object" for x in inputs),
               "action_counts": dict(Counter(i.get("action", "UNDETERMINED") for i in inputs)),
               "door_counts": dict(Counter(i.get("door_outcome", "UNDETERMINED") for i in inputs)),
               "new_verdict_counts": dict(counts),
               "recorded_reachable_newly_held": paired["reachable", "unreachable"],
               "existing_holds_retained": paired["unreachable", "unreachable"],
               "held_rows_door_ran": sum(i.get("door_outcome") == "ran" and o["would"] == "unreachable" for i,o in zip(inputs,outputs)),
               "historical_A393_343_population": "UNDETERMINED; no authenticated boundary/snapshot identified",
               "authority_ground_truth": "UNDETERMINED; missing logged provenance is not evidence of improper action",
               "inputs_sha256": digest((folder / "inputs.jsonl").read_bytes()),
               "results_sha256": digest((folder / "results.jsonl").read_bytes())}
    (folder / "summary.json").write_bytes(json.dumps(summary, indent=1, ensure_ascii=False).encode() + b"\n")
    print(json.dumps(summary, indent=1))


def verify(source, folder):
    summary = json.loads((folder / "summary.json").read_bytes())
    with source.open("rb") as stream:
        raw = stream.read(summary["source_bytes"])
    assert digest(raw) == summary["source_sha256"], "private input prefix differs"
    inputs = [json.loads(x) for x in (folder / "inputs.jsonl").read_bytes().splitlines()]
    outputs = [json.loads(x) for x in (folder / "results.jsonl").read_bytes().splitlines()]
    assert len(inputs) == len(outputs) == len(raw.splitlines()) == summary["physical_lines"]
    assert digest((folder / "inputs.jsonl").read_bytes()) == summary["inputs_sha256"]
    assert digest((folder / "results.jsonl").read_bytes()) == summary["results_sha256"]
    assert [project(i, line) for i,line in enumerate(raw.splitlines(),1)] == inputs
    assert [replay(item) for item in inputs] == outputs
    # A separate structural count can disagree with physical lines or projection.
    objects = 0
    for line in raw.splitlines():
        try:
            objects += isinstance(json.loads(line), dict)
        except ValueError:
            pass
    assert objects == summary["object_rows"]
    print("VERIFIED: input prefix hash, %d physical lines, %d JSON object rows, projection and every replay result" % (len(inputs), objects))


def public_verify(source, folder):
    summary = json.loads((folder / "summary.json").read_bytes())
    inputs = [json.loads(line) for line in source.read_bytes().splitlines()]
    result_bytes = (folder / "results.jsonl").read_bytes()
    outputs = [json.loads(line) for line in result_bytes.splitlines()]
    assert digest(source.read_bytes()) == summary["inputs_sha256"]
    assert digest(result_bytes) == summary["results_sha256"]
    assert len(inputs) == len(outputs) == summary["physical_lines"]
    assert [replay(item) for item in inputs] == outputs
    print("VERIFIED: %d published projection results; original-input fidelity requires the private ledger prefix" % len(inputs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("capture", "verify", "public"))
    parser.add_argument("source", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    {"capture": capture, "verify": verify, "public": public_verify}[args.mode](args.source, args.folder)

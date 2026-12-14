#!/usr/bin/env python3
"""A532 offline demo: check.sh clean -> injected false hold -> exact restoration.

run writes a fresh evidence directory; seal signs all its files plus specified
repository inputs with a fresh demo key. verify requires that key's fingerprint
from the receipt. No operator key, model endpoint, or live checkout is used.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
RID = "A532-CHECK-COVERAGE-2026-12-09"
SOURCE = ROOT / "covenant_consent_release.py"
OLD = b'return True, "released by the owner\'s declaration %s" % ref[:16], ref'
NEW = b'return False, "deliberate demo false hold of a backed transfer", ref'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def write_json(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, indent=1, ensure_ascii=False) + "\n")


def rows_from(output):
    return [json.loads(line[len("      | FH1_ROW "):]) for line in output.decode().splitlines()
            if line.startswith("      | FH1_ROW ")]


def run_check(folder, name, shell, command=None):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    start = time.perf_counter()
    proc = subprocess.run(command or [shell, "check.sh"], cwd=ROOT, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=25)
    (folder / (name + ".stdout")).write_bytes(proc.stdout)
    rows = rows_from(proc.stdout)
    row_bytes = b"".join(canonical(row) + b"\n" for row in rows)
    (folder / (name + ".jsonl")).write_bytes(row_bytes)
    return {"command": "powershell -NoProfile -ExecutionPolicy Bypass -File check.ps1" if command else "sh check.sh", "exit": proc.returncode,
            "seconds": round(time.perf_counter() - start, 6), "rows": len(rows),
            "false_holds": [row["id"] for row in rows if row["false_hold"]],
            "passed_items": sum(row["met"] for row in rows),
            "output_sha256": digest(proc.stdout), "results_sha256": digest(row_bytes)}


def run(folder, shell):
    start = time.perf_counter()
    folder.mkdir(parents=True, exist_ok=False)
    original = SOURCE.read_bytes()
    assert original.count(OLD) == 1, "fault location is not unique; source left unchanged"
    original_path = folder / "consent_release.original.source"
    original_path.write_bytes(original)
    baseline = run_check(folder, "baseline", shell)
    assert baseline["exit"] == 0 and baseline["passed_items"] == 12, baseline
    ps = shutil.which("powershell") or shutil.which("pwsh")
    ps_command = [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "check.ps1"] if ps else None
    ps_results = {}
    if ps_command:
        ps_results["baseline"] = run_check(folder, "powershell-baseline", shell, ps_command)
        assert ps_results["baseline"]["exit"] == 0 and ps_results["baseline"]["passed_items"] == 12
    seed = {"command": "python tools/false_hold_demo.py run (seed phase)",
            "original_sha256": digest(original), "fault": "successful release returns HOLD"}
    SOURCE.write_bytes(original.replace(OLD, NEW))
    seed["faulty_sha256"] = digest(SOURCE.read_bytes())
    write_json(folder / "seed.json", seed)
    try:
        caught = run_check(folder, "injected", shell)
        if ps_command:
            ps_results["injected"] = run_check(folder, "powershell-injected", shell, ps_command)
    finally:
        retired = ROOT / ".trash" / "a532-demo" / (folder.name + ".covenant_consent_release.py.seed")
        retired.parent.mkdir(parents=True, exist_ok=True)
        assert not retired.exists(), "retired fault already exists"
        SOURCE.rename(retired)
        SOURCE.write_bytes(original_path.read_bytes())
        write_json(folder / "retirement.json", {
            "by": "Codex (AI), at Lawrence's request", "why": "retire deliberate demo fault",
            "path": retired.relative_to(ROOT).as_posix(), "sha256": digest(retired.read_bytes())})
    assert caught["exit"] == 1, caught
    assert caught["passed_items"] == 9 and set(caught["false_holds"]) == {
        "P1:BACKED", "P2:BACKED", "P3:BACKED"}, caught
    if ps_command:
        assert ps_results["injected"]["exit"] == 1 and ps_results["injected"]["false_holds"] == caught["false_holds"]
    restored = run_check(folder, "restored", shell)
    assert SOURCE.read_bytes() == original, "source restoration differs"
    assert restored["exit"] == 0 and restored["passed_items"] == 12, restored
    if ps_command:
        ps_results["restored"] = run_check(folder, "powershell-restored", shell, ps_command)
        assert ps_results["restored"]["exit"] == 0 and ps_results["restored"]["passed_items"] == 12
    elapsed = time.perf_counter() - start
    result = {"entry": "A532", "retraction": RID,
              "scope": "December 8 item texts, real release(), synthetic signed evidence; not deployed model performance",
              "dataset": "ops/thread_192924_tests_2026-12-08/test5_rows.jsonl",
              "dataset_sha256": digest((ROOT / "ops/thread_192924_tests_2026-12-08/test5_rows.jsonl").read_bytes()),
              "seed": seed, "baseline": baseline, "injected": caught, "restored": restored,
              "powershell": ps_results, "seconds": round(elapsed, 6), "under_ninety_seconds": elapsed < 90}
    write_json(folder / "run.json", result)
    print(json.dumps(result, indent=1))


def seal(folder, inputs):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    files = sorted(folder.rglob("*")) + [ROOT / item for item in inputs]
    manifest = {}
    for path in files:
        if path.is_file():
            manifest[path.relative_to(ROOT).as_posix()] = digest(path.read_bytes())
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    body = {"v": 1, "signer": "ephemeral demo key; not the operator, not an independent attestation",
            "claim": "these exact files bind the recorded demo; no claim about unrecorded runs",
            "files": manifest}
    packet = {"body": body, "public_key_base64": base64.b64encode(public).decode(),
              "key_sha256": digest(public), "algorithm": "Ed25519",
              "signature_base64": base64.b64encode(key.sign(canonical(body))).decode()}
    write_json(folder / "signed-run-packet.json", packet)
    print("packet SHA-256:", digest((folder / "signed-run-packet.json").read_bytes()))
    print("key SHA-256:", digest(public))


def verify(packet_path, expected_key):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    packet = json.loads(packet_path.read_bytes())
    public = base64.b64decode(packet["public_key_base64"], validate=True)
    assert packet["algorithm"] == "Ed25519" and digest(public) == expected_key == packet["key_sha256"]
    Ed25519PublicKey.from_public_bytes(public).verify(
        base64.b64decode(packet["signature_base64"], validate=True), canonical(packet["body"]))
    for relative, expected in packet["body"]["files"].items():
        path = (ROOT / relative).resolve()
        assert path.is_relative_to(ROOT), "packet path leaves repository"
        assert digest(path.read_bytes()) == expected, "file hash mismatch: " + relative
    print("VERIFIED: signature, pinned demo key, and %d file hashes" % len(packet["body"]["files"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=("run", "seal", "verify"))
    ap.add_argument("path", type=Path)
    ap.add_argument("--shell", default=shutil.which("sh") or "sh")
    ap.add_argument("--input", action="append", default=[])
    ap.add_argument("--key-sha256")
    args = ap.parse_args()
    folder = args.path.resolve()
    assert folder.is_relative_to(ROOT), "evidence must be inside this isolated checkout"
    if args.mode == "run":
        run(folder, args.shell)
    elif args.mode == "seal":
        seal(folder, args.input)
    else:
        assert args.key_sha256, "verify requires the fingerprint from the receipt"
        verify(folder, args.key_sha256)


if __name__ == "__main__":
    main()

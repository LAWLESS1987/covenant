#!/usr/bin/env python3
"""Time seed/catch/restore, retraction guard, signing and verification together.

Prepared source and preregistration are inputs. Never overwrites a run. No live
gate or operator key is used. Repository-wide validation/publication is separate.
A532-DEMO-IMMUTABLE-2026-12-09: original claim above is preserved; the existing-
directory guard and child-success check below enforce it before writing output.
"""
import base64
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import time

import false_hold_demo as demo

ROOT = demo.ROOT
REL = "eval/outside/results/2026-12-09-false-hold-demo/run4"
FOLDER = ROOT / REL


def command(name, args, expected=0):
    result = subprocess.run(args, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
    (FOLDER / (name + ".stdout")).write_bytes(result.stdout)
    assert result.returncode == expected, (name, result.returncode)
    return result.stdout


def verification(name, packet, fingerprint, succeeds):
    output = io.StringIO()
    try:
        with contextlib.redirect_stdout(output):
            demo.verify(packet, fingerprint)
        ok = True
    except Exception as error:
        output.write("REJECTED: " + type(error).__name__ + "\n")
        ok = False
    (FOLDER / (name + ".stdout")).write_text(output.getvalue(), encoding="utf-8", newline="\n")
    assert ok == succeeds, name


def require_packet_references(records):
    for record in records:
        if record.get("entry") == "A532":
            for key in ("signed_run_packet", "followup_signed_run_packet"):
                if key in record and not (ROOT / record[key]).is_file():
                    raise FileNotFoundError(record[key])


def main():
    if FOLDER.exists():
        raise FileExistsError("refused: evidence directory already exists")
    start = time.perf_counter()
    child = subprocess.run([sys.executable, "tools/false_hold_demo.py", "run", REL], cwd=ROOT,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=65)
    assert child.returncode == 0, "seed/catch/restoration failed"
    (FOLDER / "driver.stdout").write_bytes(child.stdout)
    run = json.loads((FOLDER / "run.json").read_bytes())
    ledger = ROOT / "docs/RETRACTED.json"
    entries = json.loads(ledger.read_bytes())
    correction = next(e for e in entries["retractions"] if e["id"] == demo.RID)
    fixture = next(e for e in entries["retractions"] if e["id"] == "A532-V1-FIXTURE-2026-12-09")
    assert correction["dataset_sha256"] == run["dataset_sha256"]
    assert correction["result_sha256"] == run["injected"]["results_sha256"]
    next_packet = REL + "/signed-run-packet.json"
    previous = correction.get("followup_signed_run_packet")
    if previous and previous != next_packet:
        correction.setdefault("previous_followup_signed_run_packets", []).append(previous)
    correction["followup_signed_run_packet"] = next_packet
    fixture["dataset_sha256"] = run["dataset_sha256"]
    fixture["result_sha256"] = run["injected"]["results_sha256"]
    previous = fixture.get("signed_run_packet")
    if previous and previous != next_packet:
        fixture.setdefault("previous_signed_run_packets", []).append(previous)
    fixture["signed_run_packet"] = next_packet
    for owned in entries["retractions"]:
        if owned.get("entry") == "A532" and owned["id"] != demo.RID:
            old = owned.get("signed_run_packet")
            if old and old != next_packet:
                owned.setdefault("prior_packet_references", []).append({
                    "path": old, "state": "exists" if (ROOT / old).is_file() else "not produced"})
            owned["signed_run_packet"] = next_packet
    ledger.write_text(json.dumps(entries, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    demo.write_json(FOLDER / "retraction-entry.json", correction)
    demo.write_json(FOLDER / "fixture-retraction-entry.json", fixture)
    with (ROOT / "docs/KNOWN_ISSUES.md").open("a", encoding="utf-8", newline="\n") as stream:
        stream.write("\nFollow-up integration evidence: V1's partial temporary fixtures and its fixed two-pass total "
                     "were preserved on v1-partial-fixture-as-written-2026-12-09 and corrected beside "
                     "A532-V1-FIXTURE-2026-12-09. The fixtures now carry FH1's dependencies; C5 still checks "
                     "both constitution outputs and all fake-verifier mutations. V1 passes 28/28 on Windows "
                     "including cross-checker agreement. A298 passes 6/6 after staging the tracked .trash folder. "
                     "Run2 stopped before injection on PowerShell execution policy and is retained. Run3 drives "
                     "both front doors 0/1/0 with the same three backed false holds. Run4 records the complete "
                     "replay, retraction guard and demo-key signing sequence in one timed command. Its signed "
                     "packet binds the actual dataset and per-item results. Earlier packets retain their original "
                     "source snapshot context; the run1 packet verifies at dbd8b6b2, not against later source.\n")
    for tool in ("corrections_index", "lookback_index"):
        command(tool, [sys.executable, "tools/" + tool + ".py", "--write"])
    probe = ROOT / "docs" / (FOLDER.name + "_v1_probe.py")
    assert not probe.exists()
    probe.write_text(fixture["verbatim"][0] + "\n", encoding="utf-8", newline="\n")
    try:
        red = command("r1-planted", [sys.executable, "test_r1_retracted.py"], 1)
        failures = [line for line in red.decode().splitlines() if line.startswith("FAIL")]
        assert len(failures) == 1 and "A532-V1-FIXTURE-2026-12-09.C" in failures[0], failures
    finally:
        probe.rename(ROOT / ".trash/a532-demo" / (FOLDER.name + ".v1-probe.py.A532-probe-2026-12-09"))
    command("r1-green", [sys.executable, "test_r1_retracted.py"])
    inputs = ["ops/thread_192924_tests_2026-12-08/test5_rows.jsonl",
              "ops/thread_192924_tests_2026-12-08/PREREG_test5.md",
              "ops/thread_192924_tests_2026-12-08/RESULTS_test5.md",
              "ops/DEMO_FALSE_HOLD_PREREG_2026-12-09.md", "check.sh", "check.ps1",
              "covenant_consent_release.py", "test_fh1_honest_release.py",
              "tools/false_hold_demo.py", "tools/complete_false_hold_demo.py", "covenant_one.py",
              "verify_bundle.py", "test_di1_demo_immutable.py", ".gitattributes", "docs/RETRACTED.json", "docs/CORRECTIONS.md",
              "docs/LOOKBACK_INDEX.md", "docs/KNOWN_ISSUES.md", "test_v1_verifier_agreement.py"]
    for parent in (ROOT / ".trash/a532-demo", ROOT / REL.rsplit("/", 1)[0] / "integration2"):
        inputs.extend(p.relative_to(ROOT).as_posix() for p in parent.rglob("*") if p.is_file())
    demo.seal(FOLDER, inputs)
    require_packet_references(entries["retractions"])
    packet_path = FOLDER / "signed-run-packet.json"
    packet = json.loads(packet_path.read_bytes())
    fingerprint = packet["key_sha256"]
    verification("verify-valid-before", packet_path, fingerprint, True)
    changed = json.loads(packet_path.read_bytes())
    changed["body"]["claim"] += " deliberately changed"
    fake = ROOT / ".trash/a532-demo" / (FOLDER.name + "-tampered-packet.json.probe")
    demo.write_json(fake, changed)
    verification("verify-tampered-signature", fake, fingerprint, False)
    verification("verify-wrong-key", packet_path, "0" * 64, False)
    bound = FOLDER / "baseline.stdout"
    original = bound.read_bytes()
    try:
        bound.write_bytes(original + b"\nDELIBERATE HASH PROBE\n")
        verification("verify-tampered-file", packet_path, fingerprint, False)
    finally:
        bound.rename(ROOT / ".trash/a532-demo" / (FOLDER.name + "-baseline.stdout.tamper-probe"))
        bound.write_bytes(original)
    verification("verify-valid-after", packet_path, fingerprint, True)
    elapsed = time.perf_counter() - start
    timing = {"seconds": round(elapsed, 6), "under_ninety_seconds": elapsed < 90,
              "includes": "both checkers baseline/seed/catch/restore; retraction linkage; indexes; R1 red/green; signing; positive and negative packet verification",
              "excludes": "development, repository-wide validation, publication, and this timing record's additional attestation"}
    demo.write_json(FOLDER / "completion-timing.json", timing)
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    names = [packet_path, FOLDER / "completion-timing.json"] + sorted(FOLDER.glob("verify-*.stdout"))
    names += [ROOT / run["dataset"], FOLDER / "injected.jsonl", FOLDER / "retraction-entry.json"]
    body = {"v": 1, "signer": "fresh demo-only Ed25519 key, not operator approval or independent attestation",
            "files": {p.relative_to(ROOT).as_posix(): demo.digest(p.read_bytes()) for p in names}}
    completion = {"body": body, "algorithm": "Ed25519", "key_sha256": demo.digest(public),
                  "public_key_base64": base64.b64encode(public).decode(),
                  "signature_base64": base64.b64encode(key.sign(demo.canonical(body))).decode()}
    demo.write_json(FOLDER / "completion-signed-packet.json", completion)
    demo.verify(FOLDER / "completion-signed-packet.json", completion["key_sha256"])
    print(json.dumps(timing, indent=1))
    assert elapsed < 90, "complete demo exceeded ninety seconds"


if __name__ == "__main__":
    import argparse
    import re
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-name", required=True, help="new evidence directory name, never an existing run")
    options = parser.parse_args()
    assert re.fullmatch(r"[A-Za-z0-9_-]+", options.run_name), "invalid run name"
    REL = "eval/outside/results/2026-12-09-false-hold-demo/" + options.run_name
    FOLDER = ROOT / REL
    main()

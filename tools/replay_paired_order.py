"""Replay the synthetic CLI example and its suite on one Python host, with stdout evidence only."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
DATA = "docs/paired_order/"
INPUTS = ("tools/quorum_independence.py", "tools/paired_order.py", "tools/replay_paired_order.py",
          "test_paired_order.py", DATA + "plan.json", DATA + "votes.json", DATA + "expected.json")
PIN = "412e5c3d18d88bc33629d20e0be3bd2732b83ff521e00eccd712191a55d5e88b"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source_hash():
    # Normalize checkout line endings. Include paths, so reordering files is immaterial.
    manifest = {p: digest((ROOT / p).read_bytes().replace(b"\r\n", b"\n")) for p in INPUTS}
    return digest(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("ascii"))


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def invoke(*args):
    run = subprocess.run([sys.executable, "-I", "-B", "-S", *args], cwd=ROOT,
                         check=True, timeout=60, stdout=subprocess.PIPE)
    return run.stdout.replace(b"\r\n", b"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--challenge", required=True, help="fresh random hex, 16 to 64 characters")
    parser.add_argument("--source", help="expected source digest from a trusted checkout")
    args = parser.parse_args()
    if not re.fullmatch("[0-9a-f]{16,64}", args.challenge):
        parser.error("expected a hex challenge")
    start = now()
    source = source_hash()
    if args.source is not None and source != args.source:
        parser.error("source pin mismatch")
    suite = invoke("test_paired_order.py").decode("ascii").strip()
    if not re.fullmatch(r"([1-9][0-9]*)/\1 passed", suite):
        parser.error("incomplete test result")
    report = invoke("tools/quorum_independence.py", "paired", DATA + "plan.json",
                    "--pin", PIN, "--votes", DATA + "votes.json", "--json")
    if report != (ROOT / DATA / "expected.json").read_bytes().replace(b"\r\n", b"\n"):
        parser.error("CLI report differs from expected bytes")
    if source_hash() != source:
        parser.error("inputs changed during replay")
    print(json.dumps(dict(started=start, completed=now(), challenge=args.challenge,
                          python=sys.version.split()[0], suite=suite, source_sha256=source,
                          plan_sha256=PIN, result_sha256=digest(report)), sort_keys=True))


if __name__ == "__main__":
    main()

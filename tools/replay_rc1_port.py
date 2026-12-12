#!/usr/bin/env python3
"""Replay a port allocation in the RC1 fixtures: python tools/replay_rc1_port.py

Each suite runs in a separate process with only its synthetic loopback map. Its own
trickle listener requests the fixture's chosen closed port first. Both the original
closed-port helper and its replacement run as written. Nothing chooses a live target.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
AS_WRITTEN = "c3a951817b4311e9613ef56ecc36f1de096f8d3d"
SUITE = "test_rc1_route_census.py"
CENSUS = "tools/route_census.py"

# Only the test listener's allocation is scheduled. The OS decides whether
# p_closed is available; an unrelated error must never count as a reservation.
PREFERRED_BIND = '''    try:
        srv.bind(("127.0.0.1", preferred_port))
    except OSError as error:
        import errno
        if not preferred_port or (error.errno != errno.EADDRINUSE and
                                  getattr(error, "winerror", None) not in (10013, 10048)):
            raise
        srv.bind(("127.0.0.1", 0))'''


def source(path, old):
    if old:
        return subprocess.check_output(["git", "show", AS_WRITTEN + ":" + path], cwd=ROOT)
    return (ROOT / path).read_bytes()


def schedule_trickle(suite):
    changes = (
        ("def serve(handler):", "def serve(handler, preferred_port=0):"),
        ('    srv.bind(("127.0.0.1", 0))', PREFERRED_BIND),
        ("    p_trickle = serve(trickle)", "    p_trickle = serve(trickle, p_closed)\n"
         "    print('Trickle reused the closed port:', p_trickle == p_closed)"),
    )
    for before, after in changes:
        if suite.count(before) != 1:
            raise ValueError("Could not locate exactly one trickle fixture edit: " + before.strip())
        suite = suite.replace(before, after)
    return suite


def replay(old):
    label = "as written" if old else "fixed checkout"
    with tempfile.TemporaryDirectory(prefix="rc1_port_") as directory:
        root = Path(directory)
        (root / "tools").mkdir()
        (root / CENSUS).write_bytes(source(CENSUS, old))
        suite = schedule_trickle(source(SUITE, old).decode("utf-8"))
        (root / SUITE).write_text(suite, encoding="utf-8")
        env = dict(os.environ, TEMP=directory, TMP=directory, TMPDIR=directory)
        result = subprocess.run([sys.executable, "-I", "-B", SUITE], cwd=root, env=env,
                                capture_output=True, text=True, timeout=180)
    lines = [line.strip() for line in result.stdout.splitlines()]
    failed = [line for line in lines if line.startswith("FAIL ")]
    check = [line for line in lines if re.match(r"(ok|FAIL)\s+RC1\.17\s", line)]
    allocated = [line for line in lines if line.startswith("Trickle reused the closed port:")]
    counts = re.findall(r"^RC1: (\d+)/(\d+) passed$", result.stdout, re.MULTILINE)
    print(label + ":")
    for line in allocated + check + [f"RC1: {passed}/{total} passed" for passed, total in counts]:
        print("  " + line)
    if len(check) != 1 or len(counts) != 1 or allocated != [f"Trickle reused the closed port: {old}"]:
        print("  Incomplete or unexpected fixture observation.")
        if result.stderr:
            print(result.stderr[-500:])
        return False
    passed, total = map(int, counts[0])
    if old:
        return (result.returncode == 1 and failed == check and check[0].endswith(" -- LATE")
                and passed + 1 == total)
    return result.returncode == 0 and not failed and check[0].startswith("ok ") and passed == total


def main():
    if len(sys.argv) != 1:
        raise SystemExit("Usage: python tools/replay_rc1_port.py")
    return 0 if all([replay(True), replay(False)]) else 1


if __name__ == "__main__":
    sys.exit(main())

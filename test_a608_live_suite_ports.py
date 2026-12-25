#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""A608: test_c2_watchdog_live.py starts real nodes on the real ports, so it must start nothing while ANY of them is in use.

It asked about the three API ports only. On a tower where a relay to another machine's node listens on a P2P port, the API
ports were free, so it ran, and its test node B announced a chain of height 0 down that relay. Here the suite's own main() is
run on spare ports, with one of the nine held at a time. No node is started, and no real port is used.

    python test_a608_live_suite_ports.py
"""
import contextlib
import io
import os
import socket
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_c2_watchdog_live as C2  # noqa: E402


class Started(Exception):
    """The suite got past its question."""


def spare_bases():
    """Three API ports whose P2P and bridge ports are free as well, far from the real ones."""
    out, base = [], 23000
    while len(out) < 3:
        if not C2.taken([base, base + 1, base + 11]):
            out.append(base)
        base += 40
    return out


class LiveSuitePorts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bases = spare_bases()

    def setUp(self):
        nodes = [(n, b, "127.0.0.1:1") for n, b in zip("ABC", self.bases)]
        for p in (mock.patch.object(C2, "NODES", nodes),
                  mock.patch.object(C2, "WORK", os.path.join(tempfile.gettempdir(), "a608_never_made")),
                  mock.patch.object(C2.os, "makedirs", side_effect=Started),
                  mock.patch.object(C2.subprocess, "Popen", side_effect=AssertionError("a process was started"))):
            p.start()
            self.addCleanup(p.stop)

    def run_main(self):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = C2.main()
        return code, said.getvalue()

    def test_one_busy_port_of_the_nine_is_enough(self):
        for base in self.bases:
            for step, role in ((0, "API"), (1, "P2P"), (11, "bridge")):
                with self.subTest(role=role, base=base), socket.socket() as s:
                    s.bind(("127.0.0.1", base + step))
                    s.listen(8)
                    code, said = self.run_main()
                    self.assertEqual(code, 2)
                    self.assertIn("NOT RUN", said)
                    self.assertIn(str(base + step), said)

    def test_with_all_nine_free_it_goes_on(self):
        with self.assertRaises(Started):
            self.run_main()

    def test_the_real_ports_are_the_ones_the_core_takes(self):
        """The core's own preflight is asked: a node on --port N refuses when N, N+1 or N+11 is held, and names it."""
        import covenant_unified_v8 as cov
        base = self.bases[0]
        for step in (0, 1, 11):
            with self.subTest(step=step), socket.socket() as s, mock.patch.dict(os.environ):
                os.environ.pop("COVENANT_SKIP_PREFLIGHT", None)
                s.bind(("127.0.0.1", base + step))
                s.listen(8)
                said = io.StringIO()
                with contextlib.redirect_stdout(said), self.assertRaises(SystemExit):
                    cov.preflight_port_check("127.0.0.1", base, "")
                self.assertIn("port %d" % (base + step), said.getvalue())
        with mock.patch.object(C2, "NODES", [("A", 5000, ""), ("B", 5020, ""), ("C", 5060, "")]):
            self.assertEqual(sorted(C2.needed()), [5000, 5001, 5011, 5020, 5021, 5031, 5060, 5061, 5071])


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    bad = {getattr(t, "test_case", t).id() for t, _ in r.failures + r.errors}      # a test with many subtests counts once
    print("A608: %d/%d passed" % (r.testsRun - len(bad), r.testsRun))
    sys.exit(0 if r.wasSuccessful() else 1)

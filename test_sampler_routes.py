"""Offline regression checks for the collective sampler's choice of a reading."""

import math
from pathlib import Path
import sys
import unittest
from unittest.mock import call, patch

# The command-line script imports its sibling sampler_overlay by name.
sys.path.insert(0, str(Path(__file__).resolve().parent / "tools" / "collective_snn"))
try:
    import collective_snn as sampler
finally:
    sys.path.pop(0)


def reading(count):
    return {"node_id": "fixture", "octopus_pulses": count}


class SamplerRoutes(unittest.TestCase):
    def setUp(self):
        for target in ("socket.socket", "subprocess.Popen", "time.sleep"):
            guard = patch(target, side_effect=AssertionError("unexpected " + target))
            guard.start()
            self.addCleanup(guard.stop)

    def select(self, replies, order=("first", "second", "last"), other_first=False):
        peer = ("example.invalid:9000", "fixture", None)
        options = tuple((name, (), "example.invalid") for name in order)
        pairs = [("fixture", options), ("other", (("unused", (), "other.invalid"),))]
        routes = dict(reversed(pairs) if other_first else pairs)
        with patch.object(sampler.sampler_overlay, "health", side_effect=replies) as fetch:
            result = sampler.sample_routes(peer, routes)
        self.assertEqual(fetch.call_args_list, [call(route, 9000) for route in options[:len(replies)]])
        self.assertEqual(result[0], peer[0])
        return result[1:]

    def test_first_valid_stops_even_at_zero(self):
        for count in (0, 7):
            with self.subTest(count=count):
                value, error, route = self.select([reading(count)])
                self.assertEqual((value, error, route), (("fixture", count), None, "first"))
                self.assertIs(type(value[1]), int)

    def test_route_priority_follows_the_requested_peer(self):
        for other_first in (False, True):
            with self.subTest(other_first=other_first):
                result = self.select([TimeoutError("fixture timeout"), reading(0)],
                                     ("last", "first", "second"), other_first)
                self.assertEqual(result, (("fixture", 0), None, "first"))

    def test_invalid_reading_falls_back(self):
        nan = float("nan")
        self.assertTrue(math.isnan(nan))
        invalid = [None, {}, {"node_id": "fixture"}, {"octopus_pulses": 7},
                   {"node_id": "other", "octopus_pulses": 7}]
        invalid.extend(reading(n) for n in (None, False, True, -1, "7", 7.0, nan))
        for reply in invalid:
            with self.subTest(reply=reply):
                result = self.select([reply, reading(13)])
                self.assertEqual(result, (("fixture", 13), None, "second"))

    def test_last_route_recovers_after_mixed_failures(self):
        result = self.select([OSError("offline"), ValueError("malformed response"), reading(5)])
        self.assertEqual(result, (("fixture", 5), None, "last"))

    def test_unexpected_exception_is_not_a_timeout(self):
        peer = ("example.invalid:9000", "fixture", None)
        first = ("first", (), "example.invalid")
        routes = {"fixture": (first, ("unused", (), "other.invalid"))}
        replies = [RuntimeError("fixture error"), reading(7)]
        with patch.object(sampler.sampler_overlay, "health", side_effect=replies) as fetch:
            with self.assertRaisesRegex(RuntimeError, "fixture error"):
                sampler.sample_routes(peer, routes)
        fetch.assert_called_once_with(first, 9000)

    def test_exhaustion_has_no_reading_or_route(self):
        value, error, route = self.select([TimeoutError("fixture timeout"), reading(False), reading(-2)])
        self.assertIsNone(value)
        self.assertIsNone(route)
        self.assertIn("fixture timeout", error)
        for name in ("first", "second", "last"):
            self.assertIn(name, error)

    def test_no_routes_has_no_reading_or_route(self):
        value, error, route = self.select([], order=())
        self.assertIsNone(value)
        self.assertIsNone(route)
        self.assertTrue(error)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(SamplerRoutes)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    passed = result.testsRun - len({getattr(test, "test_case", test) for test, _ in result.failures + result.errors})
    print("Sampler routes: %d/%d passed" % (passed, result.testsRun))
    sys.exit(0 if result.testsRun and result.wasSuccessful() else 1)

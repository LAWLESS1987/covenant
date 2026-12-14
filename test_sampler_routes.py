"""Offline regression checks for the collective sampler's choice of a reading."""

from contextlib import nullcontext
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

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
        for target in ("socket.socket", "socket.getaddrinfo", "subprocess.Popen", "time.sleep"):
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

    def test_https_success_skips_private_routes(self):
        peer = ("example.invalid:9000", "fixture", "https://example.invalid/health")
        routes = {"fixture": [("next", (), "next.invalid")]}
        for count in (0, 7):
            with self.subTest(count=count), patch.object(sampler, "build_opener") as build, \
                    patch.object(sampler.sampler_overlay, "health") as private:
                build.return_value.open.return_value = BytesIO(json.dumps(reading(count)).encode())
                result = sampler.sample_routes(peer, routes)
                self.assertEqual(result, (peer[0], ("fixture", count), None, "https"))
                build.return_value.open.assert_called_once_with(peer[2], timeout=3)
                private.assert_not_called()

    def test_https_timeout_uses_first_verified_private_reading(self):
        peer = ("example.invalid:9000", "fixture", "https://example.invalid/health")
        options = [(key, (), key + ".invalid") for key in ("first", "next", "unused")]
        transport = Mock()
        transport.open.side_effect = TimeoutError("fixture timeout")
        transport.private.side_effect = [dict(reading(8), node_id="other"), reading(5)]
        with patch.object(sampler, "build_opener", return_value=transport), \
                patch.object(sampler.sampler_overlay, "health", transport.private):
            result = sampler.sample_routes(peer, {"fixture": options})
        self.assertEqual(result, (peer[0], ("fixture", 5), None, "next"))
        self.assertEqual(transport.method_calls, [
            call.open(peer[2], timeout=3), call.private(options[0], 9000), call.private(options[1], 9000),
        ])

    def check_overlay_fallback(self, invalid):
        # Run the real response reader against byte streams. A valid body at
        # the size limit on the second route must still be accepted.
        peer = ("example.invalid:9000", "fixture", None)
        routes = [(key, ["fixture"], key + ".invalid") for key in ("first", "next")]
        valid = b"HTTP/1.0 200 OK\r\n\r\n" + json.dumps(reading(5)).encode().ljust(65536)
        processes = Mock()
        processes.Popen.side_effect = [
            nullcontext(SimpleNamespace(stdin=BytesIO(), stdout=BytesIO(raw), kill=Mock()))
            for raw in (invalid, valid)
        ]
        with patch.object(sampler.sampler_overlay, "subprocess", processes), \
                patch.object(sampler.sampler_overlay, "Timer"):
            result = sampler.sample_routes(peer, {"fixture": routes})
        self.assertEqual(result, (peer[0], ("fixture", 5), None, "next"))
        self.assertEqual([c.args[0] for c in processes.Popen.call_args_list],
                         [cmd + ["nc", host, "9000"] for _, cmd, host in routes])

    def test_overlay_rejects_non_200(self):
        self.check_overlay_fallback(b"HTTP/1.0 503 Unavailable\r\n\r\n" + json.dumps(reading(8)).encode())

    def test_overlay_requires_header_separator(self):
        self.check_overlay_fallback(b"HTTP/1.0 200 OK\r\n" + json.dumps(reading(8)).encode())

    def test_overlay_rejects_oversized_body(self):
        body = json.dumps(reading(8)).encode().ljust(65537)
        self.check_overlay_fallback(b"HTTP/1.0 200 OK\r\n\r\n" + body)

    def test_one_vote_per_node_each_interval(self):
        # The two addresses disagree. Only the first reading counts, in both
        # intervals. A second, idle node makes the expected active fraction 1/2.
        feeds = {"https://first.invalid/health": ("fixture", (10, 13)),
                 "https://alias.invalid/health": ("fixture", (90, 90)),
                 "https://idle.invalid/health": ("idle", (4, 4))}
        args = ["sampler", "--samples", "2"]
        peers = []
        for url, (node, _) in feeds.items():
            address = sampler.urlsplit(url).hostname + ":9001"
            peers.append(address)
            args.extend(["--secure-peer", address, node, url])
        clock, opener = Mock(), Mock()

        def response(url, timeout):
            node, counts = feeds[url]
            body = dict(reading(counts[clock.sleep.call_count]), node_id=node)
            return BytesIO(json.dumps(body).encode())

        opener.open.side_effect = response
        brain = Mock(arms={"witness": Mock()})
        brain.integrate.return_value = {"witness": 0.5}
        modules = {"covenant_app": SimpleNamespace(NODES=[]),
                   "covenant_octopus": SimpleNamespace(default_octopus=lambda: brain)}
        with (patch.dict(sys.modules, modules), patch.object(sys, "path", sys.path.copy()),
              patch.object(sys, "argv", args), patch.object(sys, "stdout", StringIO()) as out,
              patch.object(Path, "exists", return_value=False), patch.object(Path, "is_file", return_value=True),
              patch.object(Path, "read_text", return_value=",".join(peers)),
              patch.object(sampler, "time", clock), patch.object(sampler, "build_opener", return_value=opener)):
            sampler.main()
        first, second = map(json.loads, out.getvalue().splitlines())
        self.assertCountEqual(opener.open.call_args_list, [call(url, timeout=3) for url in feeds] * 2)
        self.assertEqual(first["counters"], {"fixture": 10, "idle": 4})
        self.assertEqual(second["counters"], {"fixture": 13, "idle": 4})
        self.assertEqual(first["changes"], {"fixture": None, "idle": None})
        self.assertEqual(second["changes"], {"fixture": 3, "idle": 0})
        brain.arms["witness"].observe.assert_called_once_with(0.5)
        brain.integrate.assert_called_once_with()


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(SamplerRoutes)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    passed = result.testsRun - len({getattr(test, "test_case", test) for test, _ in result.failures + result.errors})
    print("Sampler routes: %d/%d passed" % (passed, result.testsRun))
    sys.exit(0 if result.testsRun and result.wasSuccessful() else 1)

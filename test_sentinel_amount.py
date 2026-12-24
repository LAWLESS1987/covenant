"""Exercise the amountUsd wire contract with synthetic orders on an ephemeral port."""
import http.client
import json
import sys
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parent / "sentinel_witness"))
import seal_service


class AmountContract(unittest.TestCase):
    def test_wire_amounts(self):
        sealer = Mock(return_value={"ok": True, "admission": "admitted"})
        gate = Mock(return_value=[])
        handler = seal_service.make_handler(sealer, {}, gate)
        with HTTPServer(("127.0.0.1", 0), handler) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                invalid = [None, "null", "true", "false", '"1"', '"abc"', '""',
                           "[]", "[1]", "{}", "0", "-0.0", "-1", "NaN",
                           "Infinity", "-Infinity", "1e309", "1e-400", "9" * 310]
                valid = ["1", "0.01", "2.5e3", "5e-324", "1.7976931348623157e308"]
                for token in invalid + valid:
                    with self.subTest(token=token):
                        sealer.reset_mock()
                        gate.reset_mock()
                        fields = '{"venue":"test","symbol":"XYZ","side":"buy","note":"test"'
                        raw = fields + (',"amountUsd":' + token if token else "") + "}"
                        conn = http.client.HTTPConnection(*server.server_address, timeout=5)
                        try:
                            conn.request("POST", "/seal", raw, {"Content-Type": "application/json"})      # A602: as tradeGate.js sends it
                            response = conn.getresponse()
                            body = json.load(response)
                        finally:
                            conn.close()
                        if token in valid:
                            self.assertEqual((response.status, body["ok"]), (200, True))
                            sealer.assert_called_once()
                            gate.assert_called_once()
                            self.assertEqual(sealer.call_args.args[1]["amount_usd"], float(token))
                            self.assertEqual(gate.call_args.args[0]["usd"], float(token))
                        else:
                            self.assertEqual((response.status, body["verdict"], body["ok"],
                                              body["sealed"]), (400, "refuse", False, False))
                            sealer.assert_not_called()
                            gate.assert_not_called()
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    print(f"RESULTS: {int(result.wasSuccessful())}/1 suites passed")
    raise SystemExit(0 if result.wasSuccessful() else 1)

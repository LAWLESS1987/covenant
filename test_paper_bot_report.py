"""Check the normal paper CLI against hand-priced synthetic fills."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class PaperReport(unittest.TestCase):
    def replay(self, closes):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bars.csv"
            path.write_text("timestamp,open,high,low,close,volume\n" + "".join(
                f"{i},100,110,90,{close},1\n" for i, close in enumerate(closes)))
            run = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("paper_bot.py")),
                                  "--csv", str(path), "--fast", "1", "--slow", "2"],
                                 capture_output=True, text=True, check=True)
            return run.stdout

    def test_equal_reference_prices_lose_both_round_trip_costs(self):
        report = self.replay([100, 100, 100, 100, 101, 99, 101, 100])
        for expected in ("Closed trades: 2  |  open positions excluded: 1",
                         "Gross P&L at reference prices: $+0.00",
                         "Modeled fees: $4.00  |  modeled spread and slippage: $4.00",
                         "Net paper P&L: $-8.00", "Maximum drawdown at trade closes: 0.80%",
                         "closed trades lost money", "Evidence for project funding: insufficient",
                         "Luck test: not run on these 2 closed trades"):
            self.assertIn(expected, report)

    def test_no_closes(self):
        report = self.replay([100] * 6)
        self.assertIn("Closed trades: 0  |  open positions excluded: 1", report)
        self.assertIn("Net paper P&L: $+0.00", report)
        self.assertIn("Maximum drawdown at trade closes: 0.00%", report)
        self.assertIn("Luck test: not run on these 0 closed trades", report)


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    print(f"RESULTS: {int(result.wasSuccessful())}/1 suites passed")
    raise SystemExit(0 if result.wasSuccessful() else 1)

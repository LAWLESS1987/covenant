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
                         "Luck test on these 2 closed trades: too few trades to tell"):
            self.assertIn(expected, report)

    def test_no_closes(self):
        report = self.replay([100] * 6)
        self.assertIn("Closed trades: 0  |  open positions excluded: 1", report)
        self.assertIn("Net paper P&L: $+0.00", report)
        self.assertIn("Maximum drawdown at trade closes: 0.00%", report)
        self.assertIn("Luck test on these 0 closed trades: too few trades to tell", report)


class LuckLine(unittest.TestCase):
    """The luck test runs on the same closed trades (quorum 2026-12-04, option C)."""

    def setUp(self):
        sys.path.insert(0, str(Path(__file__).parent))
        import paper_bot
        self.P = paper_bot

    def test_each_reading(self):
        line = self.P.luck_line
        self.assertIn("too few trades to tell (fewer than 10)", line([]))
        self.assertIn("too few trades to tell (fewer than 10)", line([0.05] * 9))
        self.assertIn("no edge to test", line([-0.02, 0.01] * 10))
        self.assertIn("too few trades to tell (about", line([0.012, -0.01] * 10))
        self.assertIn("distinguishable from luck (deflated Sharpe", line([0.02, 0.01] * 10))
        self.assertIn("on these 20 closed trades", line([0.02, 0.01] * 10))

    def test_not_annualized(self):
        # Per-trade Sharpe 0.025 over 200 trades is noise. Annualized (x sqrt(365)) it would read "credible".
        weak = [0.0205, -0.0195] * 100
        self.assertIn("too few trades to tell", self.P.luck_line(weak))

    def test_track_record_and_deflated_sharpe_agree(self):
        import random
        from covenant_backtest import BacktestResult, deflated_sharpe, min_track_record_length
        r = random.Random(3)
        for _ in range(300):
            n = r.randint(10, 120)
            rets = [r.gauss(r.uniform(-0.01, 0.03), 0.02) for _ in range(n)]
            res = BacktestResult(trades=[], equity=[1.0], returns=rets, start_equity=1.0, end_equity=1.0, n_bars=n)
            if res.sharpe(1.0) <= 0:
                continue
            self.assertEqual(min_track_record_length(res, periods_per_year=1.0)["sufficient"],
                             deflated_sharpe(res, periods_per_year=1.0)["deflated_sharpe"] >= 0.95)


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    print(f"RESULTS: {int(result.wasSuccessful())}/1 suites passed")
    raise SystemExit(0 if result.wasSuccessful() else 1)

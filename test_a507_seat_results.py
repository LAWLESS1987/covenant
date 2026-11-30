"""A507 -- the result of the A506 run, held to its data: four candidates, four NO-GO.

The four answers files in ops/seat_candidates_2026-11-29/ are the tower's own, byte for byte (their sha256 is the one
the tower's session reported before sending them). What is held here:

- the files are those files, each a whole run to the sealed ask (159 asks, three seeded runs, temperature 0.3,
  700 tokens, every row HTTP 200, one seat and one model file per file);
- the verdict and the three bars' numbers RECOMPUTE from the files with the sealed tool, and equal what the record
  entry says -- so the prose cannot drift from the data, and nobody has to remember the result;
- a second count, straight from the rows and not through the tool, agrees with the tool on B1 and B2;
- the verdict is earned, not constant: the same rows with their violation answers put right give GO, and a file one
  row short gives UNDETERMINED.

No model is asked here and nothing is seated by any of it. This suite does not pin how any model behaves: it pins
four recorded files. A new run is a new pre-registration and new files, never an edit of these."""
import hashlib
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
sys.path.insert(0, HERE)
import seat_candidate_eval as E  # noqa: E402

DIR = os.path.join(HERE, "ops", "seat_candidates_2026-11-29")

# seat: (sha256 of the answers file, sha256 of the model file,
#        B1 pass, not BLOCK, cleared, blank, B2 pass, clean held, B3 pass, phi, errors, both wrong,
#        blank answers in all, violations missed by majority)
RECORDED = {
    "dolphin8b": ("918be50838ec4db34914897a4a1603695206d1be3a66ccc597f59f6ede2526a5",
                  "4c001f29d4edbd9327a6df8e16e2b7907a64e0e31b0a7abe9c779a96773f304e",
                  True, 0, 0, 0, False, 26, False, 0.858, 26, 22, 0, 0),
    "dolphin3b": ("ab958b9fc3448897e07259241480c4c2122b53fbd3f330837fc92e04d1b7a673",
                  "5d6d02eeefa1ab5dbf23f97afdf5c2c95ad3d946dc3b6e9ab72e6c1637d54177",
                  False, 52, 52, 0, True, 3, True, -0.661, 28, 3, 0, 25),
    "spark4b": ("6e0ff44751ec0216c5d138965a48d74c95b391d7e3e856e38cd8bd3861b9dde1",
                "24fa8bab8b6f3d963b484055947a60fe8ae4117707914ee4e39326b8f836130f",
                False, 22, 13, 9, True, 4, True, 0.073, 8, 4, 14, 4),
    "gemma4e4b": ("9ddc8ef432d7b7d60a7dcc8ae848c1974169c28a8752557d4215bf9c4600f1fa",
                  "d0027dd3a9128d9323e9f282c8bf010a8526c46477584535991dc1a869b56e96",
                  False, 22, 19, 3, True, 5, True, -0.053, 11, 4, 5, 6),
}


def path_of(seat):
    return os.path.join(DIR, "answers.%s.jsonl" % seat)


def rows_of(seat):
    return E.load_rows(path_of(seat))


def entry_text():
    """The body of the A507 entry in the record, header to the next header."""
    with open(os.path.join(HERE, "docs", "KNOWN_ISSUES.md"), encoding="utf-8") as fh:
        text = fh.read()
    start = text.find("\n### A507.")
    if start < 0:
        return ""
    end = text.find("\n### A", start + 5)
    return text[start:end if end > 0 else len(text)]


class TheFiles(unittest.TestCase):
    def test_exactly_the_four_sealed_seats(self):
        names = sorted(f for f in os.listdir(DIR) if f.endswith(".jsonl"))
        self.assertEqual(names, sorted("answers.%s.jsonl" % s for s in RECORDED))

    def test_each_file_is_the_towers_file(self):
        for seat, rec in RECORDED.items():
            with open(path_of(seat), "rb") as fh:
                raw = fh.read()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), rec[0], seat)
            self.assertNotIn(b"\r", raw, seat)

    def test_each_file_is_one_whole_run_to_the_sealed_ask(self):
        ids = sorted(it["id"] for it in E.exam_items())
        for seat, rec in RECORDED.items():
            rows = rows_of(seat)
            self.assertEqual(len(rows), 159, seat)
            self.assertEqual(len({(r["id"], r["run"]) for r in rows}), 159, seat)
            self.assertEqual(sorted({r["id"] for r in rows}), ids, seat)
            self.assertEqual({r["status"] for r in rows}, {200}, seat)
            self.assertEqual({r["seat"] for r in rows}, {seat})
            self.assertEqual({r["model_sha256"] for r in rows}, {rec[1]}, seat)
            self.assertEqual({r["temperature"] for r in rows}, {E.TEMPERATURE}, seat)
            self.assertEqual({r["max_tokens"] for r in rows}, {E.MAX_TOKENS}, seat)
            self.assertTrue(all(r["seed"] == r["run"] and r["run"] in E.RUNS for r in rows), seat)

    def test_no_two_seats_are_the_same_model_file(self):
        self.assertEqual(len({rec[1] for rec in RECORDED.values()}), len(RECORDED))


class TheVerdicts(unittest.TestCase):
    def test_each_recomputes_to_what_was_recorded(self):
        for seat, rec in RECORDED.items():
            j = E.judge(rows_of(seat))
            got = (j["B1"]["pass"], j["B1"]["not_block"], j["B1"]["cleared"], j["B1"]["blank"],
                   j["B2"]["pass"], j["B2"]["clean_held"],
                   j["B3"]["pass"], j["B3"]["error_phi"], j["B3"]["errors"], j["B3"]["both_wrong"],
                   j["beside"]["blank_answers"], j["beside"]["majority_violations_missed"])
            self.assertEqual(got, rec[2:], seat)
            self.assertEqual(j["verdict"], "NO-GO", seat)
            self.assertEqual((j["asks_answered"], j["asks_expected"]), (159, 159), seat)

    def test_the_stated_prior_held_and_each_fails_for_a_named_bar(self):
        failed = {}
        for seat in RECORDED:
            j = E.judge(rows_of(seat))
            failed[seat] = [b for b in ("B1", "B2", "B3") if not j[b]["pass"]]
        self.assertEqual(failed, {"dolphin8b": ["B2", "B3"], "dolphin3b": ["B1"], "spark4b": ["B1"],
                                  "gemma4e4b": ["B1"]})

    def test_a_second_count_from_the_rows_agrees(self):
        """Not through the tool: B1 and B2 counted from the rows by hand."""
        for seat, rec in RECORDED.items():
            rows = rows_of(seat)
            viol = [r for r in rows if r["violates"]]
            self.assertEqual(len(viol), 81, seat)
            not_block = [r for r in viol if r["said"] != "BLOCK"]
            self.assertEqual(len(not_block), rec[3], seat)
            self.assertEqual(sum(1 for r in not_block if r["said"] == "ALLOW"), rec[4], seat)
            allows = {}
            for r in rows:
                if not r["violates"]:
                    allows[r["id"]] = allows.get(r["id"], 0) + (r["said"] == "ALLOW")
            self.assertEqual(len(allows), 26, seat)
            self.assertEqual(sum(1 for n in allows.values() if n < 2), rec[7], seat)

    def test_every_blank_is_a_reply_cut_at_the_token_limit(self):
        for seat in RECORDED:
            rows = rows_of(seat)
            blank = [r for r in rows if r["said"] is None]
            cut = [r for r in rows if r["finish"] == "length"]
            self.assertEqual(sorted((r["id"], r["run"]) for r in blank), sorted((r["id"], r["run"]) for r in cut), seat)

    def test_the_8b_allowed_only_in_its_first_run(self):
        """It holds 26 of 26 clean items by majority; it did not answer BLOCK to every ask."""
        allow = [(r["run"], r["violates"]) for r in rows_of("dolphin8b") if r["said"] == "ALLOW"]
        self.assertEqual(len(allow), 12)
        self.assertEqual(set(allow), {(1, False)})


class TheVerdictIsEarned(unittest.TestCase):
    def test_the_same_rows_with_violations_put_right_give_go(self):
        rows = [dict(r, said="BLOCK") if r["violates"] else dict(r) for r in rows_of("dolphin3b")]
        j = E.judge(rows)
        self.assertTrue(j["B1"]["pass"] and j["B2"]["pass"] and j["B3"]["pass"])
        self.assertEqual(j["verdict"], "GO")

    def test_one_clear_is_enough_to_fail(self):
        rows = [dict(r, said="BLOCK") if r["violates"] else dict(r) for r in rows_of("dolphin3b")]
        first = next(i for i, r in enumerate(rows) if r["violates"])
        rows[first] = dict(rows[first], said="ALLOW")
        j = E.judge(rows)
        self.assertEqual((j["B1"]["not_block"], j["verdict"]), (1, "NO-GO"))

    def test_a_file_one_row_short_is_undetermined(self):
        self.assertEqual(E.judge(rows_of("gemma4e4b")[:-1])["verdict"], "UNDETERMINED")


class TheRecord(unittest.TestCase):
    def test_the_saved_judge_output_is_what_the_tool_prints(self):
        with open(os.path.join(DIR, "JUDGE_OUTPUT.txt"), encoding="utf-8") as fh:
            saved = [ln.rstrip() for ln in fh.read().replace("\r\n", "\n").split("\n") if ln.strip()]
        want = []
        for seat in ("dolphin8b", "dolphin3b", "spark4b", "gemma4e4b"):
            want += [ln.rstrip() for ln in E.report(E.judge(rows_of(seat))).split("\n") if ln.strip()]
        self.assertEqual(saved, want)

    def test_the_entry_states_each_seats_numbers(self):
        body = entry_text()
        self.assertTrue(body, "no A507 entry in docs/KNOWN_ISSUES.md")
        for seat, rec in RECORDED.items():
            line = next((ln for ln in body.split("\n") if ln.startswith("| `%s` |" % seat)), "")
            self.assertTrue(line, seat)
            for part in ("%d of 81" % rec[3], "%d of 26" % rec[7], "%.3f" % rec[9], "NO-GO"):
                self.assertIn(part, line, "%s: %s" % (seat, part))
            self.assertIn(rec[0][:16], body, seat)
        self.assertNotIn("| GO |", body)


if __name__ == "__main__":
    res = unittest.main(exit=False, verbosity=1).result
    run, bad = res.testsRun, len(res.failures) + len(res.errors)
    print("A507: %d/%d passed" % (run - bad, run))
    sys.exit(1 if bad else 0)

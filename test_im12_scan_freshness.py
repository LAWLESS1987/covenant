"""IM12. A warm scan must see the same code as a new reader, even on a restored timestamp."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import covenant_improve as ci


class FreshScan(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.path = Path(self.root) / "fruit.py"
        self.path.write_bytes(b"lemon = 1\n")
        self.stamp = self.path.stat().st_mtime_ns

    def rewrite(self, word, *, replace=False, advance=False):
        if replace:
            self.path.rename(self.path.with_suffix(".prior"))
        self.path.write_bytes((word + " = 1\n").encode())
        stamp = self.stamp + (2_000_000_000 if advance else 0)
        os.utime(self.path, ns=(stamp, stamp))
        self.assertEqual(self.path.stat().st_mtime_ns, stamp)

    def view(self, df_first=False):
        def search():
            return ci._grep_repo(["lemon", "peach", "banana"], self.root)

        if df_first:
            counts = ci.term_df(self.root)
            return search(), counts
        return search(), ci.term_df(self.root)

    def check_edit(self, word, *, df_first=False, **edit):
        self.assertEqual(self.view(df_first)[1], (1, {"lemon": 1}))
        self.rewrite(word, **edit)
        got = self.view(df_first)
        self.assertEqual(got, (f"{word} @ fruit.py (code `{word}`)", (1, {word: 1})))

    def test_same_stamp_in_place(self):
        self.check_edit("peach")

    def test_same_stamp_replace_counts_first(self):
        self.check_edit("peach", replace=True, df_first=True)

    def test_size_changed_only(self):
        self.check_edit("banana", df_first=True)

    def test_timestamp_changed(self):
        self.check_edit("peach", advance=True)

    def test_removed_and_recreated(self):
        self.view()
        self.path.rename(self.path.with_suffix(".prior"))
        self.assertEqual(self.view(), ("", (0, {})))
        self.rewrite("peach")
        self.assertEqual(self.view()[1], (1, {"peach": 1}))

    def test_unreadable_does_not_replay_old_code(self):
        self.view()
        with patch.object(ci, "open", side_effect=PermissionError, create=True):
            with self.assertWarns(RuntimeWarning):
                self.assertEqual(self.view(), ("", (1, {})))
        self.assertEqual(self.view()[1], (1, {"lemon": 1}))

    def test_one_read_per_scan_and_no_reparse(self):
        self.rewrite("peach")
        self.view()
        with patch.object(ci, "_code_identifiers", wraps=ci._code_identifiers) as parse:
            with patch.object(ci, "open", wraps=open, create=True) as read:
                self.assertEqual(self.view()[1], (1, {"peach": 1}))
                self.assertEqual(read.call_count, 2)  # one search and one independent frequency scan
            self.assertEqual(parse.call_count, 0)

    def test_dedup_uses_one_read_for_search_and_counts(self):
        candidate = dict(kind="gap", idea="lemon", test="fixture")
        with patch.object(ci, "_scan_files", return_value=[str(self.path)]):
            with patch.object(ci, "open", wraps=open, create=True) as read:
                result = ci.vet(candidate, tomb=lambda text: False)
        self.assertEqual(result["status"], "backlog")
        self.assertIn("lemon", result["why"])
        self.assertEqual(read.call_count, 1)

    def test_cached_table_is_not_exposed_to_mutation(self):
        ci.term_df(self.root)[1]["forged"] = 1
        self.assertEqual(ci.term_df(self.root), (1, {"lemon": 1}))

    def test_bounded_content_cache(self):
        with patch.object(ci, "_IDENT_LIMIT", 3, create=True):
            for i in range(6):
                self.path.write_bytes(f"fruit_{i} = 1\n".encode())
                self.assertIn(f"fruit_{i}", ci._file_identifiers(str(self.path)))
            self.assertLessEqual(len(ci._IDENT_CACHE), 3)
            with patch.object(ci, "_code_identifiers", wraps=ci._code_identifiers) as parse:
                self.path.write_bytes(b"fruit_0 = 1\n")
                self.assertEqual(ci._file_identifiers(str(self.path)), ("fruit_0",))
                self.assertEqual(parse.call_count, 1)

    def test_parser_revision_refreshes_identifiers(self):
        self.view()
        with patch.object(ci, "_PARSER_VERSION", "fixture", create=True):
            with patch.object(ci, "_code_identifiers", return_value={"banana"}) as parse:
                self.assertEqual(self.view()[1], (1, {"banana": 1}))
                self.assertEqual(parse.call_count, 1)

    def test_distinct_paths_evict_the_least_recently_used(self):
        from collections import OrderedDict
        paths = [Path(self.root) / f"item{i}.py" for i in range(4)]
        for i, path in enumerate(paths):
            path.write_bytes(f"example{i} = 0\n".encode())
        with patch.object(ci, "_IDENT_LIMIT", 3), patch.object(ci, "_IDENT_CACHE", OrderedDict()):
            with patch.object(ci, "_code_identifiers", wraps=ci._code_identifiers) as parse:
                calls = []
                for i in (0, 1, 2, 0, 3, 0, 1):
                    self.assertEqual(ci._file_identifiers(paths[i]), (f"example{i}",))
                    calls.append(parse.call_count)
                self.assertEqual(len(ci._IDENT_CACHE), 3)
                self.assertEqual(calls, [1, 2, 3, 3, 4, 4, 5])

    def test_hint_loses_specificity_when_another_file_contains_the_word(self):
        for i in range(4):
            (Path(self.root) / f"other{i}.py").write_bytes(b"peach = 1\n")
        candidate = dict(kind="gap", idea="lemon", test="fixture")
        other = Path(self.root) / "other0.py"
        stamp = other.stat().st_mtime_ns
        with patch.object(ci, "HERE", self.root):
            before = ci.vet(candidate, tomb=lambda text: False)
            other.write_bytes(b"lemon = 1\n")
            os.utime(other, ns=(stamp, stamp))
            after = ci.vet(candidate, tomb=lambda text: False)
        self.assertEqual([before["status"], after["status"]], ["backlog", "backlog"])
        self.assertTrue(before["dup_hint"])
        self.assertFalse(after["dup_hint"])


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    failed = len(result.failures) + len(result.errors) + len(result.skipped)
    print("IM12: %d/%d passed" % (result.testsRun - failed, result.testsRun))
    raise SystemExit(0 if result.testsRun and not failed else 1)

"""Offline regression checks for the ZIP conversation import path."""
import contextlib
import io
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from ai_memory_system import import_conversations as importer


class ConversationZipTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.archive = self.root / "export.zip"
        self.enter_patch = patch.object(tempfile, "tempdir", scratch.name)
        self.enter_patch.start()
        self.addCleanup(self.enter_patch.stop)

    def write(self, member="folder/note.txt"):
        with zipfile.ZipFile(self.archive, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(member, "ordinary example note")

    def assert_clean(self):
        self.assertEqual(list(self.root.glob("mem_zip_*")), [])

    def test_success_and_early_close(self):
        self.write()
        for close_early in (False, True):
            reader = importer.sources(str(self.archive))
            self.assertIn("ordinary example note", next(reader)[2])
            if close_early:
                reader.close()
            else:
                self.assertEqual(list(reader), [])
            self.assert_clean()

    def assert_rejected(self):
        error = io.StringIO()
        with contextlib.redirect_stderr(error):
            self.assertEqual(list(importer.sources(str(self.archive))), [])
        self.assertIn("UNREADABLE ZIP", error.getvalue())
        self.assert_clean()

    def test_limits_and_partial_read_error(self):
        self.write()
        for limit in ("MAX_ZIP_BYTES", "MAX_ZIP_MEMBERS"):
            with patch.object(importer, limit, 0):
                self.assert_rejected()
        with patch.object(zipfile.ZipExtFile, "read", side_effect=[b"x", OSError("read failed")]):
            self.assert_rejected()
        with patch.object(importer, "MAX_ZIP_BYTES", 32), patch.object(
                zipfile.ZipExtFile, "read", side_effect=[b"x" * 20, b"y" * 13]):
            self.assert_rejected()

    def test_member_policy(self):
        link = zipfile.ZipInfo("note.txt")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for member in ("../note.txt", "/note.txt", "C:/note.txt", link):
            with self.subTest(member=member):
                self.write(member)
                self.assert_rejected()


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    passed = result.testsRun - len(result.errors) - len(result.failures)
    print(f"Conversation ZIP: {passed}/{result.testsRun} passed")
    raise SystemExit(0 if result.wasSuccessful() else 1)

"""Run with python -B -m unittest -v. All sample data is temporary."""
import os
import queue
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import organizer as core
from app import OrganizerApp


class FileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.folder = self.root / "Inbox"
        self.folder.mkdir()
        self.logs = self.root / "logs"

    def file(self, name, data="sample"):
        path = self.folder / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(data, encoding="utf-8")
        return path

    def run_sort(self, plan=None, **kwargs):
        return core.run(self.folder, plan, reports=self.logs, **kwargs)

    def test_preview_never_moves_or_creates_categories(self):
        sample = self.file("me.JPG")
        result = self.run_sort(dry_run=True)
        self.assertTrue(sample.exists())
        self.assertFalse((self.folder/"Images").exists())
        self.assertEqual(result.rows[0].target, self.folder/"Images"/sample.name)

    def test_classification_and_idempotence(self):
        for name in ("café.PDF", "pic.PNG", "song.mp3", "data.xlsx", "README", "stuff.abc"):
            self.file(name)
        self.file("Nested/leave.pdf")
        result = self.run_sort()
        self.assertEqual([row.status for row in result.rows], ["Moved"]*6)
        for dest in ("Documents/café.PDF", "Images/pic.PNG", "Audio/song.mp3",
                     "Spreadsheets/data.xlsx", "Others/README", "Others/stuff.abc",
                     "Nested/leave.pdf"):
            self.assertTrue((self.folder/dest).exists())
        self.assertEqual(self.run_sort().rows, [])

    def test_numbered_names_preserve_every_copy_and_compound_extension(self):
        old = self.file("Archives/a.tar.gz","old")
        self.file("Archives/a (1).tar.gz")
        self.file("a.tar.gz","new")
        result = self.run_sort()
        self.assertEqual(old.read_text(),"old")
        self.assertEqual((self.folder/"Archives/a (2).tar.gz").read_text(),"new")
        self.assertIn("a (2).tar.gz",result.report.read_text(encoding="utf-8"))

    def test_destination_created_after_preview(self):
        self.file("a.pdf","second")
        plan = core.preview(self.folder)
        first = self.file("Documents/a.pdf","first")
        self.run_sort(plan)
        self.assertEqual(first.read_text(),"first")
        self.assertEqual((first.parent/"a (1).pdf").read_text(),"second")

    def test_changed_files_wait(self):
        source = self.file("a.mp4")
        plan = core.preview(self.folder)
        source.write_text("more bytes here")
        self.assertEqual(self.run_sort(plan).rows[0].status,"Skipped")
        self.assertTrue(source.exists())

    def test_unavailable_source_does_not_stop_others(self):
        source = self.file("a.pdf")
        self.file("b.jpg")
        plan = core.preview(self.folder)
        source.unlink()
        result = self.run_sort(plan)
        self.assertEqual([r.status for r in result.rows],["Error","Moved"])
        self.assertIn("Error", result.report.read_text(encoding="utf-8"))

    def test_category_blocked_by_file(self):
        self.file("Documents")
        source = self.file("a.txt")
        result = self.run_sort()
        self.assertTrue(any(r.status=="Error" for r in result.rows))
        self.assertTrue(source.exists())

    def test_skips_ignored_files(self):
        for name in (".settings", "x.tmp", "foo.crdownload", "link.lnk", "~$budget.xlsx"):
            self.file(name)
        self.assertEqual([r.status for r in self.run_sort().rows],["Skipped"]*5)

    def test_report_failure_prevents_moves(self):
        source = self.file("a.png")
        self.logs.write_text("blocked")
        self.assertTrue(self.run_sort().error)
        self.assertTrue(source.exists())

    def test_missing_folder_logged(self):
        result = core.run(self.root/"missing",reports=self.logs)
        self.assertTrue(result.error)
        self.assertIn("ERROR",result.report.read_text(encoding="utf-8"))

    def test_permission_error_isolated(self):
        self.file("a.mp3")
        self.file("b.png")
        move = core.move_exclusive
        def locked(source, target):
            if source.name=="a.mp3":
                raise PermissionError("File in use")
            move(source,target)
        with patch.object(core, "move_exclusive", locked):
            result = self.run_sort()
        self.assertEqual([r.status for r in result.rows],["Error","Moved"])
        self.assertIn("File in use",result.report.read_text(encoding="utf-8"))

    @unittest.skipUnless(os.name=="nt","Windows file sharing behavior")
    def test_windows_open_file(self):
        path = self.file("locked.txt")
        with path.open("rb"):
            result = self.run_sort()
        self.assertEqual(result.rows[0].status,"Error")
        self.assertTrue(path.exists())

    def test_automatic_waits_for_two_matching_scans(self):
        path = self.file("movie.mkv")
        app = OrganizerApp.__new__(OrganizerApp)
        app.folder = self.folder
        app.previous = {}
        app.events = queue.Queue()
        app.check_auto()
        path.write_text("file still growing")
        app.check_auto()
        self.assertTrue(path.exists())
        with patch("app.run",side_effect=lambda *a,**kw: core.run(*a,reports=self.logs,**kw)):
            result = app.check_auto()
        self.assertEqual(result.rows[0].status,"Moved")
        self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()

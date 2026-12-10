import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import reset_demo


class ResetDemoTests(unittest.TestCase):
    def test_old_data_is_moved_not_deleted_and_demo_messages_are_written(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / "dsar.db").write_text("old")
            (base / "inbox" / "processed").mkdir(parents=True)
            (base / "inbox" / "processed" / "x.txt").write_text("old message")
            backup = reset_demo.reset(base, datetime(2026, 12, 10, 1, 30, 0))
            self.assertEqual((backup / "dsar.db").read_text(), "old")
            self.assertEqual((backup / "inbox" / "processed" / "x.txt").read_text(),
                             "old message")
            self.assertFalse((base / "dsar.db").exists())
            self.assertEqual(sorted(p.name for p in (base / "inbox").glob("*.txt")),
                             ["anna.txt", "lea.txt", "marc.txt"])

    def test_works_on_a_fresh_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            reset_demo.reset(Path(folder))
            self.assertEqual(len(list((Path(folder) / "inbox").glob("*.txt"))), 3)


if __name__ == "__main__":
    unittest.main()

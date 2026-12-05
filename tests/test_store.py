import json
import tempfile
import unittest
from pathlib import Path

from driverwatch import core
from driverwatch.core import Item, Store


class StoreSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "items.json"
        s = Store(self.path)
        s.items = [Item(url="https://a", name="A"), Item(url="https://b", name="B")]
        s.save()

    def tearDown(self):
        self.tmp.cleanup()

    def names_on_disk(self):
        return sorted(d["name"] for d in json.loads(self.path.read_text(encoding="utf-8"))["items"])

    def test_stale_window_does_not_drop_items_added_elsewhere(self):
        old = Store(self.path)  # e.g. a window opened earlier
        new = Store(self.path)
        new.items.append(Item(url="https://c", name="C"))
        new.save()
        old.items[0].state = "ok"  # the old window saves after a check
        old.save()
        self.assertEqual(self.names_on_disk(), ["A", "B", "C"])
        self.assertEqual(old.recovered, ["C"])

    def test_only_user_delete_removes_and_backs_up_first(self):
        s = Store(self.path)
        s.remove(s.items[0])
        s.save()
        self.assertEqual(self.names_on_disk(), ["B"])
        removal = [b for b in s.backups() if b["removal"]]
        self.assertTrue(removal)
        self.assertEqual(sorted(removal[0]["names"]), ["A", "B"])

    def test_restore_brings_items_back_and_backs_up_current(self):
        s = Store(self.path)
        s.remove(s.items[0])
        s.save()
        backup = [b for b in s.backups() if b["removal"]][0]["path"]
        self.assertEqual(s.restore(backup), 2)
        self.assertEqual(self.names_on_disk(), ["A", "B"])
        s.items[0].state = "ok"
        s.save()  # a later save keeps the restored list
        self.assertEqual(self.names_on_disk(), ["A", "B"])

    def test_old_backups_are_pruned(self):
        s = Store(self.path)
        bdir = s.backup_dir
        bdir.mkdir(exist_ok=True)
        for n in range(core.KEEP_BACKUPS + 10):
            (bdir / f"items-20260101-{n:06d}.json").write_text('{"items": []}', encoding="utf-8")
        s.items.append(Item(url="https://d", name="D"))
        s.save()
        normal = [p for p in bdir.glob("items-*.json") if not p.name.endswith("-before-removal.json")]
        self.assertEqual(len(normal), core.KEEP_BACKUPS)


if __name__ == "__main__":
    unittest.main()

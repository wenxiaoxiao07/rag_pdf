"""Index snapshot activation tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from assistant.workspace import (
    activate_snapshot,
    current_snapshot_id,
    ensure_snapshot_layout,
)


class WorkspaceTest(unittest.TestCase):
    def test_legacy_index_is_moved_and_activated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            index = root / "index"
            versions = root / "index_versions"
            index.mkdir()
            (index / "manifest.json").write_text("{}", encoding="utf-8")

            ensure_snapshot_layout(index, versions)
            first = current_snapshot_id(index)
            self.assertIsNotNone(first)
            self.assertTrue(index.is_symlink())
            self.assertTrue((versions / str(first) / "manifest.json").is_file())

            second = versions / "idx-next"
            second.mkdir()
            activate_snapshot(index, versions, "idx-next")
            self.assertEqual(current_snapshot_id(index), "idx-next")


if __name__ == "__main__":
    unittest.main(verbosity=2)

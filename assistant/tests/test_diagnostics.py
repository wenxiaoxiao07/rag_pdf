"""Diagnostics/readiness checks."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from assistant.config import PROJECT_ROOT, load_config
from assistant.diagnostics import DiagnosticService
from assistant.models import ModelRegistry
from assistant.prompts import PromptRegistry

INDEX = PROJECT_ROOT / "data" / "index"


class DiagnosticTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_config(profile="test", env={})
        self.models = ModelRegistry(self.config)
        self.prompts = PromptRegistry(self.config.prompts.dir)

    def service(self, index_dir: Path = INDEX, db_ok: bool = True) -> DiagnosticService:
        return DiagnosticService(
            self.config,
            models=self.models,
            prompts=self.prompts,
            index_dir=index_dir,
            db_health=lambda: {
                "ok": db_ok,
                "schema_version": 3,
                "path": "test.sqlite3",
            },
        )

    @unittest.skipUnless(INDEX.is_dir(), "需要 data/index")
    def test_ready_with_existing_index(self) -> None:
        summary = self.service().summary()
        self.assertTrue(summary["ready"], summary)
        self.assertTrue(any(item["id"] == "index.ok" for item in summary["items"]))

    def test_missing_index_is_not_ready(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            summary = self.service(Path(tmp)).summary()
        self.assertFalse(summary["ready"])
        self.assertTrue(any(item["id"] == "index.unavailable" for item in summary["items"]))

    def test_db_failure_is_not_ready(self) -> None:
        summary = self.service(db_ok=False).summary()
        self.assertFalse(summary["ready"])
        self.assertTrue(any(item["id"] == "storage.sqlite" for item in summary["items"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)

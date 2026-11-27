"""Upload staging/API tests."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from assistant.config import load_config
from server.config import Settings
from server.main import create_app


def _pdf_bytes() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class UploadApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.settings = Settings(
            db_path=root / "test.sqlite3",
            index_dir=root / "index",
            start_worker=False,
            rate_limit_per_minute=0,
        )
        self.config = load_config(profile="test", env={})
        self.config = self.config.model_copy(
            update={
                "storage": self.config.storage.model_copy(
                    update={
                        "workspace_root": root,
                        "paper_cache_dir": root / "paper_cache",
                        "index_dir": root / "index",
                    }
                )
            }
        )
        self.app = create_app(self.settings, config=self.config)
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.headers = {"X-User-Id": "u1"}
        response = self.client.post("/api/v1/sessions", json={}, headers=self.headers)
        self.session_id = response.json()["id"]

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        self.tmp.cleanup()

    def test_upload_stores_file_and_creates_ingest_run(self) -> None:
        response = self.client.post(
            "/api/v1/uploads",
            files={"file": ("paper.pdf", _pdf_bytes(), "application/pdf")},
            data={"session_id": self.session_id},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 202, response.text)
        payload = response.json()
        self.assertEqual(payload["status"], "queued")
        self.assertTrue(payload["run_id"])
        upload_id = payload["upload_id"]
        record = self.app.state.container.store.get_upload(upload_id)
        assert record is not None
        self.assertEqual(record["status"], "queued")
        run = self.app.state.container.store.get_run(payload["run_id"])
        assert run is not None
        self.assertEqual(run.type, "ingest")
        self.assertEqual(run.input["upload_id"], upload_id)
        path = self.app.state.container.uploads.original_path("u1", upload_id)
        self.assertTrue(path.is_file())

    def test_invalid_pdf_rejected(self) -> None:
        response = self.client.post(
            "/api/v1/uploads",
            files={"file": ("paper.pdf", b"not a pdf", "application/pdf")},
            data={"session_id": self.session_id},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["detail"]["code"], "upload.invalid_pdf")

    def test_indexed_duplicate_is_returned(self) -> None:
        data = _pdf_bytes()
        first = self.client.post(
            "/api/v1/uploads",
            files={"file": ("paper.pdf", data, "application/pdf")},
            data={"session_id": self.session_id},
            headers=self.headers,
        )
        upload_id = first.json()["upload_id"]
        self.app.state.container.store.update_upload(
            upload_id,
            status="indexed",
            paper_id="p1",
        )
        second = self.client.post(
            "/api/v1/uploads",
            files={"file": ("paper.pdf", data, "application/pdf")},
            data={"session_id": self.session_id},
            headers=self.headers,
        )
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(second.json()["status"], "duplicate")
        self.assertEqual(second.json()["upload_id"], upload_id)


if __name__ == "__main__":
    unittest.main(verbosity=2)

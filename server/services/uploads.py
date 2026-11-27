"""Upload staging and validation.

The HTTP layer only streams bytes here. Parsing and indexing happen in an
ingest task; this module owns path safety, size/page checks, hashing, and dedupe.
"""

from __future__ import annotations

import hashlib
import shutil
import uuid
from pathlib import Path
from typing import Any, BinaryIO

from pypdf import PdfReader

from assistant.config import AppConfig
from server.domain.ports import Store
from utils.read_utils.paths import safe_name


class UploadError(RuntimeError):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class UploadService:
    def __init__(self, store: Store, config: AppConfig) -> None:
        self.store = store
        self.config = config
        self.root = Path(config.storage.workspace_root) / "uploads"
        self.tmp_root = Path(config.storage.workspace_root) / "tmp"
        self.quarantine_root = Path(config.storage.workspace_root) / "quarantine"

    def upload_dir(self, user_id: str, upload_id: str) -> Path:
        return self.root / safe_name(user_id) / upload_id

    def original_path(self, user_id: str, upload_id: str) -> Path:
        return self.upload_dir(user_id, upload_id) / "original.pdf"

    def save(
        self,
        *,
        user_id: str,
        session_id: str,
        filename: str,
        fileobj: BinaryIO,
    ) -> dict[str, Any]:
        suffix = Path(filename or "").suffix.lower()
        allowed = {item.lower() for item in self.config.uploads.allowed_extensions}
        if suffix not in allowed:
            raise UploadError("upload.invalid_type", f"只允许上传：{sorted(allowed)}")

        if self.store.count_uploads(user_id) >= self.config.uploads.max_uploads_per_user:
            raise UploadError("upload.quota", "上传数量已达上限", status_code=409)

        upload_id = uuid.uuid4().hex
        self.tmp_root.mkdir(parents=True, exist_ok=True)
        temp_path = self.tmp_root / f"upload-{upload_id}.part"
        final_dir = self.upload_dir(user_id, upload_id)
        final_path = final_dir / "original.pdf"
        digest = hashlib.sha256()
        size = 0
        head = b""

        try:
            with temp_path.open("wb") as handle:
                while True:
                    chunk = fileobj.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > self.config.uploads.max_bytes:
                        raise UploadError(
                            "upload.too_large",
                            f"文件超过上限 {self.config.uploads.max_bytes} bytes",
                            status_code=413,
                        )
                    if len(head) < 5:
                        head += chunk[: 5 - len(head)]
                    digest.update(chunk)
                    handle.write(chunk)
                handle.flush()
            if size == 0:
                raise UploadError("upload.empty", "文件为空")
            if not head.startswith(b"%PDF-"):
                raise UploadError("upload.invalid_pdf", "文件不是 PDF")

            sha256 = digest.hexdigest()
            existing = self.store.find_upload_by_sha(sha256, user_id)
            if existing is not None:
                temp_path.unlink(missing_ok=True)
                return {**existing, "duplicate": True}

            try:
                reader = PdfReader(str(temp_path), strict=False)
                if reader.is_encrypted:
                    raise UploadError("upload.encrypted", "不支持加密 PDF")
                pages = len(reader.pages)
            except UploadError:
                raise
            except Exception as exc:  # noqa: BLE001
                raise UploadError(
                    "upload.unreadable", f"PDF 无法读取：{type(exc).__name__}", status_code=422
                ) from exc
            if pages > self.config.uploads.max_pages:
                raise UploadError(
                    "upload.too_many_pages",
                    f"页数 {pages} 超过上限 {self.config.uploads.max_pages}",
                    status_code=413,
                )

            final_dir.mkdir(parents=True, exist_ok=True)
            shutil.move(str(temp_path), str(final_path))
            record = self.store.create_upload(
                upload_id=upload_id,
                user_id=user_id,
                session_id=session_id,
                original_name=filename or "upload.pdf",
                size=size,
                sha256=sha256,
                status="stored",
            )
            return {
                **record,
                "pages": pages,
                "path": str(final_path),
                "duplicate": False,
            }
        except Exception:
            temp_path.unlink(missing_ok=True)
            if final_path.exists():
                final_path.unlink(missing_ok=True)
            raise

    def quarantine(self, user_id: str, upload_id: str, reason: str) -> None:
        source = self.original_path(user_id, upload_id)
        if not source.exists():
            return
        target_dir = self.quarantine_root / upload_id
        target_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(target_dir / "original.pdf"))
        (target_dir / "reason.txt").write_text(reason, encoding="utf-8")

"""Ingest execution: PDF validation → paper artifacts → new index snapshot."""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from assistant.config import AppConfig
from assistant.workspace import (
    activate_snapshot,
    current_snapshot_id,
    ensure_snapshot_layout,
)
from rag.index_store import load_index
from server.domain.models import AnswerResult
from server.domain.ports import Store
from utils.read_utils.paths import safe_name
from utils.read_utils.process import process_pdf


class IngestRunner:
    def __init__(
        self,
        store: Store,
        config: AppConfig,
        *,
        subprocess_timeout: float = 900.0,
    ) -> None:
        self.store = store
        self.config = config
        self.subprocess_timeout = subprocess_timeout
        self.upload_root = Path(config.storage.workspace_root) / "uploads"
        self.index_dir = Path(config.storage.index_dir)
        self.versions_dir = Path(config.storage.workspace_root) / "index_versions"

    def run(
        self,
        query: str,
        *,
        top_k: int,
        paper_id: str,
        year: int,
        section: str,
        keyword: str = "",
        neighbors: int = 0,
        use_parents: bool = True,
        history: list[dict[str, Any]] | None = None,
        summary: str | None = None,
        retrieval_query: str | None = None,
        task_type: str = "",
        paper_ids: list[str] | None = None,
        upload_id: str = "",
        poll_inbox: Callable[[], list[dict[str, Any]]] | None = None,
        emit: Callable[[str, dict[str, Any]], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> AnswerResult:
        del query, top_k, paper_id, year, section, keyword, neighbors, use_parents
        del history, summary, retrieval_query, task_type, paper_ids, poll_inbox

        record = self.store.get_upload(upload_id)
        if record is None:
            raise RuntimeError(f"上传记录不存在：{upload_id}")
        source = (
            self.upload_root
            / safe_name(str(record["user_id"]))
            / upload_id
            / "original.pdf"
        )
        if not source.is_file():
            self._fail(upload_id, "upload.file_missing", "上传文件不存在")
            raise RuntimeError(f"上传文件不存在：{source}")

        try:
            if cancel_check is not None and cancel_check():
                raise RuntimeError("cancelled")
            self._emit(emit, "step.started", "validate", "validate", "running")
            with source.open("rb") as handle:
                if not handle.read(5).startswith(b"%PDF-"):
                    raise RuntimeError("不是 PDF")
            self._emit(emit, "step.completed", "validate", "validate", "completed")

            self._emit(emit, "step.started", "parse", "parse", "running")
            process = asyncio.run(
                process_pdf(
                    source,
                    cache_root=self.config.storage.paper_cache_dir,
                    paper_id=upload_id,
                    title=record.get("original_name") or "",
                )
            )
            if not process.ok:
                raise RuntimeError("; ".join(process.warnings) or "PDF 处理失败")
            self._emit(emit, "step.completed", "parse", "parse", "completed")

            self._emit(emit, "step.started", "index", "index", "running")
            snapshot_id = self._build_snapshot()
            self._emit(emit, "index.snapshot_activated", "index", "index", "completed")
            self._emit(emit, "step.completed", "index", "index", "completed")
        except Exception as exc:  # noqa: BLE001
            self._fail(upload_id, "ingest.failed", f"{type(exc).__name__}: {exc}")
            self._emit(emit, "step.failed", "index", "index", "failed", error=str(exc))
            raise

        self.store.update_upload(
            upload_id,
            status="indexed",
            paper_id=upload_id,
        )
        return AnswerResult(
            answer=f"论文已入库并激活新索引：{record.get('original_name') or upload_id}",
            citations=[],
            invalid_citations=[],
            sources=[],
            provider="ingest",
            model="local",
            prompt_id="ingest",
            prompt_version="v1",
            retrieval_query="",
            context="",
            retrieved=0,
            context_chars=0,
        )

    def _build_snapshot(self) -> str:
        ensure_snapshot_layout(self.index_dir, self.versions_dir)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        snapshot_id = f"idx-{stamp}-{uuid.uuid4().hex[:6]}"
        temporary = self.versions_dir / f"{snapshot_id}.tmp"
        final = self.versions_dir / snapshot_id
        temporary.mkdir(parents=True, exist_ok=False)
        embedding = self.config.models.embedding
        spec = embedding.definitions[embedding.default]
        command = [
            sys.executable,
            "-m",
            "rag.build_index",
            "--cache-dir",
            str(self.config.storage.paper_cache_dir),
            "--output-dir",
            str(temporary),
            "--backend",
            spec.provider,
            "--model",
            spec.model_path,
            "--device",
            spec.device,
            "--max-length",
            str(spec.max_length),
            "--batch-size",
            str(spec.batch_size),
            "--query-instruction",
            spec.query_instruction,
            "--hash-dim",
            str(spec.hash_dim),
        ]
        current = current_snapshot_id(self.index_dir)
        if current is not None or self.index_dir.is_dir():
            command.extend(["--reuse-embeddings-from", str(self.index_dir)])
        try:
            result = subprocess.run(
                command,
                cwd=str(Path(__file__).resolve().parents[2]),
                capture_output=True,
                text=True,
                timeout=self.subprocess_timeout,
            )
            if result.returncode != 0:
                raise RuntimeError(
                    f"build_index failed: {(result.stderr or result.stdout)[-1000:]}"
                )
            load_index(temporary)
            os.replace(temporary, final)
            activate_snapshot(self.index_dir, self.versions_dir, snapshot_id)
            return snapshot_id
        except Exception:
            shutil.rmtree(temporary, ignore_errors=True)
            raise

    def _fail(self, upload_id: str, code: str, message: str) -> None:
        self.store.update_upload(
            upload_id,
            status="failed",
            error_code=code,
            error_message=message,
        )

    @staticmethod
    def _emit(
        emit: Callable[[str, dict[str, Any]], None] | None,
        event_type: str,
        step_id: str,
        name: str,
        status: str,
        *,
        error: str = "",
    ) -> None:
        if emit is None:
            return
        data = {
            "step_id": step_id,
            "name": name,
            "kind": "ingest",
            "status": status,
        }
        if error:
            data["error"] = error
        emit(event_type, data)

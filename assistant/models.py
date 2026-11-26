"""Lazy model registry.

The registry owns process-local model instances but delegates construction to
``rag.llm`` and ``rag.embedder``. It never stores resolved secrets.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from assistant.config import AppConfig, ModelSpec
from rag.embedder import build_embedder
from rag.llm import build_llm_client


class ModelError(RuntimeError):
    """Unknown model or invalid model configuration."""


class ModelRegistry:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._lock = threading.RLock()
        self._chat: dict[str, Any] = {}
        self._embedding: dict[str, Any] = {}
        # Validate default ids without loading any model.
        self._spec("chat", None)
        self._spec("embedding", None)

    # ------------------------------------------------------------------
    # lookup
    # ------------------------------------------------------------------
    def _spec(self, kind: str, model_id: str | None) -> tuple[str, ModelSpec]:
        group = getattr(self.config.models, kind)
        key = str(model_id or group.default)
        spec = group.definitions.get(key)
        if spec is None:
            available = ", ".join(sorted(group.definitions))
            raise ModelError(f"未知 {kind} 模型：{key}；可用：{available}")
        return key, spec

    @staticmethod
    def _api_key(spec: ModelSpec) -> str:
        return os.environ.get(spec.api_key_env, "") if spec.api_key_env else ""

    # ------------------------------------------------------------------
    # construction
    # ------------------------------------------------------------------
    def chat(self, model_id: str | None = None):
        key, spec = self._spec("chat", model_id)
        with self._lock:
            if key not in self._chat:
                self._chat[key] = build_llm_client(
                    spec.provider,
                    base_url=spec.base_url,
                    api_key=self._api_key(spec),
                    model=spec.model,
                    model_path=spec.model_path,
                    device=spec.device,
                    max_tokens=spec.max_tokens,
                    enable_thinking=spec.enable_thinking,
                    load_in_4bit=spec.load_in_4bit,
                    device_map=spec.device_map,
                    timeout=spec.timeout,
                )
            return self._chat[key]

    def embedding(self, model_id: str | None = None):
        key, spec = self._spec("embedding", model_id)
        with self._lock:
            if key not in self._embedding:
                if spec.provider not in {"qwen3", "hash"}:
                    raise ModelError(f"未知 embedding provider：{spec.provider}")
                self._embedding[key] = build_embedder(
                    spec.provider,
                    spec.model_path,
                    device=spec.device,
                    max_length=spec.max_length,
                    batch_size=spec.batch_size,
                    query_instruction=spec.query_instruction,
                    hash_dim=spec.hash_dim,
                )
            return self._embedding[key]

    # ------------------------------------------------------------------
    # health / lifecycle
    # ------------------------------------------------------------------
    def health(self, kind: str, model_id: str | None = None, *, deep: bool = False) -> dict[str, Any]:
        try:
            key, spec = self._spec(kind, model_id)
        except ModelError as exc:
            return {"model": model_id, "kind": kind, "ok": False, "error": str(exc)}

        issues: list[str] = []
        if kind == "chat" and spec.provider == "openai" and spec.api_key_env:
            if not self._api_key(spec):
                issues.append(f"缺少环境变量 {spec.api_key_env}")
        if spec.provider in {"local", "qwen3"}:
            path = Path(spec.model_path).expanduser()
            if not spec.model_path or "REPLACE_WITH" in spec.model_path:
                issues.append("模型路径仍是占位符")
            elif not path.exists() and "/" not in spec.model_path:
                issues.append(f"模型路径不存在：{spec.model_path}")
        if deep and not issues:
            try:
                if kind == "chat":
                    self.chat(key).chat(
                        [{"role": "user", "content": "ping"}], max_tokens=1
                    )
                else:
                    self.embedding(key).encode_query("ping")
            except Exception as exc:  # noqa: BLE001
                issues.append(f"{type(exc).__name__}: {exc}")
        return {
            "model": key,
            "kind": kind,
            "provider": spec.provider,
            "ok": not issues,
            "issues": issues,
        }

    def close(self) -> None:
        with self._lock:
            self._chat.clear()
            self._embedding.clear()

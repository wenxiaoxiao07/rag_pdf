"""Typed application configuration.

YAML is the declarative source of truth; environment variables are overlays.
Secrets are never stored in YAML: a model points at an environment variable via
``api_key_env``.

Precedence (lowest to highest):
    code defaults < config/app.yaml defaults < selected profile
    < RAG_*/SERVER_* compatibility env < ASSISTANT__* env overlays
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "app.yaml"
_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


class ConfigError(RuntimeError):
    """Invalid or incomplete application configuration."""


class _BaseModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ModelSpec(_BaseModel):
    provider: str
    model: str = ""
    model_path: str = ""
    base_url: str = ""
    api_key_env: str = ""
    device: str = "auto"
    load_in_4bit: bool = False
    device_map: str = "auto"
    max_tokens: int = 2048
    enable_thinking: bool = False
    timeout: float = 180.0
    max_length: int = 2048
    batch_size: int = 16
    query_instruction: str = ""
    hash_dim: int = 512


class ModelGroup(_BaseModel):
    default: str
    definitions: dict[str, ModelSpec]

    @field_validator("definitions")
    @classmethod
    def _non_empty(cls, value: dict[str, ModelSpec]) -> dict[str, ModelSpec]:
        if not value:
            raise ValueError("model definitions 不能为空")
        return value

    @model_validator(mode="after")
    def _default_exists(self) -> "ModelGroup":
        if self.default not in self.definitions:
            raise ValueError(f"默认模型 {self.default} 不在 definitions 中")
        return self


class ModelsConfig(_BaseModel):
    chat: ModelGroup
    embedding: ModelGroup


class PromptConfig(_BaseModel):
    dir: Path = PROJECT_ROOT / "config" / "prompts"
    defaults: dict[str, str] = Field(default_factory=lambda: {"answer": "answer@v4"})


class RetrievalConfig(_BaseModel):
    mode: str = "vector"
    candidate_k: int = 20
    rrf_k: int = 60
    bm25_weight: float = 0.05
    bm25_k1: float = 1.5
    bm25_b: float = 0.75
    rerank: bool = False
    rerank_model: str = ""
    rerank_top_n: int = 10
    rerank_batch_size: int = 8
    rerank_max_length: int = 512

    @field_validator("mode")
    @classmethod
    def _known_mode(cls, value: str) -> str:
        if value not in {"vector", "bm25", "hybrid"}:
            raise ValueError(f"未知 retrieval.mode：{value}")
        return value


class AnswerConfig(_BaseModel):
    top_k: int = 6
    max_context_chars: int = 12000
    temperature: float = 0.0
    max_tokens: int = 2048
    prompt: str = "answer@v4"


class ServerConfig(_BaseModel):
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: list[str] = Field(default_factory=lambda: ["*"])
    sse_poll_seconds: float = 0.5
    worker_poll_seconds: float = 0.5
    rate_limit_per_minute: int = 120
    start_worker: bool = True


class StorageConfig(_BaseModel):
    db_path: Path = PROJECT_ROOT / "data" / "server.sqlite3"
    index_dir: Path = PROJECT_ROOT / "data" / "index"
    paper_cache_dir: Path = PROJECT_ROOT / "data" / "paper_cache"
    workspace_root: Path = PROJECT_ROOT / "data"


class RuntimeConfig(_BaseModel):
    queue_backend: str = "sqlite"  # sqlite | memory
    lease_seconds: int = 60
    max_attempts: int = 2
    max_background_runs: int = 2


class UploadsConfig(_BaseModel):
    max_bytes: int = 50 * 1024 * 1024
    max_pages: int = 300
    allowed_extensions: list[str] = Field(default_factory=lambda: [".pdf"])
    max_uploads_per_user: int = 200
    staging_ttl_hours: int = 24


class AppConfig(_BaseModel):
    schema_version: int = 1
    profile: str = "dev"
    server: ServerConfig = Field(default_factory=ServerConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    models: ModelsConfig
    prompts: PromptConfig = Field(default_factory=PromptConfig)
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)
    answer: AnswerConfig = Field(default_factory=AnswerConfig)
    runtime: RuntimeConfig = Field(default_factory=RuntimeConfig)
    uploads: UploadsConfig = Field(default_factory=UploadsConfig)
    source_path: Path | None = None
    config_hash: str = ""

    def to_snapshot(self) -> dict[str, Any]:
        """Serializable config snapshot; contains no resolved secrets."""

        payload = self.model_dump(mode="json")
        payload.pop("source_path", None)
        return payload


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _interpolate(value: Any, env: dict[str, str]) -> Any:
    if isinstance(value, dict):
        return {key: _interpolate(item, env) for key, item in value.items()}
    if isinstance(value, list):
        return [_interpolate(item, env) for item in value]
    if not isinstance(value, str):
        return value

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        default = match.group(2)
        if name in env:
            return env[name]
        if default is not None:
            return default
        raise ConfigError(f"配置引用了未设置的环境变量：{name}")

    return _ENV_PATTERN.sub(replace, value)


def _set_nested(data: dict[str, Any], path: list[str], value: Any) -> None:
    current = data
    for key in path[:-1]:
        child = current.get(key)
        if not isinstance(child, dict):
            child = {}
            current[key] = child
        current = child
    current[path[-1]] = value


def _apply_assistant_env(data: dict[str, Any], env: dict[str, str]) -> None:
    for key, raw in env.items():
        if not key.startswith("ASSISTANT__"):
            continue
        path = [part.lower() for part in key[len("ASSISTANT__") :].split("__") if part]
        if not path:
            continue
        try:
            value = yaml.safe_load(raw)
        except yaml.YAMLError as exc:
            raise ConfigError(f"{key} 不是合法 YAML 标量：{exc}") from exc
        _set_nested(data, path, value)


def _apply_legacy_env(data: dict[str, Any], env: dict[str, str]) -> None:
    """Map existing RAG_*/SERVER_* variables onto the YAML schema."""

    chat = data.setdefault("models", {}).setdefault("chat", {})
    chat_defs = chat.setdefault("definitions", {})
    embedding = data.setdefault("models", {}).setdefault("embedding", {})
    embedding_defs = embedding.setdefault("definitions", {})
    retrieval = data.setdefault("retrieval", {})
    answer = data.setdefault("answer", {})
    server = data.setdefault("server", {})
    runtime = data.setdefault("runtime", {})

    backend = env.get("RAG_LLM_BACKEND")
    if backend:
        chat["default"] = {
            "echo": "echo",
            "local": "local-qwen",
            "openai": "api-qwen",
        }.get(backend, backend)

    if env.get("RAG_LLM_MODEL_PATH"):
        chat_defs.setdefault("local-qwen", {})["model_path"] = env["RAG_LLM_MODEL_PATH"]
    if env.get("RAG_LLM_MODEL"):
        chat_defs.setdefault("api-qwen", {})["model"] = env["RAG_LLM_MODEL"]
    if env.get("RAG_LLM_BASE_URL"):
        chat_defs.setdefault("api-qwen", {})["base_url"] = env["RAG_LLM_BASE_URL"]
    if env.get("RAG_LLM_MAX_TOKENS"):
        chat_defs.setdefault("local-qwen", {})["max_tokens"] = int(env["RAG_LLM_MAX_TOKENS"])
        chat_defs.setdefault("api-qwen", {})["max_tokens"] = int(env["RAG_LLM_MAX_TOKENS"])
    if env.get("RAG_LLM_LOAD_IN_4BIT"):
        chat_defs.setdefault("local-qwen", {})["load_in_4bit"] = (
            env["RAG_LLM_LOAD_IN_4BIT"] == "1"
        )
    if env.get("RAG_LLM_ENABLE_THINKING"):
        chat_defs.setdefault("local-qwen", {})["enable_thinking"] = (
            env["RAG_LLM_ENABLE_THINKING"] == "1"
        )
    if env.get("RAG_LLM_DEVICE_MAP"):
        chat_defs.setdefault("local-qwen", {})["device_map"] = env["RAG_LLM_DEVICE_MAP"]
    if env.get("RAG_DEVICE"):
        chat_defs.setdefault("local-qwen", {})["device"] = env["RAG_DEVICE"]
        embedding_defs.setdefault("qwen3", {})["device"] = env["RAG_DEVICE"]

    embedding_backend = env.get("RAG_EMBEDDING_BACKEND")
    if embedding_backend:
        embedding["default"] = embedding_backend
    if env.get("RAG_EMBEDDING_MODEL"):
        embedding_defs.setdefault("qwen3", {})["model_path"] = env["RAG_EMBEDDING_MODEL"]
    if env.get("RAG_QUERY_INSTRUCTION"):
        embedding_defs.setdefault("qwen3", {})["query_instruction"] = env[
            "RAG_QUERY_INSTRUCTION"
        ]
    if env.get("RAG_MAX_LENGTH"):
        embedding_defs.setdefault("qwen3", {})["max_length"] = int(env["RAG_MAX_LENGTH"])
    if env.get("RAG_BATCH_SIZE"):
        embedding_defs.setdefault("qwen3", {})["batch_size"] = int(env["RAG_BATCH_SIZE"])
    if env.get("RAG_HASH_DIM"):
        embedding_defs.setdefault("hash", {})["hash_dim"] = int(env["RAG_HASH_DIM"])

    if env.get("RAG_RETRIEVAL_MODE"):
        retrieval["mode"] = env["RAG_RETRIEVAL_MODE"]
    if env.get("RAG_RETRIEVAL_CANDIDATE_K"):
        retrieval["candidate_k"] = int(env["RAG_RETRIEVAL_CANDIDATE_K"])
    if env.get("RAG_RRF_K"):
        retrieval["rrf_k"] = int(env["RAG_RRF_K"])
    if env.get("RAG_BM25_WEIGHT"):
        retrieval["bm25_weight"] = float(env["RAG_BM25_WEIGHT"])
    if env.get("RAG_BM25_K1"):
        retrieval["bm25_k1"] = float(env["RAG_BM25_K1"])
    if env.get("RAG_BM25_B"):
        retrieval["bm25_b"] = float(env["RAG_BM25_B"])
    if env.get("RAG_RERANK"):
        retrieval["rerank"] = env["RAG_RERANK"] == "1"
    if env.get("RAG_RERANK_MODEL"):
        retrieval["rerank_model"] = env["RAG_RERANK_MODEL"]
    if env.get("RAG_RERANK_TOP_N"):
        retrieval["rerank_top_n"] = int(env["RAG_RERANK_TOP_N"])
    if env.get("RAG_RERANK_BATCH_SIZE"):
        retrieval["rerank_batch_size"] = int(env["RAG_RERANK_BATCH_SIZE"])
    if env.get("RAG_RERANK_MAX_LENGTH"):
        retrieval["rerank_max_length"] = int(env["RAG_RERANK_MAX_LENGTH"])

    if env.get("RAG_ANSWER_TOP_K"):
        answer["top_k"] = int(env["RAG_ANSWER_TOP_K"])
    if env.get("RAG_ANSWER_MAX_CONTEXT_CHARS"):
        answer["max_context_chars"] = int(env["RAG_ANSWER_MAX_CONTEXT_CHARS"])

    if env.get("SERVER_HOST"):
        server["host"] = env["SERVER_HOST"]
    if env.get("SERVER_PORT"):
        server["port"] = int(env["SERVER_PORT"])
    if env.get("SERVER_CORS_ORIGINS"):
        server["cors_origins"] = [
            item.strip() for item in env["SERVER_CORS_ORIGINS"].split(",") if item.strip()
        ]
    if env.get("SERVER_SSE_POLL_SECONDS"):
        server["sse_poll_seconds"] = float(env["SERVER_SSE_POLL_SECONDS"])
    if env.get("SERVER_WORKER_POLL_SECONDS"):
        server["worker_poll_seconds"] = float(env["SERVER_WORKER_POLL_SECONDS"])
    if env.get("SERVER_RATE_LIMIT_PER_MINUTE"):
        server["rate_limit_per_minute"] = int(env["SERVER_RATE_LIMIT_PER_MINUTE"])
    if env.get("SERVER_START_WORKER"):
        server["start_worker"] = env["SERVER_START_WORKER"] == "1"
    if env.get("SERVER_QUEUE_BACKEND"):
        runtime["queue_backend"] = env["SERVER_QUEUE_BACKEND"]
    if env.get("SERVER_LEASE_SECONDS"):
        runtime["lease_seconds"] = int(env["SERVER_LEASE_SECONDS"])
    if env.get("SERVER_MAX_ATTEMPTS"):
        runtime["max_attempts"] = int(env["SERVER_MAX_ATTEMPTS"])
    if env.get("SERVER_MAX_BACKGROUND_RUNS"):
        runtime["max_background_runs"] = int(env["SERVER_MAX_BACKGROUND_RUNS"])


def _resolve_path(value: Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path.resolve()


def _resolve_paths(data: dict[str, Any]) -> None:
    storage = data.setdefault("storage", {})
    for key in ("db_path", "index_dir", "paper_cache_dir", "workspace_root"):
        if key in storage:
            storage[key] = _resolve_path(Path(storage[key]))
    prompts = data.setdefault("prompts", {})
    if "dir" in prompts:
        prompts["dir"] = _resolve_path(Path(prompts["dir"]))


def _config_hash(data: dict[str, Any]) -> str:
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_config(
    path: str | Path | None = None,
    *,
    profile: str | None = None,
    env: dict[str, str] | None = None,
) -> AppConfig:
    """Load YAML, apply profile/env overlays, validate, and hash."""

    config_path = Path(path) if path else DEFAULT_CONFIG_PATH
    config_path = config_path.expanduser()
    if not config_path.is_file():
        raise FileNotFoundError(f"配置文件不存在：{config_path}")

    environ = dict(os.environ) if env is None else dict(env)
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ConfigError("config/app.yaml 顶层必须是 mapping")

    defaults = raw.get("defaults") or {}
    profiles = raw.get("profiles") or {}
    selected = (
        profile
        or environ.get("ASSISTANT_PROFILE")
        or defaults.get("profile")
        or "dev"
    )
    if selected not in profiles:
        raise ConfigError(f"未知配置 profile：{selected}")

    data = _deep_merge(defaults, profiles[selected])
    data.pop("profiles", None)
    data.pop("defaults", None)
    data["profile"] = selected
    data = _interpolate(data, environ)
    _apply_legacy_env(data, environ)
    _apply_assistant_env(data, environ)
    _resolve_paths(data)

    config = AppConfig.model_validate(data)
    payload = config.model_dump(mode="json")
    payload.pop("source_path", None)
    payload.pop("config_hash", None)
    return config.model_copy(
        update={
            "source_path": config_path.resolve(),
            "config_hash": _config_hash(payload),
        }
    )

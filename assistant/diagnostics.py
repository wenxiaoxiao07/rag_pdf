"""Runtime diagnostics and readiness checks.

Offline chunk-quality analysis stays in ``rag.diagnostics``. This module is
about whether the running service can serve requests: config, prompts, models,
index, storage, and disk.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from assistant.config import AppConfig, load_config
from assistant.models import ModelRegistry
from assistant.prompts import PromptError, PromptRegistry


@dataclass(frozen=True, slots=True)
class Diagnostic:
    id: str
    severity: str  # ok | info | warn | error | fatal
    component: str
    title: str
    message: str
    remediation: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "severity": self.severity,
            "component": self.component,
            "title": self.title,
            "message": self.message,
            "remediation": self.remediation,
            "evidence": self.evidence,
        }


class DiagnosticService:
    def __init__(
        self,
        config: AppConfig,
        *,
        models: ModelRegistry | None = None,
        prompts: PromptRegistry | None = None,
        index_dir: str | Path | None = None,
        db_health: Callable[[], dict[str, Any]] | None = None,
        min_free_bytes: int = 512 * 1024 * 1024,
    ) -> None:
        self.config = config
        self.models = models
        self.prompts = prompts
        self.index_dir = Path(index_dir or config.storage.index_dir).expanduser()
        self.db_health = db_health
        self.min_free_bytes = min_free_bytes

    def report(self) -> list[Diagnostic]:
        items: list[Diagnostic] = []
        items.extend(self._config_checks())
        items.extend(self._prompt_checks())
        items.extend(self._model_checks())
        items.extend(self._index_checks())
        items.extend(self._db_checks())
        items.extend(self._disk_checks())
        return items

    def ready(self) -> bool:
        return not any(item.severity in {"error", "fatal"} for item in self.report())

    def summary(self) -> dict[str, Any]:
        items = self.report()
        counts: dict[str, int] = {}
        for item in items:
            counts[item.severity] = counts.get(item.severity, 0) + 1
        return {
            "ready": not any(item.severity in {"error", "fatal"} for item in items),
            "counts": counts,
            "items": [item.to_dict() for item in items],
        }

    # ------------------------------------------------------------------
    # checks
    # ------------------------------------------------------------------
    def _config_checks(self) -> list[Diagnostic]:
        return [
            Diagnostic(
                id="config.loaded",
                severity="ok",
                component="config",
                title="配置已加载",
                message=f"profile={self.config.profile}",
                evidence={
                    "profile": self.config.profile,
                    "config_hash": self.config.config_hash,
                },
            )
        ]

    def _prompt_checks(self) -> list[Diagnostic]:
        if self.prompts is None:
            return [
                Diagnostic(
                    id="prompt.registry_missing",
                    severity="warn",
                    component="prompt",
                    title="提示词 registry 未注入",
                    message="当前只能使用硬编码提示词",
                )
            ]
        items: list[Diagnostic] = []
        try:
            self.prompts.get(self.config.answer.prompt)
            for ref in self.prompts.refs():
                self.prompts.get(ref)
            items.append(
                Diagnostic(
                    id="prompt.ok",
                    severity="ok",
                    component="prompt",
                    title="提示词已加载",
                    message=f"{len(self.prompts.refs())} 个提示词可用",
                    evidence={"refs": self.prompts.refs()},
                )
            )
        except PromptError as exc:
            items.append(
                Diagnostic(
                    id="prompt.invalid",
                    severity="error",
                    component="prompt",
                    title="提示词不可用",
                    message=str(exc),
                    remediation="检查 config/prompts/*.yaml 的 id/version 和变量",
                )
            )
        return items

    def _model_checks(self) -> list[Diagnostic]:
        if self.models is None:
            return [
                Diagnostic(
                    id="model.registry_missing",
                    severity="warn",
                    component="model",
                    title="模型 registry 未注入",
                    message="无法检查模型配置",
                )
            ]
        items: list[Diagnostic] = []
        for kind in ("chat", "embedding"):
            try:
                health = self.models.health(kind)
            except Exception as exc:  # noqa: BLE001
                items.append(
                    Diagnostic(
                        id=f"model.{kind}.exception",
                        severity="error",
                        component="model",
                        title=f"{kind} 模型检查失败",
                        message=f"{type(exc).__name__}: {exc}",
                    )
                )
                continue
            severity = "ok" if health.get("ok") else "error"
            items.append(
                Diagnostic(
                    id=f"model.{kind}",
                    severity=severity,
                    component="model",
                    title=f"{kind} 模型配置",
                    message=(
                        f"{health.get('model')} ({health.get('provider')})"
                        if health.get("ok")
                        else "; ".join(health.get("issues") or ["不可用"])
                    ),
                    remediation="检查 config/app.yaml 的 models 和对应环境变量",
                    evidence=health,
                )
            )
        return items

    def _index_checks(self) -> list[Diagnostic]:
        from rag.index_store import load_index

        try:
            manifest, embeddings, records = load_index(self.index_dir)
            if int(manifest.get("chunk_count", len(records))) != len(records):
                raise ValueError(
                    f"manifest chunk_count={manifest.get('chunk_count')}，实际={len(records)}"
                )
            if int(manifest.get("dim", embeddings.shape[1])) != int(embeddings.shape[1]):
                raise ValueError(
                    f"manifest dim={manifest.get('dim')}，实际={embeddings.shape[1]}"
                )
            return [
                Diagnostic(
                    id="index.ok",
                    severity="ok",
                    component="index",
                    title="索引可用",
                    message=f"{len(records)} chunks, dim={embeddings.shape[1]}",
                    evidence={
                        "index_dir": str(self.index_dir),
                        "chunk_count": len(records),
                        "dim": int(embeddings.shape[1]),
                    },
                )
            ]
        except Exception as exc:  # noqa: BLE001
            return [
                Diagnostic(
                    id="index.unavailable",
                    severity="error",
                    component="index",
                    title="索引不可用",
                    message=f"{type(exc).__name__}: {exc}",
                    remediation="运行 python -m rag.build_index，或检查 config storage.index_dir",
                    evidence={"index_dir": str(self.index_dir)},
                )
            ]

    def _db_checks(self) -> list[Diagnostic]:
        if self.db_health is None:
            return [
                Diagnostic(
                    id="storage.not_checked",
                    severity="info",
                    component="storage",
                    title="未检查 SQLite",
                    message="当前进程没有注入数据库健康检查",
                )
            ]
        try:
            health = self.db_health()
            ok = bool(health.get("ok"))
            return [
                Diagnostic(
                    id="storage.sqlite",
                    severity="ok" if ok else "error",
                    component="storage",
                    title="SQLite 状态",
                    message="可写" if ok else str(health.get("error") or "不可用"),
                    remediation="检查 data/server.sqlite3 权限和磁盘空间",
                    evidence=health,
                )
            ]
        except Exception as exc:  # noqa: BLE001
            return [
                Diagnostic(
                    id="storage.sqlite",
                    severity="error",
                    component="storage",
                    title="SQLite 检查失败",
                    message=f"{type(exc).__name__}: {exc}",
                    remediation="检查 data/server.sqlite3 权限和磁盘空间",
                )
            ]

    def _disk_checks(self) -> list[Diagnostic]:
        try:
            usage = shutil.disk_usage(self.config.storage.workspace_root)
            free = int(usage.free)
            severity = "ok" if free >= self.min_free_bytes else "warn"
            return [
                Diagnostic(
                    id="disk.free",
                    severity=severity,
                    component="disk",
                    title="磁盘空间",
                    message=f"剩余 {free / (1024**3):.1f} GiB",
                    remediation="清理 .tmp、旧索引或上传暂存目录",
                    evidence={"free_bytes": free, "total_bytes": int(usage.total)},
                )
            ]
        except Exception as exc:  # noqa: BLE001
            return [
                Diagnostic(
                    id="disk.free",
                    severity="warn",
                    component="disk",
                    title="磁盘空间检查失败",
                    message=f"{type(exc).__name__}: {exc}",
                )
            ]


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="RAG 助手运行时诊断")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--profile", default=None)
    args = parser.parse_args()

    config = load_config(profile=args.profile)
    models = ModelRegistry(config)
    prompts = PromptRegistry(config.prompts.dir)
    service = DiagnosticService(config, models=models, prompts=prompts)
    summary = service.summary()
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return
    for item in summary["items"]:
        print(f"[{item['severity']}] {item['id']}: {item['message']}")
    raise SystemExit(0 if summary["ready"] else 1)


if __name__ == "__main__":
    main()

"""Versioned YAML prompt registry.

Prompts are data, not code. Every prompt has an immutable ``id@version`` and
records its hash so runs can be reproduced after prompt edits.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from jinja2 import StrictUndefined
from jinja2.sandbox import SandboxedEnvironment


class PromptError(RuntimeError):
    """Invalid prompt file or unknown prompt reference."""


@dataclass(frozen=True, slots=True)
class PromptSpec:
    id: str
    version: str
    system: str
    user: str
    variables: tuple[str, ...]
    path: Path
    sha256: str

    def render_messages(self, **variables: Any) -> list[dict[str, str]]:
        environment = SandboxedEnvironment(undefined=StrictUndefined, autoescape=False)
        system = environment.from_string(self.system).render(**variables).strip("\n")
        user = environment.from_string(self.user).render(**variables).strip("\n")
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"


class PromptRegistry:
    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory).expanduser().resolve()
        self._prompts: dict[str, PromptSpec] = {}
        if not self.directory.is_dir():
            raise PromptError(f"提示词目录不存在：{self.directory}")
        paths = sorted(
            [*self.directory.glob("*.yaml"), *self.directory.glob("*.yml")]
        )
        for path in paths:
            spec = self._load_file(path)
            for key in (spec.ref, f"{spec.id}@{spec.version.lstrip('v')}"):
                existing = self._prompts.get(key)
                if existing is not None and existing.sha256 != spec.sha256:
                    raise PromptError(f"提示词重复且内容不同：{key}")
                self._prompts[key] = spec

    @staticmethod
    def _load_file(path: Path) -> PromptSpec:
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise PromptError(f"提示词 YAML 解析失败：{path}：{exc}") from exc
        if not isinstance(data, dict):
            raise PromptError(f"提示词文件必须是 mapping：{path}")

        prompt_id = str(data.get("id") or "").strip()
        version = str(data.get("version") or "").strip()
        system = data.get("system")
        user = data.get("user")
        if not prompt_id or not version:
            raise PromptError(f"提示词缺少 id/version：{path}")
        if not isinstance(system, str) or not system.strip():
            raise PromptError(f"提示词缺少 system：{path}")
        if not isinstance(user, str) or not user.strip():
            raise PromptError(f"提示词缺少 user：{path}")
        variables = data.get("variables") or []
        if not isinstance(variables, list) or not all(isinstance(item, str) for item in variables):
            raise PromptError(f"提示词 variables 必须是字符串列表：{path}")

        system = system.strip("\n")
        user = user.strip("\n")
        canonical = json.dumps(
            {"id": prompt_id, "version": version, "system": system, "user": user},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return PromptSpec(
            id=prompt_id,
            version=version,
            system=system,
            user=user,
            variables=tuple(variables),
            path=path.resolve(),
            sha256=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        )

    def get(self, ref: str) -> PromptSpec:
        key = str(ref or "").strip()
        spec = self._prompts.get(key)
        if spec is None and "@" in key:
            prompt_id, version = key.split("@", 1)
            candidates = [f"{prompt_id}@v{version}", f"{prompt_id}@{version.lstrip('v')}"]
            spec = next((self._prompts[item] for item in candidates if item in self._prompts), None)
        if spec is None:
            raise PromptError(f"未知提示词：{ref}")
        return spec

    def refs(self) -> list[str]:
        return sorted({spec.ref for spec in self._prompts.values()})

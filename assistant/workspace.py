"""Workspace paths and index snapshot activation."""

from __future__ import annotations

import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path


def current_snapshot_id(index_dir: str | Path) -> str | None:
    path = Path(index_dir)
    if path.is_symlink():
        target = Path(os.readlink(path))
        return target.name
    return None


def ensure_snapshot_layout(index_dir: str | Path, versions_dir: str | Path) -> None:
    """Move the legacy real data/index directory under index_versions."""

    index_path = Path(index_dir)
    versions_path = Path(versions_dir)
    versions_path.mkdir(parents=True, exist_ok=True)
    if index_path.is_symlink():
        return
    if not index_path.exists():
        return
    if not index_path.is_dir():
        raise RuntimeError(f"index 路径不是目录：{index_path}")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    target = versions_path / f"bootstrap-{stamp}-{uuid.uuid4().hex[:6]}"
    shutil.move(str(index_path), str(target))
    _replace_symlink(target, index_path)


def activate_snapshot(
    index_dir: str | Path,
    versions_dir: str | Path,
    snapshot_id: str,
) -> Path:
    index_path = Path(index_dir)
    target = Path(versions_dir) / snapshot_id
    if not target.is_dir():
        raise FileNotFoundError(target)
    _replace_symlink(target, index_path)
    return target


def _replace_symlink(target: Path, link: Path) -> None:
    temporary = link.with_name(f"{link.name}.tmp-{uuid.uuid4().hex[:8]}")
    os.symlink(target, temporary, target_is_directory=True)
    os.replace(temporary, link)

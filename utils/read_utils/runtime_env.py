"""把运行时缓存和临时文件固定在项目目录内。

`deploy/run.sh` / `setup_user.sh` 已经显式导出这些变量；这个模块是兜底：
直接执行 `python -m utils.read_utils` 或 `eval/*.py` 时，也不会把模型、torch
缓存或临时文件写到 `~/.cache`、`/tmp` 等共享位置。

默认**强制**把上述变量指向项目目录，保证运行时不会把模型、torch 缓存或临时
文件写到 `~/.cache`、`/tmp` 等共享位置。确实需要沿用外部缓存时，设置
``RAG_KEEP_EXTERNAL_CACHES=1``，此时改为 `setdefault`（用户显式设置为准）。
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

# 变量名 -> 项目内相对目录
_LOCAL_DIRS = {
    "TMPDIR": ".tmp",
    "HF_HOME": ".hf",
    "HF_HUB_CACHE": ".hf/hub",
    "HF_DATASETS_CACHE": ".hf/datasets",
    "TORCH_HOME": ".cache/torch",
    "XDG_CACHE_HOME": ".cache",
    "CUDA_CACHE_PATH": ".cache/cuda",
    "PIP_CACHE_DIR": ".pipcache",
    "UV_CACHE_DIR": ".uvcache",
}


def ensure_local_caches() -> None:
    """创建项目内缓存目录，并把运行时环境变量指过去。"""

    keep_external = os.environ.get("RAG_KEEP_EXTERNAL_CACHES") == "1"
    for variable, relative in _LOCAL_DIRS.items():
        path = PROJECT_ROOT / relative
        # 默认强制指向项目内；显式 require 外部缓存时才退回 setdefault。
        if keep_external:
            os.environ.setdefault(variable, str(path))
        else:
            os.environ[variable] = str(path)
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    # tempfile 可能在别的库导入时已经解析过 /tmp；默认也接管。
    tmp_dir = os.environ.get("TMPDIR")
    if tmp_dir and (not keep_external or tempfile.tempdir is None):
        tempfile.tempdir = tmp_dir


__all__ = ["PROJECT_ROOT", "ensure_local_caches"]

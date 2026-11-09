#!/usr/bin/env bash
# 云端节点环境安装。用法：
#   bash deploy/setup.sh
# 可选环境变量：
#   PYTHON_BIN   指定解释器，默认 python3（要求 3.10 ~ 3.12）
#   TORCH_INDEX  CUDA 版 torch 的索引，默认 cu126；按节点驱动改成 cu124 / cu121
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

# 所有缓存/临时目录钉在项目内，不写 ~/.cache 或共享 /tmp
export TMPDIR="$PROJECT_DIR/.tmp"
export PIP_CACHE_DIR="$PROJECT_DIR/.pipcache"
export UV_CACHE_DIR="$PROJECT_DIR/.uvcache"
export HF_HOME="$PROJECT_DIR/.hf"
export HF_HUB_CACHE="$PROJECT_DIR/.hf/hub"
export XDG_CACHE_HOME="$PROJECT_DIR/.cache"
mkdir -p "$TMPDIR" "$PIP_CACHE_DIR" "$UV_CACHE_DIR" "$HF_HUB_CACHE" "$XDG_CACHE_HOME"

PYTHON_BIN="${PYTHON_BIN:-python3}"
VENV_DIR="${VENV_DIR:-.venv}"
TORCH_INDEX="${TORCH_INDEX:-https://download.pytorch.org/whl/cu126}"

echo "== 1/5 创建虚拟环境 ($($PYTHON_BIN --version 2>&1)) =="
"$PYTHON_BIN" -m venv "$VENV_DIR"
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

echo "== 2/5 安装 uv =="
# 注意：pip 在 docling 的依赖树上会长时间回溯（本地实测 15 分钟无网络活动、纯 CPU 空转），
# 所以这里用 uv 做解析，安装时间从「不可用」降到约 3 分钟。
python -m pip install -U pip uv -q

echo "== 3/5 安装锁定依赖（105 个包，会先带入 CPU 版 torch）=="
uv pip install -r deploy/requirements-lock.txt

echo "== 4/5 替换为 CUDA 版 torch（索引 $TORCH_INDEX）=="
uv pip install --reinstall torch torchvision --index-url "$TORCH_INDEX"

echo "== 5/5 校验 =="
python - <<'PY'
import docling, pypdf, torch

print(f"docling      {docling.__version__}")
print(f"pypdf        {pypdf.__version__}")
print(f"torch        {torch.__version__}")
print(f"CUDA 可用    {torch.cuda.is_available()}")
if torch.cuda.is_available():
    print(f"GPU          {torch.cuda.get_device_name(0)}")
    print(f"显存         {torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB")
PY

echo
echo "完成。下一步："
echo "  mkdir -p data && 把 PDF 放进 data/"
echo "  bash deploy/run.sh --limit 1        # 先跑 1 篇冒烟"
echo "  bash deploy/run.sh                  # 跑全部"

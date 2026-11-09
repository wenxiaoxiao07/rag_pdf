#!/usr/bin/env bash
# 共用服务器上的「用户级」安装：不使用 sudo，不写 /usr、/opt、/etc，
# 所有 venv、缓存、模型、临时文件都在项目目录内。
#
# 用法：
#   bash deploy/setup_user.sh              # 默认 CPU 版 torch（体积小、装得快，先看转换质量）
#   WITH_CUDA=1 bash deploy/setup_user.sh  # 装 CUDA 版 torch（要快，但下载约 2.5 GB）
#   USE_LOCK=1 bash deploy/setup_user.sh   # 用 requirements-lock.txt 精确复现
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

# ---- 把所有缓存/临时目录钉在项目内（关键：不污染 /tmp 和 ~/.cache）----
export TMPDIR="$PROJECT_DIR/.tmp"
export PIP_CACHE_DIR="$PROJECT_DIR/.pipcache"
export UV_CACHE_DIR="$PROJECT_DIR/.uvcache"
export UV_PYTHON_INSTALL_DIR="$PROJECT_DIR/.python"
export HF_HOME="$PROJECT_DIR/.hf"
export HF_HUB_CACHE="$PROJECT_DIR/.hf/hub"
export XDG_CACHE_HOME="$PROJECT_DIR/.cache"
mkdir -p "$TMPDIR" "$PIP_CACHE_DIR" "$UV_CACHE_DIR" "$UV_PYTHON_INSTALL_DIR" "$HF_HUB_CACHE" "$XDG_CACHE_HOME"

echo "项目目录：$PROJECT_DIR"
echo "用户：$(whoami)  主机：$(hostname)"
echo

# ---- 1. 找一个 >=3.10 的 Python；没有就让 uv 自己装一个到项目内 ----
PY=""
for cand in python3.12 python3.11 python3.10 python3; do
  if command -v "$cand" >/dev/null 2>&1; then
    if "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>/dev/null; then
      PY="$cand"
      break
    fi
  fi
done

if [ -z "$PY" ]; then
  echo "== 系统没有 >=3.10 的 Python，改用 uv 托管的 Python（装在项目内 .python/）=="
  UV_BIN=""
  if command -v uv >/dev/null 2>&1; then
    UV_BIN="uv"
  else
    # 装到 ~/.local/bin（用户目录），不用 sudo
    curl -LsSf https://astral.sh/uv/install.sh | sh
    UV_BIN="$HOME/.local/bin/uv"
  fi
  "$UV_BIN" python install 3.12
  "$UV_BIN" venv --python 3.12 .venv
else
  echo "== 使用 $PY（$($PY --version 2>&1)）创建虚拟环境 =="
  "$PY" -m venv .venv
  UV_BIN=""
fi

# shellcheck disable=SC1091
source .venv/bin/activate

# ---- 2. 装 uv（只用它做依赖解析，pip 在 docling 上会长时间回溯）----
# 注意：uv 创建的 venv 不带 pip，所以只有在「用系统 python 建 venv」这条路径上
# 才用 pip 引导 uv；另一条路径直接复用刚装好的 uv 二进制。
if [ -z "${UV_BIN:-}" ]; then
  python -m pip install -U pip -q
  python -m pip install -U uv -q
  UV_BIN="$(command -v uv)"
fi

# ---- 3. 装依赖 ----
if [ "${USE_LOCK:-0}" = "1" ] && [ -f deploy/requirements-lock.txt ]; then
  echo "== 用锁定版本安装（105 个包）=="
  "$UV_BIN" pip install -r deploy/requirements-lock.txt
else
  echo "== 安装 docling + pypdf + fonttools（uv 按本机平台解析）=="
  "$UV_BIN" pip install "docling==2.147.0" pypdf fonttools
fi

# ---- 4. 需要 GPU 再替换 torch ----
if [ "${WITH_CUDA:-0}" = "1" ]; then
  TORCH_INDEX="${TORCH_INDEX:-https://download.pytorch.org/whl/cu121}"
  echo "== 安装 CUDA 版 torch（$TORCH_INDEX）=="
  "$UV_BIN" pip install --reinstall torch torchvision --index-url "$TORCH_INDEX"
fi

# ---- 5. 校验 ----
echo
python - <<'PY'
import docling, pypdf, torch
print(f"docling   {docling.__version__}")
print(f"pypdf     {pypdf.__version__}")
print(f"torch     {torch.__version__}")
print(f"CUDA 可用 {torch.cuda.is_available()}")
if torch.cuda.is_available():
    print(f"GPU       {torch.cuda.get_device_name(0)}")
PY

# ---- 6. 清掉安装缓存，省配额 ----
"$UV_BIN" cache clean >/dev/null 2>&1 || true
rm -rf "$PROJECT_DIR/.uvcache"/* 2>/dev/null || true

echo
echo "== 各目录占用（都应在你的项目目录内）=="
du -sh .venv .hf .tmp .python 2>/dev/null || true
echo
echo "完成。下一步：bash deploy/run.sh --limit 1"

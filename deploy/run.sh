#!/usr/bin/env bash
# 跑批量解析。所有缓存/临时目录都在项目内，不碰 /tmp、不写别人的目录。
#
#   bash deploy/run.sh                 # data/ 下全部 PDF
#   bash deploy/run.sh --limit 1       # 先跑 1 篇看效果
#   bash deploy/run.sh --prefer pypdf  # 强制 pypdf 对照（不需要模型，秒级）
#   bash deploy/run.sh --data-dir /other/path
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

if [ ! -d .venv ]; then
  echo "找不到 .venv，请先执行 bash deploy/setup_user.sh" >&2
  exit 1
fi
# shellcheck disable=SC1091
source .venv/bin/activate

# 所有写入都落在项目目录
export TMPDIR="$PROJECT_DIR/.tmp"
export PIP_CACHE_DIR="$PROJECT_DIR/.pipcache"
export UV_CACHE_DIR="$PROJECT_DIR/.uvcache"
export HF_HOME="$PROJECT_DIR/.hf"
export HF_HUB_CACHE="$PROJECT_DIR/.hf/hub"
export XDG_CACHE_HOME="$PROJECT_DIR/.cache"
export PYTHONDONTWRITEBYTECODE=1
mkdir -p "$TMPDIR" "$HF_HUB_CACHE" "$XDG_CACHE_HOME" data/paper_cache

# 共用机器上的基本礼貌：限制线程数，避免把机器 CPU 占满
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"
export MKL_NUM_THREADS="${MKL_NUM_THREADS:-4}"
export TOKENIZERS_PARALLELISM=false

# 默认交给 Docling 自动选设备（有 GPU 时比 CPU 快几十倍）。
# 共用机器请显式指定 CUDA_VISIBLE_DEVICES=<空闲卡>；要强制 CPU 设 DOCLING_DEVICE=cpu。
export DOCLING_DEVICE="${DOCLING_DEVICE:-auto}"
if [ -z "${CUDA_VISIBLE_DEVICES:-}" ] && [ "$DOCLING_DEVICE" = "auto" ]; then
  echo "提示：未指定 CUDA_VISIBLE_DEVICES，Docling 将自动选择设备（可能占用默认 GPU）。"
fi
export DOCLING_OCR="${DOCLING_OCR:-1}"
export DOCLING_TABLE="${DOCLING_TABLE:-1}"

# 国内网络下载模型慢时打开镜像
# export HF_ENDPOINT=https://hf-mirror.com

echo "项目=$PROJECT_DIR  设备=$DOCLING_DEVICE  OCR=$DOCLING_OCR  表格=$DOCLING_TABLE"
python eval/run_eval.py --prefer auto "$@"

echo
echo "看单篇每一阶段的结果：python -m utils.read_utils --dir data --limit 1"
echo "打包回传：python eval/collect_results.py"

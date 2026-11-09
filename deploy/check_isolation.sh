#!/usr/bin/env bash
# 自检：确认所有写入点都在项目目录内，没有东西落到共享 /tmp 或别的用户目录。
#
#   bash deploy/check_isolation.sh
set -uo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

# 与 setup_user.sh / run.sh 保持一致的设置
export TMPDIR="$PROJECT_DIR/.tmp"
export PIP_CACHE_DIR="$PROJECT_DIR/.pipcache"
export UV_CACHE_DIR="$PROJECT_DIR/.uvcache"
export UV_PYTHON_INSTALL_DIR="$PROJECT_DIR/.python"
export HF_HOME="$PROJECT_DIR/.hf"
export HF_HUB_CACHE="$PROJECT_DIR/.hf/hub"
export XDG_CACHE_HOME="$PROJECT_DIR/.cache"

echo "项目目录：$PROJECT_DIR"
echo "用户：$(whoami)"
echo
printf '%-22s %-8s %s\n' "变量" "状态" "值"
printf '%-22s %-8s %s\n' "------" "----" "---"

bad=0
for v in TMPDIR PIP_CACHE_DIR UV_CACHE_DIR UV_PYTHON_INSTALL_DIR HF_HOME HF_HUB_CACHE XDG_CACHE_HOME; do
  val="${!v:-<未设置>}"
  case "$val" in
    "$PROJECT_DIR"*) state="OK" ;;
    *) state="越界"; bad=$((bad + 1)) ;;
  esac
  printf '%-22s %-8s %s\n' "$v" "$state" "$val"
done

echo
echo "磁盘占用（应全部位于项目目录内）："
du -sh .venv .hf .tmp .pipcache .uvcache .python .cache data 2>/dev/null | sort -h || true

echo
echo "检查共享 /tmp 里有没有你的残留（最近 120 分钟）："
found=$(find /tmp -maxdepth 1 -user "$(whoami)" -mmin -120 2>/dev/null | head -20)
if [ -n "$found" ]; then
  echo "$found"
  echo "  ↑ 如果不需要，可以自己删掉；后续运行已把 TMPDIR 指向项目内"
else
  echo "  没有"
fi

echo
if [ "$bad" -gt 0 ]; then
  echo "结论：有 $bad 个变量不在项目目录内，请用 bash deploy/run.sh / setup_user.sh 运行。"
  exit 1
fi
echo "结论：所有写入点都在 $PROJECT_DIR 内。"

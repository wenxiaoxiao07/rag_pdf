"""论文阅读链路：PDF 解析 → Markdown → 分块 → 结构化提取 → 事实核查。"""

from .runtime_env import ensure_local_caches

# 兜底：直接跑 CLI / eval 脚本时，模型与临时文件也留在项目目录内。
ensure_local_caches()


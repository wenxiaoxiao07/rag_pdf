"""RAG 索引配置。

正式模型路径在 EMBEDDING_MODEL；也可以用环境变量覆盖：

    export RAG_EMBEDDING_MODEL=/abs/path/to/Qwen3-Embedding-0.6B

注意：rag/embedder.py 里的 PLACEHOLDER 只是判断哨兵，不要改成真实路径。
"""

from __future__ import annotations

import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
PAPER_CACHE_DIR = DATA_DIR / "paper_cache"
INDEX_DIR = DATA_DIR / "index"

# 本地 Qwen3-Embedding-0.6B 路径；也可用 RAG_EMBEDDING_MODEL 环境变量覆盖。
EMBEDDING_MODEL = os.environ.get(
    "RAG_EMBEDDING_MODEL",
    "/home/user/data/2025/wen/Pre_Models/Qwen3-Embedding-0.6B",
)

# qwen3：真实 embedding；hash：不加载模型的确定性哈希向量，仅用于流程自测。
EMBEDDING_BACKEND = os.environ.get("RAG_EMBEDDING_BACKEND", "qwen3")

# Qwen3-Embedding 的官方 query 前缀；只在 query 侧加，document 侧不加。
QUERY_INSTRUCTION = os.environ.get(
    "RAG_QUERY_INSTRUCTION",
    "Given a web search query, retrieve relevant passages that answer the query",
)

MAX_LENGTH = int(os.environ.get("RAG_MAX_LENGTH", "2048"))
BATCH_SIZE = int(os.environ.get("RAG_BATCH_SIZE", "16"))
DEVICE = os.environ.get("RAG_DEVICE", "auto")
HASH_DIM = int(os.environ.get("RAG_HASH_DIM", "512"))

# ---- 检索 ----
# vector：只看 embedding；bm25：只看关键词；hybrid：两路召回 + RRF。
RETRIEVAL_MODE = os.environ.get("RAG_RETRIEVAL_MODE", "vector")
# v9/v10 60 条评测上，candidate_k=20 / bm25_weight=0.05 作为保守混合配置；
# 默认仍保持 vector，避免未验证行为变化。
RETRIEVAL_CANDIDATE_K = int(os.environ.get("RAG_RETRIEVAL_CANDIDATE_K", "20"))
RRF_K = int(os.environ.get("RAG_RRF_K", "60"))
BM25_WEIGHT = float(os.environ.get("RAG_BM25_WEIGHT", "0.05"))
BM25_K1 = float(os.environ.get("RAG_BM25_K1", "1.5"))
BM25_B = float(os.environ.get("RAG_BM25_B", "0.75"))

# 重排：只对召回后的 top-N 做 cross-encoder，默认关闭。
RERANK = os.environ.get("RAG_RERANK", "0") == "1"
RERANK_MODEL = os.environ.get(
    "RAG_RERANK_MODEL",
    "/home/user/data/2025/wen/Pre_Models/bge-reranker-base",
)
# v9 60 条评测上，rerank top-10 的 MRR 最好（0.771），top-20 反而下降。
RERANK_TOP_N = int(os.environ.get("RAG_RERANK_TOP_N", "10"))
RERANK_BATCH_SIZE = int(os.environ.get("RAG_RERANK_BATCH_SIZE", "8"))
RERANK_MAX_LENGTH = int(os.environ.get("RAG_RERANK_MAX_LENGTH", "512"))
RERANK_DEVICE = os.environ.get("RAG_RERANK_DEVICE", DEVICE)

# ---- 答案生成 ----
# echo：不接模型，先验证检索/上下文/引用流程；openai：OpenAI 兼容接口；
# local：本地 transformers 生成模型。
LLM_BACKEND = os.environ.get("RAG_LLM_BACKEND", "echo")
LLM_BASE_URL = os.environ.get("RAG_LLM_BASE_URL", "http://127.0.0.1:8000/v1")
LLM_API_KEY = os.environ.get("RAG_LLM_API_KEY", "")
LLM_MODEL = os.environ.get("RAG_LLM_MODEL", "REPLACE_WITH_LLM_MODEL")
LLM_MODEL_PATH = os.environ.get("RAG_LLM_MODEL_PATH", "REPLACE_WITH_LOCAL_LLM_PATH")
LLM_TEMPERATURE = float(os.environ.get("RAG_LLM_TEMPERATURE", "0"))
LLM_MAX_TOKENS = int(os.environ.get("RAG_LLM_MAX_TOKENS", "2048"))
LLM_ENABLE_THINKING = os.environ.get("RAG_LLM_ENABLE_THINKING", "0") == "1"
# 8B bf16 在 16GB 卡上会 OOM；开启 4-bit 后权重约 5GB。
LLM_LOAD_IN_4BIT = os.environ.get("RAG_LLM_LOAD_IN_4BIT", "0") == "1"
LLM_DEVICE_MAP = os.environ.get("RAG_LLM_DEVICE_MAP", "auto")
ANSWER_TOP_K = int(os.environ.get("RAG_ANSWER_TOP_K", "6"))
ANSWER_MAX_CONTEXT_CHARS = int(os.environ.get("RAG_ANSWER_MAX_CONTEXT_CHARS", "12000"))

"""RAG 索引与检索：embedding + numpy 余弦检索。

当前实现面向 10 篇 / 547 个 chunk 的规模，索引是 `data/index/` 下的
`embeddings.npy + chunks.jsonl + manifest.json`。后续可无缝换 FAISS/Chroma。
"""

from utils.read_utils.runtime_env import ensure_local_caches

# 保证 transformers/模型下载不会写到 ~/.cache 或共享 /tmp。
ensure_local_caches()

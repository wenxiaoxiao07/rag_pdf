"""Embedding backends.

- Qwen3Embedder：本地 Qwen3-Embedding-0.6B，transformers 直接加载，last-token
  pooling + L2 normalize；query 侧加 Instruct 前缀，document 侧不加。
- HashEmbedder：确定性字符 n-gram 哈希，仅用于不加载模型时验证索引/查询流程，
  检索质量没有意义。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np


# 哨兵值：不要改成真实模型路径。真实路径只填 rag/config.py 或 RAG_EMBEDDING_MODEL。
PLACEHOLDER = "REPLACE_WITH_QWEN3_EMBEDDING_PATH"


def _resolve_device(device: str) -> str:
    import torch

    if device == "auto":
        return "cuda" if torch.cuda.is_available() else "cpu"
    return device


class Qwen3Embedder:
    backend = "qwen3"

    def __init__(
        self,
        model_path: str,
        *,
        device: str = "auto",
        max_length: int = 2048,
        batch_size: int = 16,
        query_instruction: str = "",
    ) -> None:
        import torch
        from transformers import AutoModel, AutoTokenizer

        if not model_path or "REPLACE_WITH" in model_path:
            raise ValueError(
                "EMBEDDING_MODEL 还是占位符。请设置 RAG_EMBEDDING_MODEL，"
                "或编辑 rag/config.py；没有模型时可先用 --backend hash 验证流程。"
            )

        local_only = Path(model_path).exists()
        if not local_only and "/" not in model_path:
            raise FileNotFoundError(f"模型路径不存在，且不像 Hugging Face 仓库名：{model_path}")

        self.device = _resolve_device(device)
        self.max_length = max_length
        self.batch_size = batch_size
        self.query_instruction = query_instruction
        self.model_path = model_path

        dtype = torch.float32
        if self.device.startswith("cuda"):
            dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16

        self.tokenizer = AutoTokenizer.from_pretrained(
            model_path,
            padding_side="left",
            local_files_only=local_only,
            trust_remote_code=False,
        )
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token

        self.model = (
            AutoModel.from_pretrained(
                model_path,
                dtype=dtype,
                local_files_only=local_only,
                trust_remote_code=False,
            )
            .to(self.device)
            .eval()
        )
        self.dim = int(self.model.config.hidden_size)

    def _format(self, texts: list[str], is_query: bool) -> list[str]:
        if not is_query:
            return texts
        prefix = f"Instruct: {self.query_instruction}\nQuery:"
        return [f"{prefix}{text}" for text in texts]

    @staticmethod
    def _last_token_pool(last_hidden, attention_mask):
        """Qwen3-Embedding 的 last-token pooling，兼容左/右 padding。"""

        import torch

        left_padding = bool((attention_mask[:, -1].sum() == attention_mask.shape[0]).item())
        if left_padding:
            return last_hidden[:, -1]
        lengths = attention_mask.sum(dim=1) - 1
        return last_hidden[
            torch.arange(last_hidden.size(0), device=last_hidden.device),
            lengths,
        ]

    def encode(self, texts: list[str], *, is_query: bool = False) -> np.ndarray:
        import torch
        import torch.nn.functional as F

        texts = [str(text) for text in texts]
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)

        formatted = self._format(texts, is_query)
        vectors: list[np.ndarray] = []
        with torch.inference_mode():
            for start in range(0, len(formatted), self.batch_size):
                batch_texts = formatted[start : start + self.batch_size]
                batch = self.tokenizer(
                    batch_texts,
                    padding=True,
                    truncation=True,
                    max_length=self.max_length,
                    return_tensors="pt",
                )
                batch = {key: value.to(self.device) for key, value in batch.items()}
                outputs = self.model(**batch)
                pooled = self._last_token_pool(outputs.last_hidden_state, batch["attention_mask"])
                pooled = F.normalize(pooled.float(), p=2, dim=1)
                vectors.append(pooled.cpu().numpy())
        return np.concatenate(vectors, axis=0).astype(np.float32)

    def encode_query(self, text: str) -> np.ndarray:
        return self.encode([text], is_query=True)[0]

    def encode_documents(self, texts: list[str]) -> np.ndarray:
        return self.encode(texts, is_query=False)


class HashEmbedder:
    """仅用于 smoke test：字符 1/2-gram 哈希到固定维度，确定性、无模型。"""

    backend = "hash"

    def __init__(self, dim: int = 512) -> None:
        self.dim = dim
        self.model_path = "hash-ngram"

    def _embed_one(self, text: str) -> np.ndarray:
        vector = np.zeros(self.dim, dtype=np.float32)
        for n in (1, 2):
            for index in range(max(0, len(text) - n + 1)):
                token = text[index : index + n]
                digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
                vector[int.from_bytes(digest, "little") % self.dim] += 1.0
        norm = float(np.linalg.norm(vector))
        if norm:
            vector /= norm
        return vector

    def encode(self, texts: list[str], *, is_query: bool = False) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return np.stack([self._embed_one(str(text)) for text in texts])

    def encode_query(self, text: str) -> np.ndarray:
        return self._embed_one(text)

    def encode_documents(self, texts: list[str]) -> np.ndarray:
        return self.encode(texts)


def build_embedder(
    backend: str,
    model_path: str,
    *,
    device: str = "auto",
    max_length: int = 2048,
    batch_size: int = 16,
    query_instruction: str = "",
    hash_dim: int = 512,
):
    if backend == "hash":
        return HashEmbedder(dim=hash_dim)
    if backend == "qwen3":
        return Qwen3Embedder(
            model_path,
            device=device,
            max_length=max_length,
            batch_size=batch_size,
            query_instruction=query_instruction,
        )
    raise ValueError(f"未知 embedding backend：{backend}")

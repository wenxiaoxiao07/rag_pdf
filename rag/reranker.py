"""Cross-encoder reranker：bge-reranker-base 的轻量封装。

只对召回后的少量候选做重排，不参与全量索引。模型按需加载，未启用 rerank
时不会占用显存。
"""

from __future__ import annotations

from pathlib import Path


class CrossEncoderReranker:
    def __init__(
        self,
        model_path: str | Path,
        *,
        device: str = "auto",
        batch_size: int = 8,
        max_length: int = 512,
    ) -> None:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.model_path = str(model_path)
        self.batch_size = max(1, int(batch_size))
        self.max_length = max(64, int(max_length))
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device
        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_path,
            local_files_only=True,
        )
        self.model = AutoModelForSequenceClassification.from_pretrained(
            self.model_path,
            local_files_only=True,
        )
        self.model.eval()
        self.model.to(self.device)

    def score(self, query: str, passages: list[str]) -> list[float]:
        """返回每个 `(query, passage)` 的相关性分数；越大越相关。"""

        if not passages:
            return []
        import torch

        scores: list[float] = []
        with torch.no_grad():
            for start in range(0, len(passages), self.batch_size):
                batch = passages[start : start + self.batch_size]
                inputs = self.tokenizer(
                    [query] * len(batch),
                    batch,
                    padding=True,
                    truncation=True,
                    max_length=self.max_length,
                    return_tensors="pt",
                )
                inputs = {key: value.to(self.device) for key, value in inputs.items()}
                logits = self.model(**inputs).logits
                if logits.ndim == 1:
                    batch_scores = logits
                elif logits.shape[-1] == 1:
                    batch_scores = logits[:, 0]
                else:
                    # 通用分类头：取最后一个 logit 作为相关性分数。
                    batch_scores = logits[:, -1]
                scores.extend(float(value) for value in batch_scores.detach().cpu().tolist())
        return scores

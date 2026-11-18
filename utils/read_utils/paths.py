"""论文缓存目录的约定。

一篇论文一个目录，目录内固定放这几样东西：

    <cache>/<paper_id>/
    ├── original.pdf        原始全文
    ├── metadata.json       书目信息 + 来源指纹（sha256）
    ├── paper.md            解析出的 Markdown（带 `<!-- page: N -->` 标记）
    ├── chunk.json          分块结果（RAG 索引的唯一输入）
    └── result.json         本次处理的逐阶段状态

结构化抽取/核查模块（`extraction.json`）已归档到 `archive/read_utils_extraction/`，
不在当前入库链路中。

所有阶段都按同一套路径找产物，所以"某一步做过了"就等于"那个文件存在且非空"，
不需要额外的状态数据库。

这条约定同时解决了一个真实 bug：原来 `paper.md` 固定写在 PDF 所在目录，
同一个目录放两篇论文时，第二篇会直接命中第一篇的缓存，静默拿到别人的正文。
"""

from __future__ import annotations

from pathlib import Path

from .models import PaperDocument


def safe_name(value: str) -> str:
    """把论文编号清理成可用作目录名的字符串。

    保留字母、数字和 ``-_.``，其余替换成下划线。不做哈希，目录名仍然能辨认是
    哪篇论文，排查问题时可以直接进目录看。
    """

    cleaned = "".join(ch if ch.isalnum() or ch in {"-", "_", "."} else "_" for ch in value)
    return cleaned[:160] or "paper"


def paper_key(paper: PaperDocument) -> str:
    """返回本地唯一编号：paperId 优先，其次 DOI，最后 id。"""

    return str(paper.paperId or paper.doi or paper.id or paper.title).strip()


def paper_dir(cache_root: str | Path, paper: PaperDocument) -> Path:
    """返回单篇论文的缓存目录（不一定存在）。"""

    return Path(cache_root) / safe_name(paper_key(paper))



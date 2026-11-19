"""论文阅读链路用到的两个数据模型：论文本身，以及一次 LLM 调用的结果。

`LLMResponse` 目前只被 `archive/read_utils_extraction/` 使用；主链路只依赖
`PaperDocument`。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


JsonObject = dict[str, Any]


@dataclass(slots=True)
class PaperDocument:
    """统一的论文领域模型。

    这一层负责把不同数据源返回的字段差异压平，避免上游流程直接依赖某个站点的私有字段。
    """

    id: str
    title: str
    authors: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    abstract: str | None = None
    year: int | None = None
    venue: str | None = None
    url: str | None = None
    pdf_url: str | None = None
    doi: str | None = None
    source: str | None = None
    paperId: str | None = None
    publication_date: str = ""
    journal_conference: str = ""
    volume: str = ""
    issue: str = ""
    language: str = ""
    metadata: JsonObject = field(default_factory=dict)

    def __post_init__(self) -> None:
        """补齐统一字段的默认值。

        旧代码通常只传 `id` 和 `venue`；新检索链路会使用 `paperId` 和
        `journal_conference`。这里把两个体系对齐，避免一次改动牵连太多下游代码。
        如果 connector 明确传入 `paperId=""`，表示这个来源没有可靠唯一编号，不会被覆盖。
        """

        if self.paperId is None:
            self.paperId = self.doi or self.id
        if not self.journal_conference and self.venue:
            self.journal_conference = self.venue

    def to_dict(self) -> JsonObject:
        """把领域对象转成普通字典，便于工具层、调试和接口输出直接消费。"""

        return {
            "id": self.id,
            "paperId": self.paperId or "",
            "title": self.title,
            "authors": list(self.authors),
            "keywords": list(self.keywords),
            "year": self.year or "",
            "abstract": self.abstract or "",
            "source": self.source or "",
            "url": self.url or "",
            "publication_date": self.publication_date,
            "journal/conference": self.journal_conference,
            "journal_conference": self.journal_conference,
            "volume": self.volume,
            "issue": self.issue,
            "language": self.language,
            "venue": self.venue,
            "pdf_url": self.pdf_url,
            "doi": self.doi,
            "metadata": dict(self.metadata),
        }


@dataclass(slots=True)
class LLMResponse:
    """统一封装一次 LLM 调用结果。

    把“成功响应”和“失败响应”统一进同一个结构，上层不用分别处理 SDK 异常类型、
    HTTP 异常类型和正常返回类型。本项目只用到 content 与 error_* 字段。
    """

    content: str = ""
    finish_reason: str | None = None
    error_status_code: int | None = None
    error_kind: str | None = None
    error_type: str | None = None
    error_code: str | None = None
    error_retry_after_s: float | None = None
    error_should_retry: bool | None = None

    @property
    def ok(self) -> bool:
        """判断当前响应是否可视为成功：只有 finish_reason == "error" 才算失败。

        长度截断、中止等情况虽然不一定是“完整回答”，但依然不是传输/协议级错误，
        因此统一视为成功响应。
        """

        return self.finish_reason != "error"

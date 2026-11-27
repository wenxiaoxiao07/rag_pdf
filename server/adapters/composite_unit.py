"""Run-level dispatcher for chat/task vs ingest executions."""

from __future__ import annotations

from typing import Any, Callable

from server.domain.models import AnswerResult
from server.domain.ports import AnswerUnit


class CompositeAnswerUnit:
    def __init__(self, answer_unit: AnswerUnit, ingest_unit: AnswerUnit) -> None:
        self.answer_unit = answer_unit
        self.ingest_unit = ingest_unit

    def run(
        self,
        query: str,
        *,
        top_k: int,
        paper_id: str,
        year: int,
        section: str,
        keyword: str = "",
        neighbors: int = 0,
        use_parents: bool = True,
        history: list[dict[str, Any]] | None = None,
        summary: str | None = None,
        retrieval_query: str | None = None,
        task_type: str = "",
        paper_ids: list[str] | None = None,
        upload_id: str = "",
        poll_inbox: Callable[[], list[dict[str, Any]]] | None = None,
        emit: Callable[[str, dict[str, Any]], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> AnswerResult:
        unit = self.ingest_unit if task_type == "ingest" else self.answer_unit
        return unit.run(
            query,
            top_k=top_k,
            paper_id=paper_id,
            year=year,
            section=section,
            keyword=keyword,
            neighbors=neighbors,
            use_parents=use_parents,
            history=history,
            summary=summary,
            retrieval_query=retrieval_query,
            task_type=task_type,
            paper_ids=paper_ids,
            upload_id=upload_id,
            poll_inbox=poll_inbox,
            emit=emit,
            cancel_check=cancel_check,
        )

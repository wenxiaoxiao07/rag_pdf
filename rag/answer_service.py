"""可复用的 RAG 答案服务（无 CLI、无 Web 依赖）。

CLI（rag/answer.py）和后端 worker 都调用 `answer_question`，避免两套逻辑。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from .steps import StepRecorder

ANSWER_PROMPT_VERSION = "v4"

SYSTEM_PROMPT = """你是论文知识库问答助手，只能依据用户提供的“检索片段”回答，不得使用片段之外的知识。
每个结论后必须标注来源，格式为 [chunkId]，例如 [多智能体系统安全防护技术研究综述:p0003:s0004]；不要写成 [chunkId: ...]。

规则：
1. 优先引用直接支持该结论的具体正文小节；不要用标题、摘要或概览块替代正文。
2. 一个结论只引用直接支持它的 chunkId；不要引用仅主题相关但不支持结论的片段。
3. 一个结论最多引用 2 个最直接的片段，不要堆砌引用。
4. 如果问题询问特定对象、数据集、场景或指标，而检索片段只讨论了其他对象/场景，
   不要用其他内容替代；明确回答“提供的片段未涉及……”并说明缺少什么。
   不要补上其他场景的成功率、耗时、准确率等数据。
5. 当问题使用“该文/该论文/该综述/本文”时，优先使用同一篇论文的片段；
   如果某一部分只能由其他论文支持，说明该文未覆盖该部分，不要补充。
   如果片段来自多篇论文且无法确定指代，说明无法确定，不要混用其他论文。
6. 如果片段不足以回答，直接回答“根据当前检索内容无法回答”；
   如果回答“无法回答”，只允许引用明确说明“未提及/没有给出”的片段，不要引用无关片段。
7. 论文的“结束语/展望/未来工作/Discussion”只能作为作者展望单独说明，
   不得写成论文已经实现的现有措施。
8. 对“哪几类/哪几个/分别是什么”这类问题，逐项解释，不要只抄表格里的短标签。
9. parentId 只用于定位，不得作为引用；引用必须使用“可引用子块”里的 chunkId。
10. 只能引用上下文中实际出现的完整 chunkId；不要根据编号猜测或扩展相邻块。
11. 不要编造 chunkId，不要输出片段之外的事实。回答使用中文，简洁、分点。"""

CITATION = re.compile(r"\[([^\[\]]+)\]")


class AnswerError(RuntimeError):
    """答案服务基础异常。"""


class NoResultsError(AnswerError):
    pass


class EmptyAnswerError(AnswerError):
    pass


class AnswerCancelled(AnswerError):
    pass


class ChatClient(Protocol):
    def chat(self, messages: list[dict], *, temperature: float = 0.0, max_tokens: int = 2048) -> str: ...


@dataclass(slots=True)
class AnswerResult:
    question: str
    answer: str
    citations: list[str]
    invalid_citations: list[str]
    sources: list[dict]
    provider: str
    model: str
    prompt_id: str = "answer"
    prompt_version: str = ANSWER_PROMPT_VERSION
    prompt_hash: str = ""
    retrieval_query: str = ""
    context: str = ""
    retrieved: int = 0
    context_chars: int = 0


def _expand_neighbors(results: list[dict], retriever: Any, radius: int) -> list[dict]:
    if radius <= 0:
        return list(results)
    items: list[dict] = []
    seen: set[str] = set()
    for result in results:
        chunk_id = result.get("chunkId")
        if chunk_id not in seen:
            items.append(result)
            seen.add(chunk_id)
        for neighbor in retriever.neighbors(chunk_id, radius=radius):
            if neighbor["chunkId"] in seen:
                continue
            items.append({**neighbor, "score": None, "is_neighbor": True})
            seen.add(neighbor["chunkId"])
    return items


def _group_parent_items(items: list[dict], retriever: Any, use_parents: bool) -> list[dict]:
    """把同一父块的命中合并成一个上下文块，避免重复送入子块正文。

    返回项可能是父块（`is_parent=True`，带 child_ids）或普通子块。
    """

    if not use_parents:
        return list(items)
    grouped: list[dict] = []
    seen_parents: set[str] = set()
    for item in items:
        parent = retriever.parent(item.get("chunkId"))
        if not parent:
            grouped.append(item)
            continue
        parent_id = str(parent.get("parentId") or "")
        if not parent_id or parent_id in seen_parents:
            continue
        seen_parents.add(parent_id)
        grouped.append(
            {
                **parent,
                "chunkId": parent_id,
                "score": item.get("score"),
                "is_parent": True,
            }
        )
    return grouped


def _format_context(items: list[dict], max_chars: int) -> str:
    blocks: list[str] = []
    remaining = max_chars
    for item in items:
        title = item.get("title") or item.get("paperId") or "-"
        section = item.get("section_path") or item.get("section") or "-"
        if item.get("is_parent"):
            child_ids = "、".join(str(child) for child in item.get("child_ids") or [])
            block = (
                f"父块定位（不可引用）: {item.get('parentId') or item.get('chunkId')}\n"
                f"论文: {title}（{item.get('year') or '-'}）\n"
                f"章节: {section}\n"
                f"页码: {item.get('page_start')}-{item.get('page_end')}\n"
                f"可引用子块: {child_ids}\n"
                f"内容（父块上下文）:\n{(item.get('content') or '').strip()}"
            )
        else:
            block = (
                f"chunkId: {item.get('chunkId')}\n"
                f"论文: {title}（{item.get('year') or '-'}）\n"
                f"章节: {section}\n"
                f"页码: {item.get('page_start')}-{item.get('page_end')}\n"
                f"内容:\n{(item.get('content') or '').strip()}"
            )
        if len(block) > remaining:
            if remaining < 500:
                break
            block = block[:remaining] + "\n...(内容截断)"
        blocks.append(block)
        remaining -= len(block)
        if remaining <= 0:
            break
    return "\n\n".join(blocks)


def _build_messages(
    question: str,
    context: str,
    prompt: Any | None = None,
    history: list[dict] | None = None,
    summary: str | None = None,
) -> list[dict]:
    if prompt is not None and hasattr(prompt, "render_messages"):
        messages = prompt.render_messages(question=question, context=context)
    else:
        user = (
            f"问题：{question}\n\n"
            f"检索片段：\n\n{context}\n\n"
            "请只依据以上片段回答，并在每个结论后标注 [chunkId]。"
        )
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
        ]
    if summary and summary.strip():
        messages = [
            {
                "role": "system",
                "content": (
                    messages[0]["content"]
                    + "\n\n会话摘要（仅用于理解指代，不得作为事实来源）：\n"
                    + summary.strip()
                ),
            },
            *messages[1:],
        ]
    if history:
        turns = [
            {
                "role": str(item.get("role")),
                "content": str(item.get("content") or "").strip(),
            }
            for item in history
            if item.get("role") in {"user", "assistant"}
            and str(item.get("content") or "").strip()
        ]
        if turns:
            return [messages[0], *turns, messages[-1]]
    return messages


def _normalise_citation(value: str) -> str:
    value = value.strip()
    value = re.sub(
        r"^(?:chunkId|chunk_id|parentId|parent_id)\s*[:：]\s*",
        "",
        value,
        flags=re.I,
    )
    return value.strip()


def _normalise_answer(answer: str) -> str:
    """把模型常见的 [chunkId: xxx] 统一成 [xxx]。"""

    answer = re.sub(
        r"\[\s*chunkId\s*[:：]\s*([^\[\]]+)\]",
        r"[\1]",
        answer,
        flags=re.I,
    )
    return answer.strip()


def _extract_citations(answer: str, valid_ids: set[str]) -> tuple[list[str], list[str]]:
    cited: list[str] = []
    for raw in CITATION.findall(answer):
        value = _normalise_citation(raw)
        if value and value not in cited:
            cited.append(value)
    invalid = [value for value in cited if value not in valid_ids]
    return cited, invalid


def model_label(client: Any) -> str:
    path = getattr(client, "model_path", None)
    if isinstance(path, str) and path:
        return path
    model = getattr(client, "model", "")
    return model if isinstance(model, str) else type(model).__name__


def _sources(items: list[dict]) -> list[dict]:
    return [
        {
            "chunkId": item.get("chunkId"),
            "parent_chunk_id": item.get("parent_chunk_id"),
            "paperId": item.get("paperId"),
            "title": item.get("title"),
            "year": item.get("year"),
            "section": item.get("section"),
            "section_path": item.get("section_path"),
            "page_start": item.get("page_start"),
            "page_end": item.get("page_end"),
            "score": item.get("score"),
            "is_neighbor": bool(item.get("is_neighbor")),
        }
        for item in items
    ]


def answer_question(
    retriever: Any,
    llm: ChatClient,
    question: str,
    *,
    top_k: int = 6,
    paper_id: str = "",
    year: int = 0,
    section: str = "",
    keyword: str = "",
    neighbors: int = 0,
    use_parents: bool = True,
    max_context_chars: int = 12000,
    temperature: float = 0.0,
    max_tokens: int = 2048,
    prompt: Any | None = None,
    history: list[dict] | None = None,
    summary: str | None = None,
    retrieval_query: str | None = None,
    emit: Callable[[str, dict], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> AnswerResult:
    """检索 → 上下文 → LLM → 引用校验，返回结构化结果。"""

    steps = StepRecorder(emit)
    search_query = (retrieval_query or question).strip() or question
    with steps.step("retrieve", kind="retrieval"):
        results = retriever.search(
            search_query,
            top_k=top_k,
            paper_id=paper_id,
            year=year,
            section=section,
            keyword=keyword,
        )
        if not results:
            raise NoResultsError("没有检索到符合条件的内容")

        items = _expand_neighbors(results, retriever, neighbors)
        context_items = _group_parent_items(items, retriever, use_parents)
        context = _format_context(context_items, max_context_chars)
        sources = _sources(items)
        if emit is not None:
            emit(
                "retrieval.completed",
                {
                    "retrieved": len(results),
                    "neighbors": len(items) - len(results),
                    "parents": sum(1 for item in context_items if item.get("is_parent")),
                    "context_chars": len(context),
                    "sources": sources,
                },
            )

    if cancel_check is not None and cancel_check():
        raise AnswerCancelled("用户取消了本次运行")

    with steps.step("generate", kind="llm"):
        messages = _build_messages(question, context, prompt, history, summary)
        answer = llm.chat(messages, temperature=temperature, max_tokens=max_tokens)
    if cancel_check is not None and cancel_check():
        raise AnswerCancelled("用户取消了本次运行")

    with steps.step("cite.validate", kind="validation"):
        answer = _normalise_answer(answer)
        if not answer:
            raise EmptyAnswerError(
                "模型没有输出最终答案（可能被 max_tokens 截断，或 thinking 占满了 token）"
            )

        valid_ids = {item["chunkId"] for item in items}
        for item in context_items:
            if item.get("is_parent"):
                valid_ids.update(str(child) for child in item.get("child_ids") or [])
        cited, invalid = _extract_citations(answer, valid_ids)

    return AnswerResult(
        question=question,
        answer=answer,
        citations=cited,
        invalid_citations=invalid,
        sources=sources,
        provider=getattr(llm, "provider", "unknown"),
        model=model_label(llm),
        prompt_id=str(getattr(prompt, "id", "answer")),
        prompt_version=str(getattr(prompt, "version", ANSWER_PROMPT_VERSION)),
        prompt_hash=str(getattr(prompt, "sha256", "")),
        retrieval_query=search_query,
        context=context,
        retrieved=len(results),
        context_chars=len(context),
    )

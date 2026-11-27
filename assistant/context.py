"""Session context assembly.

Phase 1B starts with bounded recent-turn history. Summary/rewrite can be added
on top without changing the storage or answer-service contracts.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

FOLLOW_UP_MARKERS = (
    "它",
    "该文",
    "该论文",
    "该综述",
    "本文",
    "这篇",
    "这个",
    "上述",
)


def has_self_reference(question: str) -> bool:
    return any(marker in question for marker in FOLLOW_UP_MARKERS)


def rewrite_query(question: str, history: list[dict[str, str]]) -> str:
    """Deterministic follow-up rewrite.

    This is deliberately conservative: only expand a pronoun-like question with
    the previous user turn. A model-based rewrite can replace it later.
    """

    if not has_self_reference(question):
        return question
    previous = next(
        (
            str(item.get("content") or "").strip()
            for item in reversed(history)
            if item.get("role") == "user"
        ),
        "",
    )
    if not previous or previous in question:
        return question
    return f"{previous} {question}"


def build_summary(
    messages: list[dict[str, Any]],
    *,
    max_chars: int = 1200,
    recent_messages: int = 0,
) -> str:
    """Build a bounded extractive digest.

    ``recent_messages`` excludes the turns that are also present in the recent
    history window, avoiding duplicate prompt context.
    """

    candidates = messages[:-recent_messages] if recent_messages > 0 else messages
    lines: list[str] = []
    for message in candidates[-12:]:
        role = str(message.get("role") or "")
        if role not in {"user", "assistant"}:
            continue
        content = " ".join(str(message.get("content") or "").split())
        if not content:
            continue
        prefix = "用户" if role == "user" else "助手"
        lines.append(f"{prefix}：{content[:240]}")
    summary = "\n".join(lines).strip()
    return summary[-max_chars:] if len(summary) > max_chars else summary


def infer_active_paper(
    sources: list[dict[str, Any]],
    *,
    previous: str = "",
) -> str:
    """Pick the most frequent paper in retrieved sources."""

    counts: Counter[str] = Counter()
    for source in sources:
        paper_id = str(source.get("paperId") or source.get("paper_id") or "").strip()
        if paper_id:
            counts[paper_id] += 1
    if not counts:
        return previous
    return counts.most_common(1)[0][0]


def build_history(
    messages: list[dict[str, Any]],
    *,
    exclude_run_id: str | None = None,
    max_turns: int = 6,
    max_chars: int = 8000,
) -> list[dict[str, str]]:
    """Return a bounded, chronological history for the LLM.

    ``exclude_run_id`` removes the current run's user message (it is already the
    current question in the prompt). Only user/assistant text is kept.
    """

    turns: list[dict[str, str]] = []
    for message in reversed(messages):
        if message.get("role") not in {"user", "assistant"}:
            continue
        if exclude_run_id and message.get("run_id") == exclude_run_id:
            continue
        content = str(message.get("content") or "").strip()
        if not content:
            continue
        if len(content) > max_chars:
            content = content[-max_chars:]
        if turns and sum(len(item["content"]) for item in turns) + len(content) > max_chars:
            break
        turns.append({"role": str(message["role"]), "content": content})
        if len(turns) >= max_turns * 2:
            break
    turns.reverse()
    return turns

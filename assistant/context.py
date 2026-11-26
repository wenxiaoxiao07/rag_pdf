"""Session context assembly.

Phase 1B starts with bounded recent-turn history. Summary/rewrite can be added
on top without changing the storage or answer-service contracts.
"""

from __future__ import annotations

from typing import Any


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

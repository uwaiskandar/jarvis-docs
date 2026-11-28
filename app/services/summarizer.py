"""Map-reduce summary: summarise budget-sized groups, then summarise the summaries."""

from collections.abc import Callable

MAP_PROMPT = (
    "Summarise the following part of a document in a few concise paragraphs. Keep key facts, "
    "names, numbers and dates. Write in the same language as the text.\n\n{text}"
)
FINAL_PROMPT = (
    "Write a clear summary of the following document. Start with one sentence on what the "
    "document is, then the main points as a short bullet list. Write in the same language as "
    "the text.\n\n{text}"
)
MAX_ROUNDS = 5


def _group(texts: list[str], budget: int) -> list[list[str]]:
    groups, current, size = [], [], 0
    for t in texts:
        add = len(t) + (2 if current else 0)
        if current and size + add > budget:
            groups.append(current)
            current, size, add = [], 0, len(t)
        current.append(t)
        size += add
    if current:
        groups.append(current)
    return groups


def summarize(texts: list[str], complete: Callable[[str], str], budget_chars: int) -> str:
    if not texts:
        raise ValueError("nothing to summarise")
    for _ in range(MAX_ROUNDS):
        groups = _group(texts, budget_chars)
        if len(groups) == 1:
            break
        texts = [complete(MAP_PROMPT.format(text="\n\n".join(g))) for g in groups]
    return complete(FINAL_PROMPT.format(text="\n\n".join(texts)[: budget_chars * 2]))

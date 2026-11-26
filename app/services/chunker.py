"""Split page texts into token-bounded, overlapping chunks that remember their pages.

Text is cut into sentences (or smaller pieces when a sentence alone is too long),
then sentences are packed greedily into chunks of at most ``max_tokens``. Each new
chunk starts with the last sentences of the previous one, up to ``overlap_tokens``.
"""

import re
from dataclasses import dataclass
from typing import Callable

CountTokens = Callable[[str], int]

_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|\n+")


@dataclass
class ChunkData:
    index: int
    content: str
    page_start: int
    page_end: int
    token_count: int


@dataclass
class _Segment:
    text: str
    page: int
    tokens: int


def _split_long(text: str, count: CountTokens, max_tokens: int) -> list[str]:
    """Halve by words, then by characters, until every piece fits."""
    if len(text) <= 1 or count(text) <= max_tokens:
        return [text]
    words = text.split(" ")
    if len(words) > 1:
        mid = len(words) // 2
        left, right = " ".join(words[:mid]), " ".join(words[mid:])
    else:
        mid = len(text) // 2
        left, right = text[:mid], text[mid:]
    return _split_long(left, count, max_tokens) + _split_long(right, count, max_tokens)


def _segments(pages: list[tuple[int, str]], count: CountTokens, max_tokens: int) -> list[_Segment]:
    out = []
    for page, text in pages:
        for sentence in _SENTENCE_BREAK.split(text or ""):
            sentence = sentence.strip()
            if not sentence:
                continue
            for piece in _split_long(sentence, count, max_tokens):
                out.append(_Segment(piece, page, count(piece)))
    return out


def chunk_pages(
    pages: list[tuple[int, str]],
    count_tokens: CountTokens,
    max_tokens: int,
    overlap_tokens: int,
) -> list[ChunkData]:
    chunks: list[ChunkData] = []

    def emit(segs: list[_Segment]) -> None:
        content = " ".join(s.text for s in segs)
        chunks.append(
            ChunkData(
                index=len(chunks),
                content=content,
                page_start=segs[0].page,
                page_end=segs[-1].page,
                token_count=count_tokens(content),
            )
        )

    current: list[_Segment] = []
    current_tokens = 0
    for seg in _segments(pages, count_tokens, max_tokens):
        if current and current_tokens + seg.tokens > max_tokens:
            emit(current)
            carry: list[_Segment] = []
            carry_tokens = 0
            for prev in reversed(current):
                if carry_tokens + prev.tokens > overlap_tokens:
                    break
                carry.insert(0, prev)
                carry_tokens += prev.tokens
            while carry and carry_tokens + seg.tokens > max_tokens:
                carry_tokens -= carry.pop(0).tokens
            current, current_tokens = carry, carry_tokens
        current.append(seg)
        current_tokens += seg.tokens
    if current:
        emit(current)
    return chunks

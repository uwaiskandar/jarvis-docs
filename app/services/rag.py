"""Turn retrieved chunks into a grounded, cited answer."""

from collections.abc import Callable, Iterator

from app.services.vector_store import Hit

NO_DOCUMENTS_MESSAGE = (
    "You have no processed documents to search yet. Upload a PDF, or wait until it shows as ready."
)
NOT_FOUND_MESSAGE = "I couldn't find this in your documents."

SYSTEM_PROMPT = (
    "You are a document assistant. Answer the question using ONLY the numbered context blocks "
    "provided. Cite the blocks you used like [1] or [2]. If the context does not contain the "
    f'answer, reply exactly: "{NOT_FOUND_MESSAGE}" (translated into the language of the question). '
    "Do not use outside knowledge. Always answer in the same language as the question."
)


def _pages(h: Hit) -> str:
    return f"page {h.page_start}" if h.page_start == h.page_end else f"pages {h.page_start}-{h.page_end}"


def build_messages(question: str, hits: list[Hit]) -> list[dict]:
    blocks = "\n\n".join(f"[{i}] ({h.filename}, {_pages(h)})\n{h.content}" for i, h in enumerate(hits, 1))
    user = f"Context:\n{blocks}\n\nQuestion: {question}"
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]


def source_dict(h: Hit) -> dict:
    return {
        "document_id": str(h.document_id),
        "filename": h.filename,
        "page_start": h.page_start,
        "page_end": h.page_end,
        "snippet": h.content[:300],
        "score": h.score,
    }


def answer_stream(
    question: str,
    hits: list[Hit],
    llm_stream: Callable[[list[dict]], Iterator[str]],
    min_score: float = 0.0,
    has_documents: bool = True,
) -> Iterator[dict]:
    hits = [h for h in hits if h.score >= min_score]
    yield {"type": "sources", "sources": [source_dict(h) for h in hits]}
    if not has_documents:
        yield {"type": "token", "content": NO_DOCUMENTS_MESSAGE}
    elif not hits:
        yield {"type": "token", "content": NOT_FOUND_MESSAGE}
    else:
        for token in llm_stream(build_messages(question, hits)):
            yield {"type": "token", "content": token}
    yield {"type": "done"}

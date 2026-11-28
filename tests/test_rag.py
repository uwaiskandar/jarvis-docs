import uuid

from app.services.rag import NOT_FOUND_MESSAGE, answer_stream, build_messages
from app.services.vector_store import Hit


def hit(score=0.9, name="contract.pdf", content="The term is 24 months."):
    return Hit(chunk_id=1, document_id=uuid.uuid4(), filename=name, page_start=3, page_end=4,
               content=content, score=score)


def test_build_messages_numbers_context_and_sets_rules():
    msgs = build_messages("What is the term?", [hit(), hit(name="b.pdf", content="Other.")])
    system, user = msgs[0]["content"], msgs[-1]["content"]
    assert msgs[0]["role"] == "system"
    assert "only" in system.lower() and "language" in system.lower()
    assert "[1]" in user and "[2]" in user
    assert "contract.pdf" in user and "pages 3-4" in user
    assert "What is the term?" in user


def test_no_hits_returns_not_found_without_llm():
    def llm(messages):
        raise AssertionError("LLM must not be called")

    events = list(answer_stream("q", [], llm))
    assert events[0] == {"type": "sources", "sources": []}
    assert events[1] == {"type": "token", "content": NOT_FOUND_MESSAGE}
    assert events[-1] == {"type": "done"}


def test_min_score_filters_low_hits():
    called = []
    events = list(answer_stream("q", [hit(score=0.5)], lambda m: called.append(m) or iter(["x"]), min_score=0.8))
    assert not called
    assert events[1]["content"] == NOT_FOUND_MESSAGE


def test_stream_order_sources_tokens_done():
    events = list(answer_stream("q", [hit()], lambda m: iter(["The ", "term [1]."])))
    assert events[0]["type"] == "sources"
    src = events[0]["sources"][0]
    assert src["filename"] == "contract.pdf" and src["page_start"] == 3 and src["score"] == 0.9
    assert [e["content"] for e in events[1:-1]] == ["The ", "term [1]."]
    assert events[-1] == {"type": "done"}


def test_no_ready_documents_gives_distinct_message():
    from app.services.rag import NO_DOCUMENTS_MESSAGE

    def llm(messages):
        raise AssertionError("LLM must not be called")

    events = list(answer_stream("q", [], llm, has_documents=False))
    assert events[1] == {"type": "token", "content": NO_DOCUMENTS_MESSAGE}
    assert NO_DOCUMENTS_MESSAGE != NOT_FOUND_MESSAGE

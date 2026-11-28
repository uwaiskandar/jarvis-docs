import pytest

from app.services.summarizer import summarize


class FakeLLM:
    def __init__(self):
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        return "s" * 300


def test_short_document_is_one_call():
    llm = FakeLLM()
    assert summarize(["short text", "more"], llm, budget_chars=1000) == "s" * 300
    assert len(llm.prompts) == 1


def test_long_document_map_reduce_until_it_fits():
    llm = FakeLLM()
    summarize(["a" * 400] * 10, llm, budget_chars=1000)
    # 10 chunks -> 5 groups of 2 (map) -> 5 summaries (1500 chars) -> 2 groups -> 2 summaries -> 1 final
    assert len(llm.prompts) == 8
    assert "a" * 400 not in llm.prompts[-1]


def test_empty_input_raises():
    with pytest.raises(ValueError):
        summarize([], FakeLLM(), budget_chars=1000)

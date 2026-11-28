"""Thin Ollama client: stream chat tokens or get one completion."""

from collections.abc import Iterator
from functools import lru_cache

import ollama

from app.config import get_settings


class OllamaLLM:
    def __init__(self):
        s = get_settings()
        self.client = ollama.Client(host=s.ollama_host)
        self.model = s.ollama_model
        self.options = {"num_ctx": s.ollama_num_ctx, "temperature": 0.2}

    def stream(self, messages: list[dict]) -> Iterator[str]:
        for part in self.client.chat(model=self.model, messages=messages, stream=True, options=self.options):
            token = part["message"]["content"]
            if token:
                yield token

    def complete(self, prompt: str) -> str:
        r = self.client.chat(model=self.model, messages=[{"role": "user", "content": prompt}],
                             options=self.options)
        return r["message"]["content"].strip()

    def is_available(self) -> bool:
        try:
            names = {m["model"] for m in self.client.list()["models"]}
        except Exception:
            return False
        return self.model in names or f"{self.model}:latest" in names


@lru_cache
def get_default_llm() -> OllamaLLM:
    return OllamaLLM()

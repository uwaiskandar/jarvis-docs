"""PDF -> [(page_number, text)] with PyMuPDF. Page numbers are 1-based."""

import re
from pathlib import Path

import pymupdf

_SPACES = re.compile(r"[ \t\u00a0]+")
_BLANK_LINES = re.compile(r"\n\s*\n+")


def normalize(text: str) -> str:
    lines = [_SPACES.sub(" ", line).strip() for line in text.splitlines()]
    return _BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()


def extract_pages(path: str | Path) -> list[tuple[int, str]]:
    with pymupdf.open(path) as doc:
        return [(i + 1, normalize(page.get_text())) for i, page in enumerate(doc)]


def has_text(pages: list[tuple[int, str]]) -> bool:
    return any(text.strip() for _, text in pages)

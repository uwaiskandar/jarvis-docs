from app.services.chunker import chunk_pages


def words(t: str) -> int:
    return len(t.split())


def test_empty_input_gives_no_chunks():
    assert chunk_pages([], words, 50, 10) == []


def test_empty_pages_are_skipped():
    chunks = chunk_pages([(1, ""), (2, "   "), (3, "Hello world.")], words, 50, 10)
    assert len(chunks) == 1
    assert (chunks[0].page_start, chunks[0].page_end) == (3, 3)
    assert chunks[0].content == "Hello world."


def test_chunks_never_exceed_max_tokens():
    text = " ".join(f"Sentence number {i} is here." for i in range(200))
    chunks = chunk_pages([(1, text)], words, 50, 10)
    assert len(chunks) > 1
    for c in chunks:
        assert words(c.content) <= 50
        assert c.token_count == words(c.content)
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_consecutive_chunks_overlap():
    text = " ".join(f"Fact {i} is true." for i in range(60))  # 4 words per sentence
    chunks = chunk_pages([(1, text)], words, 20, 8)
    for a, b in zip(chunks, chunks[1:]):
        last_sentence = a.content.split(". ")[-1].rstrip(".")
        assert last_sentence in b.content


def test_page_range_for_chunk_spanning_pages():
    chunks = chunk_pages([(1, "Alpha beta gamma."), (2, "Delta epsilon zeta.")], words, 50, 10)
    assert len(chunks) == 1
    assert (chunks[0].page_start, chunks[0].page_end) == (1, 2)


def test_page_ranges_follow_page_order():
    pages = [(p, " ".join(f"Page {p} line {i}." for i in range(10))) for p in range(1, 6)]
    chunks = chunk_pages(pages, words, 25, 5)
    assert chunks[0].page_start == 1 and chunks[-1].page_end == 5
    for a, b in zip(chunks, chunks[1:]):
        assert a.page_start <= b.page_start


def test_word_longer_than_limit_is_split_without_loss():
    def chars(t: str) -> int:
        return len(t) // 10 + 1

    word = "x" * 1000
    chunks = chunk_pages([(1, word)], chars, 20, 0)
    assert len(chunks) > 1
    assert all(chars(c.content) <= 20 for c in chunks)
    assert "".join(c.content for c in chunks) == word

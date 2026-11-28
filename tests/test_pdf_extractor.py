import pymupdf

from app.services.pdf_extractor import extract_pages, has_text


def _make_pdf(path, texts):
    doc = pymupdf.open()
    for t in texts:
        page = doc.new_page()
        if t:
            page.insert_text((72, 72), t)
    doc.save(path)
    doc.close()


def test_extracts_pages_in_order_with_normalised_whitespace(tmp_path):
    pdf = tmp_path / "two.pdf"
    _make_pdf(pdf, ["Hello    world", "Page   two"])
    pages = extract_pages(pdf)
    assert pages == [(1, "Hello world"), (2, "Page two")]
    assert has_text(pages)


def test_blank_pdf_has_no_text(tmp_path):
    pdf = tmp_path / "blank.pdf"
    _make_pdf(pdf, ["", ""])
    pages = extract_pages(pdf)
    assert len(pages) == 2
    assert not has_text(pages)

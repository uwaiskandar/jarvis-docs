import py_compile

from ui.client import iter_events


def test_streamlit_app_compiles():
    py_compile.compile("ui/streamlit_app.py", doraise=True)


def test_iter_events_parses_ndjson_and_skips_blank_lines():
    lines = [b'{"type": "sources", "sources": [{"filename": "a.pdf"}]}', b"",
             b'{"type": "token", "content": "Hi"}', b'{"type": "done"}']
    events = list(iter_events(lines))
    assert [e["type"] for e in events] == ["sources", "token", "done"]
    assert events[0]["sources"][0]["filename"] == "a.pdf"

"""Streamlit AppTest: errors from sidebar actions must stay visible (not be wiped by a rerun)."""

import sys
import types

import pytest
from streamlit.testing.v1 import AppTest

import ui.client as real_client

DOC = {"id": "d1", "filename": "a.pdf", "status": "ready", "error": None, "summary": None}


@pytest.fixture
def fake_client(monkeypatch):
    fake = types.ModuleType("client")
    fake.AuthError, fake.ApiError, fake.API_URL = real_client.AuthError, real_client.ApiError, "http://x"
    fake.list_documents = lambda token: [DOC]

    def fail(*args, **kwargs):
        raise real_client.ApiError("LLM unavailable: connection refused")

    fake.summarize = fake.delete = fake.reingest = fail
    monkeypatch.setitem(sys.modules, "client", fake)
    return fake


def _logged_in_app():
    at = AppTest.from_file("../ui/streamlit_app.py", default_timeout=30)
    at.session_state["token"] = "t"
    at.session_state["username"] = "u"
    return at.run()


@pytest.mark.parametrize("button", ["sum-d1", "del-d1"])
def test_action_error_stays_visible(fake_client, button):
    at = _logged_in_app()
    at.button(key=button).click().run()
    assert any("LLM unavailable" in e.value for e in at.error)

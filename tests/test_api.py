import json

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_embedder, get_llm
from app.main import create_app


class FakeLLM:
    def stream(self, messages):
        yield "answer from fake llm"

    def complete(self, prompt):
        return "fake summary"

    def is_available(self):
        return True


@pytest.fixture
def client(fake_embedder):
    app = create_app()
    app.dependency_overrides[get_embedder] = lambda: fake_embedder
    app.dependency_overrides[get_llm] = lambda: FakeLLM()
    return TestClient(app)


def test_documents_require_token(client):
    assert client.get("/documents").status_code == 401


def test_bad_token_rejected(client):
    r = client.get("/documents", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


def test_health_responds(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert {"db", "ollama", "embedder"} <= set(r.json())


def _login(client, user, password="pw"):
    r = client.post("/auth/login", data={"username": user.username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.mark.db
def test_login_wrong_password(client, make_user):
    u = make_user()
    r = client.post("/auth/login", data={"username": u.username, "password": "wrong"})
    assert r.status_code == 401


@pytest.mark.db
def test_upload_rejects_non_pdf(client, make_user):
    h = _login(client, make_user())
    r = client.post("/documents", headers=h, files={"file": ("a.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 400


@pytest.mark.db
def test_users_cannot_see_each_others_documents(client, make_user, fake_embedder):
    import pymupdf

    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), "Secret plan of user A.")
    data = pdf.tobytes()

    a, b = make_user(), make_user()
    ha, hb = _login(client, a), _login(client, b)

    r = client.post("/documents", headers=ha, files={"file": ("secret.pdf", data, "application/pdf")})
    assert r.status_code == 201, r.text
    doc_id = r.json()["id"]
    assert client.get(f"/documents/{doc_id}", headers=ha).json()["status"] == "ready"

    # B sees nothing of A's
    assert client.get("/documents", headers=hb).json() == []
    for method, path in [("get", f"/documents/{doc_id}"), ("delete", f"/documents/{doc_id}"),
                         ("post", f"/documents/{doc_id}/summary"), ("post", f"/documents/{doc_id}/reingest")]:
        assert getattr(client, method)(path, headers=hb).status_code == 404, (method, path)
    r = client.post("/chat", headers=hb, json={"question": "secret plan?", "document_ids": [doc_id]})
    events = [json.loads(line) for line in r.text.splitlines() if line.strip()]
    assert [e["type"] for e in events] == ["sources", "token", "done"]
    assert events[0]["sources"] == [] and "Secret plan" not in r.text

    # A still sees it, and its retrieval works
    r = client.post("/chat", headers=ha, json={"question": "secret plan?", "top_k": 1})
    assert "secret.pdf" in r.text
    assert client.delete(f"/documents/{doc_id}", headers=ha).status_code == 204

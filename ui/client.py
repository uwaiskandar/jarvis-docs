"""HTTP client for the Jarvis Docs API, kept free of Streamlit so it can be tested."""

import json
import os
from collections.abc import Iterable, Iterator

import requests

API_URL = os.environ.get("JARVIS_API_URL", "http://127.0.0.1:8000")
SUMMARY_TIMEOUT = 15 * 60  # summaries of long documents run many LLM calls


class AuthError(Exception):
    pass


class ApiError(Exception):
    pass


def _check(r: requests.Response) -> requests.Response:
    if r.status_code == 401:
        raise AuthError("Session expired, please log in again")
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail", r.text)
        except ValueError:
            detail = r.text
        raise ApiError(str(detail))
    return r


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def login(username: str, password: str) -> str:
    r = requests.post(f"{API_URL}/auth/login", data={"username": username, "password": password}, timeout=10)
    if r.status_code == 401:
        raise ApiError("Wrong username or password")
    return _check(r).json()["access_token"]


def me(token: str) -> dict:
    return _check(requests.get(f"{API_URL}/auth/me", headers=_h(token), timeout=10)).json()


def list_documents(token: str) -> list[dict]:
    return _check(requests.get(f"{API_URL}/documents", headers=_h(token), timeout=10)).json()


def upload(token: str, filename: str, data: bytes) -> dict:
    files = {"file": (filename, data, "application/pdf")}
    return _check(requests.post(f"{API_URL}/documents", headers=_h(token), files=files, timeout=120)).json()


def delete(token: str, doc_id: str) -> bool:
    _check(requests.delete(f"{API_URL}/documents/{doc_id}", headers=_h(token), timeout=30))
    return True


def reingest(token: str, doc_id: str) -> dict:
    return _check(requests.post(f"{API_URL}/documents/{doc_id}/reingest", headers=_h(token), timeout=30)).json()


def summarize(token: str, doc_id: str, refresh: bool = False) -> str:
    r = requests.post(f"{API_URL}/documents/{doc_id}/summary", headers=_h(token),
                      params={"refresh": str(refresh).lower()}, timeout=SUMMARY_TIMEOUT)
    return _check(r).json()["summary"]


def iter_events(lines: Iterable[bytes]) -> Iterator[dict]:
    for line in lines:
        if line and line.strip():
            yield json.loads(line)


def chat(token: str, question: str, document_ids: list[str] | None) -> Iterator[dict]:
    body = {"question": question, "document_ids": document_ids or None}
    r = _check(requests.post(f"{API_URL}/chat", headers=_h(token), json=body, stream=True, timeout=600))
    yield from iter_events(r.iter_lines())

"""Jarvis Docs UI.  Run: streamlit run ui/streamlit_app.py"""

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
import client  # noqa: E402

st.set_page_config(page_title="Jarvis Docs", page_icon="📄", layout="wide")

STATUS_ICON = {"pending": "⏳", "processing": "⏳", "ready": "✅", "failed": "❌"}


def logout() -> None:
    for key in ("token", "username", "messages", "busy"):
        st.session_state.pop(key, None)


def api(call, *args, **kwargs):
    """Run an API call; on an expired session go back to the login form."""
    try:
        return call(*args, **kwargs)
    except client.AuthError as exc:
        logout()
        st.warning(str(exc))
        st.rerun()
    except client.ApiError as exc:
        st.error(str(exc))
    except Exception as exc:  # API down, timeout, ...
        st.error(f"Cannot reach the API at {client.API_URL}: {exc}")
    return None


# ---------- login ----------
if "token" not in st.session_state:
    st.title("📄 Jarvis Docs")
    with st.form("login"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Log in"):
            token = api(client.login, username, password)
            if token:
                st.session_state.token, st.session_state.username = token, username
                st.rerun()
    st.stop()

token = st.session_state.token
st.session_state.setdefault("messages", [])
st.session_state.setdefault("uploader_key", 0)


# ---------- sidebar: upload + documents ----------
with st.sidebar:
    c1, c2 = st.columns([3, 1])
    c1.write(f"Logged in as **{st.session_state.username}**")
    if c2.button("Logout"):
        logout()
        st.rerun()

    files = st.file_uploader("Upload PDFs", type=["pdf"], accept_multiple_files=True,
                             key=f"uploader-{st.session_state.uploader_key}")
    if files and st.button("Upload", type="primary"):
        results = [api(client.upload, token, f.name, f.getvalue()) for f in files]
        if any(results):
            st.session_state.busy = True
        if all(results):  # on failure keep the files and the error on screen
            st.session_state.uploader_key += 1  # clears the uploader
            st.rerun()

    st.subheader("My documents")

    @st.fragment(run_every=3 if st.session_state.get("busy") else None)
    def document_list():
        docs = api(client.list_documents, token) or []
        busy = any(d["status"] in ("pending", "processing") for d in docs)
        if st.session_state.get("busy") and not busy:
            st.session_state.busy = False
            st.rerun(scope="app")  # refresh the document picker in the main area
        st.session_state.busy = busy

        if not docs:
            st.caption("No documents yet.")
        for d in docs:
            st.markdown(f"{STATUS_ICON.get(d['status'], '')} **{d['filename']}** · {d['status']}")
            if d["error"]:
                st.caption(d["error"])
            b1, b2 = st.columns(2)
            if d["status"] == "ready":
                if b1.button("Summarize", key=f"sum-{d['id']}"):
                    with st.spinner("Summarizing… long documents can take a few minutes"):
                        ok = api(client.summarize, token, d["id"])
                    if ok:
                        st.rerun()
            elif d["status"] == "failed":
                if b1.button("Retry", key=f"re-{d['id']}"):
                    if api(client.reingest, token, d["id"]):
                        st.session_state.busy = True
                        st.rerun(scope="app")
            if b2.button("Delete", key=f"del-{d['id']}"):
                if api(client.delete, token, d["id"]):
                    st.rerun(scope="app")
            if d["summary"]:
                with st.expander("Summary"):
                    st.markdown(d["summary"])
            st.divider()

    document_list()


# ---------- main: chat ----------
st.title("📄 Jarvis Docs")
ready = [d for d in (api(client.list_documents, token) or []) if d["status"] == "ready"]
names = {d["id"]: d["filename"] for d in ready}
selected = st.multiselect("Ask about (leave empty for all your documents)", options=list(names),
                          format_func=names.get)


def show_sources(sources: list[dict]) -> None:
    if not sources:
        return
    with st.expander("Sources"):
        for i, s in enumerate(sources, 1):
            pages = s["page_start"] if s["page_start"] == s["page_end"] else f"{s['page_start']}-{s['page_end']}"
            st.markdown(f"**[{i}] {s['filename']}**, p.{pages} · score {s['score']:.2f}")
            st.caption(s["snippet"])


for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        show_sources(m.get("sources", []))

if question := st.chat_input("Ask a question about your documents…"):
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        sources: list[dict] = []

        def tokens():
            # client.chat is a generator: its errors surface here, while iterating
            try:
                for event in client.chat(token, question, selected):
                    if event["type"] == "sources":
                        sources.extend(event["sources"])
                    elif event["type"] == "token":
                        yield event["content"]
                    elif event["type"] == "error":
                        yield f"\n\n⚠️ {event['message']}"
            except client.AuthError:
                yield "⚠️ Your session expired. Please log out and log in again."
            except Exception as exc:
                yield f"⚠️ Cannot get an answer: {exc}"

        with st.spinner("Searching your documents…"):
            answer = st.write_stream(tokens())
        show_sources(sources)
    st.session_state.messages.append({"role": "assistant", "content": answer, "sources": sources})

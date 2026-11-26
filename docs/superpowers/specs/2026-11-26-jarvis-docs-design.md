# Jarvis Docs: Design

Date: 2026-11-26
Status: draft, awaiting approval

## Intent
A small local app where a user uploads PDF documents and then asks anything about them in plain language. Answers come from the user's own documents, with page citations. Each document can also be summarised.

It is an MVP for the author and 1–2 colleagues, running on the author's machine. It needs to work and be understandable. It does not need to be production ready. It also demonstrates the core RAG skills: PDF processing, embeddings, vector search with pgvector, and calling an LLM.

## Goals
- Upload one or more PDFs. The app extracts the text, chunks it, embeds the chunks, and stores them in Postgres with pgvector.
- Ask a question about your own documents, either all of them or a chosen subset. Get an answer grounded in the retrieved text, with sources (file name, page, snippet).
- Generate a summary of a document and cache it.
- Several user accounts, each seeing only their own documents.
- Everything runs locally. No paid APIs.

## Non-goals (MVP)
- Deployment, HTTPS, scaling, or concurrent load beyond 1–3 people.
- Self-service sign-up, password reset, roles, or sharing documents between users.
- OCR for scanned PDFs. These are rejected with a clear message.
- File types other than PDF.
- Conversation memory. Each question is answered on its own.
- Hybrid search, rerankers, and evaluation tooling. These are possible later improvements.
- A polished UI. Streamlit is enough.

## Anti-goals (failure even if it "works")
- **Leaking content across users.** A user's question, list, summary or delete must never touch another user's documents. Ownership is enforced in every database query, not only in the UI. Requests for another user's document id return 404.
- **Confident answers the documents don't support.** If the retrieved text doesn't contain the answer, the assistant says it can't find it in the documents.
- **Silent truncation.** Chunks must fit the embedding model's input limit, so no text is dropped without notice.

## Constraints
- Windows 11 machine with Python 3.11 and Docker Desktop installed.
- Local LLM via Ollama. Local embeddings via sentence-transformers.
- Documents may be in Indonesian or English.

## Approaches considered
1. **FastAPI backend + Streamlit UI (chosen).** Streamlit logs in and calls a REST API with a token, and the API does all the work. This means slightly more code (token handling, two processes). In return it gives a real API that can be tested in Swagger and reused by a future frontend. The author picked this.
2. **Streamlit only.** Streamlit calls the services directly. It has the least code and one process, but no API. Rejected because the API is the part worth keeping if the MVP succeeds.
3. **LangChain / LlamaIndex.** These cut code but hide chunking, embedding and retrieval, which are the parts this project is meant to show. Rejected.

## Decided design

### Runtime
- **Postgres 16 + pgvector** runs in Docker via `docker-compose.yml` (`pgvector/pgvector:pg16`). It is mapped to host port **5433** so it can't clash with a Laragon Postgres on 5432. *(Builder's call.)*
- **Ollama** is installed natively on Windows, not in Docker, so it can use the GPU. The default model is **`qwen2.5:7b`**, chosen for good Indonesian and English. The model name is configurable. *(Builder's call.)*
- **Hardware** (checked): RTX 3060 Laptop GPU with 6 GB VRAM, 31 GB RAM, Ryzen 7 5800H.
  - `qwen2.5:7b` (Q4, about 4.7 GB) fits on the GPU. Ollama's `num_ctx` is set explicitly (default 8192, configurable) so the RAG context isn't silently cut to Ollama's small default.
  - The **embedder runs on the CPU by default**, which leaves the VRAM for Ollama. The device is configurable (`EMBEDDING_DEVICE=cpu|cuda`). `requirements.txt` uses the CPU build of PyTorch, which is simpler to install on Windows. *(Builder's call.)*
- **API:** FastAPI on Uvicorn, port 8000. **UI:** Streamlit, port 8501. Both run from one Python venv.
- **Network:** by default both bind to localhost only. The bind host is configurable. The README has an optional section for letting a colleague connect over the LAN (bind to 0.0.0.0 and add a Windows firewall rule), with a note that traffic is plain HTTP. *(Builder's call.)*
- **Startup recovery:** on API startup, any document stuck in `pending` or `processing` (for example after a crash) is marked `failed` with the error "interrupted", so it can be reingested. Reingest deletes the document's old chunks first. *(Builder's call.)*
- Settings come from `.env` via pydantic-settings: DB URL, Ollama host and model, embedding model, chunk sizes, top_k, JWT secret, and upload size limit.

### Stack
FastAPI, Pydantic v2, SQLAlchemy 2.0 (sync, psycopg 3), the `pgvector` Python package, Alembic, PyMuPDF, sentence-transformers, the `ollama` Python client, `bcrypt`, PyJWT, Streamlit, requests, and pytest.

### Users and auth
- `users` table: id, username (unique), password_hash, created_at.
- Accounts are created with a CLI command: `python -m app.cli create-user <username>`, which prompts for the password. There is no sign-up endpoint.
- `POST /auth/login` returns a JWT (HS256 with a secret from `.env`; the expiry is configurable, default 24h). Every other endpoint requires `Authorization: Bearer <token>`, except `/health`.
- Streamlit keeps the token in `st.session_state` and shows a login form when there is no token. A logout button clears the token.

### Data model
- **documents**:
  - `id` uuid
  - `user_id` FK
  - `filename`
  - `file_path`
  - `page_count`
  - `status` (pending | processing | ready | failed)
  - `error`
  - `summary` (nullable)
  - `created_at`
- **chunks**:
  - `id`
  - `document_id` FK, ON DELETE CASCADE
  - `chunk_index`
  - `page_start`
  - `page_end`
  - `content`
  - `token_count`
  - `embedding vector(768)`
  - indexes: HNSW (`vector_cosine_ops`) on the embedding, and an index on `document_id`
- The first migration enables the `vector` extension.
- Files are stored on disk at `storage/uploads/<user_id>/<document_id>.pdf`.

### Ingestion
Ingestion runs as a FastAPI `BackgroundTasks` job after upload:
1. **Validate the upload.** Reject anything that isn't a `.pdf` with `%PDF` magic bytes, or anything over 50 MB.
2. **Extract text** page by page with PyMuPDF, then normalise whitespace. If the whole document has no text, set it to `failed` with the error "No extractable text (scanned PDF? OCR not supported yet)".
3. **Chunk** the text into pieces of about **400 tokens with about 60 tokens of overlap**, measured with the embedding model's tokenizer. The splitter prefers paragraph, then line, then sentence boundaries. Each chunk records `page_start` and `page_end`. The chunks must stay under the model's 512-token limit, including the `"passage: "` prefix.
4. **Embed** with `intfloat/multilingual-e5-base` (768 dimensions) in batches. Passages get a `"passage: "` prefix and queries get a `"query: "` prefix. Vectors are normalised. The model is loaded once at API startup.
5. **Store** the chunks in a bulk insert and set the document to `ready`. On any error, set it to `failed` and store the error text. A **reingest** endpoint lets the user retry a failed document.

### Question answering
- `POST /chat` takes `{question, document_ids?: [], top_k?: 5}`.
- **Retrieval:** embed the query, then run a cosine search over chunks joined to documents where `documents.user_id = current_user` and `status = 'ready'`, plus `document_id IN (...)` if document ids were given. Take the top_k results. Score = 1 − cosine distance.
- **Prompt:** the system prompt says to answer only from the numbered context blocks, cite them as [1], [2], and so on, say it can't find the answer if it isn't there, and reply in the language of the question. Each context block is labelled with its file name and page range.
- **Response:** streamed as NDJSON. The first line is `{"type":"sources", ...}`, then lines of `{"type":"token","content":...}`, then `{"type":"done"}`. Each source has the document id, file name, page_start, page_end, snippet and score.
- If the user has no ready documents, the API returns a clear message and does not call the LLM.
- **"Can't find it" guard:** the main guard is the prompt instruction. There is also a configurable minimum score, `MIN_SCORE`, which defaults to 0 (off) because e5 scores need tuning on real documents. When it is set and no chunk passes it, the API returns "I couldn't find this in your documents" without calling the LLM. Retrieval scores are logged so the cutoff can be tuned. For the MVP, the bar is the manual test. *(Builder's call.)*
- Because `user_id` and `document_id` filters are combined with an HNSW index, the query sets `hnsw.ef_search` high enough (for example 100) that filtering doesn't return fewer than top_k results. At this scale an exact scan would also be fine. *(Builder's call.)*

### Summary
- `POST /documents/{id}/summary` (add `?refresh=true` to regenerate).
- If the document fits in one prompt (a configurable character budget, for example about 12k characters), the LLM summarises it in one call.
- Otherwise it uses map-reduce: chunks are grouped into budget-sized groups, each group is summarised, and those summaries are summarised again (repeating if needed).
- The summary is cached in `documents.summary`. It is not streamed, because the MVP doesn't need it.

### API endpoints
| Method | Path | Purpose |
|---|---|---|
| POST | /auth/login | Log in and get a JWT |
| GET | /auth/me | The current user |
| POST | /documents | Upload a PDF (multipart). Returns the document with status `pending`. |
| GET | /documents | List your documents with their status |
| GET | /documents/{id} | Document detail, including the chunk count |
| DELETE | /documents/{id} | Delete the row, its chunks and the file |
| POST | /documents/{id}/reingest | Retry ingestion for a failed document |
| POST | /documents/{id}/summary | Generate a summary or return the cached one |
| POST | /chat | Ask a question (streamed) |
| GET | /health | Check the DB, Ollama and the embedder (no auth) |

All `/documents/{id}` routes return 404 when the document belongs to another user.

### Streamlit UI
```
+- Sidebar ------------------+ +- Main ---------------------------------+
| Logged in as uwais [Logout]| | Ask about: [multiselect: all docs v]   |
| [Upload PDFs]              | |                                        |
| -- My documents --         | | You: What is the contract term?        |
| contract.pdf   ready       | | AI:  The term is 24 months [1].        |
|   [Summarize] [Delete]     | |      > Sources                         |
| report.pdf     processing  | |        [1] contract.pdf p.3 (0.82) ".." |
| scan.pdf       failed      | |                                        |
|   (No extractable text)    | | [ Ask a question...                  ] |
+----------------------------+ +----------------------------------------+
```
- While any document is pending or processing, the document list refreshes every few seconds.
- A summary appears in an expander under its document.
- Chat history lives in the session only and is not stored.

### Project layout
```
app/          main.py, config.py, db.py, models.py, schemas.py, security.py, cli.py
app/api/      auth.py, documents.py, chat.py, deps.py (get_db, get_current_user)
app/services/ pdf_extractor.py, chunker.py, embedder.py, vector_store.py, llm.py, ingestion.py, rag.py, summarizer.py
ui/           streamlit_app.py
alembic/      migrations
tests/        unit tests
storage/uploads/  (gitignored)
docker-compose.yml, .env.example, requirements.txt, README.md
```

### Testing
- **Unit tests:** the chunker (page metadata, overlap, chunk size), the extractor (a PDF generated with PyMuPDF inside the test), prompt building, and password and JWT helpers.
- **One integration test** (skipped when the DB is unreachable) shows that user B can't retrieve, list or delete user A's chunks or documents.
- **Manual end-to-end:** create two users. Upload a PDF as user A and ask a question whose answer is on a known page; it must cite that page. Ask something that isn't in the PDF; the answer must say it can't find it. Log in as user B and confirm A's document isn't visible.

## Left to the builder
- Exact prompt wording, chunk sizes within the stated range, and the top_k default.
- How the splitter is implemented, and how the token count is measured.
- Details of the Streamlit layout and wording, and error message text.
- Test file structure and fixtures.
- README contents, which must cover how to install Ollama, pull the model, start Postgres, run migrations, create a user, and start the API and UI.

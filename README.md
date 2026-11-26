# Jarvis Docs

A local AI document assistant. Upload PDFs, then ask questions about them. Answers come only from your own documents and include page citations. You can also get a summary of each document.

Everything runs on your machine:
- **FastAPI** backend
- **Streamlit** UI
- **Postgres + pgvector** for vector search
- **sentence-transformers** embeddings (`multilingual-e5-base`, which handles Indonesian and English)
- **Ollama** as the local LLM (`qwen2.5:7b` by default)

Each user has their own login and sees only their own documents.

Design: [docs/superpowers/specs/2026-11-26-jarvis-docs-design.md](docs/superpowers/specs/2026-11-26-jarvis-docs-design.md)

## Setup (Windows)

1. **Install Ollama.** Get it from https://ollama.com/download (the native Windows app, so it uses the GPU). Then pull the model:
   ```
   ollama pull qwen2.5:7b
   ```
2. **Start Postgres with pgvector.** This needs Docker Desktop running.
   ```
   docker compose up -d
   ```
3. **Set up the Python environment.** Use Python 3.11:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   copy .env.example .env
   ```
   Edit `.env` and set `JWT_SECRET` to a long random string.
4. **Create the tables:**
   ```
   alembic upgrade head
   ```
5. **Create a login for each person:**
   ```
   python -m app.cli create-user alice
   ```
   It prompts for the password.

## Run

Use two terminals, both with the venv active.

```
uvicorn app.main:app --port 8000
streamlit run ui/streamlit_app.py
```

- **UI:** http://localhost:8501
- **API docs (Swagger):** http://localhost:8000/docs. Use the **Authorize** button with a username and password.
- **Health check:** http://localhost:8000/health shows whether the DB, Ollama and the embedder are OK.

The first API start downloads the embedding model (about 1 GB) from Hugging Face. Later starts load it from the cache.

## How it works

1. **Upload.** The PDF is saved to `storage/uploads/<user>/` and ingested in the background:
   - The text is extracted page by page (PyMuPDF).
   - It's split into chunks of about 400 tokens with some overlap. Each chunk remembers its pages.
   - Each chunk is embedded and stored in the `chunks` table (`vector(768)` with an HNSW index).
2. **Ask.** The question is embedded, and the closest chunks from *your* ready documents are retrieved. The model is told to answer only from them and to cite them as [1], [2].
3. **Summarize.** Short documents are summarised in one call. Long ones use map-reduce: each part is summarised, then the summaries are summarised. The result is cached.

**Scanned PDFs** (images without a text layer) are rejected with "No extractable text". OCR is not supported yet.

## Configuration (`.env`)

| Variable | Default | Notes |
|---|---|---|
| `OLLAMA_MODEL` | `qwen2.5:7b` | Any model you have pulled. `qwen2.5:3b` is faster. |
| `OLLAMA_NUM_CTX` | `8192` | Context window passed to Ollama |
| `EMBEDDING_DEVICE` | `cpu` | `cuda` needs the CUDA build of PyTorch |
| `CHUNK_MAX_TOKENS` / `CHUNK_OVERLAP_TOKENS` | `400` / `60` | Must stay under e5's 512-token limit |
| `TOP_K` | `5` | Chunks retrieved per question |
| `MIN_SCORE` | `0.0` (off) | If no chunk scores above this, the API answers "not found" without calling the LLM. The API logs retrieval scores so you can tune it. |
| `MAX_UPLOAD_MB` | `50` | |

## Letting a colleague connect over the LAN (optional)

By default everything listens on localhost only. To let someone else on your network use it:

```
streamlit run ui/streamlit_app.py --server.address 0.0.0.0
```

Then allow port 8501 through Windows Firewall:

```
netsh advfirewall firewall add rule name="Jarvis Docs" dir=in action=allow protocol=TCP localport=8501
```

The API can stay on localhost, because only Streamlit talks to it. Traffic is plain HTTP, so only do this on a network you trust.

## Tests

```
python -m pytest -q
```

Tests marked `db` need the Postgres container running. They are skipped otherwise.

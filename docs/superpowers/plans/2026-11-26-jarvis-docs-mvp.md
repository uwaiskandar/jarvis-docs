# Jarvis Docs MVP: Implementation Plan

Spec: `docs/superpowers/specs/2026-11-26-jarvis-docs-design.md`. The spec is binding; this plan argues from it.

## Global constraints
- Python 3.11, with a venv at `.venv`. The test command is `.venv/Scripts/python -m pytest -q`.
- The core logic must be unit-testable without Postgres, Ollama, or downloading the embedding model. Services take their collaborators (tokenizer/counter, embed function, LLM function) as parameters, with real defaults.
- Tests that need Postgres are marked `db` and skipped when `DATABASE_URL` is unreachable.
- Every query that touches documents or chunks filters by `user_id`.

## Interfaces
- `app.config.Settings` / `get_settings()`: produced by Task 1 and used by every later task.
- `app.services.chunker.chunk_pages(pages: list[tuple[int,str]], count_tokens, max_tokens, overlap_tokens) -> list[ChunkData]`. `ChunkData` has the fields `index, content, page_start, page_end, token_count`. Produced by Task 2, used by Task 6.
- `app.services.pdf_extractor.extract_pages(path) -> list[tuple[int,str]]` (page numbers are 1-based). Produced by Task 3, used by Task 6.
- `app.security.hash_password / verify_password / create_token / decode_token`: produced by Task 4, used by Task 9.
- `app.models.User, Document, Chunk`, and `app.db.SessionLocal, get_db`: produced by Task 5, used by Tasks 6–9.
- `app.services.rag.build_messages(question, hits)` and `answer_stream(...)`: produced by Task 7, used by Task 9.
- `app.services.summarizer.summarize(texts, llm_complete, budget_chars)`: produced by Task 8, used by Task 9.

## Task 1: Project scaffold and config
- Files: `.gitignore`, `requirements.txt`, `.env.example`, `docker-compose.yml`, `pytest.ini`, `app/__init__.py`, `app/config.py`, `tests/test_config.py`.
- Test: when `get_settings()` reads its defaults, `embedding_dim == 768`, `chunk_max_tokens <= 480`, and the DB URL points at port 5433. An env override (`OLLAMA_MODEL=x`) is picked up.
- Run: `.venv/Scripts/python -m pytest -q tests/test_config.py`. Expected: the tests pass.

## Task 2: Chunker
- Files: `app/services/chunker.py`, `tests/test_chunker.py`.
- Tests:
  - Chunks never exceed `max_tokens`.
  - Consecutive chunks overlap.
  - `page_start` and `page_end` are correct for a chunk that spans a page boundary.
  - Empty pages are skipped.
  - Empty input gives `[]`.
  - A single word longer than the limit is still split.
- Run: `pytest -q tests/test_chunker.py`. Expected: the tests pass.

## Task 3: PDF extractor
- Files: `app/services/pdf_extractor.py`, `tests/test_pdf_extractor.py`.
- Tests:
  - A 2-page PDF generated with PyMuPDF inside the test gives `[(1, ...), (2, ...)]` with normalised whitespace.
  - A blank PDF gives pages whose text is empty, so `has_text()` is False.
- Run: `pytest -q tests/test_pdf_extractor.py`. Expected: the tests pass.

## Task 4: Security helpers
- Files: `app/security.py`, `tests/test_security.py`.
- Tests:
  - Hashing a password and verifying it round-trips; a wrong password fails.
  - A token round-trips to its user id.
  - An expired or tampered token raises.
- Run: `pytest -q tests/test_security.py`. Expected: the tests pass.

## Task 5: DB models and migration
- Files: `app/db.py`, `app/models.py`, `alembic.ini`, `alembic/env.py`, `alembic/script.py.mako`, `alembic/versions/0001_initial.py`, `tests/test_models.py`.
- Tests:
  - The metadata has the tables users, documents and chunks.
  - The chunks embedding column dimension equals `settings.embedding_dim`.
  - The `documents.user_id` foreign key exists.
  - The chunk to document foreign key has `ondelete=CASCADE`.
- Run: `pytest -q tests/test_models.py`. Expected: the tests pass.

## Task 6: Embedder, vector store and ingestion
- Files: `app/services/embedder.py`, `app/services/vector_store.py`, `app/services/ingestion.py`, `tests/test_ingestion.py`.
- `ingest_document(db, doc, *, extract, embed, count_tokens)`:
  - Sets the status to processing.
  - Extracts the text, and fails with "No extractable text…" if there is none.
  - Deletes any old chunks.
  - Chunks, embeds in batches, inserts, and sets the status to ready.
  - On any exception, sets the status to failed and stores the error.
- The vector store's `search(db, user_id, query_vec, top_k, document_ids)` filters by user and by ready status, and sets `hnsw.ef_search`.
- Tests:
  - Unit test (fake session): a no-text PDF ends as failed with the message.
  - Unit test (fake session): an exception during embedding ends as failed.
  - Unit test (fake session): the happy path calls embed with the `passage: ` prefix and ends as ready.
  - DB test (marked `db`): user B's search never returns user A's chunks.
- Run: `pytest -q tests/test_ingestion.py`. Expected: the unit tests pass, and the db tests are skipped when there is no DB.

## Task 7: LLM wrapper and RAG
- Files: `app/services/llm.py`, `app/services/rag.py`, `tests/test_rag.py`.
- Tests:
  - `build_messages` numbers the context blocks [1].., includes the file name and pages, and the system prompt has the "only from context" and language rules.
  - `answer_stream` with no hits yields the "couldn't find" message and never calls the LLM.
  - `min_score` filters out low hits.
  - The sources event comes first, then tokens, then done.
- Run: `pytest -q tests/test_rag.py`. Expected: the tests pass.

## Task 8: Summarizer
- Files: `app/services/summarizer.py`, `tests/test_summarizer.py`.
- Tests:
  - Short input makes 1 LLM call.
  - Long input makes map calls plus a reduce, and the reduce repeats until everything fits the budget.
  - Empty input raises.
- Run: `pytest -q tests/test_summarizer.py`. Expected: the tests pass.

## Task 9: API and CLI
- Files: `app/main.py`, `app/schemas.py`, `app/api/{__init__,deps,auth,documents,chat,health}.py`, `app/cli.py`, `tests/test_api.py`.
- Startup: a lifespan handler marks pending and processing documents as failed ("interrupted") and preloads the embedder unless `PRELOAD_EMBEDDER=false`.
- Tests:
  - Without a token, `/documents` returns 401 (no DB needed).
  - `/health` responds.
  - DB-marked tests: login; upload a non-PDF and get 400; user B gets 404 on user A's document, and A's document is not in B's list.
- Run: `pytest -q tests/test_api.py`. Expected: the unit tests pass, and the db tests are skipped when there is no DB.

## Task 10: Streamlit UI and README
- Files: `ui/streamlit_app.py`, `README.md`.
- The UI has a login form, an upload sidebar with a status list that auto-refreshes while anything is processing, summarize and delete buttons, and a chat with a document multiselect, a streamed answer and a sources expander.
- Summary requests use a long client timeout of 15 minutes.
- Test: `tests/test_ui_compiles.py` byte-compiles the UI and checks that its NDJSON parser helper handles the sources, token and done events.
- Run: `pytest -q`. Expected: the whole suite passes.

## Review focus
- Cross-user isolation in every query path: list, get, delete, summary, reingest, chat retrieval.
- Chunks staying under 512 tokens, including the prefix.
- Failure paths in ingestion leave a document in `failed` status, never stuck.

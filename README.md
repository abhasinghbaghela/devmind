# DevMind — AI Codebase Intelligence & Engineering Assistant

DevMind is a full-stack codebase understanding, architecture analysis, grounded RAG Q&A, and pull request review platform. It indexes GitHub repositories with Tree-sitter AST parsing and `pgvector` embeddings, maps internal file dependencies and hotspot scores, and grounds every AI answer, review finding, and bug investigation in verified repository file paths and line numbers.

## Architecture

```mermaid
flowchart LR
    UI["React 19 + TypeScript + Tailwind (Vite / Nginx)"] -->|"REST + SSE + Polling"| API["FastAPI API (Auth, Explorer, Search, Chat, Architecture, Insights)"]
    API -->|"Enqueue 202"| Redis["Redis 7 Broker & Rate Limit Store"]
    Redis --> Worker["Celery Worker (Git Clone, Tree-sitter AST, Embeddings)"]
    API --> PG["PostgreSQL 16 + pgvector (HNSW)"]
    Worker --> PG
    API -->|"Structured JSON & SSE"| Gemini["Google Gemini API"]
    Worker -->|"768-dim Embeddings"| Gemini
    API -->|"PR Diffs"| GitHub["GitHub REST API"]
```

## Core Features

- **Async Repository Ingestion**: Safe shallow `git clone` (`--depth 1`, HTTPS `github.com` validation), configurable repo size limits (`INGESTION_MAX_FILES`, `INGESTION_MAX_TOTAL_BYTES`, `INGESTION_MAX_FILE_BYTES`), single-pass Tree-sitter AST extraction (Python, JavaScript, TypeScript/TSX), Celery + Redis background jobs (`202 Accepted` or `inprocess` `BackgroundTasks`), duplicate/stale-job recovery, and live UI progress polling.
- **Hybrid Code Search (RRF)**: Combines `pgvector` HNSW cosine similarity (`gemini-embedding-001`, 768 dimensions) with SQL identifier/text matching using Reciprocal Rank Fusion.
- **Grounded RAG Q&A & Symbol Explanations**: Server-Sent Events (SSE) streaming chat with conversation history, `<retrieved_code>` prompt-injection isolation, and verified `[file:start-end]` line citations.
- **Architecture, Cycles & Hotspots**: Internal import graph extraction, circular dependency detection, complexity/centrality hotspot scoring, deterministic Mermaid flowcharts, and cached AI Markdown architecture overviews.
- **Engineering Quality Insights**:
  - Static **Test Coverage Insights** linking test suites to source modules and ranking untested high-risk hotspots.
  - **Structured AI Code Review** with Gemini JSON schema output and line-bound verification.
  - **Bug Investigation Assistant** parsing Python/JS stack traces alongside dependency neighbors and hybrid search.
- **GitHub PR Analyzer & BFS Blast Radius**: Reverses `FileDependency` edges and runs Breadth-First Search (BFS) to trace direct/transitive callers and impacted tests, combined with GitHub PR diff fetching and AI review.
- **Security Hardening & Evaluation**: Sliding-window rate limiting (`429 Retry-After`, trusted-proxy `X-Forwarded-For` validation, verified user-ID quotas), Content Security Policy (`index.html` + strict API headers), tightened CORS, and an automated RAG/citation benchmark (`backend/evals/run_rag_eval.py`).

## Tech Stack

- **Backend**: Python 3.13, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 + `pgvector`, Redis 7, Celery 5, Tree-sitter, Google GenAI SDK (`google-genai`), `httpx`, `PyJWT`, `pwdlib` (Argon2)
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS v4, Mermaid, `react-markdown` + `rehype-sanitize`
- **Testing & Tooling**: `pytest`, Vitest + Testing Library, ESLint, Docker & Docker Compose

## Quick Start (Local Development)

### 1. Start PostgreSQL (`pgvector`) & Redis

```powershell
cp .env.example .env
# Fill in POSTGRES_PASSWORD, JWT_SECRET_KEY, and GEMINI_API_KEY in .env
docker compose up -d
```

### 2. Run Backend Migrations, Worker & API

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\uvicorn app.main:app --reload
```

In a second terminal (from `backend/`):

```powershell
# On Windows, Celery requires --pool=solo
.\.venv\Scripts\celery -A app.worker.celery_app worker --loglevel=info --pool=solo
```

### 3. Run Frontend Dev Server

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Production Deployment (Docker Compose)

Build and launch the full 5-service stack (`postgres`, `redis`, `backend`, `worker`, `frontend` Nginx proxy):

```powershell
docker compose -f docker-compose.prod.yml up --build -d
```

## Verification & Benchmarks

```powershell
# Backend unit & integration test suite
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Offline RAG retrieval (Recall@3 / MRR) & citation grounding benchmark
.\.venv\Scripts\python.exe -m evals.run_rag_eval

# Frontend lint, production build & Vitest suite
cd ..\frontend
npm run lint
npm run build
npm test
```

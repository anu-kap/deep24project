# deep24project

Dockerized bug-fix pipeline: given a repo file (or pasted code) and a bug description, the app **loops**: generate tests → run tests → fix (if tests fail). Each time a fix doesn’t pass, the loop continues with the new failure as context until tests pass or a max iteration count (default 20) is reached.

## Structure

- **`frontend/`** – React + Vite UI (file/code + bug description form, results)
- **`backend/`** – Python FastAPI with three agents (Ollama only, no OpenAI):
  1. **Test generator** (LangGraph + Ollama) – builds pytest cases from the bug description
  2. **Test runner** – runs the generated tests and reports pass/fail
  3. **Fixing agent** – on failure, produces a patch; if tests still fail, the loop resets with the new bug (patched code + failure output) and continues

## Run with Docker

Install [Ollama](https://ollama.com), run `ollama pull llama3.2`, then:

- **Local:** Start Ollama, then `docker compose up --build`.
- **Docker with Ollama on host:** Set `OLLAMA_BASE_URL=http://host.docker.internal:11434` so the backend container can reach Ollama.

```bash
docker compose up --build
```

**Build slow or stuck at “resolving provenance”?**  
Docker is generating attestation metadata. For a faster build, skip it:

```bash
./scripts/build-no-provenance.sh   # builds images without attestation, then compose up
# or one-off:
docker build --provenance=false -f backend/Dockerfile -t deep24project-backend ./backend
docker build --provenance=false -f frontend/Dockerfile -t deep24project-frontend ./frontend
docker compose up
```

- App: http://localhost
- Backend API: http://localhost:4000

## Run locally (no Docker)

**Backend (Python 3.11+):**
```bash
cd backend
pip install -r requirements.txt
# Ollama must be running: install from https://ollama.com, then ollama pull llama3.2
uvicorn main:app --reload --port 4000
```

**Frontend:**
```bash
cd frontend && npm install && npm run dev
```

Open http://localhost:5173. Ensure the frontend proxy targets the backend (see `frontend/vite.config.js`).

## Usage

1. Enter a **file path** (e.g. `source.py`) and either paste **source code** or a **repo file URL** (raw link).
2. Enter a **bug description** in natural language.
3. Click **Analyze & fix**. The pipeline loops: generate tests → run tests → fix if needed. If a fix doesn’t pass, it continues with the new failure as context until tests pass or 20 iterations (configurable via `max_iterations` in the request).

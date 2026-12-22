# CodeSense AI

**Live demo: https://codesense-ai-pjf4.onrender.com**

> The demo runs on a free instance that sleeps when idle, so the first
> request can take up to a minute. After that it responds normally.

CodeSense AI helps you understand an unfamiliar codebase. Paste a public
GitHub repository link and it builds a map of the project, then answers
questions about the code with citations to the exact source lines.

## Features

- **GitHub import** — paste a public repository URL; no clone or setup needed
- **Codebase DNA Map** — deterministic file/folder tree with language counts
- **Ask your code** — natural-language Q&A grounded in retrieved snippets,
  every answer citing `path:start_line-end_line`
- **Bug Detective** — evidence-based bug hunt with severity-ranked findings
- **Fix Review** — code review with suggested fixes, grounded in the same
  snippet evidence
- **Safe by design** — imported code is stored as data only and is never
  executed; `.env` files, key files, `node_modules/`, `.venv/` and `.git/`
  are excluded automatically

## How it works

1. The backend downloads the repository's public codeload ZIP archive
   (no `git clone`, no shell) and indexes its text files.
2. A question is matched against the indexed code; the most relevant
   snippets (at most eight, 12,000 characters) are sent to the LLM.
3. The model's answer is validated locally — citations that don't match a
   supplied snippet are dropped instead of shown.

## Stack

- **Frontend:** React + Vite (repository root, `src/App.tsx`)
- **Backend:** FastAPI (`backend/`, `backend/app/main.py`), which also
  serves the built frontend in production
- **LLM:** any OpenAI-compatible API (the live demo uses Groq)
- **Deploy:** single Docker service on Render (`Dockerfile`, `render.yaml`)

## Prerequisites

- Node.js 20.19+ or 22.12+
- Python 3.11+

## Run on Windows

Open two PowerShell terminals in the repository root.

### Backend

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Set local values in `backend\.env` for `LLM_API_KEY` and `LLM_MODEL` to enable
Q&A/review. For Groq, use model `openai/gpt-oss-20b` and set
`LLM_BASE_URL=https://api.groq.com/openai/v1`. Leave `LLM_BASE_URL` unset to
use OpenAI. Never commit `.env` or put real credentials in `.env.example`.
Repository contents are stored under `backend/data/repositories` by default;
set `CODESENSE_REPOSITORIES_DIR` to use another directory. OpenAPI docs are at
<http://127.0.0.1:8000/docs>.

### Frontend

```powershell
npm install
npm run dev
```

Open the URL Vite prints (normally <http://localhost:5173>). The Vite proxy
forwards `/repositories` requests to `http://127.0.0.1:8000`.

On macOS/Linux the same flow is: `cd backend && python3 -m venv .venv &&
.venv/bin/pip install -r requirements.txt && cp .env.example .env &&
.venv/bin/uvicorn app.main:app --port 8000`, then `npm install && npm run
dev` in the repository root.

## Environment variables

The backend loads these values from environment or `backend/.env`:

| Variable | Purpose | Default |
| --- | --- | --- |
| `APP_NAME` | API title | `CodeSense API` |
| `APP_ENV` | Environment label | `development` |
| `DEBUG` | Debug flag; tracebacks remain hidden | `false` |
| `ALLOWED_ORIGINS` | JSON array of CORS origins | localhost frontend origins |
| `CORS_ALLOW_CREDENTIALS` | CORS credential support | `false` |
| `LLM_API_KEY` | Provider key, held as a secret setting | unset |
| `LLM_MODEL` | OpenAI-compatible model name | unset |
| `LLM_BASE_URL` | Optional OpenAI-compatible API base URL | unset (OpenAI default) |
| `LLM_TIMEOUT_SECONDS` | Provider request timeout | `30` |

CORS is configured from settings. Both `LLM_API_KEY` and `LLM_MODEL` are
required for live AI requests. Groq's `openai/gpt-oss-20b` is listed as
available and supports the JSON Schema response format used by the backend
with `strict: false`; outputs are still parsed and validated locally.

## API

Errors use a safe JSON envelope:

```json
{"error":{"code":"no_relevant_snippets","message":"No relevant code snippets were found."}}
```

| Method and path | Behavior |
| --- | --- |
| `GET /health` (also `/api/health`) | Health status |
| `POST /repositories` | ZIP upload via multipart `file`; returns a UUID |
| `POST /repositories/github` | Import a **public** GitHub repo: JSON `{"url":"https://github.com/owner/repo"}` (optional `ref` branch/tag, or a `/tree/<branch>` URL) |
| `GET /repositories/{id}/files` | Sorted repository file paths and sizes |
| `GET /repositories/{id}/map` | Deterministic file/folder tree and language counts; no LLM call |
| `GET /repositories/{id}/search?q=...` | Case-insensitive matching lines |
| `POST /repositories/{id}/ask` | Q&A grounded in search snippets |
| `POST /repositories/{id}/review` | Structured, evidence-grounded findings |

Ask request: `{"question":"Where is authentication handled?"}`. Review request:
`{"focus":"src/service.py"}` (`focus` is optional).

Q&A returns an answer and sources; review returns a summary and findings with
`low`, `medium`, or `high` severity. Every source uses
`{"path":"src/example.py","start_line":10,"end_line":20}`. The adapter connects
the existing repository search results (`path`, `line_number`, `line`) to the
LLM snippet contract (`path`, `start_line`, `end_line`, `content`), without
duplicating extraction, indexing, or search.

At most eight snippets and 12,000 characters are sent to the LLM. Source
references are validated against supplied snippets. Show a loading state while
AI requests run; on failure display the safe `error.message` and offer retry
or correction. Validation/no-result errors are 422, unknown repositories 404,
missing LLM configuration/search unavailability 503, provider timeout 504,
and invalid provider output 502.

ZIP uploads are bounded (25 MB archive, 2,000 files after exclusions, 5 MB
per file, 50 MB extracted) and reject traversal paths, symlinks, special
files, encrypted entries, duplicate paths, and malformed archives.
`node_modules/`, `.venv/`, `.git/`, real `.env` files and key files are
excluded automatically. GitHub import downloads the public codeload ZIP
archive for the repository (no `git clone`, no shell); private or
nonexistent repositories return a clear 404 explaining that the repo must be
public or uploaded as a ZIP. Uploaded code is stored as data only and is
never executed.

The DNA Map reads only the already-extracted repository file paths. Its stable
response includes `repository_id`, file/folder totals, language counts, and a
nested `structure` tree. Unknown file extensions are reported as `Unknown`.

## Checks

From `backend`:

```powershell
python -m pytest
ruff check .
python -m compileall app tests
```

Frontend production build (repository root):

```powershell
npm run build
```

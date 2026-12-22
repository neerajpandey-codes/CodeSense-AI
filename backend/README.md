# CodeSense backend

FastAPI handles bounded ZIP uploads, deterministic Codebase DNA Maps, file listing, text search, snippet-grounded
Q&A, and evidence-based review. Uploaded repository code is never executed.

## Setup and run (Windows)

From the repository root:

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Set `LLM_API_KEY` and `LLM_MODEL` in the ignored local `.env` file to enable
provider calls. For Groq, use model `openai/gpt-oss-20b` and set
`LLM_BASE_URL=https://api.groq.com/openai/v1`. Leave `LLM_BASE_URL` unset to
use OpenAI. Do not put real credentials in `.env.example`.

## Settings

| Variable | Purpose | Default |
| --- | --- | --- |
| `APP_NAME` | API title | `CodeSense API` |
| `APP_ENV` | Environment label | `development` |
| `DEBUG` | Debug flag; tracebacks stay hidden | `false` |
| `ALLOWED_ORIGINS` | JSON array of CORS origins | localhost frontend origins |
| `CORS_ALLOW_CREDENTIALS` | CORS credential support | `false` |
| `LLM_API_KEY` | Secret provider credential | unset |
| `LLM_MODEL` | OpenAI-compatible model name | unset |
| `LLM_BASE_URL` | Optional OpenAI-compatible API base URL | unset (OpenAI default) |
| `LLM_TIMEOUT_SECONDS` | Provider timeout | `30` |

Repository storage defaults to `backend/data/repositories`; set
`CODESENSE_REPOSITORIES_DIR` to change it. CORS is read from settings only.
Groq's `openai/gpt-oss-20b` is listed as available and supports the JSON Schema
response format used here with `strict: false`; output is still parsed and
validated locally.

## API

- `GET /health` (also `GET /api/health`)
- `POST /repositories` — multipart upload field `file`; returns `repository_id`
- `POST /repositories/github` — JSON `{"url":"https://github.com/owner/repo"}`
  (optional `ref`); imports a **public** GitHub repo via its codeload ZIP
  archive. Private/nonexistent repos return a clear 404.
- `GET /repositories/{repository_id}/files`
- `GET /repositories/{repository_id}/map` — file/folder tree and language counts;
  reads extracted files only and makes no LLM call
- `GET /repositories/{repository_id}/search?q={text}`
- `POST /repositories/{repository_id}/ask` — JSON `{"question":"..."}`
- `POST /repositories/{repository_id}/review` — JSON `{"focus":"..."}`; focus
  is optional

Ask returns `answer` and `sources`; review returns `summary` and structured
`findings`. Both use source references shaped as
`{"path":"src/example.py","start_line":10,"end_line":20}`.

## Search and AI integration

The Q&A/review search adapter calls the existing `search_repository` function.
It maps its search matches (`path`, `line_number`, `line`) to snippets with
`path`, `start_line`, `end_line`, and `content`. It does not duplicate file
extraction or search. AI requests are capped at eight snippets and 12,000
snippet-content characters. Returned references are validated against supplied
snippets.

Errors use the safe JSON envelope
`{"error":{"code":"...","message":"..."}}`. Validation and no-result errors
are 422; unknown repositories are 404; search/provider unavailability and
missing LLM configuration are 503; provider timeouts are 504; malformed or
unsupported LLM output is 502. Provider details and secrets are not returned.

ZIP uploads are size-limited (25 MB archive, 2,000 files after exclusions,
5 MB per file, 50 MB extracted) and reject traversal paths, symlinks, special
files, encrypted/duplicate paths, and malformed archives. `node_modules/`,
`.venv/`, `.git/`, real `.env` files and key files are excluded automatically.
Error responses carry the specific reason (too large, invalid ZIP, private
repo, ...) in `error.message`. Repository contents are data only and are
never executed. The frontend that talks to this backend is the repository
root app (`../src/App.tsx`), not the deprecated `../frontend/` landing page.

The map response is deterministic: it contains `repository_id`, totals,
language counts, and a nested `structure` made of `directory` and `file` nodes.
Unrecognized extensions use the language name `Unknown`.

## Checks

Run from this directory:

```powershell
python -m pytest
ruff check .
python -m compileall app tests
```

The integration flow tests use an in-memory sample archive and mocked LLM
responses; tests make no real provider requests.

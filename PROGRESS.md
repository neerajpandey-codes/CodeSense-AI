# CodeSense AI Frontend Progress

## Roadmap

1. Foundation: app shell, navigation, routing, visual system, reusable components.
2. Repository onboarding: connect/select repository and show indexing states.
3. Codebase explorer: interactive DNA map and dependency details.
4. Intelligence workspace: repository Q&A and bug investigation with source evidence.
5. Fix workflow: patch review and actual backend test results.
6. Integration and polish: verified API wiring, accessibility, responsive design, final checks.

## Decisions

- The repository had no application files, backend source, project scripts, or API contract to reuse. Its `.git` directory is empty/uninitialized.
- Starting a new React + TypeScript + Vite frontend. Styling uses local CSS design tokens and reusable styles to avoid adding a Tailwind build dependency before package installation is available.
- Navigation is hash-based and client-side. No repository or analysis result is represented as real data; non-overview destinations explicitly show the disconnected-repository state.
- No backend integration or API endpoint has been assumed.

## Stage status

- Block 1 (Foundation): implemented app shell, responsive sidebar, hash navigation, overview, reusable feature cards, base design system, and honest disconnected/empty states.
- Checks: `npm run build` attempted and could not start because `tsc` is unavailable before dependency installation. `npm install --offline` confirmed required packages are not present in the local npm cache (`ENOTCACHED`). An online `npm install` was started but returned no progress and was stopped. Node v24.22.1 and npm 11.19.0 are available.
- Blockers/limitations: frontend dependencies have not been installed, so typecheck/build are unverified. Repository/backend APIs are absent. Install declared npm packages when registry access is available, then rerun `npm run build`.
- Next: Block 2, repository onboarding, after the foundation is verified.

## Backend integration

### Shared branch and integration

- Pulled `origin/main` at `5b8af76` (merge commit for the frontend foundation).
- Preserved the upstream upload, ZIP extraction, storage, file-list, and
  substring-search implementation. ZIP code is treated as data and is never
  executed.
- Wired the AI routes to the real `search_repository` function through a
  typed adapter. Search matches (`path`, `line_number`, `line`) are mapped to
  `CodeSnippet` objects with `path`, `start_line`, `end_line`, and `content`.
- Configured CORS from Pydantic Settings and registered safe JSON error
  handlers without changing successful upload/file-list/search response
  contracts.
- Added mock-backed upload → files → ask → review integration coverage.

### Current validation

- `python -m pip install -r requirements.txt` (from `backend`) — passed; all
  runtime and test dependencies are installed.
- `python -m pytest -q` (from `backend`) — passed: 16 tests, including the
  full mocked upload → files → ask → review flow and the ZIP traversal /
  symlink rejection tests. Starlette emits one HTTPX-backed `TestClient`
  deprecation warning.
- `ruff check .` (from `backend`) — passed.
- `python -m compileall -q app tests` (from `backend`) — passed.
- `python -m pip check` — passed; no broken requirements.
- API import and startup smoke — passed; health endpoint responds and OpenAPI
  exposes upload, file listing, search, ask, and review routes.
- CORS allow-origin integration test — passed.
- `git check-ignore -v backend\\.env` — passed; local environment file is
  ignored. Credential-pattern scan — no API-key-shaped values found.
- No real provider requests were made; LLM responses and provider failures
  are mocked in tests.
- ZIP path-traversal protections were not changed and their tests pass.

### Remaining limitations

- Search results are currently individual matching lines; richer surrounding
  context remains a search-layer limitation.
- Live LLM behavior is not verified without provider credentials.

### Codebase DNA Map

- Added `GET /repositories/{repository_id}/map`. It uses the existing
  extracted repository files to return a deterministic nested directory tree,
  file/folder totals, and extension-based language counts; it does not execute
  uploaded code or call the LLM.
- Added coverage for populated/nested, unknown-extension, empty, and missing
  repositories. Upload, file-list, search, ask, and review contracts remain
  unchanged.

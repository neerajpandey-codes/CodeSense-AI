# CodeSense backend MVP

FastAPI accepts small ZIP uploads, stores extracted source files under a generated repository ID, lists the files, and searches UTF-8 text. Uploaded code is never executed.

## Start on Windows

From the repository root, open PowerShell and run:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If activation is blocked in the current PowerShell window:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Repository files are stored under `backend/data/repositories` by default. Set `CODESENSE_REPOSITORIES_DIR` before starting Uvicorn to use another storage directory.

## API contract

All responses are JSON. Errors use FastAPI's standard `{"detail": "..."}` response.

### `GET /health`

Returns `{"status":"ok","service":"codesense-api"}`. `/api/health` is also kept as an alias for the current frontend.

### `POST /repositories`

Send a `multipart/form-data` upload using the field name `file`. On success, returns HTTP 201:

```json
{
  "repository_id": "generated-uuid",
  "filename": "project.zip",
  "file_count": 12,
  "total_bytes": 48321
}
```

The upload limit is 10 MiB compressed, 20 MiB extracted, 2 MiB per file, 1,000 files, and 2,000 ZIP entries. Unsafe paths, symlinks, special files, encrypted entries, duplicate paths, and malformed ZIPs are rejected. Extracted files are plain data and are never run.

### `GET /repositories/{repository_id}/files`

Returns a sorted file list:

```json
{
  "repository_id": "generated-uuid",
  "files": [{"path": "src/main.py", "size_bytes": 1250}]
}
```

### `GET /repositories/{repository_id}/search?q={text}`

Searches UTF-8 text files for a case-insensitive substring. Binary or non-UTF-8 files are skipped. Matching lines are 1-based; results are capped at 500.

```json
{
  "repository_id": "generated-uuid",
  "query": "TODO",
  "matches": [{"path": "src/main.py", "line_number": 8, "line": "# TODO: handle errors"}],
  "truncated": false
}
```

## Test

With the backend virtual environment active, run from `backend`:

```powershell
python -m unittest discover -s tests -v
```

## Manually test each endpoint

With Uvicorn running in another terminal:

```powershell
curl.exe http://127.0.0.1:8000/health
curl.exe -F "file=@C:\path\to\project.zip" http://127.0.0.1:8000/repositories
curl.exe http://127.0.0.1:8000/repositories/<repository_id>/files
curl.exe --get --data-urlencode "q=TODO" http://127.0.0.1:8000/repositories/<repository_id>/search
```

Copy `repository_id` from the upload response into the final two commands.

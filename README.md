# CodeSense

An AI-powered codebase understanding and code review tool, built as a 3-day hackathon project.

## Initial architecture

- `frontend/`: React, Vite, and Tailwind CSS. In development, Vite proxies `/api` requests to FastAPI.
- `backend/`: FastAPI application. The initial API is `GET /api/health`.
- Later, codebase ingestion, retrieval, and review endpoints can be added behind the same API.

## Prerequisites

- Node.js 20.19+ or 22.12+
- Python 3.10+

## Run on Windows

Open two PowerShell terminals in the repository root.

### Terminal 1: backend

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If PowerShell blocks virtual environment activation, run this once in that terminal and activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

The health endpoint is available at <http://127.0.0.1:8000/api/health>; interactive API docs are at <http://127.0.0.1:8000/docs>.

### Terminal 2: frontend

```powershell
cd frontend
npm install
npm run dev
```

Open the URL printed by Vite (normally <http://localhost:5173>). The page requests `/api/health`; Vite forwards that request to `http://127.0.0.1:8000`.

## Production build

```powershell
cd frontend
npm run build
```

The initial setup is for local development. Production hosting and API deployment configuration can be added when the project needs them.

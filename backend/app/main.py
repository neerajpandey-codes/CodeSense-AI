from __future__ import annotations

import os
import re
import shutil
import stat
import tempfile
import uuid
import zipfile
from io import BytesIO
from pathlib import Path, PurePosixPath

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as ai_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.schemas.repository_map import RepositoryMapResponse
from app.services.repository_map import build_repository_map
from app.services.repository_search import RepositorySearchAdapter

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.3.0", debug=False)
app.state.debug = settings.debug
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)
register_error_handlers(app)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_ZIP_ENTRIES = 2_000
MAX_FILES = 1_000
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_EXTRACTED_BYTES = 20 * 1024 * 1024
MAX_SEARCH_MATCHES = 500
REPOSITORIES_DIR = Path(
    os.environ.get(
        "CODESENSE_REPOSITORIES_DIR",
        Path(__file__).resolve().parents[1] / "data" / "repositories",
    )
)


def _repository_path(repository_id: str) -> Path:
    try:
        canonical_id = str(uuid.UUID(repository_id))
    except (ValueError, AttributeError):
        raise HTTPException(status_code=404, detail="Repository not found") from None
    root = REPOSITORIES_DIR.resolve()
    repository = (root / canonical_id).resolve()
    if repository.parent != root or not repository.is_dir():
        raise HTTPException(status_code=404, detail="Repository not found")
    return repository


def _safe_member_path(member_name: str) -> PurePosixPath:
    normalized = member_name.replace("\\", "/")
    if (
        not normalized
        or normalized.startswith("/")
        or re.match(r"^[a-zA-Z]:", normalized)
        or "\x00" in normalized
    ):
        raise HTTPException(status_code=400, detail="ZIP contains an unsafe path")

    path = PurePosixPath(normalized)
    if (
        not path.parts
        or any(part in ("", ".", "..") for part in path.parts)
        or any(":" in part for part in path.parts)
    ):
        raise HTTPException(status_code=400, detail="ZIP contains an unsafe path")
    reserved_names = {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{n}" for n in range(1, 10)),
        *(f"LPT{n}" for n in range(1, 10)),
    }
    for part in path.parts:
        stem = part.split(".", 1)[0].rstrip(" .").upper()
        if (
            part.endswith((" ", "."))
            or any(ord(character) < 32 or character in '<>"|?*' for character in part)
            or stem in reserved_names
        ):
            raise HTTPException(
                status_code=400, detail="ZIP contains a path that is unsafe on Windows"
            )
    return path


def _extract_zip(contents: bytes, destination: Path) -> tuple[int, int]:
    try:
        archive = zipfile.ZipFile(BytesIO(contents))
    except (zipfile.BadZipFile, OSError):
        raise HTTPException(
            status_code=400, detail="Upload must be a valid ZIP file"
        ) from None

    try:
        infos = archive.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise HTTPException(
                status_code=413,
                detail=f"ZIP may contain at most {MAX_ZIP_ENTRIES} entries",
            )
        files = [info for info in infos if not info.is_dir()]
        if len(files) > MAX_FILES:
            raise HTTPException(
                status_code=413, detail=f"ZIP may contain at most {MAX_FILES} files"
            )

        total_size = 0
        validated: list[tuple[zipfile.ZipInfo, PurePosixPath]] = []
        seen: set[str] = set()
        for info in infos:
            relative = _safe_member_path(
                info.filename.rstrip("/\\") if info.is_dir() else info.filename
            )
            mode = info.external_attr >> 16
            file_type = stat.S_IFMT(mode)
            if stat.S_ISLNK(mode) or (
                file_type and file_type not in (stat.S_IFREG, stat.S_IFDIR)
            ):
                raise HTTPException(
                    status_code=400,
                    detail="ZIP may contain regular files and directories only",
                )
            if info.flag_bits & 0x1:
                raise HTTPException(
                    status_code=400, detail="Encrypted ZIP entries are not supported"
                )
            key = relative.as_posix().casefold()
            if key in seen:
                raise HTTPException(
                    status_code=400, detail="ZIP contains duplicate paths"
                )
            seen.add(key)
            if info.is_dir():
                continue
            if info.file_size > MAX_FILE_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=f"Each file must be at most {MAX_FILE_BYTES} bytes",
                )
            total_size += info.file_size
            if total_size > MAX_EXTRACTED_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=f"Extracted ZIP must be at most {MAX_EXTRACTED_BYTES} bytes",
                )
            validated.append((info, relative))

        file_keys = {relative.as_posix().casefold() for _, relative in validated}
        for _, relative in validated:
            for index in range(1, len(relative.parts)):
                parent_key = (
                    PurePosixPath(*relative.parts[:index]).as_posix().casefold()
                )
                if parent_key in file_keys:
                    raise HTTPException(
                        status_code=400,
                        detail="ZIP file paths conflict with a parent file",
                    )

        # Do not write until every ZIP member has passed validation.
        for info, relative in validated:
            target = destination.joinpath(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            written = 0
            with archive.open(info, "r") as source, target.open("xb") as output:
                while chunk := source.read(64 * 1024):
                    written += len(chunk)
                    if written > MAX_FILE_BYTES or written > info.file_size:
                        raise HTTPException(
                            status_code=413,
                            detail="ZIP entry exceeded its declared size",
                        )
                    output.write(chunk)
            if written != info.file_size:
                raise HTTPException(
                    status_code=400, detail="ZIP entry size did not match its metadata"
                )

        return len(validated), total_size
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError):
        raise HTTPException(status_code=400, detail="ZIP could not be read") from None
    finally:
        archive.close()


@app.get("/health")
@app.get("/api/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "codesense-api"}


@app.post("/repositories", status_code=201)
async def upload_repository(file: UploadFile = File(...)) -> dict[str, object]:
    contents = await file.read(MAX_UPLOAD_BYTES + 1)
    await file.close()
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"ZIP upload must be at most {MAX_UPLOAD_BYTES} bytes",
        )

    REPOSITORIES_DIR.mkdir(parents=True, exist_ok=True)
    repository_id = str(uuid.uuid4())
    staging = Path(tempfile.mkdtemp(prefix="upload-", dir=REPOSITORIES_DIR))
    try:
        file_count, total_bytes = _extract_zip(contents, staging)
        destination = REPOSITORIES_DIR / repository_id
        staging.replace(destination)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    return {
        "repository_id": repository_id,
        "filename": file.filename,
        "file_count": file_count,
        "total_bytes": total_bytes,
    }


@app.get("/repositories/{repository_id}/files")
async def list_repository_files(repository_id: str) -> dict[str, object]:
    root = _repository_path(repository_id)
    files = [
        {"path": path.relative_to(root).as_posix(), "size_bytes": path.stat().st_size}
        for path in root.rglob("*")
        if path.is_file() and not path.is_symlink()
    ]
    files.sort(key=lambda item: str(item["path"]).casefold())
    return {"repository_id": repository_id, "files": files}


@app.get("/repositories/{repository_id}/map", response_model=RepositoryMapResponse)
async def get_repository_map(repository_id: str) -> RepositoryMapResponse:
    root = _repository_path(repository_id)
    file_paths = [
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and not path.is_symlink()
    ]
    return build_repository_map(repository_id, file_paths)


@app.get("/repositories/{repository_id}/search")
async def search_repository(
    repository_id: str,
    q: str = Query(min_length=1, max_length=200),
) -> dict[str, object]:
    root = _repository_path(repository_id)
    needle = q.casefold()
    matches: list[dict[str, object]] = []
    truncated = False

    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix().casefold()):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for line_number, line in enumerate(content.splitlines(), start=1):
            if needle in line.casefold():
                if len(matches) == MAX_SEARCH_MATCHES:
                    truncated = True
                    break
                matches.append(
                    {
                        "path": path.relative_to(root).as_posix(),
                        "line_number": line_number,
                        "line": line[:1_000],
                    }
                )
        if truncated:
            break

    return {
        "repository_id": repository_id,
        "query": q,
        "matches": matches,
        "truncated": truncated,
    }


app.include_router(ai_router)
app.state.repository_search = RepositorySearchAdapter(search_repository)

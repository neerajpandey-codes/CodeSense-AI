from __future__ import annotations

import os
import re
import shutil
import stat
import tempfile
import time
import uuid
from collections import defaultdict, deque
import zipfile
from io import BytesIO
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlparse
from urllib.request import Request, urlopen

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi import Request as FastAPIRequest
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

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

# The public demo spends the owner's LLM quota, so cap the expensive
# endpoints per visitor IP. In-memory is fine for a single instance;
# limits are generous for a human trying the demo, tight for a script.
RATE_LIMIT_WINDOW_SECONDS = 600
RATE_LIMITS = (
    ("/ask", 15),
    ("/review", 15),
    ("/repositories/github", 20),
    ("/repositories", 60),
)
_rate_limit_hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)


@app.middleware("http")
async def rate_limit_expensive_endpoints(request: FastAPIRequest, call_next):
    if request.method == "POST":
        limit = next(
            (n for suffix, n in RATE_LIMITS if request.url.path.endswith(suffix)),
            None,
        )
        if limit is not None:
            forwarded = request.headers.get("x-forwarded-for", "")
            client_ip = (
                forwarded.split(",")[0].strip()
                or (request.client.host if request.client else "unknown")
            )
            key = (client_ip, request.url.path.rsplit("/", 1)[-1])
            now = time.monotonic()
            hits = _rate_limit_hits[key]
            while hits and hits[0] <= now - RATE_LIMIT_WINDOW_SECONDS:
                hits.popleft()
            if len(hits) >= limit:
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Demo limit reached for now. "
                        "Please wait a few minutes and try again."
                    },
                )
            hits.append(now)
    return await call_next(request)


MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_ZIP_ENTRIES = 4_000
MAX_FILES = 2_000
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_EXTRACTED_BYTES = 50 * 1024 * 1024
MAX_SEARCH_MATCHES = 500
GITHUB_DOWNLOAD_TIMEOUT_SECONDS = 30
# Dependency folders and secret files are never useful for code analysis, and
# including them was the classic way a demo ZIP blew past the size limits.
IGNORED_DIRECTORIES = {"node_modules", ".venv", "venv", "__pycache__", ".git"}
IGNORED_FILENAMES = {"id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"}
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


def _mb(byte_count: int) -> str:
    return f"{byte_count // (1024 * 1024)} MB"


def _is_ignored_path(relative: PurePosixPath) -> bool:
    parts = [part.casefold() for part in relative.parts]
    if any(part in IGNORED_DIRECTORIES for part in parts[:-1]):
        return True
    filename = parts[-1] if parts else ""
    if filename in IGNORED_FILENAMES or filename.endswith((".pem", ".key")):
        return True
    # Real .env files hold secrets; examples/templates are safe and useful.
    if filename == ".env" or (
        filename.startswith(".env.")
        and not filename.endswith((".example", ".sample", ".template"))
    ):
        return True
    return False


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


def _extract_zip(
    contents: bytes, destination: Path, *, strip_common_top_level: bool = False
) -> tuple[int, int]:
    try:
        archive = zipfile.ZipFile(BytesIO(contents))
    except (zipfile.BadZipFile, OSError):
        raise HTTPException(
            status_code=400,
            detail=(
                "Upload must be a valid ZIP file. If this is a GitHub "
                "repository, paste its URL in the GitHub box instead."
            ),
        ) from None

    try:
        infos = archive.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"ZIP may contain at most {MAX_ZIP_ENTRIES:,} entries "
                    f"(this one has {len(infos):,}). Remove node_modules/.venv "
                    "and zip the project again."
                ),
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
            if info.is_dir() or _is_ignored_path(relative):
                continue
            if len(validated) >= MAX_FILES:
                raise HTTPException(
                    status_code=413,
                    detail=(
                        f"Repository may contain at most {MAX_FILES:,} files "
                        "after excluding node_modules/.venv."
                    ),
                )
            if info.file_size > MAX_FILE_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=(
                        f"File '{relative.as_posix()[:120]}' is larger than "
                        f"the {_mb(MAX_FILE_BYTES)} per-file limit."
                    ),
                )
            total_size += info.file_size
            if total_size > MAX_EXTRACTED_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=(
                        f"Extracted repository must be at most "
                        f"{_mb(MAX_EXTRACTED_BYTES)}."
                    ),
                )
            validated.append((info, relative))

        if strip_common_top_level and validated and all(
            len(relative.parts) > 1 for _, relative in validated
        ):
            top_levels = {relative.parts[0] for _, relative in validated}
            if len(top_levels) == 1:
                validated = [
                    (info, PurePosixPath(*relative.parts[1:]))
                    for info, relative in validated
                ]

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


def _store_repository_zip(
    contents: bytes,
    *,
    filename: str,
    source: str,
    strip_common_top_level: bool = False,
) -> dict[str, object]:
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Repository ZIP must be at most {_mb(MAX_UPLOAD_BYTES)}. "
                "Remove node_modules/.venv and try again."
            ),
        )

    REPOSITORIES_DIR.mkdir(parents=True, exist_ok=True)
    repository_id = str(uuid.uuid4())
    staging = Path(tempfile.mkdtemp(prefix="upload-", dir=REPOSITORIES_DIR))
    try:
        file_count, total_bytes = _extract_zip(
            contents, staging, strip_common_top_level=strip_common_top_level
        )
        destination = REPOSITORIES_DIR / repository_id
        staging.replace(destination)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    return {
        "repository_id": repository_id,
        "filename": filename,
        "source": source,
        "file_count": file_count,
        "total_bytes": total_bytes,
    }


@app.post("/repositories", status_code=201)
async def upload_repository(file: UploadFile = File(...)) -> dict[str, object]:
    contents = await file.read(MAX_UPLOAD_BYTES + 1)
    await file.close()
    return _store_repository_zip(
        contents, filename=file.filename or "repository.zip", source="zip"
    )


class GitHubRepositoryRequest(BaseModel):
    url: str = Field(min_length=1, max_length=500)
    ref: str | None = Field(default=None, max_length=200)


def _parse_github_url(raw_url: str) -> tuple[str, str, str | None]:
    """Return (owner, repo, ref) for a public github.com repository URL."""
    url = raw_url.strip()
    ssh_match = re.match(r"^git@github\.com:([^/]+)/(.+?)(?:\.git)?$", url)
    if ssh_match:
        owner, repo = ssh_match.group(1), ssh_match.group(2)
        ref = None
    else:
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in (
            "github.com",
            "www.github.com",
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    "Paste a GitHub repository URL like "
                    "https://github.com/owner/repository"
                ),
            )
        if parsed.username or parsed.password or parsed.port:
            raise HTTPException(
                status_code=422, detail="GitHub URL must not contain credentials."
            )
        segments = [unquote(part) for part in parsed.path.split("/") if part]
        if len(segments) < 2:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Paste a GitHub repository URL like "
                    "https://github.com/owner/repository"
                ),
            )
        owner, repo = segments[0], segments[1]
        if repo.endswith(".git"):
            repo = repo[: -len(".git")]
        ref = None
        if len(segments) > 2:
            if segments[2] == "tree" and len(segments) > 3:
                ref = "/".join(segments[3:])
            else:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "Paste the repository root URL "
                        "(https://github.com/owner/repository), optionally "
                        "with /tree/<branch>."
                    ),
                )

    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", owner):
        raise HTTPException(status_code=422, detail="Invalid GitHub owner name.")
    if repo in (".", "..") or not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", repo):
        raise HTTPException(status_code=422, detail="Invalid GitHub repository name.")
    return owner, repo, ref


def _validate_ref(ref: str | None) -> str | None:
    if ref is None:
        return None
    ref = ref.strip()
    if (
        not ref
        or len(ref) > 200
        or not re.fullmatch(r"[A-Za-z0-9._/-]+", ref)
        or ".." in ref
        or "//" in ref
        or ref.startswith(("/", "-", "."))
        or ref.endswith(("/", "."))
    ):
        raise HTTPException(status_code=422, detail="Invalid branch or tag name.")
    return ref


def _download_github_zip(owner: str, repo: str, ref: str | None) -> bytes:
    # Download the codeload ZIP archive; never shell out to git with user input.
    archive_ref = quote(ref or "HEAD", safe="/")
    download_url = (
        f"https://codeload.github.com/{quote(owner)}/{quote(repo)}"
        f"/zip/{archive_ref}"
    )
    request = Request(
        download_url,
        headers={"User-Agent": "CodeSense-AI/0.3", "Accept": "application/zip"},
    )
    try:
        with urlopen(request, timeout=GITHUB_DOWNLOAD_TIMEOUT_SECONDS) as response:
            chunks: list[bytes] = []
            total = 0
            while chunk := response.read(64 * 1024):
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            f"GitHub repository archive is larger than "
                            f"{_mb(MAX_UPLOAD_BYTES)}. Upload a ZIP without "
                            "node_modules/.venv instead."
                        ),
                    )
                chunks.append(chunk)
    except HTTPError as exc:
        if exc.code == 404:
            raise HTTPException(
                status_code=404,
                detail=(
                    "GitHub repository not found. Check the URL and branch — "
                    "private repositories cannot be imported this way; make "
                    "the repo public or upload a ZIP."
                ),
            ) from None
        if exc.code == 429:
            raise HTTPException(
                status_code=429,
                detail="GitHub rate limit hit. Wait a few minutes and try again.",
            ) from None
        raise HTTPException(
            status_code=502,
            detail=(
                f"GitHub refused the download (HTTP {exc.code}). The repo may "
                "be private or rate-limited; make it public or upload a ZIP."
            ),
        ) from None
    except (URLError, TimeoutError, OSError):
        raise HTTPException(
            status_code=502,
            detail="Could not reach GitHub to download the repository. Try again.",
        ) from None

    contents = b"".join(chunks)
    if not contents.startswith(b"PK"):
        raise HTTPException(
            status_code=502, detail="GitHub did not return a ZIP archive."
        )
    return contents


@app.post("/repositories/github", status_code=201)
def import_github_repository(
    payload: GitHubRepositoryRequest,
) -> dict[str, object]:
    owner, repo, url_ref = _parse_github_url(payload.url)
    ref = _validate_ref(payload.ref or url_ref)
    contents = _download_github_zip(owner, repo, ref)
    result = _store_repository_zip(
        contents,
        filename=f"{owner}/{repo}",
        source="github",
        strip_common_top_level=True,
    )
    result["source_url"] = f"https://github.com/{owner}/{repo}"
    result["ref"] = ref or "HEAD"
    return result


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


_MAP_CONTENT_MAX_FILE_BYTES = 512 * 1024
_MAP_CONTENT_MAX_TOTAL_BYTES = 8 * 1024 * 1024
_MAP_BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip",
    ".gz", ".tar", ".woff", ".woff2", ".ttf", ".eot", ".mp3", ".mp4",
    ".traineddata", ".bin", ".exe", ".dll", ".so", ".pyc",
}


def _read_map_contents(root: Path, file_paths: list[str]) -> dict[str, str]:
    """Read text contents for dependency extraction, skipping binary,
    oversized, and secret files. Imported code is read as data only."""
    contents: dict[str, str] = {}
    total = 0
    for relative in file_paths:
        pure = PurePosixPath(relative)
        name = pure.name.casefold()
        if pure.suffix.casefold() in _MAP_BINARY_EXTENSIONS:
            continue
        if name == ".env" or name.endswith((".pem", ".key")):
            continue
        path = root / relative
        try:
            size = path.stat().st_size
            if size > _MAP_CONTENT_MAX_FILE_BYTES:
                continue
            if total + size > _MAP_CONTENT_MAX_TOTAL_BYTES:
                break
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw:
            continue
        total += size
        contents[relative] = raw.decode("utf-8", errors="ignore")
    return contents


@app.get("/repositories/{repository_id}/map", response_model=RepositoryMapResponse)
async def get_repository_map(repository_id: str) -> RepositoryMapResponse:
    root = _repository_path(repository_id)
    file_paths = [
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and not path.is_symlink()
    ]
    contents = _read_map_contents(root, file_paths)
    return build_repository_map(repository_id, file_paths, contents)


@app.get("/repositories/{repository_id}/search")
async def search_repository(
    repository_id: str,
    q: str = Query(min_length=1, max_length=200),
    context_lines: int = Query(default=0, ge=0, le=20),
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
        lines = content.splitlines()
        for line_number, line in enumerate(lines, start=1):
            if needle in line.casefold():
                if len(matches) == MAX_SEARCH_MATCHES:
                    truncated = True
                    break
                match: dict[str, object] = {
                    "path": path.relative_to(root).as_posix(),
                    "line_number": line_number,
                    "line": line[:1_000],
                }
                if context_lines:
                    # The Ask/review flow needs the code around a match, not
                    # just the matching line, to answer where something is
                    # handled. Public search stays line-only by default.
                    start = max(1, line_number - context_lines)
                    end = min(len(lines), line_number + context_lines)
                    match["context_start_line"] = start
                    match["context_end_line"] = end
                    match["context"] = "\n".join(lines[start - 1 : end])[:4_000]
                matches.append(match)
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

# In production the same service serves the built frontend, so the site and
# API share one origin and no separate frontend host or CORS setup is needed.
# Locally, Vite serves the frontend and this mount simply does not exist.
FRONTEND_DIST_DIR = Path(
    os.environ.get(
        "FRONTEND_DIST_DIR",
        Path(__file__).resolve().parents[2] / "dist",
    )
)
if (FRONTEND_DIST_DIR / "index.html").is_file():
    app.mount(
        "/",
        StaticFiles(directory=FRONTEND_DIST_DIR, html=True),
        name="frontend",
    )

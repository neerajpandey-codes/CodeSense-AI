"""Repository structure + flowchart dependency map.

The structure tree is deterministic (folders/files/languages). On top of it
this module extracts a real dependency graph from file contents:

- Python imports via ``ast`` (absolute ``app.xxx`` style and relative imports),
  resolved against the repository's own files.
- TypeScript/JavaScript/HTML/CSS relative imports, resolved with common
  extensions and ``index.*`` files.
- Frontend API calls (fetch/axios URLs) matched to the backend files that
  define those routes.
- A few external nodes (GitHub repo input, LLM API, database) only when the
  code shows evidence of them.

Nothing is hardcoded to a specific repository; unresolvable imports
(stdlib / third-party packages) simply produce no edge.
"""

from __future__ import annotations

import ast
import re
from collections import Counter, defaultdict
from pathlib import PurePosixPath

from app.schemas.repository_map import (
    FlowEdge,
    FlowGroup,
    FlowNode,
    LanguageSummary,
    RepositoryMapDirectory,
    RepositoryMapFile,
    RepositoryMapNode,
    RepositoryMapResponse,
    RepositoryMapSummary,
)

_LANGUAGE_BY_EXTENSION = {
    ".c": "C",
    ".cc": "C++",
    ".cpp": "C++",
    ".cs": "C#",
    ".css": "CSS",
    ".go": "Go",
    ".html": "HTML",
    ".java": "Java",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".json": "JSON",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".md": "Markdown",
    ".php": "PHP",
    ".py": "Python",
    ".rb": "Ruby",
    ".rs": "Rust",
    ".sh": "Shell",
    ".sql": "SQL",
    ".svg": "SVG",
    ".swift": "Swift",
    ".toml": "TOML",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".xml": "XML",
    ".yaml": "YAML",
    ".yml": "YAML",
}
_UNKNOWN_LANGUAGE = "Unknown"

MAX_FLOW_NODES = 120
MAX_FLOW_EDGES = 400

_CONFIG_NAMES = {
    "dockerfile",
    "render.yaml",
    "render.yml",
    "docker-compose.yml",
    "docker-compose.yaml",
    "vercel.json",
    "package.json",
    "package-lock.json",
    "tsconfig.json",
    "requirements.txt",
    "pyproject.toml",
    ".gitignore",
    ".dockerignore",
    ".env.example",
    "vite.config.ts",
    "vite.config.js",
    "next.config.js",
    "tailwind.config.js",
}
_FRONTEND_EXTENSIONS = {".tsx", ".jsx", ".css", ".html", ".vue", ".svelte"}
_JS_EXTENSIONS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
_RESOLVE_EXTENSIONS = [
    "",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".css",
    ".json",
    ".html",
    ".py",
]
_DESCRIPTION_BY_NAME = {
    "main.py": "FastAPI app / entry point",
    "app.py": "Application entry point",
    "routes.py": "API routes",
    "api.py": "API layer",
    "main.tsx": "Frontend entry point",
    "main.ts": "Frontend entry point",
    "index.tsx": "Frontend entry point",
    "index.html": "HTML entry page",
    "app.tsx": "Main UI component",
    "app.jsx": "Main UI component",
    "styles.css": "Global styles",
    "index.css": "Global styles",
    "config.py": "Configuration",
    "settings.py": "Configuration",
    "errors.py": "Error handling",
    "llm_service.py": "LLM client service",
    "repository_map.py": "Codebase map builder",
    "repository_search.py": "Snippet search service",
    "dockerfile": "Container build",
    "render.yaml": "Render deploy config",
    "package.json": "JS dependencies & scripts",
    "requirements.txt": "Python dependencies",
    "readme.md": "Documentation",
    "__init__.py": "Package marker",
}


def build_repository_map(
    repository_id: str,
    file_paths: list[str],
    file_contents: dict[str, str] | None = None,
) -> RepositoryMapResponse:
    """Build a deterministic view of already-extracted repository files."""
    root: dict[str, object] = {}
    language_counts: Counter[str] = Counter()
    folders: set[str] = set()

    for path in sorted(file_paths, key=str.casefold):
        parts = PurePosixPath(path).parts
        current = root
        for index, part in enumerate(parts[:-1]):
            folder_path = PurePosixPath(*parts[: index + 1]).as_posix()
            folders.add(folder_path)
            child = current.setdefault(part, {})
            if not isinstance(child, dict):
                raise ValueError(
                    "A repository path cannot be both a file and directory"
                )
            current = child
        language = language_for_path(path)
        language_counts[language] += 1
        current[parts[-1]] = (path, language)

    structure = _build_nodes(root, ())
    languages = [
        LanguageSummary(name=name, file_count=count)
        for name, count in sorted(
            language_counts.items(), key=lambda item: item[0].casefold()
        )
    ]
    nodes, edges, groups = _build_flow_graph(file_paths, file_contents or {})
    return RepositoryMapResponse(
        repository_id=repository_id,
        summary=RepositoryMapSummary(
            total_files=len(file_paths),
            total_folders=len(folders),
            languages=languages,
        ),
        structure=structure,
        nodes=nodes,
        edges=edges,
        groups=groups,
    )


def language_for_path(path: str) -> str:
    extension = PurePosixPath(path).suffix.casefold()
    return _LANGUAGE_BY_EXTENSION.get(extension, _UNKNOWN_LANGUAGE)


def _build_nodes(
    entries: dict[str, object], parent_parts: tuple[str, ...]
) -> list[RepositoryMapNode]:
    nodes: list[RepositoryMapNode] = []
    for name in sorted(entries, key=str.casefold):
        value = entries[name]
        if isinstance(value, dict):
            path = PurePosixPath(*parent_parts, name).as_posix()
            nodes.append(
                RepositoryMapDirectory(
                    path=path,
                    children=_build_nodes(value, (*parent_parts, name)),
                )
            )
        else:
            file_path, language = value
            nodes.append(RepositoryMapFile(path=file_path, language=language))
    return nodes


# --------------------------------------------------------------------------
# Flowchart dependency graph
# --------------------------------------------------------------------------


def _kind_for_path(path: str) -> str:
    pure = PurePosixPath(path)
    parts = [part.casefold() for part in pure.parts]
    name = parts[-1]
    extension = pure.suffix.casefold()

    if (
        any(part in {"tests", "test", "__tests__", "spec"} for part in parts[:-1])
        or name.startswith("test_")
        or name.endswith(("_test.py", ".test.ts", ".test.tsx", ".test.js", ".spec.ts"))
    ):
        return "test"
    if name in _CONFIG_NAMES or extension in {".yaml", ".yml", ".toml"}:
        return "config"
    if any(part in {"schemas", "schema", "models", "dto", "dtos"} for part in parts[:-1]):
        return "schema"
    if extension in _FRONTEND_EXTENSIONS or any(
        part in {"frontend", "components", "pages", "views"} for part in parts[:-1]
    ):
        return "frontend"
    if parts[0] == "src" and extension in _JS_EXTENSIONS:
        return "frontend"
    if any(part in {"services", "service", "core", "utils", "helpers", "lib"} for part in parts[:-1]):
        return "service"
    if extension == ".py" or any(
        part in {"backend", "api", "server"} for part in parts[:-1]
    ):
        return "backend"
    if extension in _JS_EXTENSIONS:
        return "frontend"
    return "other"


def _group_for_path(path: str) -> str:
    parent = PurePosixPath(path).parent.as_posix()
    return parent if parent not in {"", "."} else "."


def _description_for(path: str, kind: str, content: str) -> str:
    name = PurePosixPath(path).name.casefold()
    if name in _DESCRIPTION_BY_NAME:
        return _DESCRIPTION_BY_NAME[name]
    if kind == "schema":
        return f"{PurePosixPath(path).stem.replace('_', ' ').title()} schema"
    if kind == "test":
        return "Tests"
    if content:
        if path.endswith(".py"):
            try:
                docstring = ast.get_docstring(ast.parse(content))
            except (SyntaxError, ValueError):
                docstring = None
            if docstring:
                first = docstring.strip().splitlines()[0].strip()
                if first:
                    return first[:70]
        for line in content.splitlines()[:12]:
            stripped = line.strip()
            for prefix in ("//", "#", "/*", "*"):
                if stripped.startswith(prefix):
                    text = stripped[len(prefix):].strip(" */")
                    if len(text) >= 8 and not text.startswith(("!", "import", "from")):
                        return text[:70]
                    break
    language = language_for_path(path)
    return f"{language} {kind} file" if kind != "other" else f"{language} file"


def _build_flow_graph(
    file_paths: list[str], contents: dict[str, str]
) -> tuple[list[FlowNode], list[FlowEdge], list[FlowGroup]]:
    if not file_paths:
        return [], [], []

    path_set = set(file_paths)
    nodes: dict[str, FlowNode] = {}
    for path in file_paths:
        kind = _kind_for_path(path)
        nodes[path] = FlowNode(
            id=path,
            label=PurePosixPath(path).name,
            path=path,
            group=_group_for_path(path),
            language=language_for_path(path),
            kind=kind,  # type: ignore[arg-type]
            description=_description_for(path, kind, contents.get(path, "")),
        )

    raw_edges: list[FlowEdge] = []
    raw_edges.extend(_python_import_edges(file_paths, contents, nodes))
    raw_edges.extend(_js_import_edges(file_paths, contents, path_set, nodes))
    raw_edges.extend(_html_edges(file_paths, contents, path_set))
    raw_edges.extend(_api_call_edges(file_paths, contents, nodes))
    raw_edges.extend(_deploy_edges(file_paths, contents, nodes))
    external_nodes, external_edges = _external_nodes_and_edges(
        file_paths, contents, nodes
    )
    nodes.update(external_nodes)
    raw_edges.extend(external_edges)

    nodes, edges = _aggregate(nodes, raw_edges)
    edges = _dedupe_edges(edges)[:MAX_FLOW_EDGES]

    groups = _build_groups(nodes)
    ordered_nodes = sorted(
        nodes.values(), key=lambda n: (n.group.casefold(), n.label.casefold())
    )
    return ordered_nodes, edges, groups


def _edge(
    source: str, target: str, label: str, kind: str, nodes: dict[str, FlowNode]
) -> FlowEdge | None:
    if source == target:
        return None
    if source not in nodes and not source.startswith("external:"):
        return None
    if target not in nodes and not target.startswith("external:"):
        return None
    return FlowEdge(source=source, target=target, label=label, kind=kind)  # type: ignore[arg-type]


def _import_edge_kind(source: str, target: str, nodes: dict[str, FlowNode]) -> tuple[str, str]:
    source_kind = nodes[source].kind if source in nodes else "other"
    target_kind = nodes[target].kind if target in nodes else "other"
    if source_kind == "test":
        return "tests", "tests"
    if target_kind == "schema":
        return "schema", "schema"
    return "import", "import"


# --- Python imports --------------------------------------------------------


def _python_module_index(file_paths: list[str]) -> dict[tuple[str, ...], str]:
    """Map every dotted suffix of a .py path to the file, e.g.
    backend/app/services/llm_service.py is reachable as
    (app, services, llm_service), (services, llm_service), (llm_service,).
    The candidate with the fewest extra leading parts wins."""
    index: dict[tuple[str, ...], str] = {}
    for path in file_paths:
        if not path.endswith(".py"):
            continue
        parts = list(PurePosixPath(path).parts)
        stem = parts[-1][:-3]
        module_parts = parts[:-1] + ([] if stem == "__init__" else [stem])
        if not module_parts:
            continue
        for start in range(len(module_parts)):
            key = tuple(module_parts[start:])
            existing = index.get(key)
            if existing is None or len(PurePosixPath(path).parts) < len(
                PurePosixPath(existing).parts
            ):
                index[key] = path
    return index


def _resolve_python_module(
    module_parts: tuple[str, ...], index: dict[tuple[str, ...], str]
) -> str | None:
    if not module_parts:
        return None
    if module_parts in index:
        return index[module_parts]
    # e.g. import app.services.llm_service where only services/llm_service.py
    # exists under some prefix: try dropping leading parts.
    for start in range(1, len(module_parts)):
        candidate = module_parts[start:]
        if candidate in index:
            return index[candidate]
    return None


def _python_import_edges(
    file_paths: list[str],
    contents: dict[str, str],
    nodes: dict[str, FlowNode],
) -> list[FlowEdge]:
    index = _python_module_index(file_paths)
    edges: list[FlowEdge] = []
    for path in file_paths:
        if not path.endswith(".py") or path not in contents:
            continue
        try:
            tree = ast.parse(contents[path])
        except (SyntaxError, ValueError):
            continue
        package_parts = list(PurePosixPath(path).parts[:-1])
        for node in ast.walk(tree):
            targets: list[str] = []
            if isinstance(node, ast.Import):
                for alias in node.names:
                    resolved = _resolve_python_module(
                        tuple(alias.name.split(".")), index
                    )
                    if resolved:
                        targets.append(resolved)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    keep = len(package_parts) - (node.level - 1)
                    base = package_parts[:keep] if keep > 0 else []
                    module_parts = tuple(
                        base + (node.module.split(".") if node.module else [])
                    )
                else:
                    module_parts = tuple(node.module.split(".")) if node.module else ()
                resolved = _resolve_python_module(module_parts, index)
                if resolved:
                    targets.append(resolved)
                # from package import submodule -> package/submodule.py
                for alias in node.names:
                    sub = _resolve_python_module(module_parts + (alias.name,), index)
                    if sub and sub != resolved:
                        targets.append(sub)
            for target in targets:
                label, kind = _import_edge_kind(path, target, nodes)
                edge = _edge(path, target, label, kind, nodes)
                if edge:
                    edges.append(edge)
    return edges


# --- JS/TS/HTML/CSS imports -------------------------------------------------

_JS_IMPORT_RE = re.compile(
    r"""(?:import|export)\s+(?:[^'"]*?\s+from\s+)?['"]([^'"]+)['"]"""
    r"""|require\(\s*['"]([^'"]+)['"]\s*\)"""
    r"""|import\(\s*['"]([^'"]+)['"]\s*\)"""
)
_CSS_IMPORT_RE = re.compile(r"""@import\s+(?:url\()?['"]([^'"]+)['"]""")
_HTML_REF_RE = re.compile(r"""(?:src|href)\s*=\s*['"]([^'"]+)['"]""")


def _resolve_relative(source: str, specifier: str, path_set: set[str]) -> str | None:
    if specifier.startswith("@/"):
        base = PurePosixPath("src") / specifier[2:]
    elif specifier.startswith("/"):
        base = PurePosixPath(specifier.lstrip("/"))
    elif specifier.startswith("."):
        base = PurePosixPath(source).parent / specifier
    else:
        return None  # bare package import (react, axios, ...)
    parts: list[str] = []
    for part in base.parts:
        if part == "..":
            if parts:
                parts.pop()
        elif part not in {".", ""}:
            parts.append(part)
    normalized = "/".join(parts)
    for extension in _RESOLVE_EXTENSIONS:
        candidate = normalized + extension
        if candidate in path_set:
            return candidate
    for extension in _RESOLVE_EXTENSIONS[1:]:
        candidate = f"{normalized}/index{extension}"
        if candidate in path_set:
            return candidate
    return None


def _js_import_edges(
    file_paths: list[str],
    contents: dict[str, str],
    path_set: set[str],
    nodes: dict[str, FlowNode],
) -> list[FlowEdge]:
    edges: list[FlowEdge] = []
    for path in file_paths:
        extension = PurePosixPath(path).suffix.casefold()
        if path not in contents:
            continue
        specifiers: list[str] = []
        if extension in _JS_EXTENSIONS:
            for match in _JS_IMPORT_RE.finditer(contents[path]):
                specifiers.append(next(g for g in match.groups() if g))
        elif extension == ".css":
            specifiers.extend(_CSS_IMPORT_RE.findall(contents[path]))
        else:
            continue
        for specifier in specifiers:
            target = _resolve_relative(path, specifier, path_set)
            if target:
                label, kind = _import_edge_kind(path, target, nodes)
                edge = _edge(path, target, label, kind, nodes)
                if edge:
                    edges.append(edge)
    return edges


def _html_edges(
    file_paths: list[str], contents: dict[str, str], path_set: set[str]
) -> list[FlowEdge]:
    edges: list[FlowEdge] = []
    for path in file_paths:
        if not path.endswith(".html") or path not in contents:
            continue
        for specifier in _HTML_REF_RE.findall(contents[path]):
            if specifier.startswith(("http://", "https://", "data:", "#")):
                continue
            target = _resolve_relative(path, specifier, path_set)
            if target and target != path:
                edges.append(
                    FlowEdge(source=path, target=target, label="loads", kind="import")
                )
    return edges


# --- Frontend -> backend API calls ------------------------------------------

_ROUTE_RE = re.compile(
    r"""@\w+\.(?:get|post|put|patch|delete)\(\s*['"]([^'"]+)['"]"""
)
_API_TOKEN_RE = re.compile(r"/(repositories|health|map|ask|review|api)\b")
_API_WORD_RE = re.compile(r"""['"`](ask|review)['"`]""")


def _api_call_edges(
    file_paths: list[str], contents: dict[str, str], nodes: dict[str, FlowNode]
) -> list[FlowEdge]:
    route_files: dict[str, set[str]] = defaultdict(set)
    for path in file_paths:
        if not path.endswith(".py") or path not in contents:
            continue
        if nodes[path].kind == "test":
            continue
        for route in _ROUTE_RE.findall(contents[path]):
            for segment in route.split("/"):
                segment = segment.strip("{}")
                if segment:
                    route_files[segment].add(path)

    edges: list[FlowEdge] = []
    for path in file_paths:
        extension = PurePosixPath(path).suffix.casefold()
        if extension not in _JS_EXTENSIONS | {".html"} or path not in contents:
            continue
        content = contents[path]
        if "fetch(" not in content and "axios" not in content:
            continue
        tokens = set(_API_TOKEN_RE.findall(content))
        tokens.update(_API_WORD_RE.findall(content))
        labels_by_target: dict[str, set[str]] = defaultdict(set)
        for token in tokens:
            for target in route_files.get(token, set()):
                labels_by_target[target].add(token)
        for target, matched in labels_by_target.items():
            specific = sorted(matched - {"repositories", "api"})
            label = f"{' / '.join(specific)} API" if specific else "API call"
            edge = _edge(path, target, label, "api", nodes)
            if edge:
                edges.append(edge)
    return edges


# --- Deploy / serves ---------------------------------------------------------


def _deploy_edges(
    file_paths: list[str], contents: dict[str, str], nodes: dict[str, FlowNode]
) -> list[FlowEdge]:
    backend_entry = next(
        (p for p in file_paths if PurePosixPath(p).name == "main.py"), None
    )
    frontend_entry = next(
        (
            p
            for p in file_paths
            if PurePosixPath(p).name in {"main.tsx", "index.html", "App.tsx"}
        ),
        None,
    )
    edges: list[FlowEdge] = []
    for path in file_paths:
        name = PurePosixPath(path).name.casefold()
        if name in {
            "dockerfile",
            "render.yaml",
            "render.yml",
            "docker-compose.yml",
            "docker-compose.yaml",
        }:
            target = backend_entry or frontend_entry
            if target:
                edge = _edge(path, target, "deploys", "deploy", nodes)
                if edge:
                    edges.append(edge)
        elif name == "vercel.json" and frontend_entry:
            edge = _edge(path, frontend_entry, "deploys", "deploy", nodes)
            if edge:
                edges.append(edge)
    if backend_entry and frontend_entry and "StaticFiles" in contents.get(
        backend_entry, ""
    ):
        edge = _edge(backend_entry, frontend_entry, "serves", "deploy", nodes)
        if edge:
            edges.append(edge)
    return edges


# --- External nodes ----------------------------------------------------------

_LLM_EVIDENCE_RE = re.compile(
    r"from openai import|import openai|AsyncOpenAI|OpenAI\(|groq|anthropic|"
    r"llm_api_key|LLM_API_KEY",
    re.IGNORECASE,
)
_LLM_CLIENT_RE = re.compile(
    r"^\s*(?:from|import)\s+(?:openai|groq|anthropic)\b|AsyncOpenAI\(|OpenAI\(",
    re.IGNORECASE | re.MULTILINE,
)
_DB_EVIDENCE_RE = re.compile(
    r"^\s*(?:from|import)\s+(?:supabase|sqlalchemy|psycopg2?|pymongo|prisma)\b"
    r"|create_client\(|create_engine\(",
    re.IGNORECASE | re.MULTILINE,
)


def _external_nodes_and_edges(
    file_paths: list[str], contents: dict[str, str], nodes: dict[str, FlowNode]
) -> tuple[dict[str, FlowNode], list[FlowEdge]]:
    external: dict[str, FlowNode] = {}
    edges: list[FlowEdge] = []

    github = FlowNode(
        id="external:github",
        label="GitHub Repo",
        path="",
        group="external-input",
        language="External",
        kind="external",
        description="Imported repository (input)",
    )
    external[github.id] = github
    entry = next(
        (
            p
            for preferred in ("index.html", "main.tsx", "App.tsx", "main.py")
            for p in file_paths
            if PurePosixPath(p).name == preferred
        ),
        file_paths[0] if file_paths else None,
    )
    if entry:
        edges.append(
            FlowEdge(
                source=github.id, target=entry, label="imported repo", kind="external"
            )
        )

    llm_sources = [
        p
        for p in file_paths
        if p.endswith(".py")
        and nodes[p].kind != "test"
        and _LLM_EVIDENCE_RE.search(contents.get(p, ""))
    ]
    client_sources = [
        p
        for p in llm_sources
        if "llm" in PurePosixPath(p).name.casefold()
        or _LLM_CLIENT_RE.search(contents.get(p, ""))
    ] or llm_sources[:2]
    if client_sources:
        llm = FlowNode(
            id="external:llm",
            label="LLM API",
            path="",
            group="external-services",
            language="External",
            kind="external",
            description="Groq / OpenAI-compatible API",
        )
        external[llm.id] = llm
        for source in client_sources[:3]:
            edges.append(
                FlowEdge(source=source, target=llm.id, label="LLM API", kind="external")
            )

    db_sources = [
        p
        for p in file_paths
        if PurePosixPath(p).suffix.casefold() in {".py", ".ts", ".tsx", ".js"}
        and _DB_EVIDENCE_RE.search(contents.get(p, ""))
        and nodes[p].kind != "test"
    ]
    if db_sources:
        database = FlowNode(
            id="external:database",
            label="Database",
            path="",
            group="external-services",
            language="External",
            kind="external",
            description="Database / Supabase",
        )
        external[database.id] = database
        for source in db_sources[:3]:
            edges.append(
                FlowEdge(
                    source=source, target=database.id, label="queries", kind="external"
                )
            )
    return external, edges


# --- Aggregation + dedupe ----------------------------------------------------


def _aggregate(
    nodes: dict[str, FlowNode], edges: list[FlowEdge]
) -> tuple[dict[str, FlowNode], list[FlowEdge]]:
    """Collapse leaf files per folder when the graph would be cluttered.

    Test/config/other files in a folder aggregate first; if still over the
    cap, whole folders aggregate. Edges are remapped, self-edges dropped."""
    remap: dict[str, str] = {}

    def collapse(members: list[FlowNode], kind: str) -> None:
        if len(members) < 2:
            return
        folder = members[0].group
        aggregate_id = f"group:{folder}:{kind}"
        if aggregate_id in nodes:
            aggregate = nodes[aggregate_id]
            previous = (
                int(aggregate.description.split()[0])
                if aggregate.description[:1].isdigit()
                else 0
            )
            count = previous + len(members)
        else:
            count = len(members)
            aggregate = FlowNode(
                id=aggregate_id,
                label="files",
                path=folder,
                group=folder,
                language=members[0].language,
                kind=kind,  # type: ignore[arg-type]
                description="",
            )
            nodes[aggregate_id] = aggregate
        folder_name = PurePosixPath(folder).name or "root"
        aggregate.label = f"{folder_name}/ ({count} files)"
        aggregate.description = f"{count} {kind} files"
        for member in members:
            remap[member.id] = aggregate_id
            nodes.pop(member.id, None)

    def folder_members() -> dict[str, list[FlowNode]]:
        grouped: dict[str, list[FlowNode]] = defaultdict(list)
        for node in nodes.values():
            if not node.id.startswith(("external:", "group:")):
                grouped[node.group].append(node)
        return grouped

    if len(nodes) > 60:
        for _folder, members in sorted(folder_members().items()):
            for kind in ("test", "config", "other"):
                same_kind = [m for m in members if m.kind == kind]
                if len(same_kind) > 4:
                    collapse(same_kind, kind)

    guard = 0
    while len(nodes) > MAX_FLOW_NODES and guard < 500:
        guard += 1
        grouped = folder_members()
        if not grouped:
            break
        _folder, members = max(grouped.items(), key=lambda item: len(item[1]))
        if len(members) < 2:
            leaves = [n for n in nodes.values() if not n.id.startswith("external:")]
            if not leaves:
                break
            victim = sorted(leaves, key=lambda n: n.id)[-1]
            remap[victim.id] = victim.id
            nodes.pop(victim.id)
            continue
        for kind in (
            "test",
            "config",
            "other",
            "schema",
            "service",
            "frontend",
            "backend",
        ):
            same_kind = [m for m in members if m.kind == kind]
            if len(same_kind) >= 2:
                collapse(same_kind, kind)
                break
        else:
            collapse(members, members[0].kind)

    def resolve(node_id: str) -> str:
        seen: set[str] = set()
        while node_id in remap and node_id not in seen:
            seen.add(node_id)
            node_id = remap[node_id]
        return node_id

    remapped: list[FlowEdge] = []
    for edge in edges:
        source, target = resolve(edge.source), resolve(edge.target)
        if source == target or source not in nodes or target not in nodes:
            continue
        remapped.append(
            FlowEdge(source=source, target=target, label=edge.label, kind=edge.kind)
        )
    return nodes, remapped


def _dedupe_edges(edges: list[FlowEdge]) -> list[FlowEdge]:
    seen: dict[tuple[str, str, str], FlowEdge] = {}
    for edge in edges:
        key = (edge.source, edge.target, edge.kind)
        existing = seen.get(key)
        if existing is None or len(edge.label) < len(existing.label):
            seen[key] = edge
    return sorted(
        seen.values(), key=lambda e: (e.source.casefold(), e.target.casefold(), e.kind)
    )


def _build_groups(nodes: dict[str, FlowNode]) -> list[FlowGroup]:
    members: dict[str, list[FlowNode]] = defaultdict(list)
    for node in nodes.values():
        members[node.group].append(node)
    groups: list[FlowGroup] = []
    for group_id in sorted(members, key=str.casefold):
        kinds = Counter(node.kind for node in members[group_id])
        kind = kinds.most_common(1)[0][0]
        if group_id == "external-input":
            label = "External input"
        elif group_id == "external-services":
            label = "External services"
        elif group_id == ".":
            label = "Repository root"
        else:
            label = f"{group_id}/"
        groups.append(FlowGroup(id=group_id, label=label, kind=kind))  # type: ignore[arg-type]
    return groups

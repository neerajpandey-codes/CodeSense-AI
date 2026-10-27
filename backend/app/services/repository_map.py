from collections import Counter
from pathlib import PurePosixPath

from app.schemas.repository_map import (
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


def build_repository_map(
    repository_id: str, file_paths: list[str]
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
    return RepositoryMapResponse(
        repository_id=repository_id,
        summary=RepositoryMapSummary(
            total_files=len(file_paths),
            total_folders=len(folders),
            languages=languages,
        ),
        structure=structure,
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

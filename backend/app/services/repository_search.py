import inspect
import re
from collections.abc import Awaitable, Callable
from typing import Protocol

from fastapi import HTTPException

from app.schemas.snippet import CodeSnippet


class RepositorySearchError(Exception):
    status_code = 503
    code = "repository_search_unavailable"
    message = "Repository search is temporarily unavailable."


class RepositorySearchUnavailableError(RepositorySearchError):
    pass


class RepositoryNotFoundError(RepositorySearchError):
    status_code = 404
    code = "repository_not_found"
    message = "Repository not found."


class NoRelevantSnippetsError(RepositorySearchError):
    status_code = 422
    code = "no_relevant_snippets"
    message = "No relevant code snippets were found."


class RepositorySearch(Protocol):
    async def search(
        self, repository_id: str, query: str
    ) -> list[CodeSnippet]: ...


SearchFunction = Callable[..., Awaitable[dict[str, object]]]
MAX_QUERY_TERMS = 6
MAX_SNIPPETS_RETURNED = 24
MAX_SNIPPETS_PER_FILE = 2
CONTEXT_LINES = 6
MAX_MERGED_LINES = 37
MAX_SEARCH_TERM_LENGTH = 200
_STOP_WORDS = {
    "about",
    "and",
    "are",
    "but",
    "code",
    "codebase",
    "does",
    "explain",
    "file",
    "files",
    "find",
    "for",
    "from",
    "handled",
    "how",
    "into",
    "please",
    "show",
    "tell",
    "that",
    "the",
    "this",
    "what",
    "when",
    "where",
    "which",
    "with",
}
_CODE_SUFFIXES = {
    ".c", ".cc", ".cpp", ".cs", ".css", ".go", ".html", ".java", ".js",
    ".jsx", ".kt", ".php", ".py", ".rb", ".rs", ".swift", ".ts", ".tsx",
}
_DOC_SUFFIXES = {".md", ".rst", ".txt"}
_DEFINITION_PREFIXES = (
    "@app.", "@router.", "async def ", "class ", "const ", "def ",
    "export ", "function ", "public ", "private ",
)


class RepositorySearchAdapter:
    """Adapt Developer 1's existing substring search endpoint."""

    def __init__(self, search_function: SearchFunction) -> None:
        self._search_function = search_function

    async def search(self, repository_id: str, query: str) -> list[CodeSnippet]:
        terms = _search_terms(query)
        # Search every meaningful term and rank the merged results. The old
        # behaviour returned on the first term with any match, so a question
        # like "Where is the ZIP upload handled in this codebase?" stopped at
        # generic "codebase" lines and never reached the upload code.
        found: dict[tuple[str, int, int], CodeSnippet] = {}
        parameters = inspect.signature(self._search_function).parameters
        wants_context = "context_lines" in parameters or any(
            parameter.kind is inspect.Parameter.VAR_KEYWORD
            for parameter in parameters.values()
        )
        for term in terms:
            try:
                extra = {"context_lines": CONTEXT_LINES} if wants_context else {}
                result = await self._search_function(
                    repository_id,
                    q=term,
                    **extra,
                )
            except HTTPException as exc:
                if exc.status_code == 404:
                    raise RepositoryNotFoundError from None
                raise RepositorySearchUnavailableError from None

            matches = result.get("matches")
            if not isinstance(matches, list):
                raise RepositorySearchUnavailableError

            for snippet in _snippets_from_matches(matches):
                key = (snippet.path, snippet.start_line, snippet.end_line)
                found.setdefault(key, snippet)
        return _rank_snippets(_merge_overlapping(list(found.values())), terms)

def _search_terms(query: str) -> list[str]:
    terms = re.findall(r"[A-Za-z0-9_]{3,}", query)
    seen: dict[str, str] = {}
    for term in terms:
        folded = term.casefold()
        if folded not in _STOP_WORDS:
            seen.setdefault(folded, term[:MAX_SEARCH_TERM_LENGTH])
    # Longer terms are usually the more specific ones (authentication, upload).
    return sorted(seen.values(), key=lambda term: (-len(term), term.casefold()))[
        :MAX_QUERY_TERMS
    ]


def _rank_snippets(
    snippets: list[CodeSnippet], terms: list[str]
) -> list[CodeSnippet]:
    folded_terms = [term.casefold() for term in terms]

    def score(snippet: CodeSnippet) -> float:
        line = snippet.content.casefold()
        path = snippet.path.casefold()
        total = 0.0
        for term in folded_terms:
            weight = 1.0 + min(len(term), 10) / 10
            occurrences = line.count(term)
            if occurrences:
                total += weight * (1 + min(occurrences - 1, 4) * 0.25)
            if term in path:
                total += weight / 2
        suffix = "." + path.rsplit(".", 1)[-1] if "." in path else ""
        if suffix in _CODE_SUFFIXES:
            total += 0.25
        elif suffix in _DOC_SUFFIXES:
            total -= 0.5
        if any(
            text.strip().casefold().startswith(_DEFINITION_PREFIXES)
            for text in snippet.content.splitlines()
        ):
            total += 0.5
        if "/tests/" in f"/{path}" or "/test_" in f"/{path}" or ".test." in path:
            # Tests mention features a lot; the implementation should win.
            total -= 1.0
        return total

    ranked = sorted(
        snippets,
        key=lambda snippet: (-score(snippet), snippet.path, snippet.start_line),
    )
    selected: list[CodeSnippet] = []
    per_file: dict[str, int] = {}
    for snippet in ranked:
        if per_file.get(snippet.path, 0) >= MAX_SNIPPETS_PER_FILE:
            continue
        per_file[snippet.path] = per_file.get(snippet.path, 0) + 1
        selected.append(snippet)
        if len(selected) >= MAX_SNIPPETS_RETURNED:
            break
    return selected

def _snippets_from_matches(matches: list[object]) -> list[CodeSnippet]:
    snippets: list[CodeSnippet] = []
    for match in matches:
        if not isinstance(match, dict):
            raise RepositorySearchUnavailableError
        try:
            if isinstance(match.get("context"), str) and match["context"]:
                snippets.append(
                    CodeSnippet(
                        path=match["path"],
                        start_line=match["context_start_line"],
                        end_line=match["context_end_line"],
                        content=match["context"],
                    )
                )
            else:
                snippets.append(
                    CodeSnippet(
                        path=match["path"],
                        start_line=match["line_number"],
                        end_line=match["line_number"],
                        content=match["line"],
                    )
                )
        except (KeyError, TypeError, ValueError):
            raise RepositorySearchUnavailableError from None
    return snippets


def _merge_overlapping(snippets: list[CodeSnippet]) -> list[CodeSnippet]:
    """Merge overlapping context windows from the same file into one snippet."""
    merged: list[CodeSnippet] = []
    for snippet in sorted(
        snippets, key=lambda item: (item.path, item.start_line, item.end_line)
    ):
        if (
            merged
            and merged[-1].path == snippet.path
            and snippet.start_line <= merged[-1].end_line + 1
            and max(snippet.end_line, merged[-1].end_line)
            - merged[-1].start_line
            + 1
            <= MAX_MERGED_LINES
        ):
            current = merged[-1]
            if snippet.end_line > current.end_line:
                extra_lines = snippet.content.splitlines()[
                    current.end_line - snippet.start_line + 1 :
                ]
                merged[-1] = CodeSnippet(
                    path=current.path,
                    start_line=current.start_line,
                    end_line=snippet.end_line,
                    content="\n".join(
                        [*current.content.splitlines(), *extra_lines]
                    ),
                )
        else:
            merged.append(snippet)
    return merged

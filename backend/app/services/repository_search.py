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
MAX_QUERY_TERMS = 5
MAX_SEARCH_TERM_LENGTH = 200
_STOP_WORDS = {
    "and",
    "are",
    "but",
    "for",
    "from",
    "handled",
    "how",
    "into",
    "where",
    "with",
}


class RepositorySearchAdapter:
    """Adapt Developer 1's existing substring search endpoint."""

    def __init__(self, search_function: SearchFunction) -> None:
        self._search_function = search_function

    async def search(self, repository_id: str, query: str) -> list[CodeSnippet]:
        terms = _search_terms(query)
        for term in terms:
            try:
                result = await self._search_function(
                    repository_id,
                    q=term,
                )
            except HTTPException as exc:
                if exc.status_code == 404:
                    raise RepositoryNotFoundError from None
                raise RepositorySearchUnavailableError from None

            matches = result.get("matches")
            if not isinstance(matches, list):
                raise RepositorySearchUnavailableError

            snippets = _snippets_from_matches(matches)
            if snippets:
                return snippets
        return []


def _search_terms(query: str) -> list[str]:
    exact_query = query.strip()[:MAX_SEARCH_TERM_LENGTH]
    if not exact_query:
        return []

    terms = re.findall(r"[A-Za-z0-9_]{3,}", query)
    terms = sorted(
        {
            term
            for term in terms
            if term.casefold() not in _STOP_WORDS
        },
        key=lambda term: (-len(term), term.casefold()),
    )
    return list(
        dict.fromkeys(
            [exact_query, *(term[:MAX_SEARCH_TERM_LENGTH] for term in terms)]
        )
    )[:MAX_QUERY_TERMS]


def _snippets_from_matches(matches: list[object]) -> list[CodeSnippet]:
    snippets: list[CodeSnippet] = []
    for match in matches:
        if not isinstance(match, dict):
            raise RepositorySearchUnavailableError
        try:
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

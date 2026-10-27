from typing import Protocol

from pydantic import BaseModel, Field, model_validator


class CodeSnippet(BaseModel):
    path: str = Field(min_length=1)
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    content: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_line_range(self) -> "CodeSnippet":
        if self.end_line < self.start_line:
            raise ValueError("end_line must be at least start_line")
        return self


class RepositorySearchError(Exception):
    status_code = 503
    code = "repository_search_unavailable"
    message = "Repository search is temporarily unavailable."


class RepositorySearchUnavailableError(RepositorySearchError):
    pass


class RepositoryNotFoundError(RepositorySearchError):
    """Raised by a search adapter when the requested repository does not exist."""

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
    ) -> list[CodeSnippet]:
        """Return relevant snippets or raise RepositoryNotFoundError."""
        ...

from typing import Literal

from pydantic import BaseModel, Field


class LanguageSummary(BaseModel):
    name: str = Field(min_length=1)
    file_count: int = Field(ge=1)


class RepositoryMapSummary(BaseModel):
    total_files: int = Field(ge=0)
    total_folders: int = Field(ge=0)
    languages: list[LanguageSummary]


class RepositoryMapFile(BaseModel):
    path: str = Field(min_length=1)
    type: Literal["file"] = "file"
    language: str = Field(min_length=1)


class RepositoryMapDirectory(BaseModel):
    path: str = Field(min_length=1)
    type: Literal["directory"] = "directory"
    children: list["RepositoryMapNode"]


RepositoryMapNode = RepositoryMapFile | RepositoryMapDirectory
RepositoryMapDirectory.model_rebuild()


class RepositoryMapResponse(BaseModel):
    repository_id: str = Field(min_length=1)
    summary: RepositoryMapSummary
    structure: list[RepositoryMapNode]

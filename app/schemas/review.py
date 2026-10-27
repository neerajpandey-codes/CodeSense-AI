from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ReviewRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    focus: str | None = Field(default=None, max_length=500)

    @field_validator("focus", mode="before")
    @classmethod
    def blank_focus_is_unspecified(cls, value: str | None) -> str | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class ReviewSource(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    path: str = Field(min_length=1)
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_line_range(self) -> "ReviewSource":
        if self.end_line < self.start_line:
            raise ValueError("end_line must be at least start_line")
        return self


class ReviewFinding(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    severity: Literal["low", "medium", "high"]
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=1200)
    suggested_fix: str = Field(min_length=1, max_length=800)
    sources: list[ReviewSource] = Field(min_length=1, max_length=4)


class ReviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    summary: str = Field(min_length=1, max_length=1000)
    findings: list[ReviewFinding] = Field(max_length=20)

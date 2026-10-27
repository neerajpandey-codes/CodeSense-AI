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

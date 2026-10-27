from pydantic import BaseModel, ConfigDict, Field


class AskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=1000)


class SourceReference(BaseModel):
    path: str = Field(min_length=1)
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)


class AskResponse(BaseModel):
    answer: str = Field(min_length=1, max_length=3000)
    sources: list[SourceReference] = Field(max_length=8)

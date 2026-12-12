from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.services.scholar.text import normalize_doi

PaperSource = Literal["openalex", "arxiv", "semantic_scholar"]
AuthorName = Annotated[str, Field(min_length=1, max_length=500)]
ReferencedId = Annotated[str, Field(min_length=1, max_length=500)]


class Paper(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: PaperSource
    external_id: str | None = Field(default=None, max_length=500)
    doi: str | None = Field(default=None, max_length=500)
    title: str | None = Field(default=None, max_length=5000)
    authors: list[AuthorName] | None = Field(default=None, max_length=1000)
    year: int | None = Field(default=None, ge=1000, le=9999)
    venue: str | None = Field(default=None, max_length=1000)
    abstract: str | None = Field(default=None, max_length=30000)
    citation_count: int | None = Field(default=None, ge=0)
    oa_pdf_url: str | None = Field(default=None, max_length=2000)
    url: str | None = Field(default=None, max_length=2000)
    referenced_ids: list[ReferencedId] | None = Field(default=None, max_length=10000)

    @field_validator("doi")
    @classmethod
    def canonicalize_doi(cls, value: str | None) -> str | None:
        return normalize_doi(value)


class PaperSearchFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    year_from: int | None = Field(default=None, ge=1900, le=2100)
    year_to: int | None = Field(default=None, ge=1900, le=2100)
    min_citations: int | None = Field(default=None, ge=0)
    open_access: bool = False

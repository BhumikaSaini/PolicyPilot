"""
Pydantic models for the comparison table and citations.
"""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class CoverageStatus(str, Enum):
    COVERED = "covered"
    PARTIAL = "partial"
    NOT_COVERED = "not_covered"
    UNKNOWN = "unknown"


class Citation(BaseModel):
    doc_id: str = Field(..., description="ID of the source document")
    plan_name: str = Field(..., description="Name of the insurance plan")
    section_title: str = Field(
        ...,
        description="Section title from the source document",
    )
    page_number: int = Field(..., description="Page number in the source PDF")
    excerpt: str = Field(
        ...,
        description="Verbatim short quote from the most relevant passage, max 40 words",
        max_length=500,
    )


class ComparisonCell(BaseModel):
    criterion_id: str = Field(..., description="ID of the criterion being evaluated")
    plan_name: str = Field(..., description="Name of the plan being evaluated")
    status: CoverageStatus = Field(..., description="Coverage determination")
    summary: str = Field(
        ...,
        description="1-2 sentence plain-English explanation of coverage or why it is unknown",
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Model confidence in the status determination based on retrieved context clarity",
    )
    citation: Citation | None = Field(
        default=None,
        description="Source citation. None when status is UNKNOWN.",
    )


class ComparisonTable(BaseModel):
    plan_names: list[str] = Field(..., description="Ordered list of plan names (columns)")
    cells: list[ComparisonCell] = Field(
        ...,
        description="Flat list of all cells. Keyed by (criterion_id, plan_name).",
    )
    narrative: str = Field(
        ...,
        description="AI-generated ranked recommendation narrative based on user priorities",
    )
    generated_at: datetime = Field(default_factory=datetime.utcnow)

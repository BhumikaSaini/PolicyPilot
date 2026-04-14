"""
Pydantic models for policy documents.
"""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class DocumentStatus(str, Enum):
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class PolicyDocument(BaseModel):
    doc_id: str = Field(..., description="UUID for this document")
    filename: str = Field(..., description="Original filename of the uploaded PDF")
    plan_names: list[str] = Field(
        default_factory=list,
        description="Plan names extracted by LLM. One PDF may contain multiple plans.",
    )
    page_count: int = Field(..., description="Total pages in the PDF")
    status: DocumentStatus = Field(default=DocumentStatus.PROCESSING)
    is_sample: bool = Field(
        default=False,
        description="True if this is a pre-loaded sample document",
    )
    uploaded_at: datetime = Field(default_factory=datetime.utcnow)


class DocumentStatusResponse(BaseModel):
    """Response for polling document processing status."""

    doc_id: str
    status: DocumentStatus
    plan_names: list[str] = Field(default_factory=list)

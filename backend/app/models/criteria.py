"""
Pydantic models for user criteria extraction and management.
"""

from enum import Enum

from pydantic import BaseModel, Field


class Priority(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Criterion(BaseModel):
    criterion_id: str = Field(..., description="UUID for this criterion")
    label: str = Field(
        ...,
        description="Short human-readable label, e.g. 'Mental Health Coverage'",
    )
    standard_term: str = Field(
        ...,
        description="Official insurance/healthcare terminology, e.g. 'Behavioral Health Benefits'",
    )
    user_description: str = Field(
        ...,
        description="What the user said, paraphrased concisely",
    )
    plain_english: str = Field(
        ...,
        description="1-sentence plain-language explanation of the standard term for tooltip display",
    )
    priority: Priority = Field(
        default=Priority.MEDIUM,
        description="User-assigned priority. Defaults to medium; user adjusts in UI.",
    )


class CriteriaList(BaseModel):
    criteria: list[Criterion] = Field(
        ...,
        description="Ordered list of evaluation criteria extracted from user input",
    )


class CriteriaExtractRequest(BaseModel):
    user_input: str = Field(
        ...,
        description="Free-text description of what the user needs from a health plan",
        min_length=10,
    )


class CriteriaConfirmRequest(BaseModel):
    criteria: CriteriaList = Field(
        ...,
        description="Criteria list after user has edited and assigned priorities",
    )

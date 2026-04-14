"""
Pydantic models for session state.

Session is stored in-memory server-side. No database required for portfolio scope.
Identified by a session cookie set on first request.
"""

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.chat import ChatMessage
from app.models.comparison import ComparisonTable
from app.models.criteria import CriteriaList
from app.models.documents import PolicyDocument


class SessionState(BaseModel):
    session_id: str = Field(..., description="UUID identifying this session")
    documents: list[PolicyDocument] = Field(
        default_factory=list,
        description="All documents loaded in this session (uploaded + sample)",
    )
    criteria: CriteriaList | None = Field(
        default=None,
        description="Confirmed criteria list. Set after user confirms on criteria screen.",
    )
    comparison_table: ComparisonTable | None = Field(
        default=None,
        description="Generated comparison table. Set after comparison generation completes.",
    )
    chat_history: list[ChatMessage] = Field(
        default_factory=list,
        description="Full conversation history. Sent as context on each chat LLM call.",
    )
    follow_up_questions: list[str] = Field(
        default_factory=list,
        description="Current set of 5 suggested follow-up questions.",
    )
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

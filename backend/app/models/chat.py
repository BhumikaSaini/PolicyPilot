"""
Pydantic models for chat messages and follow-up questions.
"""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field

from app.models.comparison import Citation


class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"


class ChatMessage(BaseModel):
    message_id: str = Field(..., description="UUID for this message")
    role: MessageRole
    content: str = Field(..., description="Message text content")
    citations: list[Citation] = Field(
        default_factory=list,
        description="Citations referenced in this message (assistant messages only)",
    )
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class ChatRequest(BaseModel):
    message: str = Field(
        ...,
        description="User's follow-up question. History is managed server-side.",
        min_length=1,
    )


class ChatResponse(BaseModel):
    message: ChatMessage
    follow_up_questions: list[str] = Field(
        ...,
        description="5 suggested follow-up questions regenerated after each response",
    )


class FollowUpQuestionsResponse(BaseModel):
    questions: list[str] = Field(
        ...,
        description="Exactly 5 suggested follow-up questions relevant to the current comparison",
    )

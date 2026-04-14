"""
Chat router — follow-up Q&A and follow-up question regeneration.
"""

import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request

from app.models.chat import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    FollowUpQuestionsResponse,
    MessageRole,
)
from app.services.chat import answer_question, generate_follow_up_questions
from app.utils.session_manager import get_or_create_session, get_session_id_from_request, save_session

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
async def chat(body: ChatRequest, request: Request):
    """
    Answer a follow-up question using RAG over the session's loaded documents.

    Chat history is managed server-side — the client only sends the new message.
    Returns the assistant response plus 5 regenerated follow-up question suggestions.
    """
    session_id = get_session_id_from_request(request)
    session = get_or_create_session(session_id)

    index = request.app.state.index
    bm25_nodes = request.app.state.bm25_nodes
    groq_client = request.app.state.groq_client

    user_message = ChatMessage(
        message_id=str(uuid.uuid4()),
        role=MessageRole.USER,
        content=body.message,
        citations=[],
        timestamp=datetime.utcnow(),
    )
    session.chat_history.append(user_message)

    assistant_message = await answer_question(
        question=body.message,
        session=session,
        index=index,
        bm25_nodes=bm25_nodes,
        groq_client=groq_client,
    )
    session.chat_history.append(assistant_message)

    follow_up_questions = await generate_follow_up_questions(
        session=session,
        last_assistant_message=assistant_message.content,
        groq_client=groq_client,
    )
    session.follow_up_questions = follow_up_questions
    save_session(session)

    logger.info(
        f"Chat response generated for session {session.session_id}. "
        f"History length: {len(session.chat_history)}"
    )

    return ChatResponse(
        message=assistant_message,
        follow_up_questions=follow_up_questions,
    )


@router.post("/followup-questions", response_model=FollowUpQuestionsResponse)
async def regenerate_follow_up_questions(request: Request):
    """Regenerate the 5 suggested follow-up question chips."""
    session_id = get_session_id_from_request(request)
    session = get_or_create_session(session_id)
    groq_client = request.app.state.groq_client

    last_message = ""
    if session.chat_history:
        for msg in reversed(session.chat_history):
            if msg.role == MessageRole.ASSISTANT:
                last_message = msg.content
                break

    questions = await generate_follow_up_questions(
        session=session,
        last_assistant_message=last_message,
        groq_client=groq_client,
    )
    session.follow_up_questions = questions
    save_session(session)

    return FollowUpQuestionsResponse(questions=questions)

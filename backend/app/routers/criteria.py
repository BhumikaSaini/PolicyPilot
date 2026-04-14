"""
Criteria router — extraction and confirmation.
"""

import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from app.models.criteria import CriteriaConfirmRequest, CriteriaExtractRequest, CriteriaList
from app.services.criteria import extract_criteria
from app.utils.session_manager import get_or_create_session, get_session_id_from_request, save_session

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/criteria", tags=["criteria"])


@router.post("/extract", response_model=CriteriaList)
async def extract_criteria_endpoint(body: CriteriaExtractRequest, request: Request):
    """
    Extract structured criteria from user's free-text input.

    Uses LLM with few-shot prompting and schema-injected structured output.
    All priorities default to MEDIUM — user adjusts in the editable table.
    Does NOT store in session; user reviews and edits before confirming.
    """
    groq_client = request.app.state.groq_client

    criteria_list = await extract_criteria(
        user_input=body.user_input,
        groq_client=groq_client,
    )

    logger.info(
        f"Criteria extracted: {len(criteria_list.criteria)} items "
        f"for input: {body.user_input[:60]!r}"
    )
    return criteria_list


@router.post("/confirm")
async def confirm_criteria(
    body: CriteriaConfirmRequest,
    request: Request,
    response: Response,
):
    """
    Store confirmed, user-edited criteria in session state.

    This is the gate before comparison generation — criteria are locked here.
    Returns the updated session state and sets the session cookie.
    """
    session_id = get_session_id_from_request(request)
    session = get_or_create_session(session_id)

    session.criteria = body.criteria
    save_session(session)

    if not request.cookies.get("session_id"):
        response.set_cookie(
            key="session_id",
            value=session.session_id,
            httponly=True,
            samesite="lax",
        )

    logger.info(
        f"Criteria confirmed for session {session.session_id}: "
        f"{len(body.criteria.criteria)} criteria"
    )
    return {"session_id": session.session_id, "criteria": session.criteria}

"""
Session router — session state retrieval and reset.
"""

import logging

from fastapi import APIRouter, Request
from fastapi.responses import Response

from app.models.session import SessionState
from app.utils.session_manager import (
    create_session,
    delete_session,
    get_or_create_session,
    get_session_id_from_request,
    save_session,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/session", tags=["session"])


@router.get("", response_model=SessionState)
async def get_session(request: Request, response: Response):
    """
    Return the current session state.

    Used by the frontend to rehydrate the Zustand store on page refresh.
    Creates a new session if no valid session_id is present.
    """
    session_id = get_session_id_from_request(request)
    session = get_or_create_session(session_id)

    if not request.cookies.get("session_id"):
        response.set_cookie(
            key="session_id",
            value=session.session_id,
            httponly=True,
            samesite="lax",
            max_age=86400 * 7,
        )

    return session


@router.delete("")
async def reset_session(request: Request, response: Response):
    """
    Delete the current session and create a fresh one.

    Called when the user clicks "Start Over". Clears all documents,
    criteria, comparison table, and chat history.
    """
    old_session_id = get_session_id_from_request(request)
    if old_session_id:
        delete_session(old_session_id)
        logger.info(f"Session {old_session_id} deleted (user reset).")

    new_session = create_session()
    save_session(new_session)

    response.set_cookie(
        key="session_id",
        value=new_session.session_id,
        httponly=True,
        samesite="lax",
        max_age=86400 * 7,
    )

    logger.info(f"New session created after reset: {new_session.session_id}")
    return {"success": True, "session": new_session}

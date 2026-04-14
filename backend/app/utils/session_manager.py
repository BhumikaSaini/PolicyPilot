"""
In-memory session store keyed by session_id (browser cookie / X-Session-ID header).
Each session holds the full state for one anonymous user: documents, criteria,
comparison table, and chat history.

No database required for demo scope. Sessions are per-process; restart clears all.
For production: swap the dict for Redis with TTL expiry.
"""

import logging
import uuid
from datetime import datetime

from app.models.session import SessionState

logger = logging.getLogger(__name__)

_sessions: dict[str, SessionState] = {}


def create_session() -> SessionState:
    session_id = str(uuid.uuid4())
    session = SessionState(
        session_id=session_id,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    _sessions[session_id] = session
    logger.info(f"Created session: {session_id}")
    return session


def get_session(session_id: str) -> SessionState | None:
    return _sessions.get(session_id)


def get_or_create_session(session_id: str | None) -> SessionState:
    if session_id:
        session = get_session(session_id)
        if session:
            return session
        logger.warning(f"Session not found: {session_id}. Creating new session.")
    return create_session()


def save_session(session: SessionState) -> None:
    session.updated_at = datetime.utcnow()
    _sessions[session.session_id] = session


def delete_session(session_id: str) -> bool:
    if session_id in _sessions:
        del _sessions[session_id]
        logger.info(f"Deleted session: {session_id}")
        return True
    return False


def session_count() -> int:
    return len(_sessions)


def get_session_id_from_request(request) -> str | None:
    """Read session ID from X-Session-ID header, falling back to cookie."""
    header_id = request.headers.get("x-session-id")
    if header_id:
        return header_id
    return request.cookies.get("session_id")

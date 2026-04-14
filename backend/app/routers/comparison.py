"""
Comparison router — triggers parallel async table generation with SSE streaming.

SSE event format:
    {"type": "cell",      "cell": <ComparisonCell JSON>}
    {"type": "narrative", "narrative": "<string>"}
    {"type": "done"}
    {"type": "error",     "message": "<string>"}
"""

import json
import logging
from collections.abc import AsyncGenerator
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.models.comparison import ComparisonCell, ComparisonTable
from app.services.comparison import generate_comparison_table
from app.utils.session_manager import get_or_create_session, get_session_id_from_request, save_session

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/comparison", tags=["comparison"])


@router.post("/generate")
async def generate_comparison(request: Request):
    """
    Generate the full comparison table as an SSE stream.

    Reads criteria and documents from session state — client sends no body.

    Pre-conditions:
    - Session must have confirmed criteria (POST /api/criteria/confirm called first)
    - Session must have at least one loaded document
    """
    session_id = get_session_id_from_request(request)
    session = get_or_create_session(session_id)

    if not session.criteria:
        raise HTTPException(
            status_code=400,
            detail="No confirmed criteria found. "
                   "Please complete the criteria step before generating a comparison.",
        )

    if not session.documents:
        raise HTTPException(
            status_code=400,
            detail="No documents loaded. Please upload documents or load sample plans first.",
        )

    index = request.app.state.index
    bm25_nodes = request.app.state.bm25_nodes
    groq_client = request.app.state.groq_client

    async def event_stream() -> AsyncGenerator[str, None]:
        completed_cells: list[ComparisonCell] = []
        narrative: str = ""

        try:
            async for result in generate_comparison_table(
                criteria=session.criteria,
                documents=session.documents,
                index=index,
                bm25_nodes=bm25_nodes,
                groq_client=groq_client,
            ):
                if isinstance(result, ComparisonCell):
                    completed_cells.append(result)
                    yield _sse_event({"type": "cell", "cell": result.model_dump(mode="json")})
                elif isinstance(result, str):
                    narrative = result
                    yield _sse_event({"type": "narrative", "narrative": narrative})

            all_plan_names = []
            for doc in session.documents:
                all_plan_names.extend(doc.plan_names)
            unique_plans = list(dict.fromkeys(all_plan_names))

            session.comparison_table = ComparisonTable(
                plan_names=unique_plans,
                cells=completed_cells,
                narrative=narrative,
                generated_at=datetime.utcnow(),
            )
            save_session(session)

            yield _sse_event({"type": "done"})
            logger.info(
                f"Comparison complete for session {session.session_id}: "
                f"{len(completed_cells)} cells"
            )

        except Exception as e:
            logger.error(f"Comparison stream error: {e}", exc_info=True)
            yield _sse_event({
                "type": "error",
                "message": "An error occurred while generating the comparison. Please try again.",
            })

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # disables nginx buffering for SSE
        },
    )


def _sse_event(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"

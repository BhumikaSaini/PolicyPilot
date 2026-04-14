"""
Follow-up Q&A with full session context.

Chat history is maintained server-side and injected into every LLM call —
the client only sends the new message. Retrieval runs without a plan_name
filter since chat questions may span multiple plans.

Follow-up question suggestions are regenerated after every response.
"""

import logging
import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.chat import ChatMessage, MessageRole
from app.models.comparison import Citation
from app.models.session import SessionState
from app.services.retrieval import extract_citation_metadata, retrieve
from app.utils.groq_client import GroqClient
from app.utils.prompt_registry import PromptRegistry

logger = logging.getLogger(__name__)

# Max (user, assistant) turn pairs injected into each prompt; older turns dropped silently
MAX_HISTORY_TURNS = 10


class _FollowUpQuestionsSchema(BaseModel):
    questions: list[str]


async def answer_question(
    question: str,
    session: SessionState,
    index,
    bm25_nodes: list,
    groq_client: GroqClient,
) -> ChatMessage:
    """
    Answer a follow-up question using RAG over the session's loaded documents.

    No plan_name filter — chat questions can span multiple plans.
    Returns a graceful error message rather than raising on failure.
    """
    try:
        nodes, context = await retrieve(
            query=question,
            index=index,
            bm25_nodes=bm25_nodes,
            plan_name=None,
        )

        session_context = _build_session_context_for_chat(session)
        history_text = _format_chat_history_for_prompt(
            session.chat_history,
            max_turns=MAX_HISTORY_TURNS,
        )

        prompt = (
            f"Session context:\n{session_context}\n\n"
            f"Relevant passages from the policy documents:\n"
            f"{context if context else 'No relevant passages found.'}\n\n"
            f"Conversation so far:\n{history_text}\n\n"
            f"User question: {question}\n\n"
            "Answer the question based on the policy documents and conversation context. "
            "If the answer cannot be determined from the documents, say so clearly. "
            "Cite specific plan names, sections, and page numbers when referencing details."
        )

        answer_text = await groq_client.complete(
            prompt=prompt,
            max_tokens=768,
            temperature=0.1,
        )

        citations: list[Citation] = []
        citation_meta = extract_citation_metadata(nodes)
        if citation_meta:
            try:
                citations = [Citation(**citation_meta)]
            except Exception:
                pass  # citations are best-effort; never fail the response for them

        return ChatMessage(
            message_id=str(uuid.uuid4()),
            role=MessageRole.ASSISTANT,
            content=answer_text,
            citations=citations,
            timestamp=datetime.utcnow(),
        )

    except Exception as e:
        logger.error(f"Chat answer failed: {e}", exc_info=True)
        return ChatMessage(
            message_id=str(uuid.uuid4()),
            role=MessageRole.ASSISTANT,
            content=(
                "I encountered an error while looking up that information. "
                "Please try rephrasing your question or ask something else."
            ),
            citations=[],
            timestamp=datetime.utcnow(),
        )


async def generate_follow_up_questions(
    session: SessionState,
    last_assistant_message: str,
    groq_client: GroqClient,
) -> list[str]:
    """
    Generate 5 suggested follow-up questions based on current session context.

    Returns a default fallback list on failure.
    """
    criteria_list = "No criteria confirmed yet."
    plan_names = "No plans loaded yet."

    if session.criteria:
        criteria_list = ", ".join(
            f"{c.label} [{c.priority.value}]"
            for c in session.criteria.criteria
        )

    all_plan_names = []
    for doc in session.documents:
        all_plan_names.extend(doc.plan_names)
    if all_plan_names:
        plan_names = ", ".join(dict.fromkeys(all_plan_names))  # deduplicate, preserve order

    try:
        prompt = PromptRegistry.get(
            "tasks/followup_questions",
            output_schema=_FollowUpQuestionsSchema.model_json_schema(),
            criteria_list=criteria_list,
            plan_names=plan_names,
            last_assistant_message=last_assistant_message[:500],
        )

        result = await groq_client.complete_structured(
            prompt=prompt,
            response_model=_FollowUpQuestionsSchema,
            max_tokens=384,
            temperature=0.3,
        )

        questions = result.questions[:5]
        if len(questions) < 5:
            questions.extend(_default_follow_up_questions()[len(questions):5])

        return questions

    except Exception as e:
        logger.error(f"Follow-up question generation failed: {e}", exc_info=True)
        return _default_follow_up_questions()


# Internal helpers

def _format_chat_history_for_prompt(history: list[ChatMessage], max_turns: int) -> str:
    if not history:
        return "(No previous messages)"

    recent = history[-(max_turns * 2):]
    lines: list[str] = []
    for msg in recent:
        role_label = "User" if msg.role == MessageRole.USER else "Assistant"
        lines.append(f"{role_label}: {msg.content}")

    return "\n".join(lines)


def _build_session_context_for_chat(session: SessionState) -> str:
    """
    Build a concise session summary injected into each chat prompt.

    Grounds the LLM in the user's specific comparison without re-sending
    the full comparison table on every call.
    """
    lines: list[str] = []

    all_plan_names = []
    for doc in session.documents:
        all_plan_names.extend(doc.plan_names)
    unique_plans = list(dict.fromkeys(all_plan_names))

    if unique_plans:
        lines.append(f"Plans being compared: {', '.join(unique_plans)}")
    else:
        lines.append("No plans loaded.")

    if session.criteria:
        criteria_summary = "; ".join(
            f"{c.label} ({c.priority.value})"
            for c in session.criteria.criteria
        )
        lines.append(f"User's criteria: {criteria_summary}")

    if session.comparison_table and session.comparison_table.cells:
        lines.append("Comparison summary by plan:")
        from collections import Counter
        for plan_name in unique_plans:
            plan_cells = [
                c for c in session.comparison_table.cells
                if c.plan_name == plan_name
            ]
            counts = Counter(c.status.value for c in plan_cells)
            summary = ", ".join(
                f"{count} {status.replace('_', ' ')}"
                for status, count in counts.items()
            )
            lines.append(f"  {plan_name}: {summary}")

    return "\n".join(lines)


def _default_follow_up_questions() -> list[str]:
    return [
        "What is the deductible for each plan?",
        "Which plan has the best coverage for prescription drugs?",
        "Are there any significant exclusions I should know about?",
        "What does 'out-of-pocket maximum' mean and how does it compare across plans?",
        "Which plan would be best if I need specialist care frequently?",
    ]

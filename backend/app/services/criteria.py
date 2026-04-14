"""
LLM-based structured criteria extraction from free text.

Takes the user's plain-language insurance needs and returns a structured
CriteriaList with standard insurance terminology, plain-English definitions,
and default Medium priorities.

Few-shot prompting (2 examples in the prompt template) significantly improves
output quality for this open-ended extraction task. UUIDs are assigned here
after parsing — never delegated to the LLM.
"""

import logging
import uuid

from pydantic import BaseModel

from app.models.criteria import Criterion, CriteriaList, Priority
from app.utils.groq_client import GroqClient
from app.utils.prompt_registry import PromptRegistry

logger = logging.getLogger(__name__)


class _LLMCriterion(BaseModel):
    """
    Intermediate schema for LLM output before UUID assignment.

    criterion_id excluded intentionally — LLM-generated UUIDs are unreliable.
    """
    label: str
    standard_term: str
    user_description: str
    plain_english: str
    priority: Priority = Priority.MEDIUM


class _LLMCriteriaList(BaseModel):
    criteria: list[_LLMCriterion]


async def extract_criteria(user_input: str, groq_client: GroqClient) -> CriteriaList:
    """
    Extract structured insurance criteria from free-text input.

    Uses few-shot prompting with schema-injected structured output.
    Returns 3-8 criteria with priorities defaulted to MEDIUM.
    """
    prompt = PromptRegistry.get(
        "tasks/criteria_extraction",
        output_schema=_LLMCriteriaList.model_json_schema(),
        user_input=user_input,
    )

    llm_result = await groq_client.complete_structured(
        prompt=prompt,
        response_model=_LLMCriteriaList,
        max_tokens=1024,
        temperature=0.1,
    )

    criteria = [
        Criterion(
            criterion_id=str(uuid.uuid4()),
            label=c.label,
            standard_term=c.standard_term,
            user_description=c.user_description,
            plain_english=c.plain_english,
            priority=c.priority,
        )
        for c in llm_result.criteria
    ]

    logger.info(
        f"Extracted {len(criteria)} criteria from user input "
        f"({len(user_input)} chars): {[c.label for c in criteria]}"
    )

    return CriteriaList(criteria=criteria)

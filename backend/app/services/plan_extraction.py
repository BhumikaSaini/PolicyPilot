"""
LLM-based plan name extraction from PDF content.

Reads the first few pages of an uploaded PDF and calls the LLM to extract
insurance plan names. The UI displays extracted names with an inline edit option
so users can correct errors before proceeding — auto-extract plus user confirmation
gives a seamless UX with a safety net.
"""

import logging
from pathlib import Path

import fitz  # PyMuPDF
from pydantic import BaseModel, field_validator

from app.utils.groq_client import GroqClient
from app.utils.prompt_registry import PromptRegistry

logger = logging.getLogger(__name__)

EXTRACTION_PAGE_LIMIT = 3   # most plans put their name on the cover or first summary page
MAX_EXCERPT_CHARS = 3000


class PlanNameExtractionResult(BaseModel):
    plan_names: list[str]

    @field_validator("plan_names")
    @classmethod
    def must_be_nonempty_strings(cls, v: list[str]) -> list[str]:
        return [name.strip() for name in v if name.strip()]


async def extract_plan_names(pdf_path: Path, groq_client: GroqClient) -> list[str]:
    """
    Extract insurance plan names from the first pages of a PDF.

    Falls back to [pdf_path.stem] if text extraction fails, the LLM call
    fails, or the LLM returns an empty list.
    """
    fallback = [pdf_path.stem.replace("_", " ").replace("-", " ").title()]

    excerpt = _extract_page_text(pdf_path, max_pages=EXTRACTION_PAGE_LIMIT)
    if not excerpt.strip():
        logger.warning(
            f"No text extracted from {pdf_path.name} for plan name detection. "
            f"Falling back to filename: {fallback}"
        )
        return fallback

    excerpt = excerpt[:MAX_EXCERPT_CHARS]

    try:
        prompt = PromptRegistry.get(
            "tasks/plan_name_extraction",
            output_schema=PlanNameExtractionResult.model_json_schema(),
            document_excerpt=excerpt,
        )

        result = await groq_client.complete_structured(
            prompt=prompt,
            response_model=PlanNameExtractionResult,
            max_tokens=256,
            temperature=0.0,
        )

        if result.plan_names:
            logger.info(
                f"Extracted {len(result.plan_names)} plan name(s) from "
                f"{pdf_path.name}: {result.plan_names}"
            )
            return result.plan_names

        logger.warning(f"LLM returned empty plan_names for {pdf_path.name}. Falling back to: {fallback}")
        return fallback

    except Exception as e:
        logger.error(
            f"Plan name extraction failed for {pdf_path.name}: {e}. "
            f"Falling back to: {fallback}",
            exc_info=True,
        )
        return fallback


def _extract_page_text(pdf_path: Path, max_pages: int = EXTRACTION_PAGE_LIMIT) -> str:
    """Extract plain text from the first N pages via PyMuPDF."""
    try:
        pdf = fitz.open(str(pdf_path))
    except Exception as e:
        logger.error(f"PyMuPDF failed to open {pdf_path.name}: {e}")
        return ""

    pages_text: list[str] = []
    limit = min(max_pages, len(pdf))

    for page_index in range(limit):
        text = pdf[page_index].get_text("text")
        if text.strip():
            pages_text.append(text.strip())

    pdf.close()
    return "\n\n".join(pages_text)

"""
Comparison table generation — parallel async per-cell RAG lookups.

Generates the full N×M table (N criteria × M plan names). Each cell is an
independent RAG lookup filtered to its plan's documents, preventing cross-plan
hallucination. All cells run concurrently via asyncio.gather with a semaphore
cap of 5 (Groq rate limit compliance).

Results are yielded as an async generator for SSE streaming — the frontend
populates the table cell-by-cell as results arrive. The narrative summary is
generated as the final step using chain-of-thought prompting.
"""

import asyncio
import logging
from collections.abc import AsyncGenerator
from datetime import datetime

from app.models.comparison import Citation, ComparisonCell, ComparisonTable, CoverageStatus
from app.models.criteria import CriteriaList, Priority
from app.models.documents import PolicyDocument
from app.services.retrieval import extract_citation_metadata, retrieve
from app.utils.groq_client import GroqClient
from app.utils.prompt_registry import PromptRegistry

logger = logging.getLogger(__name__)

CONCURRENCY_LIMIT = 5


async def generate_comparison_table(
    criteria: CriteriaList,
    documents: list[PolicyDocument],
    index,
    bm25_nodes: list,
    groq_client: GroqClient,
) -> AsyncGenerator[ComparisonCell | str, None]:
    """
    Generate the full comparison table as an async stream of cells.

    Yields ComparisonCell objects as they complete (unordered), then the
    narrative string as the final item.
    """
    plan_names = _collect_plan_names(documents)
    if not plan_names:
        logger.warning("No plan names found in loaded documents — comparison table will be empty.")
        return

    logger.info(
        f"Generating comparison table: {len(criteria.criteria)} criteria × "
        f"{len(plan_names)} plans = {len(criteria.criteria) * len(plan_names)} cells"
    )

    plan_doc_map = _build_plan_doc_map(documents)
    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)
    completed_cells: list[ComparisonCell] = []

    tasks = [
        _generate_cell(
            criterion=criterion,
            plan_name=plan_name,
            doc_id=plan_doc_map.get(plan_name, ""),
            index=index,
            bm25_nodes=bm25_nodes,
            groq_client=groq_client,
            semaphore=semaphore,
        )
        for criterion in criteria.criteria
        for plan_name in plan_names
    ]

    for coro in asyncio.as_completed(tasks):
        cell = await coro
        completed_cells.append(cell)
        yield cell

    logger.info("All cells complete. Generating narrative summary...")
    narrative = await _generate_narrative(
        criteria=criteria,
        cells=completed_cells,
        plan_names=plan_names,
        groq_client=groq_client,
    )
    yield narrative


async def _generate_cell(
    criterion,
    plan_name: str,
    doc_id: str,
    index,
    bm25_nodes: list,
    groq_client: GroqClient,
    semaphore: asyncio.Semaphore,
) -> ComparisonCell:
    """
    Generate one comparison cell under semaphore-controlled concurrency.

    On any failure returns a safe UNKNOWN cell — a single cell error never
    breaks the whole table.
    """
    async with semaphore:
        try:
            query = (
                f"Does {plan_name} cover {criterion.standard_term}? "
                f"Specifically: {criterion.user_description}"
            )

            nodes, context = await retrieve(
                query=query,
                index=index,
                bm25_nodes=bm25_nodes,
                plan_name=plan_name,
            )

            if not context.strip():
                return _unknown_cell(
                    criterion_id=criterion.criterion_id,
                    plan_name=plan_name,
                    reason="No relevant passages found in this plan's document.",
                )

            prompt = PromptRegistry.get(
                "tasks/comparison_cell",
                output_schema=ComparisonCell.model_json_schema(),
                plan_name=plan_name,
                criterion_label=criterion.label,
                standard_term=criterion.standard_term,
                user_description=criterion.user_description,
                retrieved_context=context,
                criterion_id=criterion.criterion_id,
                doc_id=doc_id,
            )

            cell = await groq_client.complete_structured(
                prompt=prompt,
                response_model=ComparisonCell,
                max_tokens=512,
                temperature=0.0,
            )

            # Override with ground-truth values — LLM may echo them back incorrectly
            cell.criterion_id = criterion.criterion_id
            cell.plan_name = plan_name

            if cell.citation is None and cell.status != CoverageStatus.UNKNOWN:
                citation_meta = extract_citation_metadata(nodes)
                if citation_meta:
                    cell.citation = Citation(**citation_meta)

            logger.debug(
                f"Cell [{criterion.label} × {plan_name}]: "
                f"status={cell.status}, confidence={cell.confidence:.2f}"
            )
            return cell

        except Exception as e:
            logger.error(
                f"Cell generation failed [{criterion.label} × {plan_name}]: {e}",
                exc_info=True,
            )
            return _unknown_cell(
                criterion_id=criterion.criterion_id,
                plan_name=plan_name,
                reason="Could not determine — check document manually.",
            )


async def _generate_narrative(
    criteria: CriteriaList,
    cells: list[ComparisonCell],
    plan_names: list[str],
    groq_client: GroqClient,
) -> str:
    """
    Generate the AI recommendation narrative after all cells complete.

    Uses chain-of-thought prompting — the prompt instructs step-by-step
    reasoning before synthesis, weighted by user-assigned priorities.
    """
    criteria_with_priorities = "\n".join(
        f"- {c.label} [{c.priority.value.upper()}]: {c.plain_english}"
        for c in criteria.criteria
    )

    table_summary = _build_table_summary_for_narrative(criteria, cells, plan_names)

    prompt = PromptRegistry.get(
        "tasks/narrative_summary",
        criteria_with_priorities=criteria_with_priorities,
        comparison_table_summary=table_summary,
    )

    try:
        return await groq_client.complete(
            prompt=prompt,
            max_tokens=512,
            temperature=0.2,
        )
    except Exception as e:
        logger.error(f"Narrative generation failed: {e}", exc_info=True)
        return (
            "Unable to generate a recommendation summary at this time. "
            "Please review the comparison table above and use the chat interface "
            "to ask follow-up questions."
        )


def _build_table_summary_for_narrative(
    criteria: CriteriaList,
    cells: list[ComparisonCell],
    plan_names: list[str],
) -> str:
    """
    Format comparison results as structured text for the narrative prompt.

    Criteria sorted HIGH → MEDIUM → LOW so chain-of-thought naturally weights
    high-priority criteria first.
    """
    cell_index: dict[tuple[str, str], ComparisonCell] = {
        (c.criterion_id, c.plan_name): c for c in cells
    }

    priority_order = {Priority.HIGH: 0, Priority.MEDIUM: 1, Priority.LOW: 2}
    sorted_criteria = sorted(
        criteria.criteria,
        key=lambda c: priority_order.get(c.priority, 1),
    )

    sections: list[str] = []
    for criterion in sorted_criteria:
        lines = [f"{criterion.label} [{criterion.priority.value.upper()}]:"]
        for plan_name in plan_names:
            cell = cell_index.get((criterion.criterion_id, plan_name))
            if cell:
                status_label = cell.status.value.replace("_", " ").title()
                summary_short = cell.summary[:120] if cell.summary else "No information"
                lines.append(f"  - {plan_name}: {status_label} — \"{summary_short}\"")
            else:
                lines.append(f"  - {plan_name}: Unknown")
        sections.append("\n".join(lines))

    return "\n\n".join(sections)


# Helpers

def _collect_plan_names(documents: list[PolicyDocument]) -> list[str]:
    """Collect unique plan names from loaded documents, preserving insertion order."""
    seen: set[str] = set()
    plan_names: list[str] = []
    for doc in documents:
        for name in doc.plan_names:
            if name not in seen:
                seen.add(name)
                plan_names.append(name)
    return plan_names


def _build_plan_doc_map(documents: list[PolicyDocument]) -> dict[str, str]:
    """Map plan_name → doc_id. Multi-plan PDFs map all names to the same doc_id."""
    plan_doc: dict[str, str] = {}
    for doc in documents:
        for name in doc.plan_names:
            plan_doc[name] = doc.doc_id
    return plan_doc


def _unknown_cell(criterion_id: str, plan_name: str, reason: str) -> ComparisonCell:
    return ComparisonCell(
        criterion_id=criterion_id,
        plan_name=plan_name,
        status=CoverageStatus.UNKNOWN,
        summary=reason,
        confidence=0.0,
        citation=None,
    )

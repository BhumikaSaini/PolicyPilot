"""
PDF ingestion: parse → chunk → tag with metadata.

Pipeline per document:
1. Parse with PyMuPDF (span-level font metadata for section detection)
2. Detect section headings heuristically per page
3. Build one LlamaIndex Document per page with metadata
4. Sentence Window Node Parser (Small-to-Big): one sentence per node,
   ±3 sentence window stored in metadata for retrieval-time expansion
5. Metadata propagates to all child nodes: plan_name, doc_id, page_number, section_title

One Document per page ensures page_number metadata is accurate on every node.
PyMuPDF is used directly rather than the LlamaIndex reader because we need
span-level font metadata for section detection.
"""

import logging
import re
import uuid
from datetime import datetime
from pathlib import Path

import fitz  # PyMuPDF
from llama_index.core import Document
from llama_index.core.node_parser import SentenceWindowNodeParser

from app.models.documents import DocumentStatus, PolicyDocument

logger = logging.getLogger(__name__)

SECTION_TITLE_MIN_FONT_SIZE = 13.0
SECTION_TITLE_MIN_LENGTH = 3
SECTION_TITLE_MAX_LENGTH = 120
SENTENCE_WINDOW_SIZE = 3

SAMPLE_DOCS_DIR = Path(__file__).parent.parent.parent / "data" / "sample_docs"


async def ingest_pdf(
    pdf_path: Path,
    doc_id: str,
    plan_names: list[str],
    is_sample: bool = False,
) -> tuple[PolicyDocument, list]:
    """
    Parse a PDF into LlamaIndex nodes with full metadata.

    Returns (PolicyDocument, nodes). PolicyDocument.status=FAILED and nodes=[]
    on any error — never raises.
    """
    try:
        logger.info(f"Ingesting PDF: {pdf_path.name} (doc_id={doc_id})")

        page_documents = _parse_pdf_to_page_documents(
            pdf_path=pdf_path,
            doc_id=doc_id,
            plan_names=plan_names,
        )
        page_count = len(page_documents)

        if page_count == 0:
            logger.warning(f"No pages extracted from {pdf_path.name}. Is this a scanned PDF?")
            return _failed_document(doc_id, pdf_path, plan_names, is_sample), []

        parser = SentenceWindowNodeParser.from_defaults(
            window_size=SENTENCE_WINDOW_SIZE,
            window_metadata_key="window",
            original_text_metadata_key="original_text",
        )
        nodes = parser.get_nodes_from_documents(page_documents)

        logger.info(
            f"Ingested {pdf_path.name}: {page_count} pages → {len(nodes)} nodes "
            f"(plans: {plan_names})"
        )

        policy_doc = PolicyDocument(
            doc_id=doc_id,
            filename=pdf_path.name,
            plan_names=plan_names,
            page_count=page_count,
            status=DocumentStatus.READY,
            is_sample=is_sample,
            uploaded_at=datetime.utcnow(),
        )
        return policy_doc, nodes

    except Exception as e:
        logger.error(f"Failed to ingest {pdf_path.name}: {e}", exc_info=True)
        return _failed_document(doc_id, pdf_path, plan_names, is_sample), []


async def load_sample_documents() -> tuple[list[PolicyDocument], list]:
    """
    Load and parse all PDFs in backend/data/sample_docs/.

    Called once at startup when no pre-built FAISS index exists. In production
    the pre-built index is committed to the repo and this is skipped at runtime.

    Plan names are pre-assigned via data/sample_docs/plans.json to avoid LLM
    calls at startup. Falls back to filename stem if the file isn't present.
    """
    if not SAMPLE_DOCS_DIR.exists():
        logger.warning(f"Sample docs directory not found: {SAMPLE_DOCS_DIR}")
        return [], []

    plans_registry = _load_sample_plans_registry()

    pdf_files = sorted(SAMPLE_DOCS_DIR.glob("*.pdf"))
    if not pdf_files:
        logger.warning(f"No PDFs found in {SAMPLE_DOCS_DIR}")
        return [], []

    all_documents: list[PolicyDocument] = []
    all_nodes: list = []

    for pdf_path in pdf_files:
        doc_id = str(uuid.uuid4())
        plan_names = plans_registry.get(pdf_path.name, [pdf_path.stem])

        policy_doc, nodes = await ingest_pdf(
            pdf_path=pdf_path,
            doc_id=doc_id,
            plan_names=plan_names,
            is_sample=True,
        )

        if policy_doc.status == DocumentStatus.READY:
            all_documents.append(policy_doc)
            all_nodes.extend(nodes)
        else:
            logger.warning(f"Skipping failed sample doc: {pdf_path.name}")

    logger.info(
        f"Loaded {len(all_documents)} sample documents, "
        f"{len(all_nodes)} total nodes."
    )
    return all_documents, all_nodes


# Internal helpers

def _parse_pdf_to_page_documents(
    pdf_path: Path,
    doc_id: str,
    plan_names: list[str],
) -> list[Document]:
    """
    Convert each PDF page to a LlamaIndex Document with metadata.

    Uses span-level font metadata to detect section titles. Metadata set here
    propagates to all child nodes produced by SentenceWindowNodeParser.
    """
    documents: list[Document] = []
    # For multi-plan PDFs all plans share the same nodes; the first name is
    # used as the primary filter key. The UI shows all plan_names to the user.
    primary_plan_name = plan_names[0] if plan_names else pdf_path.stem

    try:
        pdf = fitz.open(str(pdf_path))
    except Exception as e:
        logger.error(f"PyMuPDF failed to open {pdf_path}: {e}")
        return []

    current_section = "General"

    for page_index in range(len(pdf)):
        page = pdf[page_index]
        page_number = page_index + 1

        page_dict = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)
        page_text_parts: list[str] = []

        for block in page_dict.get("blocks", []):
            if block.get("type") != 0:  # 0 = text block; skip image blocks
                continue

            for line in block.get("lines", []):
                line_text_parts: list[str] = []
                max_font_size = 0.0

                for span in line.get("spans", []):
                    span_text = span.get("text", "").strip()
                    span_size = span.get("size", 0.0)
                    if span_text:
                        line_text_parts.append(span_text)
                        max_font_size = max(max_font_size, span_size)

                line_text = " ".join(line_text_parts).strip()
                if not line_text:
                    continue

                current_section = _detect_section_title(
                    text=line_text,
                    font_size=max_font_size,
                    prev_section=current_section,
                )
                page_text_parts.append(line_text)

        page_text = "\n".join(page_text_parts).strip()

        if len(page_text) < 50:
            continue

        metadata = _build_node_metadata(
            doc_id=doc_id,
            filename=pdf_path.name,
            plan_name=primary_plan_name,
            page_number=page_number,
            section_title=current_section,
        )

        documents.append(Document(text=page_text, metadata=metadata))

    pdf.close()
    return documents


def _detect_section_title(text: str, font_size: float, prev_section: str) -> str:
    """
    Heuristic: decide if a line is a section heading.

    Criteria (either is sufficient):
    - Font size > SECTION_TITLE_MIN_FONT_SIZE, OR
    - Text is ALL CAPS with at least 2 words

    Excludes very short/long strings and purely numeric lines.
    """
    stripped = text.strip()

    if not stripped:
        return prev_section

    if len(stripped) < SECTION_TITLE_MIN_LENGTH or len(stripped) > SECTION_TITLE_MAX_LENGTH:
        return prev_section

    if re.fullmatch(r"[\d\s\.\-\$\%\,]+", stripped):
        return prev_section

    is_large_font = font_size >= SECTION_TITLE_MIN_FONT_SIZE
    is_all_caps = stripped.isupper() and len(stripped.split()) >= 2

    if is_large_font or is_all_caps:
        title = stripped.title() if stripped.isupper() else stripped
        logger.debug(f"Section detected: '{title}' (font={font_size:.1f}, caps={is_all_caps})")
        return title

    return prev_section


def _build_node_metadata(
    doc_id: str,
    filename: str,
    plan_name: str,
    page_number: int,
    section_title: str,
) -> dict:
    return {
        "doc_id": doc_id,
        "filename": filename,
        "plan_name": plan_name,
        "page_number": page_number,
        "section_title": section_title,
    }


def _load_sample_plans_registry() -> dict[str, list[str]]:
    """
    Load pre-assigned plan names from data/sample_docs/plans.json.
    Format: { "filename.pdf": ["Plan Name A", "Plan Name B"] }
    Returns empty dict if not found — caller falls back to filename stem.
    """
    import json

    registry_path = SAMPLE_DOCS_DIR / "plans.json"
    if not registry_path.exists():
        logger.warning(
            "No plans.json found in sample_docs/. "
            "Plan names will default to PDF filename stems."
        )
        return {}

    try:
        return json.loads(registry_path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.error(f"Failed to load plans.json: {e}")
        return {}


def _failed_document(
    doc_id: str,
    pdf_path: Path,
    plan_names: list[str],
    is_sample: bool,
) -> PolicyDocument:
    return PolicyDocument(
        doc_id=doc_id,
        filename=pdf_path.name,
        plan_names=plan_names,
        page_count=0,
        status=DocumentStatus.FAILED,
        is_sample=is_sample,
        uploaded_at=datetime.utcnow(),
    )

"""
Documents router — upload, status polling, sample listing, deletion.

Upload flow:
1. POST /upload      → save PDF to disk, assign doc_id, return status=PROCESSING
2. Background task   → extract plan names via LLM, ingest to index, update status=READY
3. GET /{id}/status  → frontend polls until READY, then shows extracted plan names
"""

import logging
import uuid
from pathlib import Path

import aiofiles
from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Request, Response, UploadFile

from app.models.documents import DocumentStatus, DocumentStatusResponse, PolicyDocument
from app.services.ingestion import ingest_pdf
from app.services.indexing import add_nodes_to_index
from app.services.plan_extraction import extract_plan_names
from app.utils.session_manager import get_or_create_session, get_session_id_from_request, save_session

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/documents", tags=["documents"])

UPLOAD_DIR = Path(__file__).parent.parent.parent / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_CONTENT_TYPE = "application/pdf"
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB

_processing_docs: dict[str, PolicyDocument] = {}


@router.post("/upload", response_model=list[PolicyDocument])
async def upload_documents(
    request: Request,
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
):
    """
    Upload one or more PDF policy documents.

    Returns immediately with status=PROCESSING for each file.
    Poll GET /api/documents/{doc_id}/status until status=READY.
    """
    session_id = get_session_id_from_request(request)
    session = get_or_create_session(session_id)

    initial_docs: list[PolicyDocument] = []

    for upload in files:
        if upload.content_type not in (ALLOWED_CONTENT_TYPE, "application/octet-stream"):
            raise HTTPException(
                status_code=422,
                detail=f"File '{upload.filename}' is not a PDF. Only PDF files are supported.",
            )

        content = await upload.read()

        if len(content) > MAX_FILE_SIZE_BYTES:
            raise HTTPException(
                status_code=422,
                detail=f"File '{upload.filename}' exceeds the 50 MB size limit.",
            )

        doc_id = str(uuid.uuid4())
        safe_filename = f"{doc_id}_{upload.filename}"
        pdf_path = UPLOAD_DIR / safe_filename

        async with aiofiles.open(pdf_path, "wb") as f:
            await f.write(content)

        doc = PolicyDocument(
            doc_id=doc_id,
            filename=upload.filename,
            plan_names=[],
            page_count=0,
            status=DocumentStatus.PROCESSING,
            is_sample=False,
        )

        _processing_docs[doc_id] = doc
        initial_docs.append(doc)

        background_tasks.add_task(
            _process_uploaded_document,
            pdf_path=pdf_path,
            doc_id=doc_id,
            session_id=session.session_id,
            groq_client=request.app.state.groq_client,
            index=request.app.state.index,
            bm25_nodes=request.app.state.bm25_nodes,
        )

    logger.info(f"Accepted {len(initial_docs)} uploaded documents for processing.")
    return initial_docs


@router.get("/samples", response_model=list[PolicyDocument])
async def list_sample_documents(request: Request):
    """Return pre-loaded sample policy documents."""
    session_id = get_session_id_from_request(request)
    session = get_or_create_session(session_id)

    sample_docs = [doc for doc in session.documents if doc.is_sample]

    if not sample_docs and hasattr(request.app.state, "sample_documents"):
        sample_docs = request.app.state.sample_documents

    return sample_docs


@router.post("/samples/load")
async def load_sample_documents(request: Request, response: Response):
    """
    Add all sample documents to the current session.

    Called when the user clicks "Try Sample Plans". Sample docs are already
    indexed — this just registers them in the session.
    """
    session_id = get_session_id_from_request(request)
    session = get_or_create_session(session_id)

    sample_docs: list[PolicyDocument] = getattr(request.app.state, "sample_documents", [])

    existing_ids = {doc.doc_id for doc in session.documents}
    new_samples = [doc for doc in sample_docs if doc.doc_id not in existing_ids]
    session.documents.extend(new_samples)
    save_session(session)

    logger.info(f"Loaded {len(new_samples)} sample documents into session {session.session_id}.")

    if not request.cookies.get("session_id"):
        response.set_cookie(
            key="session_id",
            value=session.session_id,
            httponly=True,
            samesite="lax",
            max_age=86400 * 7,
        )

    return {"loaded": len(new_samples), "documents": session.documents}


@router.get("/{doc_id}/status", response_model=DocumentStatusResponse)
async def get_document_status(doc_id: str):
    """Poll document processing status. Returns plan_names once READY."""
    doc = _processing_docs.get(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found.")

    return DocumentStatusResponse(
        doc_id=doc.doc_id,
        status=doc.status,
        plan_names=doc.plan_names,
    )


@router.patch("/{doc_id}/plan-names")
async def update_plan_names(doc_id: str, request: Request, body: dict):
    """Allow the user to correct LLM-extracted plan names via inline edit in the UI."""
    plan_names: list[str] = body.get("plan_names", [])
    if not plan_names:
        raise HTTPException(status_code=422, detail="plan_names must not be empty.")

    session_id = get_session_id_from_request(request)
    session = get_or_create_session(session_id)

    for doc in session.documents:
        if doc.doc_id == doc_id:
            doc.plan_names = plan_names
            save_session(session)
            logger.info(f"Updated plan names for {doc_id}: {plan_names}")
            return {"doc_id": doc_id, "plan_names": plan_names}

    raise HTTPException(status_code=404, detail=f"Document {doc_id} not found in session.")


@router.delete("/{doc_id}")
async def delete_document(doc_id: str, request: Request):
    """
    Remove a document from the current session.

    Note: Nodes are not removed from the in-memory FAISS index — the index
    is rebuilt on next startup. Acceptable for demo scope.
    """
    session_id = get_session_id_from_request(request)
    session = get_or_create_session(session_id)

    before = len(session.documents)
    session.documents = [d for d in session.documents if d.doc_id != doc_id]

    if len(session.documents) == before:
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found.")

    save_session(session)
    _processing_docs.pop(doc_id, None)

    logger.info(f"Removed document {doc_id} from session {session.session_id}.")
    return {"success": True}


# ---------------------------------------------------------------------------
# Background task
# ---------------------------------------------------------------------------

async def _process_uploaded_document(
    pdf_path: Path,
    doc_id: str,
    session_id: str,
    groq_client,
    index,
    bm25_nodes: list,
) -> None:
    from app.utils.session_manager import get_session

    try:
        logger.info(f"Extracting plan names from {pdf_path.name}...")
        plan_names = await extract_plan_names(pdf_path, groq_client)

        logger.info(f"Ingesting {pdf_path.name}...")
        policy_doc, nodes = await ingest_pdf(
            pdf_path=pdf_path,
            doc_id=doc_id,
            plan_names=plan_names,
            is_sample=False,
        )

        if nodes:
            updated_index, updated_nodes = add_nodes_to_index(
                index=index,
                existing_nodes=bm25_nodes,
                new_nodes=nodes,
            )
            bm25_nodes.clear()
            bm25_nodes.extend(updated_nodes)

        session = get_session(session_id)
        if session:
            session.documents.append(policy_doc)
            save_session(session)

        _processing_docs[doc_id] = policy_doc
        logger.info(
            f"Document {doc_id} ({pdf_path.name}) ready. "
            f"Plans: {plan_names}, Pages: {policy_doc.page_count}"
        )

    except Exception as e:
        logger.error(f"Background processing failed for {doc_id}: {e}", exc_info=True)
        if doc_id in _processing_docs:
            _processing_docs[doc_id].status = DocumentStatus.FAILED

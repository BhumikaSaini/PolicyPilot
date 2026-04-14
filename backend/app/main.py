"""
PolicyPilot — FastAPI application entry point.

Startup sequence (lifespan):
1. Load embedding model (bge-small-en-v1.5) into memory
2. Pre-warm cross-encoder reranker
3. Load pre-built FAISS + BM25 indexes from disk (or ingest sample docs on first run)
4. Make indexes available app-wide via app.state
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import chat, comparison, criteria, documents, session

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("PolicyPilot starting up...")

    from app.services.indexing import get_embedding_model
    app.state.embed_model = get_embedding_model()

    # Pre-warm cross-encoder weights so the first query doesn't pay cold-start cost
    from llama_index.core.postprocessor import SentenceTransformerRerank
    from app.services.retrieval import RERANKER_MODEL
    from app.config import settings
    SentenceTransformerRerank(model=RERANKER_MODEL, top_n=settings.rerank_top_n)
    logger.info("Cross-encoder reranker pre-warmed.")

    from app.services.indexing import load_indexes
    app.state.index, app.state.bm25_nodes = await load_indexes()

    from app.services.ingestion import load_sample_documents as _load_sample_meta
    sample_docs, _ = await _load_sample_meta()
    app.state.sample_documents = sample_docs
    logger.info(f"Sample documents available: {len(sample_docs)}")

    from app.utils.groq_client import GroqClient
    app.state.groq_client = GroqClient()

    logger.info("Startup complete. Ready to serve requests.")
    yield

    logger.info("PolicyPilot shutting down.")


app = FastAPI(
    title="PolicyPilot API",
    description="RAG-powered health insurance policy comparator",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten to frontend URL before final deployment
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents.router)
app.include_router(criteria.router)
app.include_router(comparison.router)
app.include_router(chat.router)
app.include_router(session.router)


@app.get("/api/health", tags=["health"])
async def health_check():
    from app.utils.session_manager import session_count
    return {
        "status": "ok",
        "active_sessions": session_count(),
    }

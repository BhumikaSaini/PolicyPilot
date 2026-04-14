"""
FAISS vector index and BM25 index management.

Two parallel indexes power hybrid retrieval:
- FAISS vector index  — semantic similarity via bge-small-en-v1.5 embeddings
- BM25 index          — keyword frequency scoring (nodes serialised to pickle)

Pre-built index strategy (HuggingFace deployment):
Sample documents are embedded once and artifacts committed to backend/data/faiss_index/.
At startup load_indexes() loads from disk — no re-embedding at runtime.
User-uploaded documents are added to the in-memory index per session.

FAISS over ChromaDB: binary file persistence, no server process, stronger industry signal.
bge-small-en-v1.5: top of MTEB small-model leaderboard, CPU-only, no API cost.
"""

import logging
import pickle
from functools import lru_cache
from pathlib import Path

import faiss
from llama_index.core import Settings, StorageContext, VectorStoreIndex, load_index_from_storage
from llama_index.core.storage.docstore import SimpleDocumentStore
from llama_index.core.storage.index_store import SimpleIndexStore
from llama_index.vector_stores.faiss import FaissVectorStore
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.retrievers.bm25 import BM25Retriever

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIM = 384  # bge-small-en-v1.5 output dimension

FAISS_INDEX_DIR = Path(__file__).parent.parent.parent / "data" / "faiss_index"
FAISS_INDEX_FILE = FAISS_INDEX_DIR / "faiss_index.bin"
DOCSTORE_FILE = FAISS_INDEX_DIR / "docstore.json"
BM25_INDEX_FILE = FAISS_INDEX_DIR / "bm25_index.pkl"


async def load_indexes() -> tuple[VectorStoreIndex, list]:
    """
    Load FAISS and BM25 indexes at application startup.

    If all three artifact files exist: load from disk (no re-embedding).
    Otherwise: ingest sample docs and build from scratch, then persist.

    Returns (VectorStoreIndex, all_nodes) where all_nodes is the BM25 corpus.
    """
    FAISS_INDEX_DIR.mkdir(parents=True, exist_ok=True)

    if _all_index_files_exist():
        logger.info("Pre-built index files found. Loading from disk...")
        return await _load_indexes_from_disk()

    logger.info("No pre-built index found. Ingesting sample documents and building indexes...")
    return await _build_indexes_from_sample_docs()


async def build_indexes(nodes: list) -> tuple[VectorStoreIndex, list]:
    """
    Build FAISS and BM25 indexes from a list of LlamaIndex nodes.

    Used for first-run index creation and when users upload new documents.
    User-uploaded doc indexes are in-memory only (not persisted).
    """
    if not nodes:
        raise ValueError("Cannot build index from empty node list.")

    logger.info(f"Building FAISS index from {len(nodes)} nodes...")

    embed_model = get_embedding_model()
    Settings.embed_model = embed_model

    faiss_index = faiss.IndexFlatL2(EMBEDDING_DIM)
    vector_store = FaissVectorStore(faiss_index=faiss_index)
    storage_context = StorageContext.from_defaults(vector_store=vector_store)

    index = VectorStoreIndex(
        nodes=nodes,
        storage_context=storage_context,
        show_progress=True,
    )

    logger.info("FAISS index built successfully.")
    return index, nodes


def persist_indexes(index: VectorStoreIndex, nodes: list) -> None:
    """
    Persist FAISS index, docstore, and BM25 nodes to disk.

    Files written:
        faiss_index.bin  — raw FAISS index
        docstore.json    — LlamaIndex node store with text + metadata
        bm25_index.pkl   — serialised node list for BM25 reconstruction

    Note: BM25Retriever itself can't be pickled (Cython Stemmer), so we
    pickle the nodes and reconstruct the retriever at query time.
    """
    FAISS_INDEX_DIR.mkdir(parents=True, exist_ok=True)

    faiss_index = index.vector_store._faiss_index
    faiss.write_index(faiss_index, str(FAISS_INDEX_FILE))
    logger.info(f"FAISS index saved → {FAISS_INDEX_FILE}")

    index.storage_context.persist(persist_dir=str(FAISS_INDEX_DIR))
    logger.info(f"Docstore saved → {DOCSTORE_FILE}")

    with open(BM25_INDEX_FILE, "wb") as f:
        pickle.dump(nodes, f)
    logger.info(f"BM25 nodes saved → {BM25_INDEX_FILE}")


def add_nodes_to_index(
    index: VectorStoreIndex,
    existing_nodes: list,
    new_nodes: list,
) -> tuple[VectorStoreIndex, list]:
    """Add new nodes from a user-uploaded document to the existing in-memory index."""
    logger.info(f"Adding {len(new_nodes)} new nodes to existing index...")

    for node in new_nodes:
        index.insert_nodes([node])

    combined_nodes = existing_nodes + new_nodes
    logger.info(f"Index now contains {len(combined_nodes)} total nodes.")
    return index, combined_nodes


@lru_cache(maxsize=1)
def get_embedding_model() -> HuggingFaceEmbedding:
    """
    Return a cached HuggingFaceEmbedding instance for bge-small-en-v1.5.

    lru_cache ensures the ~130MB model is loaded once and reused across all calls.
    Runs entirely on CPU.
    """
    logger.info(f"Loading embedding model: {EMBEDDING_MODEL}")
    model = HuggingFaceEmbedding(
        model_name=EMBEDDING_MODEL,
        embed_batch_size=32,
    )
    logger.info("Embedding model loaded.")
    return model


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _all_index_files_exist() -> bool:
    return (
        FAISS_INDEX_FILE.exists()
        and DOCSTORE_FILE.exists()
        and BM25_INDEX_FILE.exists()
    )


async def _load_indexes_from_disk() -> tuple[VectorStoreIndex, list]:
    embed_model = get_embedding_model()
    Settings.embed_model = embed_model

    faiss_index = faiss.read_index(str(FAISS_INDEX_FILE))
    vector_store = FaissVectorStore(faiss_index=faiss_index)

    storage_context = StorageContext.from_defaults(
        vector_store=vector_store,
        persist_dir=str(FAISS_INDEX_DIR),
    )

    index = load_index_from_storage(storage_context)
    logger.info("VectorStoreIndex loaded from disk.")

    with open(BM25_INDEX_FILE, "rb") as f:
        nodes = pickle.load(f)
    logger.info(f"Loaded {len(nodes)} BM25 nodes from disk.")

    return index, nodes


async def _build_indexes_from_sample_docs() -> tuple[VectorStoreIndex, list]:
    """Ingest sample documents, build indexes, persist. Runs only on first startup."""
    from app.services.ingestion import load_sample_documents

    _, nodes = await load_sample_documents()

    if not nodes:
        logger.warning(
            "No nodes produced from sample documents. "
            "Index will be empty. Add PDFs to data/sample_docs/ and restart."
        )
        faiss_index = faiss.IndexFlatL2(EMBEDDING_DIM)
        vector_store = FaissVectorStore(faiss_index=faiss_index)
        storage_context = StorageContext.from_defaults(vector_store=vector_store)
        empty_index = VectorStoreIndex(nodes=[], storage_context=storage_context)
        return empty_index, []

    index, nodes = await build_indexes(nodes)
    persist_indexes(index, nodes)
    logger.info("Sample document indexes built and persisted.")
    return index, nodes

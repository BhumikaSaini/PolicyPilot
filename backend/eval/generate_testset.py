"""
Ragas Synthetic Testset Generator (Ragas 0.2.x API)

Usage:
    cd backend
    python eval/generate_testset.py

Output:
    eval/testset.json
"""

import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

TESTSET_OUTPUT = Path(__file__).parent / "testset.json"
TEST_SIZE = 20
SAMPLE_DOCS_DIR = Path(__file__).parent.parent / "data" / "sample_docs"


def main():
    from langchain_groq import ChatGroq
    from langchain_huggingface import HuggingFaceEmbeddings
    from langchain_community.document_loaders import PyMuPDFLoader
    from ragas.testset import TestsetGenerator
    from ragas.llms import LangchainLLMWrapper
    from ragas.embeddings import LangchainEmbeddingsWrapper

    from app.config import settings

    # ── Load documents ────────────────────────────────────────────────────────
    pdf_files = sorted(SAMPLE_DOCS_DIR.glob("*.pdf"))
    if not pdf_files:
        logger.error(f"No PDFs found in {SAMPLE_DOCS_DIR}")
        return

    logger.info(f"Loading {len(pdf_files)} PDF files...")
    all_docs = []
    for pdf_path in pdf_files:
        try:
            loader = PyMuPDFLoader(str(pdf_path))
            docs = loader.load()
            all_docs.extend(docs)
            logger.info(f"  Loaded {pdf_path.name}: {len(docs)} pages")
        except Exception as e:
            logger.warning(f"  Failed to load {pdf_path.name}: {e}")

    if not all_docs:
        logger.error("No documents loaded.")
        return

    logger.info(f"Total pages loaded: {len(all_docs)}")

    # ── Initialise LLM and embeddings ─────────────────────────────────────────
    logger.info("Initialising LLM and embeddings...")

    generator_llm = LangchainLLMWrapper(
        ChatGroq(
            model="llama-3.1-8b-instant",  # smaller model = higher rate limits
            api_key=settings.groq_api_key,
            temperature=0.1,
            max_retries=5,
            request_timeout=60,
        )
    )

    embeddings = LangchainEmbeddingsWrapper(
        HuggingFaceEmbeddings(
            model_name="BAAI/bge-small-en-v1.5",
        )
    )

    # ── Generate testset ──────────────────────────────────────────────────────
    logger.info(f"Generating {TEST_SIZE} test questions (this takes ~5-10 minutes)...")

    generator = TestsetGenerator(
        llm=generator_llm,
        embedding_model=embeddings,
    )

    testset = generator.generate_with_langchain_docs(
        documents=all_docs,
        testset_size=TEST_SIZE,
    )

    # ── Save testset ──────────────────────────────────────────────────────────
    df = testset.to_pandas()
    logger.info(f"\nGenerated {len(df)} questions.")
    if "question_type" in df.columns:
        logger.info(f"Question types:\n{df['question_type'].value_counts().to_string()}")

    records = df.to_dict(orient="records")
    TESTSET_OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    with open(TESTSET_OUTPUT, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False, default=str)

    logger.info(f"Testset saved → {TESTSET_OUTPUT}")


if __name__ == "__main__":
    main()

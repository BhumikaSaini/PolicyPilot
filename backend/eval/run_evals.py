"""
Ragas Evaluation Runner + W&B Weave Tracing

Runs the full RAG pipeline against the generated testset and computes
Ragas core metrics. All LLM calls logged to W&B Weave for observability.

Ragas Core Metrics:
    Faithfulness      — Answers only claim what retrieved context supports.
                        Detects hallucination. Score 0-1, higher is better.
    Answer Relevancy  — Answer is relevant to the question asked.
                        Detects off-topic responses. Score 0-1.
    Context Precision — Of retrieved chunks, what fraction were useful?
                        Measures retrieval signal-to-noise. Score 0-1.
    Context Recall    — Was all needed information retrieved?
                        Detects missing context. Score 0-1.

Before/After Story:
    Run with RERANKING=false → results/baseline_metrics.json
    Run with RERANKING=true  → results/improved_metrics.json
    The eval_report.ipynb visualises the improvement.

Usage:
    cd backend
    RERANKING=false python eval/run_evals.py   # baseline
    RERANKING=true  python eval/run_evals.py   # with reranking

Output:
    eval/results/baseline_metrics.json  or  eval/results/improved_metrics.json
"""

import asyncio
import json
import logging
import os
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

TESTSET_PATH = Path(__file__).parent / "testset.json"
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

USE_RERANKING = os.getenv("RERANKING", "true").lower() == "true"
RUN_LABEL = "improved" if USE_RERANKING else "baseline"
RESULTS_FILE = RESULTS_DIR / f"{RUN_LABEL}_metrics.json"


async def run_rag_for_question(
    question: str,
    index,
    bm25_nodes: list,
    groq_client,
) -> dict:
    """
    Run the full RAG pipeline for one evaluation question.

    Returns dict with keys: question, answer, contexts, ground_truth
    in the format Ragas expects.
    """
    from app.services.retrieval import retrieve
    from app.utils.groq_client import GroqClient

    nodes, context = await retrieve(
        query=question,
        index=index,
        bm25_nodes=bm25_nodes,
        plan_name=None,   # no plan filter for eval — search across all plans
    )

    if not context.strip():
        return {
            "question": question,
            "answer": "No relevant context found in the documents.",
            "contexts": [],
        }

    prompt = (
        f"Answer the following question based strictly on the provided context.\n\n"
        f"Context:\n{context}\n\n"
        f"Question: {question}\n\n"
        f"Answer concisely and accurately. "
        f"If the context does not contain enough information, say so clearly."
    )

    answer = await groq_client.complete(
        prompt=prompt,
        max_tokens=512,
        temperature=0.0,
    )

    contexts = [n.node.text for n in nodes if n.node.text.strip()]

    return {
        "question": question,
        "answer": answer,
        "contexts": contexts,
    }


async def main():
    import weave
    from datasets import Dataset
    from ragas import evaluate
    from ragas.metrics import (
        faithfulness,
        answer_relevancy,
        context_precision,
        context_recall,
    )
    from langchain_groq import ChatGroq
    from langchain_huggingface import HuggingFaceEmbeddings
    from ragas.llms import LangchainLLMWrapper
    from ragas.embeddings import LangchainEmbeddingsWrapper

    from app.config import settings
    from app.services.indexing import load_indexes
    from app.utils.groq_client import GroqClient

    # ── Load testset ──────────────────────────────────────────────────────────
    if not TESTSET_PATH.exists():
        logger.error(
            f"Testset not found at {TESTSET_PATH}. "
            "Run generate_testset.py first."
        )
        return

    with open(TESTSET_PATH, encoding="utf-8") as f:
        testset = json.load(f)

    logger.info(f"Loaded {len(testset)} test questions.")
    logger.info(f"Run label: {RUN_LABEL} (reranking={'ON' if USE_RERANKING else 'OFF'})")

    # ── Init W&B Weave ────────────────────────────────────────────────────────
    if settings.wandb_api_key:
        weave.init(settings.wandb_project)
        logger.info(f"W&B Weave initialized: project={settings.wandb_project}")
    else:
        logger.warning("WANDB_API_KEY not set — skipping W&B Weave tracing.")

    # ── Load indexes ──────────────────────────────────────────────────────────
    logger.info("Loading indexes...")
    index, bm25_nodes = await load_indexes()
    groq_client = GroqClient()
    logger.info("Indexes loaded.")

    # ── Override reranking setting ────────────────────────────────────────────
    # Patch the config so retrieval service respects the RERANKING env var
    if not USE_RERANKING:
        import app.services.retrieval as retrieval_module
        original_rerank = retrieval_module._rerank

        def _no_op_rerank(query, nodes, top_n):
            """Bypass reranking for baseline run."""
            return nodes[:top_n]

        retrieval_module._rerank = _no_op_rerank
        logger.info("Reranking DISABLED for this run (baseline).")
    else:
        logger.info("Reranking ENABLED for this run (improved).")

    # ── Run RAG pipeline on all test questions ────────────────────────────────
    logger.info("Running RAG pipeline on test questions...")

    results = []
    for i, item in enumerate(testset):
        question = item.get("question", "")
        ground_truth = item.get("ground_truth", item.get("answer", ""))

        if not question:
            continue

        logger.info(f"  [{i+1}/{len(testset)}] {question[:70]!r}")

        result = await run_rag_for_question(
            question=question,
            index=index,
            bm25_nodes=bm25_nodes,
            groq_client=groq_client,
        )
        result["ground_truth"] = ground_truth
        results.append(result)

    logger.info(f"Completed {len(results)} RAG pipeline runs.")

    # ── Compute Ragas metrics ─────────────────────────────────────────────────
    logger.info("Computing Ragas metrics...")

    eval_dataset = Dataset.from_list([
        {
            "question": r["question"],
            "answer": r["answer"],
            "contexts": r["contexts"],
            "ground_truth": r["ground_truth"],
        }
        for r in results
    ])

    # Ragas needs LangChain-wrapped LLM and embeddings
    ragas_llm = LangchainLLMWrapper(
        ChatGroq(
            model="llama-3.3-70b-versatile",
            api_key=settings.groq_api_key,
            temperature=0.0,
        )
    )
    ragas_embeddings = LangchainEmbeddingsWrapper(
        HuggingFaceEmbeddings(model_name="BAAI/bge-small-en-v1.5")
    )

    result = evaluate(
        dataset=eval_dataset,
        metrics=[
            faithfulness,
            answer_relevancy,
            context_precision,
            context_recall,
        ],
        llm=ragas_llm,
        embeddings=ragas_embeddings,
        raise_exceptions=False,
    )

    # ── Save results ──────────────────────────────────────────────────────────
    metrics_dict = {
        "run_label": RUN_LABEL,
        "reranking_enabled": USE_RERANKING,
        "timestamp": datetime.utcnow().isoformat(),
        "n_questions": len(results),
        "metrics": {
            "faithfulness": float(result["faithfulness"]),
            "answer_relevancy": float(result["answer_relevancy"]),
            "context_precision": float(result["context_precision"]),
            "context_recall": float(result["context_recall"]),
        },
        "per_question_results": results,
    }

    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump(metrics_dict, f, indent=2, ensure_ascii=False, default=str)

    logger.info(f"Results saved → {RESULTS_FILE}")

    # ── Print summary ─────────────────────────────────────────────────────────
    print("\n" + "="*50)
    print(f"RAGAS EVALUATION RESULTS — {RUN_LABEL.upper()}")
    print("="*50)
    for metric, score in metrics_dict["metrics"].items():
        print(f"  {metric:<25} {score:.4f}")
    print("="*50 + "\n")


if __name__ == "__main__":
    asyncio.run(main())

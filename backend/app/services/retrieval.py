"""
Retrieval pipeline: route → retrieve → rerank → sentence-window expand → trim.

Per query:
1. Route to "hybrid" or "semantic" via query_router
2. Retrieve top-K candidates (vector only, or BM25+vector fused via RRF)
3. Apply plan_name metadata filter if provided (isolates per-plan retrieval for comparison cells)
4. Cross-encoder rerank top-K → top-N
5. Expand sentence windows (Small-to-Big pattern)
6. Trim to token budget
"""

import logging

from llama_index.core.postprocessor import MetadataReplacementPostProcessor, SentenceTransformerRerank
from llama_index.core.schema import NodeWithScore, QueryBundle
from llama_index.core.retrievers import VectorIndexRetriever
from llama_index.core.vector_stores.types import (
    FilterCondition,
    FilterOperator,
    MetadataFilter,
    MetadataFilters,
)
from llama_index.retrievers.bm25 import BM25Retriever

from app.config import settings
from app.utils.query_router import RetrievalStrategy, route_query

logger = logging.getLogger(__name__)

RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


async def retrieve(
    query: str,
    index,
    bm25_nodes: list,
    plan_name: str | None = None,
) -> tuple[list[NodeWithScore], str]:
    """
    Full retrieval pipeline: route → retrieve → rerank → expand → trim.

    Args:
        query: Search query or chat question.
        index: VectorStoreIndex from app.state.index.
        bm25_nodes: All nodes for BM25 corpus from app.state.bm25_nodes.
        plan_name: If provided, restricts retrieval to this plan's documents.
                   Used for every comparison table cell to prevent cross-plan
                   context contamination.

    Returns:
        (nodes, context) — reranked NodeWithScore list + trimmed context string.
    """
    strategy: RetrievalStrategy = route_query(query)
    filters = _build_metadata_filter(plan_name)

    logger.debug(
        f"Retrieving: strategy={strategy}, plan_filter={plan_name!r}, "
        f"query={query[:80]!r}"
    )

    nodes = await _retrieve_candidates(
        query=query,
        strategy=strategy,
        index=index,
        bm25_nodes=bm25_nodes,
        filters=filters,
        top_k=settings.retrieval_top_k,
    )

    if not nodes:
        logger.warning(f"No nodes retrieved for query: {query[:80]!r}")
        return [], ""

    nodes = _rerank(query=query, nodes=nodes, top_n=settings.rerank_top_n)
    nodes = _expand_sentence_windows(nodes)
    context = _trim_context_to_budget(nodes, max_tokens=settings.context_max_tokens)

    logger.debug(f"Retrieved {len(nodes)} nodes after reranking.")
    return nodes, context


def extract_citation_metadata(nodes: list[NodeWithScore]) -> dict:
    """
    Extract citation fields from the highest-scoring reranked node.

    Returns empty dict if nodes is empty.
    """
    if not nodes:
        return {}

    top_node = nodes[0].node
    metadata = top_node.metadata or {}

    words = top_node.text.split()
    excerpt = " ".join(words[:40])
    if len(words) > 40:
        excerpt += "..."

    return {
        "doc_id": metadata.get("doc_id", ""),
        "plan_name": metadata.get("plan_name", ""),
        "section_title": metadata.get("section_title", "General"),
        "page_number": metadata.get("page_number", 0),
        "excerpt": excerpt,
    }


# Internal helpers

async def _retrieve_candidates(
    query: str,
    strategy: RetrievalStrategy,
    index,
    bm25_nodes: list,
    filters: MetadataFilters | None,
    top_k: int,
) -> list[NodeWithScore]:
    """
    Retrieve candidates using semantic or hybrid search.

    Uses manual RRF fusion instead of QueryFusionRetriever to avoid
    LlamaIndex's forced dependency on Settings.llm (OpenAI).

    Manual post-filtering by plan_name replaces LlamaIndex MetadataFilters
    which silently drops all FAISS results when top_k < corpus_size / n_plans.
    """
    plan_name = _extract_plan_name_from_filters(filters)
    retrieval_top_k = top_k * 15 if plan_name else top_k

    vector_retriever = VectorIndexRetriever(
        index=index,
        similarity_top_k=retrieval_top_k,
    )
    vector_results = await vector_retriever.aretrieve(query)

    if strategy == "semantic":
        if plan_name:
            vector_results = _manual_filter_by_plan(vector_results, plan_name)
        return vector_results[:top_k]

    bm25_corpus = _filter_nodes_by_plan(bm25_nodes, filters)
    if not bm25_corpus:
        if plan_name:
            vector_results = _manual_filter_by_plan(vector_results, plan_name)
        return vector_results[:top_k]

    bm25_retriever = BM25Retriever.from_defaults(
        nodes=bm25_corpus,
        similarity_top_k=top_k,
    )
    bm25_results = bm25_retriever.retrieve(query)

    fused = _reciprocal_rank_fusion(
        ranked_lists=[vector_results, bm25_results],
        top_k=retrieval_top_k,
    )

    if plan_name:
        fused = _manual_filter_by_plan(fused, plan_name)

    return fused[:top_k]


def _rerank(
    query: str,
    nodes: list[NodeWithScore],
    top_n: int,
) -> list[NodeWithScore]:
    if len(nodes) <= top_n:
        return nodes

    reranker = SentenceTransformerRerank(
        model=RERANKER_MODEL,
        top_n=top_n,
    )
    query_bundle = QueryBundle(query_str=query)
    return reranker.postprocess_nodes(nodes, query_bundle=query_bundle)


def _expand_sentence_windows(nodes: list[NodeWithScore]) -> list[NodeWithScore]:
    """
    Replace each node's sentence-level text with its stored ±window context.

    SentenceWindowNodeParser stores the expanded context in metadata["window"].
    MetadataReplacementPostProcessor swaps node.text with that window so the
    LLM gets richer context while retrieval matched on the precise sentence.
    """
    window_replacer = MetadataReplacementPostProcessor(
        target_metadata_key="window",
    )
    try:
        return window_replacer.postprocess_nodes(nodes)
    except Exception as e:
        logger.warning(f"Sentence window expansion failed, using original nodes: {e}")
        return nodes


def _trim_context_to_budget(
    nodes: list[NodeWithScore],
    max_tokens: int,
) -> str:
    """
    Concatenate node texts up to a token budget (word_count × 1.3 estimate).

    Nodes are already reranked highest-first, so truncation drops least-relevant
    content. Each chunk is prefixed with section title and page for LLM grounding.
    """
    context_parts: list[str] = []
    total_tokens = 0.0

    for node_with_score in nodes:
        node = node_with_score.node
        text = node.text.strip()
        if not text:
            continue

        estimated_tokens = len(text.split()) * 1.3
        if total_tokens + estimated_tokens > max_tokens:
            break

        section = node.metadata.get("section_title", "")
        page = node.metadata.get("page_number", "")
        prefix = f"[ {section} — Page {page} ]" if section and page else ""
        chunk = f"{prefix}\n{text}" if prefix else text

        context_parts.append(chunk)
        total_tokens += estimated_tokens

    return "\n\n".join(context_parts)


def _build_metadata_filter(plan_name: str | None) -> MetadataFilters | None:
    if not plan_name:
        return None

    return MetadataFilters(
        filters=[
            MetadataFilter(
                key="plan_name",
                value=plan_name,
                operator=FilterOperator.EQ,
            )
        ],
        condition=FilterCondition.AND,
    )


def _filter_nodes_by_plan(
    nodes: list,
    filters: MetadataFilters | None,
) -> list:
    """
    Pre-filter BM25 corpus to nodes matching the plan_name filter.

    BM25Retriever doesn't natively support MetadataFilters, so we filter
    the corpus before passing it to BM25Retriever.
    """
    if filters is None:
        return nodes

    plan_name = None
    for f in filters.filters:
        if f.key == "plan_name" and f.operator == FilterOperator.EQ:
            plan_name = f.value
            break

    if plan_name is None:
        return nodes

    filtered = [n for n in nodes if n.metadata.get("plan_name") == plan_name]
    logger.debug(
        f"BM25 corpus filtered to {len(filtered)}/{len(nodes)} nodes "
        f"for plan: {plan_name!r}"
    )
    return filtered


def _manual_filter_by_plan(
    nodes: list[NodeWithScore],
    plan_name: str,
) -> list[NodeWithScore]:
    """
    Filter retrieved nodes to the target plan_name.

    Replaces LlamaIndex's built-in MetadataFilters on FAISS, which silently
    drops all results when top_k is too small to guarantee target-plan nodes.
    """
    filtered = [n for n in nodes if n.node.metadata.get("plan_name") == plan_name]
    logger.debug(
        f"Manual plan filter: {len(filtered)}/{len(nodes)} nodes "
        f"kept for plan: {plan_name!r}"
    )
    return filtered


def _extract_plan_name_from_filters(filters: MetadataFilters | None) -> str | None:
    if filters is None:
        return None
    for f in filters.filters:
        if f.key == "plan_name" and f.operator == FilterOperator.EQ:
            return f.value
    return None


def _reciprocal_rank_fusion(
    ranked_lists: list[list[NodeWithScore]],
    top_k: int,
    k: int = 60,
) -> list[NodeWithScore]:
    """
    Merge ranked lists using Reciprocal Rank Fusion.

    Score = Σ 1/(k + rank_i). k=60 is the standard constant from Cormack et al. (2009).
    Robust to score scale differences between BM25 and cosine similarity.
    """
    scores: dict[str, float] = {}
    node_map: dict[str, NodeWithScore] = {}

    for ranked_list in ranked_lists:
        for rank, node_with_score in enumerate(ranked_list):
            node_id = node_with_score.node.node_id
            rrf_score = 1.0 / (k + rank + 1)  # rank is 0-indexed so +1
            scores[node_id] = scores.get(node_id, 0.0) + rrf_score
            node_map[node_id] = node_with_score

    sorted_ids = sorted(scores.keys(), key=lambda nid: scores[nid], reverse=True)

    result = []
    for node_id in sorted_ids[:top_k]:
        node_with_score = node_map[node_id]
        result.append(NodeWithScore(node=node_with_score.node, score=scores[node_id]))

    return result

"""
Determines retrieval strategy based on query content.

Insurance queries fall into two buckets:
- Terminology-heavy (specific insurance keywords) → hybrid BM25 + semantic search.
  BM25 excels at exact term matching ("out-of-pocket maximum", "formulary tier 3").
- Conceptual/paraphrased → pure semantic vector search.

Routing is a deterministic keyword match — no LLM call, keeps latency low.
"""

import re
from typing import Literal

RetrievalStrategy = Literal["hybrid", "semantic"]

INSURANCE_KEYWORDS: frozenset[str] = frozenset({
    # Cost-sharing
    "deductible", "copay", "copayment", "coinsurance", "premium",
    "out-of-pocket", "out of pocket", "oop", "maximum", "maximum out-of-pocket",
    # Plan types
    "hmo", "ppo", "epo", "pos", "hsa", "fsa", "hra",
    "health maintenance", "preferred provider", "exclusive provider",
    # Network
    "in-network", "out-of-network", "network", "in network", "out of network",
    "provider", "specialist", "referral", "primary care", "pcp",
    # Pharmacy
    "formulary", "generic", "brand", "specialty drug", "tier",
    "prescription", "pharmacy", "drug",
    # Benefits
    "benefit", "coverage", "covered", "exclusion", "limitation",
    "prior authorization", "preauthorization", "pre-authorization",
    "rider", "amendment", "endorsement",
    # Document reference
    "section", "page", "schedule", "summary", "plan document", "sbc",
    "explanation of benefits", "eob",
    # Care
    "preventive", "preventative", "emergency", "urgent care", "inpatient",
    "outpatient", "mental health", "behavioral health", "substance",
    "maternity", "newborn", "pediatric", "vision", "dental",
    "rehabilitation", "skilled nursing", "hospice", "home health",
    "durable medical", "dme",
    # Financial
    "allowable", "allowed amount", "balance billing", "claim",
})


def route_query(query: str) -> RetrievalStrategy:
    """
    Determine retrieval strategy for a given query.

    Returns:
        "hybrid"   — BM25 + semantic with RRF fusion
        "semantic" — pure vector search
    """
    q_lower = query.lower()
    toks = set(re.findall(r"\b[\w-]+\b", q_lower))

    # Check multi-word phrases first
    for phrase in INSURANCE_KEYWORDS:
        if " " in phrase and phrase in q_lower:
            return "hybrid"

    if toks & INSURANCE_KEYWORDS:
        return "hybrid"

    return "semantic"

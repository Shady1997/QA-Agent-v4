"""
eval/retrieval_metrics.py (v6.2) — pure, testable retrieval metrics.

`compute_retrieval_metrics` takes, per query, the ordered list of retrieved
document ids and the set of relevant ids, and returns Recall@K, Precision@K,
and MRR. It has no dependency on the live retriever, so it's unit-testable
offline; `evaluate_retriever` (below) wires it to the real hybrid search.
"""
from __future__ import annotations

from typing import Dict, List, Sequence, Set


def _recall_at_k(retrieved: Sequence[str], relevant: Set[str], k: int) -> float:
    if not relevant:
        return 0.0
    top = set(retrieved[:k])
    return len(top & relevant) / len(relevant)


def _precision_at_k(retrieved: Sequence[str], relevant: Set[str], k: int) -> float:
    if k == 0:
        return 0.0
    top = retrieved[:k]
    if not top:
        return 0.0
    return sum(1 for r in top if r in relevant) / len(top)


def _reciprocal_rank(retrieved: Sequence[str], relevant: Set[str]) -> float:
    for i, doc_id in enumerate(retrieved, start=1):
        if doc_id in relevant:
            return 1.0 / i
    return 0.0


def compute_retrieval_metrics(
    per_query: List[Dict[str, object]], k: int = 5
) -> Dict[str, float]:
    """
    per_query: [{"retrieved": [id, ...], "relevant": [id, ...]}, ...]
    Returns mean Recall@K, Precision@K, MRR across queries.
    """
    if not per_query:
        return {"recall_at_k": 0.0, "precision_at_k": 0.0, "mrr": 0.0, "k": k, "queries": 0}

    recalls, precisions, rrs = [], [], []
    for q in per_query:
        retrieved = list(q.get("retrieved", []))          # type: ignore[arg-type]
        relevant = set(q.get("relevant", []))             # type: ignore[arg-type]
        recalls.append(_recall_at_k(retrieved, relevant, k))
        precisions.append(_precision_at_k(retrieved, relevant, k))
        rrs.append(_reciprocal_rank(retrieved, relevant))

    n = len(per_query)
    return {
        "recall_at_k": round(sum(recalls) / n, 4),
        "precision_at_k": round(sum(precisions) / n, 4),
        "mrr": round(sum(rrs) / n, 4),
        "k": k,
        "queries": n,
    }

"""Pure retrieval metrics."""
from app.eval.retrieval_metrics import compute_retrieval_metrics


def test_perfect_retrieval():
    per = [{"retrieved": ["a","b","c"], "relevant": ["a","b"]}]
    m = compute_retrieval_metrics(per, k=3)
    assert m["recall_at_k"] == 1.0
    assert m["mrr"] == 1.0


def test_partial_and_rank():
    per = [{"retrieved": ["x","a","y"], "relevant": ["a"]}]
    m = compute_retrieval_metrics(per, k=3)
    assert m["recall_at_k"] == 1.0
    assert m["mrr"] == 0.5           # relevant doc at rank 2
    assert round(m["precision_at_k"],3) == round(1/3,3)


def test_miss_and_empty():
    assert compute_retrieval_metrics([{"retrieved":["x"],"relevant":["a"]}], k=3)["mrr"] == 0.0
    assert compute_retrieval_metrics([], k=3)["queries"] == 0

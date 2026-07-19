"""Observability: track() records latency + token fields; summary aggregates."""
import app.utils.metrics as metrics


def test_track_and_summary(monkeypatch):
    metrics._ENABLED = True
    metrics._BUFFER.clear()
    with metrics.track("llm_call", prompt="x", model="m") as m:
        m["prompt_tokens"] = 10
        m["response_tokens"] = 20
        m["total_tokens"] = 30
    agg = metrics.summary()
    assert agg["llm_call"]["count"] == 1
    assert agg["llm_call"]["tokens"] == 30
    assert agg["llm_call"]["avg_latency_s"] >= 0


def test_estimate_tokens():
    assert metrics.estimate_tokens("a" * 40) == 10
    assert metrics.estimate_tokens("") == 0

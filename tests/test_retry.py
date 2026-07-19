"""Per-node retry policy."""
import app.utils.metrics as metrics
from app.utils.retry import with_retry


def test_retries_then_succeeds(monkeypatch):
    monkeypatch.setenv("NODE_RETRY_BACKOFF", "0")
    calls = {"n": 0}

    @with_retry(name="flaky", max_retries=3)
    def flaky(state):
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("transient")
        return {"ok": True}

    assert flaky({})["ok"] is True
    assert calls["n"] == 3


def test_raises_after_exhausting(monkeypatch):
    monkeypatch.setenv("NODE_RETRY_BACKOFF", "0")

    @with_retry(name="always", max_retries=1)
    def always(state):
        raise ValueError("nope")

    import pytest
    with pytest.raises(ValueError):
        always({})

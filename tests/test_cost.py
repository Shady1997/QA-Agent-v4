"""Cost estimation from env pricing."""
import app.utils.metrics as metrics


def test_zero_cost_by_default(monkeypatch):
    monkeypatch.delenv("COST_PER_1K_PROMPT", raising=False)
    monkeypatch.delenv("COST_PER_1K_COMPLETION", raising=False)
    assert metrics.cost_usd(1000, 1000) == 0.0


def test_cloud_pricing(monkeypatch):
    monkeypatch.setenv("COST_PER_1K_PROMPT", "0.003")
    monkeypatch.setenv("COST_PER_1K_COMPLETION", "0.015")
    assert metrics.cost_usd(1000, 1000) == round(0.003 + 0.015, 6)

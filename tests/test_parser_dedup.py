"""Test-case parser + dedup (core utilities)."""
from app.utils.parser import parse_test_cases
import app.utils.dedup as dedup


def test_parser_extracts_fields():
    raw = "Title: Login\nFeature: Auth\nSteps:\n1. open\n2. submit\nExpected Result: ok\nPriority: High"
    tcs = parse_test_cases(raw)
    assert len(tcs) == 1
    assert tcs[0].title == "Login"
    assert len(tcs[0].steps) == 2


def test_dedup_removes_duplicates(monkeypatch):
    # deterministic embeddings: identical text → identical vector
    monkeypatch.setattr(dedup.embeddings, "embed_documents",
                        lambda sigs: [[1.0, 0.0] if "Login" in s else [0.0, 1.0] for s in sigs])
    a = {"title": "Login", "steps": ["open", "submit"], "expected_result": "ok"}
    b = {"title": "Login", "steps": ["open", "submit"], "expected_result": "ok"}
    c = {"title": "Logout", "steps": ["click logout"], "expected_result": "bye"}
    kept, dropped = dedup.dedup_test_cases([a, b, c])
    assert len(kept) == 2 and len(dropped) == 1


def test_dedup_trivial_passthrough():
    kept, dropped = dedup.dedup_test_cases([{"title": "one", "steps": ["x"]}])
    assert len(kept) == 1 and dropped == []

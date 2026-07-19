"""Adaptive + recursive routing (pure functions)."""
import pytest
from app.nodes.routing import parse_mode, route_mode, route_after_approval, parse_refinement


@pytest.mark.parametrize("prompt,expected", [
    ("work on QA-1", "full"),
    ("review QA-1 with full analysis", "full"),
    ("just generate tests for QA-1", "fast"),
    ("skip analysis and generate QA-1", "fast"),
    ("quickly make tests for QA-1", "fast"),
    ("generate directly for QA-1", "fast"),
    ("do a thorough deep analysis of QA-1", "full"),  # full wins over 'fast' hints
])
def test_parse_mode(prompt, expected):
    assert parse_mode(prompt) == expected


def test_route_mode():
    assert route_mode({"mode": "fast"}) == "fast"
    assert route_mode({"mode": "full"}) == "full"
    assert route_mode({}) == "full"                     # default


def test_route_after_approval():
    assert route_after_approval({"approval_decision": "approved"}) == "approved"
    assert route_after_approval({"approval_decision": "refine"}) == "refine"
    assert route_after_approval({"approval_decision": "rejected"}) == "rejected"
    assert route_after_approval({}) == "rejected"       # fail-closed default


def test_parse_refinement():
    r = parse_refinement("add more negative cases")
    assert r["decision"] == "refine" and "negative" in r["feedback"]
    r2 = parse_refinement("enhance: make expected results concrete")
    assert r2["feedback"].startswith("make expected")
    assert parse_refinement("looks good") == {}          # not a refine request

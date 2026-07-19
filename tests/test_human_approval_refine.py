"""human_approval gate — refine branch passes through without pushing/rejecting."""
from app.nodes.human_approval import human_approval
CASES = [{"title": "TC1"}, {"title": "TC2"}]


def test_refine_passthrough():
    out = human_approval({"approval_decision": "refine", "test_cases_structured": CASES})
    assert out["approval_decision"] == "refine"
    assert out["approved_test_cases"] == []

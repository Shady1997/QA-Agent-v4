"""Approval gate node: fail-closed unless explicitly approved."""
from app.nodes.human_approval import human_approval

CASES = [{"title": "TC1"}, {"title": "TC2"}, {"title": "TC3"}]


def test_approved_all_when_no_subset():
    out = human_approval({"approval_decision": "approved", "test_cases_structured": CASES})
    assert out["approval_decision"] == "approved"
    assert len(out["approved_test_cases"]) == 3


def test_approved_subset_preserved():
    out = human_approval({"approval_decision": "approved",
                          "test_cases_structured": CASES,
                          "approved_test_cases": [CASES[0], CASES[2]]})
    assert len(out["approved_test_cases"]) == 2


def test_fail_closed_when_pending_or_rejected():
    for decision in ("pending", "rejected", ""):
        out = human_approval({"approval_decision": decision, "test_cases_structured": CASES})
        assert out["approval_decision"] == "rejected"
        assert out["approved_test_cases"] == []

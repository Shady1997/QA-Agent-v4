"""Fine-tuning dataset + learning few-shot formatting helpers."""
from app.learning.dataset import _case_to_output, _input_for
from app.learning.examples import _format_case

CASE = {"title": "Login valid", "feature": "Auth", "scenario": "happy path",
        "preconditions": "user exists", "test_data": "u/p",
        "steps": ["open", "submit"], "expected_result": "dashboard", "priority": "High"}


def test_case_to_output_has_key_fields():
    out = _case_to_output(CASE)
    assert "Title: Login valid" in out and "1. open" in out and "Expected Result: dashboard" in out


def test_input_for_uses_feature_scenario():
    inp = _input_for(CASE)
    assert "Auth" in inp and "happy path" in inp
    assert _input_for({}) == "General application behavior"


def test_format_case_readable():
    block = _format_case(CASE)
    assert "Login valid" in block and "Expected Result: dashboard" in block

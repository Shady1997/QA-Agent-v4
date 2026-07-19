"""Xray Test issue description embeds steps + expected result (fallback path)."""
from app.jira.xray_client import XrayClient


def test_description_contains_steps_and_expected():
    tc = {"title": "Login", "feature": "Auth", "scenario": "valid login",
          "preconditions": "user exists", "test_data": "u/p",
          "steps": ["open", "enter", "submit"], "expected_result": "dashboard"}
    d = XrayClient._description(tc)
    assert "Auth" in d and "user exists" in d
    assert "open" in d and "enter" in d and "submit" in d
    assert "dashboard" in d

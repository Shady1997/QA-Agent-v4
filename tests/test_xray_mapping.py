"""Xray step mapping: test case → manual steps (data first, expected last)."""
from app.jira.xray_client import test_case_to_steps as to_steps


def test_steps_place_data_and_result():
    tc = {"title": "Login", "steps": ["open", "enter creds", "submit"],
          "test_data": "user/pass", "expected_result": "dashboard shown"}
    steps = to_steps(tc)
    assert len(steps) == 3
    assert steps[0]["data"] == "user/pass"       # data on first step
    assert steps[0]["result"] == ""
    assert steps[-1]["result"] == "dashboard shown"  # expected on last step


def test_empty_steps_makes_one_synthetic_step():
    tc = {"title": "Smoke", "scenario": "app loads", "expected_result": "ok"}
    steps = to_steps(tc)
    assert len(steps) == 1
    assert steps[0]["result"] == "ok"

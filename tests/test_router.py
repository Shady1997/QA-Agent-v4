"""Router: freeform text → (intent, state overrides)."""
from app.chat import route


def test_work_on_routes_to_review():
    assert route("work on QA-123") == ("review", {"story_key": "QA-123", "mode": "full"})


def test_review_and_generate_variants():
    assert route("review QA-500 please")[0] == "review"
    assert route("generate tests for QA-9")[0] == "review"


def test_execute_keys_and_story():
    assert route("execute QA-1, QA-2") == ("execute", {"test_keys": ["QA-1", "QA-2"]})
    assert route("execute story QA-50") == ("execute", {"story_key": "QA-50"})


def test_plan_and_demo_and_empty():
    assert route("plan from resources")[0] == "plan"
    assert route("run demo saucedemo")[0] == "demo"
    assert route("") == ("", {})


def test_review_requires_a_key():
    # "review" without a key should not misfire as a review intent.
    intent, _ = route("please review the results")
    assert intent != "review"

"""Heuristic quality scorers."""
from app.eval.scorers import score_test_case, score_scenario, score_suite, grounding_ratio

GOOD = {"title": "Login with valid credentials", "steps": ["open login page","enter username","enter password","click submit"],
        "expected_result": "user lands on the dashboard", "preconditions": "user exists",
        "priority": "High", "test_data": "user/pass"}
BAD = {"title": "x", "steps": [], "expected_result": ""}


def test_good_case_scores_high():
    r = score_test_case(GOOD)
    assert r["score"] >= 0.85 and r["issues"] == []


def test_bad_case_scores_low_with_issues():
    r = score_test_case(BAD)
    assert r["score"] < 0.4
    assert "no steps" in r["issues"] and "no expected result" in r["issues"]


def test_vague_expected_result_flagged():
    r = score_test_case({**GOOD, "expected_result": "works"})
    assert "expected result too vague to verify" in r["issues"]


def test_scenario_gwt():
    good = score_scenario("Given a user, When they log in, Then dashboard appears")
    assert good["score"] >= 0.8
    bad = score_scenario("do login")
    assert bad["score"] < good["score"]


def test_suite_aggregates_and_flags_weak():
    s = score_suite([GOOD, BAD, {**GOOD, "feature": "Auth"}])
    assert s["count"] == 3
    assert len(s["weak_cases"]) >= 1
    assert s["coverage_features"] == 1


def test_grounding_ratio():
    ctx = "the invoice date must not be in the future for a sales invoice"
    high = grounding_ratio({"title": "invoice date future", "steps": ["enter invoice date"], "expected_result": "future rejected"}, ctx)
    low = grounding_ratio({"title": "quantum banana teleport", "steps": ["xyzzy"], "expected_result": "frobnicate"}, ctx)
    assert high > low

"""
eval/scorers.py (v6.2) — objective, offline quality scoring.

Turns "the tests look fine" into a number. These are heuristic scorers (no LLM
needed) so they run in CI and quantify improvement over time:

  • score_test_case   — completeness + testability of one case (0..1 + issues)
  • score_scenario    — Given/When/Then structure & specificity of one scenario
  • score_suite       — aggregate quality + coverage + grounding across a batch
  • grounding_ratio   — fraction of a case's content grounded in the source
                        context (a cheap hallucination proxy)

An optional LLM-judge lives in eval/judge.py for teams that want a second,
model-based opinion; the heuristics are the always-on baseline.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List

_ACTION_VERBS = {
    "click", "enter", "select", "open", "navigate", "verify", "submit", "input",
    "choose", "check", "login", "logout", "search", "add", "remove", "save",
    "upload", "download", "assert", "validate", "press", "type", "fill",
}


def _tokens(text: str) -> List[str]:
    return re.findall(r"[a-zA-Z\u0600-\u06FF]{3,}", (text or "").lower())


# ---------------------------------------------------------------------------
# Test case
# ---------------------------------------------------------------------------

def score_test_case(tc: Dict[str, Any]) -> Dict[str, Any]:
    """Completeness + testability of one test case. Returns {score, issues, checks}."""
    checks: Dict[str, bool] = {}
    issues: List[str] = []

    title = (tc.get("title") or "").strip()
    steps = [s for s in (tc.get("steps") or []) if str(s).strip()]
    expected = (tc.get("expected_result") or "").strip()

    checks["has_title"] = bool(title)
    checks["title_meaningful"] = len(title) >= 8
    checks["has_steps"] = len(steps) >= 1
    checks["multi_step"] = len(steps) >= 2
    checks["has_expected_result"] = bool(expected)
    checks["has_preconditions"] = bool((tc.get("preconditions") or "").strip())
    checks["has_priority"] = bool(tc.get("priority"))
    checks["has_test_data"] = bool((tc.get("test_data") or "").strip())
    # steps should read like actions
    step_text = " ".join(steps).lower()
    checks["actionable_steps"] = any(v in step_text for v in _ACTION_VERBS)
    # expected result should be verifiable, not vague
    checks["verifiable_expected"] = bool(expected) and not re.fullmatch(
        r"(works?|ok|pass(ed)?|success)\.?", expected.strip().lower()
    )

    if not checks["has_title"]:
        issues.append("missing title")
    if not checks["has_steps"]:
        issues.append("no steps")
    if not checks["has_expected_result"]:
        issues.append("no expected result")
    if checks["has_expected_result"] and not checks["verifiable_expected"]:
        issues.append("expected result too vague to verify")
    if not checks["actionable_steps"]:
        issues.append("steps lack action verbs")

    # Weighted score — the must-haves dominate.
    weights = {
        "has_title": 1, "title_meaningful": 0.5, "has_steps": 2, "multi_step": 0.5,
        "has_expected_result": 2, "verifiable_expected": 1, "has_preconditions": 0.5,
        "has_priority": 0.5, "has_test_data": 0.5, "actionable_steps": 1,
    }
    got = sum(w for key, w in weights.items() if checks.get(key))
    score = round(got / sum(weights.values()), 3)
    return {"score": score, "issues": issues, "checks": checks}


# ---------------------------------------------------------------------------
# Scenario
# ---------------------------------------------------------------------------

def score_scenario(text: str) -> Dict[str, Any]:
    low = (text or "").lower()
    checks = {
        "has_given": "given" in low,
        "has_when": "when" in low,
        "has_then": "then" in low,
        "specific": len(_tokens(text)) >= 6,
        "actionable": any(v in low for v in _ACTION_VERBS),
    }
    issues = []
    if not (checks["has_given"] and checks["has_when"] and checks["has_then"]):
        issues.append("not full Given/When/Then")
    if not checks["specific"]:
        issues.append("too short / non-specific")
    score = round(sum(1 for v in checks.values() if v) / len(checks), 3)
    return {"score": score, "issues": issues, "checks": checks}


# ---------------------------------------------------------------------------
# Grounding (cheap hallucination proxy)
# ---------------------------------------------------------------------------

def grounding_ratio(tc: Dict[str, Any], context: str) -> float:
    """
    Fraction of the test case's content tokens that also appear in the source
    context. Low grounding on a case with concrete values is a hallucination
    smell (not a proof). Returns 0..1; 1.0 if there's nothing to check.
    """
    ctx = set(_tokens(context))
    if not ctx:
        return 1.0
    body = " ".join([
        tc.get("title", ""), tc.get("scenario", ""), tc.get("preconditions", ""),
        " ".join(tc.get("steps") or []), tc.get("expected_result", ""),
    ])
    toks = _tokens(body)
    if not toks:
        return 1.0
    grounded = sum(1 for t in toks if t in ctx)
    return round(grounded / len(toks), 3)


# ---------------------------------------------------------------------------
# Suite
# ---------------------------------------------------------------------------

def score_suite(cases: List[Dict[str, Any]], context: str = "") -> Dict[str, Any]:
    if not cases:
        return {"count": 0, "avg_quality": 0.0, "coverage_features": 0,
                "weak_cases": [], "avg_grounding": None}

    per = [score_test_case(c) for c in cases]
    avg_quality = round(sum(p["score"] for p in per) / len(per), 3)
    features = {(c.get("feature") or "").strip() for c in cases if (c.get("feature") or "").strip()}
    weak = [
        {"title": c.get("title", "?"), "score": p["score"], "issues": p["issues"]}
        for c, p in zip(cases, per) if p["score"] < 0.6
    ]
    grounding = None
    if context:
        grounding = round(sum(grounding_ratio(c, context) for c in cases) / len(cases), 3)

    return {
        "count": len(cases),
        "avg_quality": avg_quality,
        "coverage_features": len(features),
        "weak_cases": weak,
        "avg_grounding": grounding,
    }

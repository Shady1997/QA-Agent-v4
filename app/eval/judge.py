"""
eval/judge.py (v6.2) — OPTIONAL LLM-as-judge (needs Ollama).

Heuristic scorers are the always-on baseline; this adds a model opinion for
teams that want it. Kept small and defensive — never crashes the eval run.
"""
from __future__ import annotations
import json
from typing import Any, Dict, List


def judge_test_cases(cases: List[Dict[str, Any]], context: str = "") -> Dict[str, Any]:
    from app.nodes._common import run_template
    sample = cases[:10]
    payload = json.dumps(
        [{"title": c.get("title"), "steps": c.get("steps"),
          "expected_result": c.get("expected_result")} for c in sample],
        ensure_ascii=False,
    )
    # Reuses the prompt registry / loader; expects an 'eval_judge' template.
    raw = run_template("eval_judge", context=context[:4000], test_cases=payload)
    try:
        return json.loads(raw)
    except Exception:
        return {"raw": raw[:2000], "note": "judge output was not valid JSON"}

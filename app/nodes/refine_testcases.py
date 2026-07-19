"""
refine_testcases (v6.5) — the recursive "enhance" node.

When the human asks to improve the generated cases at the approval gate, the
graph loops back here with their feedback, enhances the existing test cases,
and returns to the approval gate for another look. Runs any number of times.

Degrades safely: if the LLM call fails, the existing cases are returned
unchanged (with a note) so the loop never dead-ends.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

from app.state import QAState
from app.utils.retry import with_retry
from app.utils.logger import log_step, log_success, log_error, Timer
from app.utils.parser import parse_test_cases
from app.nodes._common import run_template


@with_retry(name="refine_testcases")
def refine_testcases(state: QAState) -> Dict[str, Any]:
    feedback = (state.get("refine_feedback") or "").strip()
    existing: List[Dict[str, Any]] = state.get("test_cases_structured", []) or []
    count = int(state.get("refine_count", 0)) + 1

    try:
        with Timer(f"Refine Test Cases (pass {count})"):
            log_step(f"Enhancing {len(existing)} case(s) per feedback: {feedback[:80]!r}")
            if not existing:
                return {"refine_count": count}

            payload = json.dumps(existing, ensure_ascii=False, default=str)[:12000]
            response = run_template(
                "refine_testcases",
                feedback=feedback or "Improve clarity, add missing negative cases, "
                                     "and make expected results concrete and verifiable.",
                existing_test_cases=payload,
            )
            refined = [tc.model_dump() for tc in parse_test_cases(response)]

            if not refined:                       # model returned nothing usable
                log_success("No parseable refinements — keeping existing cases")
                return {"refine_count": count}

            log_success(f"Refined into {len(refined)} case(s)")
            return {
                "test_cases_structured": refined,
                "refine_count": count,
                # reset the decision so the gate asks again
                "approval_decision": "pending",
                "approved_test_cases": [],
            }

    except Exception as e:
        log_error("Refine Test Cases", e)
        return {"refine_count": count, "approval_decision": "pending"}

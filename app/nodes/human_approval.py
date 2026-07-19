"""
human_approval (v5) — the human-in-the-loop gate.

The graph is compiled with `interrupt_before=["human_approval"]`, so execution
PAUSES right before this node. The driver (interactive chat / `review` command)
then:
  1. shows the generated test cases,
  2. collects the human's decision,
  3. writes `approval_decision` + `approved_test_cases` into the graph state
     via `graph.update_state(...)`,
  4. resumes with `graph.invoke(None, config)`.

When the node finally runs (after resume), it just normalizes/validates the
decision the human recorded and logs a summary. It NEVER auto-approves: if no
explicit approval was recorded, it treats the batch as rejected (fail-closed),
so nothing reaches Xray without a human "yes".
"""
from __future__ import annotations

from typing import Any, Dict, List

from app.state import QAState
from app.utils.logger import log_step, log_success, log_warning


def human_approval(state: QAState) -> Dict[str, Any]:
    decision = (state.get("approval_decision") or "pending").strip().lower()
    all_cases: List[Dict[str, Any]] = state.get("test_cases_structured", []) or []
    approved: List[Dict[str, Any]] = state.get("approved_test_cases") or []

    log_step("Human approval gate")

    if decision == "approved":
        # If the human approved without selecting a subset, approve everything.
        if not approved:
            approved = all_cases
        summary = {
            "decision": "approved",
            "total_generated": len(all_cases),
            "approved": len(approved),
            "rejected": len(all_cases) - len(approved),
            "comment": state.get("approval_comment", ""),
        }
        log_success(f"Approved {len(approved)}/{len(all_cases)} test case(s) for Xray")
        return {"approval_decision": "approved", "approved_test_cases": approved, "approval_summary": summary}

    if decision == "refine":
        # Pass through to the refine loop — nothing is pushed, nothing rejected.
        log_success("Refinement requested — looping back to enhance the cases")
        return {"approval_decision": "refine", "approved_test_cases": []}

    # Fail-closed: anything that isn't an explicit approval means DO NOT push.
    log_warning(f"No approval recorded (decision='{decision}') — nothing will be pushed to Xray")
    return {
        "approval_decision": "rejected",
        "approved_test_cases": [],
        "approval_summary": {
            "decision": decision or "rejected",
            "total_generated": len(all_cases),
            "approved": 0,
            "rejected": len(all_cases),
            "comment": state.get("approval_comment", ""),
        },
    }

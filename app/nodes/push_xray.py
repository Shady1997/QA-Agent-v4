"""
push_xray (v5) — publish ONLY human-approved test cases to Xray.

Runs after the human_approval gate. If the decision wasn't "approved" (or the
approved list is empty), it does nothing — the fail-closed guarantee. Each
approved case becomes an Xray Test issue with manual steps, linked back to the
originating story, and optionally added to a Test Plan / Test Execution.
"""
from __future__ import annotations

from typing import Any, Dict, List

from app.state import QAState
from app.jira.xray_client import get_xray
from app.utils.logger import log_step, log_success, log_warning, log_error, Timer


def push_xray(state: QAState) -> Dict[str, Any]:
    try:
        with Timer("Xray Publish (approved only)"):
            decision = (state.get("approval_decision") or "").strip().lower()
            approved: List[Dict[str, Any]] = state.get("approved_test_cases") or []

            if decision != "approved" or not approved:
                log_warning("No approved test cases — skipping Xray push (fail-closed).")
                return {"xray_keys": []}

            xray = get_xray()
            if not xray.ready():
                log_warning("Xray/Jira not configured — cannot push approved tests.")
                return {"xray_keys": []}

            log_step(f"Publishing {len(approved)} approved test(s) to Xray")
            outcome = xray.publish_tests(
                test_cases=approved,
                story_key=state.get("story_key", ""),
                test_plan_key=state.get("xray_test_plan_key", ""),
                test_execution_key=state.get("xray_test_execution_key", ""),
            )
            keys = outcome.get("xray_keys", [])
            log_success(f"Pushed {len(keys)} Xray Test(s): {', '.join(keys) or '—'}")
            if outcome.get("failed"):
                log_warning(f"{outcome['failed']} test(s) failed to publish")

            return {"xray_keys": keys, "jira_keys": keys}

    except Exception as e:
        log_error("Xray Publish", e)
        return {"xray_keys": []}

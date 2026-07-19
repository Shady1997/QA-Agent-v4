"""
update_test_status — push Pass/Fail back to Jira (or Xray) for each execution.

For each execution with a `test_key`:
  - Add a comment summarizing the run
  - Transition the issue to a configurable state (default: keep open)
  - If Xray, post a TestRun via REST API (optional, future-friendly)

Configurable via env:
  JIRA_PASS_TRANSITION   — workflow name to apply on pass (default: none)
  JIRA_FAIL_TRANSITION   — workflow name to apply on fail (default: none)
  JIRA_ADD_COMMENT       — "1" to add a comment summarizing the run (default: 1)
"""
from __future__ import annotations

import os
from typing import Any, Dict

from app.state import QAState
from app.jira.client import get_jira
from app.utils.logger import log_step, log_success, log_warning, log_info


PASS_TRANSITION = os.getenv("JIRA_PASS_TRANSITION", "").strip()
FAIL_TRANSITION = os.getenv("JIRA_FAIL_TRANSITION", "").strip()
ADD_COMMENT = os.getenv("JIRA_ADD_COMMENT", "1") not in {"0", "false", "no"}


def _comment_body(execution: Dict[str, Any], bugs_for_test: list) -> str:
    status = execution["status"].upper()
    icon = {"PASSED": "✅", "FAILED": "❌", "BLOCKED": "🚫", "SKIPPED": "⏭"}.get(status, "•")

    lines = [
        f"{icon} *QA Agent v4 execution: {status}*",
        "",
        f"- *Duration:* {execution['duration_ms']} ms",
        f"- *Started:* {execution['started_at']}",
        f"- *Steps:* {len(execution.get('step_results', []))}",
    ]

    if execution["status"] != "passed":
        lines.append(f"- *Failed at step:* {execution.get('failed_step_index')}")
        lines.append(f"- *Error:* {execution.get('error_summary', '')[:200]}")
        if bugs_for_test:
            keys = ", ".join(b.get("jira_key", "(unfiled)") for b in bugs_for_test)
            lines.append(f"- *Bug(s) filed:* {keys}")

    lines += [
        "",
        f"_Evidence dir:_ {execution.get('evidence_dir', '')}",
    ]
    return "\n".join(lines)


def _do_transition(jira, key: str, transition_name: str) -> bool:
    try:
        transitions = jira.transitions(key)
        target = next(
            (t for t in transitions
             if t["name"].lower() == transition_name.lower()),
            None,
        )
        if not target:
            log_warning(f"No transition '{transition_name}' available for {key}")
            return False
        jira.transition_issue(key, target["id"])
        return True
    except Exception as exc:
        log_warning(f"Transition failed for {key}: {exc}")
        return False


def update_test_status(state: QAState):
    executions = state.get("executions", []) or []
    bugs = state.get("bugs", []) or []

    if not executions:
        return {}

    jira = get_jira()
    if jira is None:
        log_warning("Jira not configured — skipping status update")
        return {}

    has_keys = any(e.get("test_key") for e in executions)
    if not has_keys:
        log_info("No test_keys on executions — nothing to update in Jira")
        return {}

    log_step("Updating test status in Jira")
    updated = 0

    # Group bugs by related test
    bugs_by_test: Dict[str, list] = {}
    for bug in bugs:
        key = bug.get("related_test_key")
        if key:
            bugs_by_test.setdefault(key, []).append(bug)

    for execution in executions:
        key = execution.get("test_key")
        if not key:
            continue

        if ADD_COMMENT:
            try:
                jira.add_comment(key, _comment_body(execution, bugs_by_test.get(key, [])))
            except Exception as exc:
                log_warning(f"Comment failed for {key}: {exc}")

        # Optional workflow transition
        target_transition = (
            PASS_TRANSITION if execution["status"] == "passed" else FAIL_TRANSITION
        )
        if target_transition:
            _do_transition(jira, key, target_transition)

        updated += 1

    log_success(f"Updated {updated} Jira test(s)")
    return {}

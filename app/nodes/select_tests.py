"""
select_tests — resolve which test cases to execute.

Three input sources, checked in order:
  1. state["test_cases_to_execute"]      — already provided (e.g. from demo_runner)
  2. state["test_keys"]                  — list of Jira keys ["QA-101", ...]
  3. state["story_key"]                  — story; fetch all linked tests
  4. state["test_cases_structured"]      — fallback to whatever the planning
                                            pipeline produced earlier in the run

After resolution, only cases with `automation_candidate=True` AND non-empty
`executable_steps` are kept. The rest are recorded as `blocked` so they
show up in the report.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List

from app.state import QAState
from app.jira.client import get_jira
from app.utils.logger import log_step, log_success, log_warning, log_info


PROJECT = os.getenv("JIRA_PROJECT", "")


def _fetch_by_keys(keys: List[str]) -> List[Dict[str, Any]]:
    """Fetch issues from Jira by key and reconstruct test-case dicts."""
    jira = get_jira()
    if not jira or not keys:
        return []
    cases = []
    for key in keys:
        try:
            issue = jira.issue(key)
            cases.append({
                "title": issue.fields.summary,
                "test_key": key,
                "description": getattr(issue.fields, "description", "") or "",
                # executable_steps must be parsed from description or a custom field
                "executable_steps": _extract_executable_steps(
                    getattr(issue.fields, "description", "") or ""
                ),
                "_source": "jira",
            })
        except Exception as exc:
            log_warning(f"Failed to fetch {key}: {exc}")
    return cases


def _fetch_by_story(story_key: str) -> List[Dict[str, Any]]:
    """Fetch all tests linked to a story (by 'tests' or 'Relates' link)."""
    jira = get_jira()
    if not jira or not story_key:
        return []
    try:
        # JQL: any issue linked to the story
        jql = f'project = {PROJECT} AND issue in linkedIssues("{story_key}") ' \
              f'AND issuetype in ("Test", "Task") ORDER BY key ASC'
        issues = jira.search_issues(jql, maxResults=200)
    except Exception as exc:
        log_warning(f"JQL search failed: {exc}")
        return []
    keys = [i.key for i in issues]
    log_info(f"Found {len(keys)} test(s) linked to {story_key}")
    return _fetch_by_keys(keys)


def _extract_executable_steps(description: str) -> List[Dict[str, Any]]:
    """
    Pull a JSON block out of a Jira description if it's surrounded by
    ```executable_steps ... ``` fences (our publisher emits this).
    """
    import json
    import re
    if not description:
        return []
    match = re.search(
        r"```executable_steps\s*(.*?)```",
        description,
        re.DOTALL | re.IGNORECASE,
    )
    if not match:
        # Fallback: any json fenced block
        match = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", description, re.DOTALL)
    if not match:
        return []
    try:
        return json.loads(match.group(1).strip())
    except Exception:
        return []


def select_tests(state: QAState):
    log_step("Selecting tests to execute")

    cases: List[Dict[str, Any]] = []

    # 1. already provided
    if state.get("test_cases_to_execute"):
        cases = list(state["test_cases_to_execute"])
        log_info(f"Using {len(cases)} pre-provided test case(s)")

    # 2. specific Jira keys
    elif state.get("test_keys"):
        cases = _fetch_by_keys(state["test_keys"])
        log_info(f"Resolved {len(cases)} case(s) from {len(state['test_keys'])} keys")

    # 3. story
    elif state.get("story_key"):
        cases = _fetch_by_story(state["story_key"])

    # 4. local planning output
    elif state.get("test_cases_structured"):
        cases = list(state["test_cases_structured"])
        log_info(f"Using {len(cases)} case(s) from current planning run")

    # Triage: only keep executable ones
    runnable = [c for c in cases if c.get("automation_candidate", True)
                and (c.get("executable_steps") or [])]
    blocked = [c for c in cases if not (c.get("executable_steps") or [])]

    if blocked:
        log_warning(
            f"{len(blocked)} case(s) skipped — no executable_steps. "
            "Re-run planning with v4 prompt to generate them."
        )

    log_success(f"{len(runnable)} case(s) ready for execution")

    return {"test_cases_to_execute": runnable}

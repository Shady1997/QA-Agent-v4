"""
jira_bug_creator — create Jira bugs from analyzed failures.

For each Bug in state["bugs"] (not already created):
  - POST to Jira as Bug issuetype
  - Link to the related test (Relates issue link, or Defect link if Xray)
  - Attach evidence files (screenshots, video, trace)
  - Populate `jira_key` and `created=True` on the bug dict

If JIRA isn't configured, marks all bugs as not-created and logs once.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.state import QAState
from app.jira.client import get_jira
from app.utils.logger import log_step, log_success, log_warning, log_error, log_info


PROJECT = os.getenv("JIRA_PROJECT", "")
BUG_ISSUETYPE = os.getenv("JIRA_BUG_ISSUETYPE", "Bug")
LINK_TYPE = os.getenv("JIRA_BUG_LINK_TYPE", "Relates")
MAX_ATTACHMENT_BYTES = int(os.getenv("JIRA_MAX_ATTACHMENT_BYTES", str(15 * 1024 * 1024)))


def _build_fields(bug: Dict[str, Any]) -> Dict[str, Any]:
    cls = bug.get("classification") or {}
    fields = {
        "project":     {"key": PROJECT},
        "summary":     bug["summary"][:255],
        "description": bug["description"],
        "issuetype":   {"name": BUG_ISSUETYPE},
        "labels":      [
            "AI_QA", "Generated", "Auto_Bug",
            f"category_{cls.get('category', 'Unknown')}",
        ],
    }
    # Priority — some projects don't allow it, fall back silently in caller
    priority = cls.get("priority")
    if priority:
        fields["priority"] = {"name": priority}
    return fields


def _attach_files(jira, issue_key: str, paths: List[str]) -> int:
    attached = 0
    for path_str in paths or []:
        path = Path(path_str)
        if not path.exists():
            continue
        try:
            if path.stat().st_size > MAX_ATTACHMENT_BYTES:
                log_warning(f"Skipping (too large): {path}")
                continue
            with path.open("rb") as f:
                jira.add_attachment(issue=issue_key, attachment=f, filename=path.name)
            attached += 1
        except Exception as exc:
            log_warning(f"Attach failed for {path}: {exc}")
    return attached


def _link_to_test(jira, bug_key: str, test_key: Optional[str]) -> bool:
    if not test_key:
        return False
    try:
        jira.create_issue_link(type=LINK_TYPE, inwardIssue=bug_key, outwardIssue=test_key)
        return True
    except Exception as exc:
        log_warning(f"Link {bug_key} → {test_key} failed: {exc}")
        return False


def _create_one(jira, bug: Dict[str, Any]) -> None:
    fields = _build_fields(bug)
    try:
        issue = jira.create_issue(fields=fields)
    except Exception as exc:
        # Retry without priority if that was the problem
        if "priority" in str(exc).lower():
            fields.pop("priority", None)
            try:
                issue = jira.create_issue(fields=fields)
            except Exception as exc2:
                log_error("create_bug", exc2)
                bug["created"] = False
                return
        else:
            log_error("create_bug", exc)
            bug["created"] = False
            return

    bug["jira_key"] = issue.key
    bug["created"] = True

    # Link to related test
    if bug.get("related_test_key"):
        linked = _link_to_test(jira, issue.key, bug["related_test_key"])
        if linked:
            log_info(f"    🔗 linked to {bug['related_test_key']}")

    # Attach evidence
    n = _attach_files(jira, issue.key, bug.get("evidence_paths", []))
    log_info(f"    📎 {n} evidence file(s) attached")


def jira_bug_creator(state: QAState):
    bugs = state.get("bugs", []) or []
    pending = [b for b in bugs if not b.get("created")]

    if not pending:
        log_info("No bugs to create")
        return {"bugs": bugs}

    jira = get_jira()
    if jira is None or not PROJECT:
        log_warning(
            "Jira not configured — bugs remain in state.bugs but won't be filed. "
            "Set JIRA_URL, JIRA_EMAIL, JIRA_API_TOKEN, JIRA_PROJECT to enable."
        )
        return {"bugs": bugs}

    log_step(f"Creating {len(pending)} Jira bug(s)")
    for bug in pending:
        log_info(f"  ▶ {bug['summary'][:80]}")
        _create_one(jira, bug)
        if bug.get("created"):
            log_success(f"    ✅ {bug['jira_key']}")

    created = [b for b in bugs if b.get("created")]
    log_success(f"Created {len(created)} / {len(pending)} bug(s)")
    return {"bugs": bugs}

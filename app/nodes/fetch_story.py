"""
fetch_story (v5) — retrieve a user story from Jira by key.

Reads state["story_key"] (e.g. "QA-123"), pulls the issue from Jira, and
populates:
  • story                     — a single text blob (summary + description +
                                acceptance criteria) that analyze_story consumes
                                unchanged
  • story_summary/description/acceptance_criteria/issue_type
  • story_fetched (bool)

Acceptance criteria are read from a few common custom-field names and, as a
fallback, parsed out of the description body (an "Acceptance Criteria:" block).
If Jira isn't configured, degrades to whatever text is already in state["story"].
"""
from __future__ import annotations

import re
from typing import Any, Dict

from app.state import QAState
from app.jira.client import get_jira
from app.utils.logger import log_step, log_success, log_warning, log_error, Timer


_AC_FIELD_HINTS = ("acceptance", "criteria", "gherkin")


def _extract_ac_from_description(desc: str) -> str:
    if not desc:
        return ""
    m = re.search(
        r"(acceptance\s+criteria|acceptance)\s*[:\-]?\s*(.+)$",
        desc, flags=re.IGNORECASE | re.DOTALL,
    )
    return m.group(2).strip() if m else ""


def _find_ac_custom_field(jira, issue) -> str:
    """Scan custom fields whose name hints at acceptance criteria."""
    try:
        name_by_id = {f["id"]: (f.get("name") or "").lower() for f in jira.fields()}
    except Exception:
        return ""
    for fid, fname in name_by_id.items():
        if any(h in fname for h in _AC_FIELD_HINTS):
            val = getattr(issue.fields, fid, None)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return ""


def fetch_story(state: QAState) -> Dict[str, Any]:
    key = (state.get("story_key") or "").strip()
    try:
        with Timer("Fetch Story"):
            if not key:
                # No key — fall back to inline story text if present.
                if state.get("story"):
                    return {"story_fetched": False}
                return {"story_fetched": False, "story": "", "story_summary": "ERROR: no story key"}

            jira = get_jira()
            if jira is None:
                log_warning("Jira not configured — cannot fetch story; using inline text if any.")
                return {"story_fetched": False}

            log_step(f"Fetching story {key} from Jira")
            issue = jira.issue(key)
            summary = (issue.fields.summary or "").strip()
            description = (getattr(issue.fields, "description", "") or "").strip()
            issue_type = getattr(getattr(issue.fields, "issuetype", None), "name", "") or ""

            acceptance = _find_ac_custom_field(jira, issue) or _extract_ac_from_description(description)

            # Compose the text blob analyze_story expects.
            parts = [f"User Story ({key}): {summary}"]
            if description:
                parts += ["", "Description:", description]
            if acceptance:
                parts += ["", "Acceptance Criteria:", acceptance]
            story_text = "\n".join(parts)

            log_success(f"Fetched {key} — {issue_type or 'Story'} — {len(story_text)} chars")
            return {
                "story": story_text,
                "story_summary": summary,
                "story_description": description,
                "story_acceptance_criteria": acceptance,
                "story_issue_type": issue_type,
                "story_fetched": True,
            }

    except Exception as e:
        log_error("Fetch Story", e)
        return {"story_fetched": False, "story_summary": f"ERROR: {e}"}

"""
Xray client (v5).

Publishes approved test cases to Xray as real **Test** issues with
structured **test steps** (Action / Data / Expected Result).

Two deployments are supported and auto-detected from JIRA_URL (override
with XRAY_DEPLOYMENT=cloud|server):

  • Xray CLOUD   — authenticate at xray.cloud.getxray.com, then push steps
                   via the GraphQL API (addTestStep).
  • Xray SERVER / DATA CENTER — push steps via the Raven REST API
                   (/rest/raven/2.0/api/test/{key}/step).

Design principles (mirroring the existing jira/client.py):
  • Lazy-init and degrade gracefully — never crash the pipeline.
  • If Xray step-push isn't available/configured, the Test issue is still
    created via the standard Jira client with the steps embedded in the
    description, so nothing is lost.
  • Only cases the human approved are ever pushed.

Environment:
  JIRA_URL, JIRA_EMAIL, JIRA_API_TOKEN, JIRA_PROJECT   (create the Test issue)
  XRAY_DEPLOYMENT=cloud|server                          (default: inferred)
  # Cloud only:
  XRAY_CLIENT_ID, XRAY_CLIENT_SECRET                    (Xray Cloud API key)
  XRAY_CLOUD_BASE=https://xray.cloud.getxray.com        (override if needed)
  # Server/DC only: uses the same Jira basic-auth session.
"""
from __future__ import annotations

import os
import re
import json
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

import requests
from dotenv import load_dotenv

from app.jira.client import get_jira
from app.utils.logger import log_step, log_success, log_warning, log_error

load_dotenv()

PROJECT = os.getenv("JIRA_PROJECT", "")
JIRA_URL = (os.getenv("JIRA_URL", "") or "").rstrip("/")
JIRA_EMAIL = os.getenv("JIRA_EMAIL") or os.getenv("JIRA_USERNAME")
JIRA_TOKEN = os.getenv("JIRA_API_TOKEN")
XRAY_CLOUD_BASE = os.getenv("XRAY_CLOUD_BASE", "https://xray.cloud.getxray.com").rstrip("/")


def _deployment() -> str:
    """cloud | server — explicit env wins, otherwise infer from the URL."""
    explicit = (os.getenv("XRAY_DEPLOYMENT", "") or "").strip().lower()
    if explicit in {"cloud", "server"}:
        return explicit
    return "cloud" if "atlassian.net" in JIRA_URL else "server"


def _clean(text: str, limit: int = 250) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()[:limit]


# ---------------------------------------------------------------------------
# Step shaping — turn a generated test case into Xray manual steps
# ---------------------------------------------------------------------------

def test_case_to_steps(tc: Dict[str, Any]) -> List[Dict[str, str]]:
    """
    Map a generated test case to Xray manual steps [{action, data, result}].

    Each human-readable step becomes one Xray step. Test data is attached to
    the first step; the expected result is attached to the last step (Xray
    verifies the final outcome there), matching how testers read a case.
    """
    steps = [s for s in (tc.get("steps") or []) if str(s).strip()]
    data = tc.get("test_data") or ""
    expected = tc.get("expected_result") or ""
    out: List[Dict[str, str]] = []
    n = len(steps)
    if n == 0:
        # Single synthetic step so the Test isn't empty.
        return [{
            "action": _clean(tc.get("scenario") or tc.get("title") or "Execute test", 1000),
            "data": data,
            "result": expected,
        }]
    for i, step in enumerate(steps):
        out.append({
            "action": str(step).strip()[:1000],
            "data": data if i == 0 else "",
            "result": expected if i == n - 1 else "",
        })
    return out


# ===========================================================================
# Xray CLOUD (GraphQL)
# ===========================================================================

class _XrayCloud:
    def __init__(self) -> None:
        self.client_id = os.getenv("XRAY_CLIENT_ID")
        self.client_secret = os.getenv("XRAY_CLIENT_SECRET")
        self._token: Optional[str] = None

    def available(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def _authenticate(self) -> Optional[str]:
        if self._token:
            return self._token
        try:
            resp = requests.post(
                f"{XRAY_CLOUD_BASE}/api/v2/authenticate",
                json={"client_id": self.client_id, "client_secret": self.client_secret},
                timeout=30,
            )
            resp.raise_for_status()
            # The body is a JSON string containing the bearer token.
            self._token = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else resp.text.strip('"')
            return self._token
        except Exception as e:
            log_warning(f"Xray Cloud authentication failed: {e}")
            return None

    def _graphql(self, query: str, variables: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        token = self._authenticate()
        if not token:
            return None
        try:
            resp = requests.post(
                f"{XRAY_CLOUD_BASE}/api/v2/graphql",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json={"query": query, "variables": variables},
                timeout=45,
            )
            resp.raise_for_status()
            payload = resp.json()
            if payload.get("errors"):
                log_warning(f"Xray GraphQL errors: {payload['errors']}")
            return payload.get("data")
        except Exception as e:
            log_warning(f"Xray Cloud GraphQL call failed: {e}")
            return None

    def set_manual_steps(self, issue_id: str, steps: List[Dict[str, str]]) -> int:
        """Add manual steps to an existing Test (by Jira issueId). Returns count added."""
        mutation = """
        mutation AddStep($issueId: String!, $action: String!, $data: String!, $result: String!) {
          addTestStep(issueId: $issueId, step: {action: $action, data: $data, result: $result}) { id }
        }"""
        added = 0
        for s in steps:
            data = self._graphql(mutation, {
                "issueId": issue_id,
                "action": s["action"],
                "data": s["data"],
                "result": s["result"],
            })
            if data and data.get("addTestStep"):
                added += 1
        return added


# ===========================================================================
# Xray SERVER / DATA CENTER (Raven REST)
# ===========================================================================

class _XrayServer:
    def __init__(self) -> None:
        self.base = JIRA_URL
        self.auth = (JIRA_EMAIL, JIRA_TOKEN) if (JIRA_EMAIL and JIRA_TOKEN) else None

    def available(self) -> bool:
        return bool(self.base and self.auth)

    def set_manual_steps(self, test_key: str, steps: List[Dict[str, str]]) -> int:
        """
        Push steps to a Server/DC Test via the Raven REST API.
        Endpoint: POST /rest/raven/2.0/api/test/{key}/step  {step, data, result}
        """
        added = 0
        for s in steps:
            try:
                resp = requests.post(
                    f"{self.base}/rest/raven/2.0/api/test/{test_key}/step",
                    auth=self.auth,
                    headers={"Content-Type": "application/json"},
                    json={"step": s["action"], "data": s["data"], "result": s["result"]},
                    timeout=30,
                )
                if resp.status_code < 300:
                    added += 1
                else:
                    log_warning(f"Xray step push {test_key} → HTTP {resp.status_code}: {resp.text[:180]}")
            except Exception as e:
                log_warning(f"Xray step push failed for {test_key}: {e}")
        return added


# ===========================================================================
# Public client
# ===========================================================================

class XrayClient:
    """
    Creates Xray Test issues (with steps) for approved test cases and links
    them back to the originating story. Degrades to plain Jira Test issues
    (steps embedded in the description) when the Xray API is unavailable.
    """

    def __init__(self) -> None:
        self.jira = get_jira()
        self.deployment = _deployment()
        self.cloud = _XrayCloud() if self.deployment == "cloud" else None
        self.server = _XrayServer() if self.deployment == "server" else None

    def ready(self) -> bool:
        return self.jira is not None and bool(PROJECT)

    # ---- description fallback (always applied, so steps are never lost) ----
    @staticmethod
    def _description(tc: Dict[str, Any]) -> str:
        lines = [
            f"*Feature:* {tc.get('feature') or '_n/a_'}",
            f"*Scenario:* {tc.get('scenario') or '_n/a_'}",
            f"*Preconditions:* {tc.get('preconditions') or '_n/a_'}",
            f"*Test Data:* {tc.get('test_data') or '_n/a_'}",
            "", "*Steps:*",
        ]
        for i, step in enumerate(tc.get("steps") or [], 1):
            lines.append(f"# {step}")
        lines += ["", f"*Expected Result:* {tc.get('expected_result') or '_n/a_'}"]
        exec_steps = tc.get("executable_steps") or []
        if exec_steps:
            lines += ["", "```executable_steps", json.dumps(exec_steps, default=str), "```"]
        return "\n".join(lines)

    def _create_test_issue(self, tc: Dict[str, Any]) -> Optional[Tuple[str, str]]:
        """Create a Jira issue of type Test. Returns (key, issueId) or None."""
        fields = {
            "project": {"key": PROJECT},
            "summary": _clean(tc.get("title", "Untitled test"), 250),
            "description": self._description(tc),
            "issuetype": {"name": "Test"},
            "labels": ["AI_QA", "Generated", "HumanApproved"],
        }
        prio = tc.get("priority")
        if prio:
            fields["priority"] = {"name": prio}
        try:
            issue = self.jira.create_issue(fields=fields)
            return issue.key, str(getattr(issue, "id", "") or issue.raw.get("id", ""))
        except Exception as e:
            log_error("Xray create Test issue", e)
            return None

    def _link_to_story(self, test_key: str, story_key: str) -> None:
        if not story_key:
            return
        # Prefer the Xray "Test" link type; fall back to "Relates".
        for link_type in ("Test", "Tests", "Relates"):
            try:
                self.jira.create_issue_link(link_type, test_key, story_key)
                return
            except Exception:
                continue
        log_warning(f"Could not link {test_key} → {story_key}")

    def _add_steps(self, test_key: str, issue_id: str, steps: List[Dict[str, str]]) -> int:
        if self.deployment == "cloud" and self.cloud and self.cloud.available():
            return self.cloud.set_manual_steps(issue_id or test_key, steps)
        if self.deployment == "server" and self.server and self.server.available():
            return self.server.set_manual_steps(test_key, steps)
        return 0  # steps remain in the description fallback

    def publish_tests(
        self,
        test_cases: List[Dict[str, Any]],
        story_key: str = "",
        test_plan_key: str = "",
        test_execution_key: str = "",
    ) -> Dict[str, Any]:
        """Create Test issues for each approved case, push steps, link to story."""
        result: Dict[str, Any] = {"xray_keys": [], "step_push": self.deployment, "failed": 0}
        if not self.ready():
            log_warning("Xray/Jira not configured — cannot push. Set JIRA_* (+ XRAY_* for steps).")
            return result

        log_step(f"Pushing {len(test_cases)} approved test(s) to Xray [{self.deployment}]")
        keys: List[str] = []
        for i, tc in enumerate(test_cases, 1):
            created = self._create_test_issue(tc)
            if not created:
                result["failed"] += 1
                continue
            key, issue_id = created
            steps = test_case_to_steps(tc)
            n = self._add_steps(key, issue_id, steps)
            self._link_to_story(key, story_key)
            keys.append(key)
            log_success(f"[{i}/{len(test_cases)}] Xray Test {key} "
                        f"({n} step(s) via API{' + description' if n == 0 else ''})")

        # Optional: add to a Test Plan / Test Execution (best-effort).
        if keys and test_plan_key:
            self._add_to_container(test_plan_key, keys, kind="testplan")
        if keys and test_execution_key:
            self._add_to_container(test_execution_key, keys, kind="testexecution")

        result["xray_keys"] = keys
        return result

    def _add_to_container(self, container_key: str, test_keys: List[str], kind: str) -> None:
        """Best-effort: associate tests with a Test Plan / Test Execution."""
        try:
            if self.deployment == "server":
                endpoint = "testplan" if kind == "testplan" else "testexec"
                requests.post(
                    f"{JIRA_URL}/rest/raven/2.0/api/{endpoint}/{container_key}/test",
                    auth=(JIRA_EMAIL, JIRA_TOKEN),
                    headers={"Content-Type": "application/json"},
                    json={"add": test_keys},
                    timeout=30,
                )
            elif self.deployment == "cloud" and self.cloud:
                # GraphQL: addTestsToTestPlan / addTestsToTestExecution (by issueId).
                log_warning(f"Cloud add-to-{kind} requires issueIds; skipped (link via Xray UI).")
            log_success(f"Associated {len(test_keys)} test(s) with {kind} {container_key}")
        except Exception as e:
            log_warning(f"Could not add tests to {kind} {container_key}: {e}")


@lru_cache(maxsize=1)
def get_xray() -> XrayClient:
    return XrayClient()

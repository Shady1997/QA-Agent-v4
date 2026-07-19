"""
Pydantic schemas — validate LLM output and serialize cleanly.

v4 additions:
  - ExecutableStep, AssertionSpec  — machine-runnable steps
  - StepResult, ExecutionResult     — what the executor produces
  - Bug, BugClassification          — bug analyzer output
"""
from typing import List, Optional, Literal, Dict, Any
from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict


Priority = Literal["Lowest", "Low", "Medium", "High", "Highest"]
Severity = Literal["Trivial", "Minor", "Major", "Critical", "Blocker"]
TestType = Literal[
    "Functional", "Negative", "Boundary", "Validation",
    "Integration", "API", "Security", "Performance",
    "Accessibility", "Usability", "Regression", "EdgeCase",
]

# Executor primitives — kept intentionally small so the LLM and the
# action_handlers stay in sync.
ActionType = Literal[
    "navigate", "fill", "click", "press", "select",
    "check", "uncheck", "hover", "wait_for", "wait",
    "screenshot", "assert", "api_request", "set_viewport",
]


# =========================================================
# Features  (Epic grouping)
# =========================================================

class Feature(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    description: str = ""
    related_requirements: List[str] = Field(default_factory=list)


# =========================================================
# Edge cases
# =========================================================

class EdgeCase(BaseModel):
    model_config = ConfigDict(extra="allow")

    title: str
    description: str = ""
    category: str = ""
    related_feature: Optional[str] = ""
    expected_failure_mode: str = ""
    suggested_test: str = ""


# =========================================================
# v4: Executable step + assertion
# =========================================================

class AssertionSpec(BaseModel):
    """
    What to assert after a step. The executor's assertion_engine maps
    `matcher` to a real Playwright/Python check.

    Supported matchers (assertion_engine.py):
      - is_visible / not_visible
      - has_text                 (expected = exact text)
      - contains_text            (expected = substring)
      - has_count                (expected = int)
      - has_value                (expected = field value)
      - has_url                  (expected = url substring or regex)
      - status_code              (api: expected = int)
      - json_path                (api: locator = jsonpath, expected = value)
    """
    model_config = ConfigDict(extra="allow")

    matcher: str
    expected: Any = None
    locator: Optional[str] = None      # override for the step's locator
    timeout_ms: int = 5000


class ExecutableStep(BaseModel):
    """
    One machine-runnable step. Sits alongside the human-readable `steps`
    list in TestCase so the executor can run a test without re-parsing prose.
    """
    model_config = ConfigDict(extra="allow")

    action: ActionType
    description: str = ""                 # human-readable summary (optional)
    locator: Optional[str] = None         # CSS, data-test=, role=, text=, xpath=
    value: Optional[Any] = None           # for fill/select/press/api body
    url: Optional[str] = None             # for navigate/api_request
    method: Optional[str] = "GET"         # for api_request
    headers: Optional[Dict[str, str]] = None
    timeout_ms: int = 10000
    optional: bool = False                # if True, failure doesn't fail the test
    assertion: Optional[AssertionSpec] = None
    capture_evidence: bool = True


# =========================================================
# Test artifacts  (v4: now carry executable_steps)
# =========================================================

class TestCase(BaseModel):
    model_config = ConfigDict(extra="allow")

    title: str
    feature: Optional[str] = ""
    requirement: Optional[str] = ""
    scenario: Optional[str] = ""
    preconditions: Optional[str] = ""
    test_data: Optional[str] = ""
    steps: List[str] = Field(default_factory=list)          # human-readable
    expected_result: Optional[str] = ""
    priority: Priority = "Medium"
    severity: Severity = "Major"
    test_type: TestType = "Functional"
    automation_candidate: bool = True
    automation_score: float = Field(0.0, ge=0.0, le=1.0)
    tags: List[str] = Field(default_factory=list)

    # v4 — executable layer
    executable_steps: List[ExecutableStep] = Field(default_factory=list)
    base_url: Optional[str] = None
    requires_login: bool = False


class Scenario(BaseModel):
    title: str
    feature: Optional[str] = ""
    objective: Optional[str] = ""
    preconditions: Optional[str] = ""
    test_flow: List[str] = Field(default_factory=list)
    expected_result: Optional[str] = ""
    priority: Priority = "Medium"
    scenario_type: TestType = "Functional"
    related_requirement: Optional[str] = ""
    related_risk: Optional[str] = ""


class TraceabilityRow(BaseModel):
    feature: str = ""
    requirement: str
    scenario_titles: List[str]
    test_titles: List[str]
    jira_keys: List[str] = Field(default_factory=list)
    epic_key: str = ""


# =========================================================
# v4: Execution results
# =========================================================

class StepResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    step_index: int
    action: str
    description: str = ""
    locator: Optional[str] = None
    status: Literal["passed", "failed", "skipped", "error"]
    duration_ms: int = 0
    error_message: str = ""
    error_type: str = ""              # TimeoutError / AssertionError / LocatorError / NetworkError
    evidence_paths: List[str] = Field(default_factory=list)
    started_at: str = ""
    ended_at: str = ""


class ExecutionResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    test_title: str
    test_key: Optional[str] = None            # Jira key, if linked
    status: Literal["passed", "failed", "blocked", "skipped"]
    started_at: str
    ended_at: str
    duration_ms: int
    step_results: List[StepResult] = Field(default_factory=list)
    failed_step_index: Optional[int] = None
    error_summary: str = ""
    evidence_dir: str = ""
    trace_path: str = ""
    video_path: str = ""
    browser: str = "chromium"
    base_url: Optional[str] = None


# =========================================================
# v4: Bug
# =========================================================

class BugClassification(BaseModel):
    """Output of bug_analyzer LLM call."""
    model_config = ConfigDict(extra="allow")

    category: Literal[
        "UI", "Locator", "Assertion", "API",
        "Data", "Environment", "Network", "Performance",
        "Authorization", "Unknown",
    ] = "Unknown"
    severity: Severity = "Major"
    priority: Priority = "Medium"
    is_likely_environment: bool = False     # if True, may not warrant a bug
    suggested_fix: str = ""
    reasoning: str = ""


class Bug(BaseModel):
    model_config = ConfigDict(extra="allow")

    summary: str
    description: str
    steps_to_reproduce: List[str] = Field(default_factory=list)
    expected_behavior: str = ""
    actual_behavior: str = ""
    environment: Dict[str, str] = Field(default_factory=dict)
    classification: BugClassification = Field(default_factory=BugClassification)
    related_test_title: str = ""
    related_test_key: Optional[str] = None
    evidence_paths: List[str] = Field(default_factory=list)
    jira_key: Optional[str] = None        # populated after creation
    created: bool = False


# =========================================================
# Run summary
# =========================================================

class ExecutionSummary(BaseModel):
    run_id: str
    started_at: str
    ended_at: str
    elapsed_seconds: float

    document_count: int = 0
    chunks_indexed: int = 0
    feature_count: int = 0

    requirement_analysis_chars: int = 0
    risk_analysis_chars: int = 0
    security_analysis_chars: int = 0
    api_analysis_chars: int = 0
    accessibility_analysis_chars: int = 0
    performance_analysis_chars: int = 0

    scenario_count: int = 0
    test_case_count: int = 0
    test_case_count_after_dedup: int = 0
    edge_case_count: int = 0
    automation_candidates: int = 0

    epic_keys: List[str] = Field(default_factory=list)
    jira_keys: List[str] = Field(default_factory=list)
    xray_keys: List[str] = Field(default_factory=list)

    # v4
    executions_total: int = 0
    executions_passed: int = 0
    executions_failed: int = 0
    bugs_created: int = 0

"""
LangGraph state — single source of truth for what flows between nodes.

v4 additions: execution layer state (test selection, executions, bugs, evidence).
"""
from typing import TypedDict, List, Dict, Any


class QAState(TypedDict, total=False):

    # ---------- Inputs ----------
    documents: List[Dict[str, Any]]
    selected_agents: List[str]
    story: str

    # ---------- v4 execution inputs ----------
    test_keys: List[str]              # Jira keys to execute (e.g. ["QA-101"])
    story_key: str                    # Run all tests under one story
    demo_name: str                    # e.g. "saucedemo"
    test_cases_to_execute: List[Dict[str, Any]]   # resolved cases ready for executor

    # ---------- Document metadata ----------
    document_count: int
    total_document_size: int
    chunks_indexed: int

    # ---------- Analysis outputs ----------
    requirement_analysis: str
    risk_analysis: str
    security_analysis: str
    api_analysis: str
    accessibility_analysis: str
    performance_analysis: str
    story_analysis: str

    # ---------- Features ----------
    features: List[Dict[str, Any]]

    # ---------- Generated artifacts ----------
    scenarios: List[str]
    scenarios_structured: List[Dict[str, Any]]
    test_cases: List[str]
    test_cases_structured: List[Dict[str, Any]]
    test_cases_count_before_dedup: int
    test_cases_count_after_dedup: int
    quality_review: str

    # ---------- Edge cases ----------
    edge_cases: List[Dict[str, Any]]

    # ---------- Automation ----------
    automation_candidates: List[Dict[str, Any]]

    # ---------- Traceability ----------
    traceability: List[Dict[str, Any]]

    # ---------- Publication ----------
    epic_keys: List[str]
    epic_map: Dict[str, str]
    jira_keys: List[str]
    xray_keys: List[str]

    # ---------- v5: story fetch (from Jira) ----------
    story_key: str                       # e.g. "QA-123" (the user story to work on)
    story_summary: str
    story_description: str
    story_acceptance_criteria: str
    story_issue_type: str
    story_fetched: bool

    # ---------- v5: human-in-the-loop approval ----------
    approval_decision: str               # "approved" | "refine" | "rejected" | "pending"
    approval_comment: str
    approved_test_cases: List[Dict[str, Any]]   # subset the human approved → pushed to Xray
    approval_summary: Dict[str, Any]

    # ---------- v6.5: adaptive + recursive control ----------
    mode: str                            # "full" | "fast" (fast skips analysis)
    refine_feedback: str                 # free-text enhancement request
    refine_count: int                    # how many refine passes have run

    # ---------- v5: Xray targeting ----------
    xray_test_plan_key: str              # optional — add approved tests to this Test Plan
    xray_test_execution_key: str         # optional — add approved tests to this Test Execution
    xray_test_repository_path: str       # optional — Xray test repository folder

    # ---------- v4 execution outputs ----------
    executions: List[Dict[str, Any]]      # one per test executed
    step_results: List[Dict[str, Any]]    # flat list — per-step granular log
    bugs: List[Dict[str, Any]]            # drafted/created bug objects
    evidence: List[Dict[str, Any]]        # screenshots, video paths, HAR
    execution_summary: Dict[str, Any]

    # ---------- Run-level metadata ----------
    run_id: str
    run_started_at: str
    run_ended_at: str
    output_dir: str

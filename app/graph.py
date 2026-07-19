"""
LangGraph workflows (v4).

Three graphs:

  graph           — full planning pipeline (v3 behavior, unchanged)
  story_graph     — small planning graph for a single story (v3, unchanged)
  execution_graph — NEW v4: select tests → execute → analyze bugs →
                    file bugs → update Jira → write report
  demo_graph      — NEW v4: load demo YAML → same execution loop

The planning graph ends at `report` exactly like v3.
The execution graphs share the `select_tests → execute_testcase → bug_analyzer
→ jira_bug_creator → update_test_status → evidence_collector` tail.
"""
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from app.state import QAState


def _make_checkpointer():
    """
    v6: durable checkpointer so a paused review survives a process restart.
    Falls back to in-memory if the sqlite checkpoint extra isn't installed.
    """
    import os
    path = os.getenv("LANGGRAPH_CHECKPOINT_DB", "app/memory/checkpoints.db")
    try:
        import sqlite3
        from langgraph.checkpoint.sqlite import SqliteSaver
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        return SqliteSaver(sqlite3.connect(path, check_same_thread=False))
    except Exception:
        return MemorySaver()

# v3 planning nodes
from app.nodes.load_documents import load_documents
from app.nodes.requirement_analyst import requirement_analyst
from app.nodes.risk_analyst import risk_analyst
from app.nodes.security_analyst import security_analyst
from app.nodes.api_analyst import api_analyst
from app.nodes.accessibility_analyst import accessibility_analyst
from app.nodes.performance_analyst import performance_analyst
from app.nodes.feature_extractor import feature_extractor
from app.nodes.generate_scenarios import generate_scenarios
from app.nodes.edge_case_analyst import edge_case_analyst
from app.nodes.generate_testcases import generate_testcases
from app.nodes.automation_candidate_detector import automation_candidate_detector
from app.nodes.quality_reviewer import quality_reviewer
from app.nodes.traceability_matrix import traceability_matrix
from app.nodes.publish_jira import publish_jira
from app.nodes.report_generator import report_generator
from app.nodes.analyze_story import analyze_story

# v4 execution nodes
from app.nodes.select_tests import select_tests
from app.nodes.execute_testcase import execute_testcase
from app.nodes.bug_analyzer import bug_analyzer
from app.nodes.jira_bug_creator import jira_bug_creator
from app.nodes.update_test_status import update_test_status
from app.nodes.evidence_collector import evidence_collector
from app.nodes.demo_runner import demo_runner

# v5 human-in-the-loop nodes
from app.nodes.fetch_story import fetch_story
from app.nodes.human_approval import human_approval
from app.nodes.push_xray import push_xray

# v6.5 adaptive + recursive
from app.nodes.refine_testcases import refine_testcases
from app.nodes.routing import route_mode, route_after_approval


# =========================================================
# Full planning graph (v3 behavior)
# =========================================================

def _build_full_graph():
    builder = StateGraph(QAState)

    builder.add_node("load_documents",          load_documents)
    builder.add_node("requirement",             requirement_analyst)
    builder.add_node("risk",                    risk_analyst)
    builder.add_node("security",                security_analyst)
    builder.add_node("api",                     api_analyst)
    builder.add_node("accessibility",           accessibility_analyst)
    builder.add_node("performance",             performance_analyst)
    builder.add_node("features",                feature_extractor)
    builder.add_node("scenarios",               generate_scenarios)
    builder.add_node("edge_cases",              edge_case_analyst)
    builder.add_node("testcases",               generate_testcases)
    builder.add_node("automation_candidates",   automation_candidate_detector)
    builder.add_node("quality_review",          quality_reviewer)
    builder.add_node("traceability",            traceability_matrix)
    builder.add_node("jira",                    publish_jira)
    builder.add_node("report",                  report_generator)

    builder.set_entry_point("load_documents")
    builder.add_edge("load_documents", "requirement")

    for parallel_node in ["risk", "security", "api", "accessibility", "performance"]:
        builder.add_edge("requirement", parallel_node)
    for parallel_node in ["risk", "security", "api", "accessibility", "performance"]:
        builder.add_edge(parallel_node, "features")

    builder.add_edge("features",              "scenarios")
    builder.add_edge("scenarios",             "edge_cases")
    builder.add_edge("edge_cases",            "testcases")
    builder.add_edge("testcases",             "automation_candidates")
    builder.add_edge("automation_candidates", "quality_review")
    builder.add_edge("quality_review",        "traceability")
    builder.add_edge("traceability",          "jira")
    builder.add_edge("jira",                  "report")
    builder.add_edge("report",                END)

    return builder.compile()


graph = _build_full_graph()


# =========================================================
# Story planning graph (v3 behavior)
# =========================================================

def _build_story_graph():
    builder = StateGraph(QAState)
    builder.add_node("analyze_story", analyze_story)
    builder.add_node("features",      feature_extractor)
    builder.add_node("scenarios",     generate_scenarios)
    builder.add_node("edge_cases",    edge_case_analyst)
    builder.add_node("testcases",     generate_testcases)
    builder.add_node("automation",    automation_candidate_detector)
    builder.add_node("traceability",  traceability_matrix)
    builder.add_node("jira",          publish_jira)
    builder.add_node("report",        report_generator)

    builder.set_entry_point("analyze_story")
    builder.add_edge("analyze_story", "features")
    builder.add_edge("features",      "scenarios")
    builder.add_edge("scenarios",     "edge_cases")
    builder.add_edge("edge_cases",    "testcases")
    builder.add_edge("testcases",     "automation")
    builder.add_edge("automation",    "traceability")
    builder.add_edge("traceability",  "jira")
    builder.add_edge("jira",          "report")
    builder.add_edge("report",        END)
    return builder.compile()


story_graph = _build_story_graph()


# =========================================================
# v4: Execution graph
# =========================================================

def _build_execution_graph():
    builder = StateGraph(QAState)

    builder.add_node("select_tests",       select_tests)
    builder.add_node("execute",            execute_testcase)
    builder.add_node("bug_analyzer",       bug_analyzer)
    builder.add_node("jira_bugs",          jira_bug_creator)
    builder.add_node("update_test_status", update_test_status)
    builder.add_node("evidence",           evidence_collector)

    builder.set_entry_point("select_tests")
    builder.add_edge("select_tests",       "execute")
    builder.add_edge("execute",            "bug_analyzer")
    builder.add_edge("bug_analyzer",       "jira_bugs")
    builder.add_edge("jira_bugs",          "update_test_status")
    builder.add_edge("update_test_status", "evidence")
    builder.add_edge("evidence",           END)
    return builder.compile()


execution_graph = _build_execution_graph()


# =========================================================
# v4: Demo graph (same tail, different head)
# =========================================================

def _build_demo_graph():
    builder = StateGraph(QAState)

    builder.add_node("demo",               demo_runner)
    builder.add_node("execute",            execute_testcase)
    builder.add_node("bug_analyzer",       bug_analyzer)
    builder.add_node("jira_bugs",          jira_bug_creator)
    builder.add_node("evidence",           evidence_collector)

    builder.set_entry_point("demo")
    builder.add_edge("demo",         "execute")
    builder.add_edge("execute",      "bug_analyzer")
    builder.add_edge("bug_analyzer", "jira_bugs")
    builder.add_edge("jira_bugs",    "evidence")
    builder.add_edge("evidence",     END)
    return builder.compile()


demo_graph = _build_demo_graph()


# =========================================================
# v5: Review graph (human-in-the-loop → Xray)
# =========================================================
#
#   fetch_story → analyze_story → features → scenarios → edge_cases
#     → testcases → automation → traceability
#     → [PAUSE: human approval] → human_approval → push_xray → report
#
# The graph is compiled with a checkpointer and `interrupt_before` the
# human_approval node, so execution STOPS after generating test cases and
# waits for the human decision. Only after approval does it push to Xray.

_REVIEW_CHECKPOINTER = _make_checkpointer()


def _build_review_graph():
    builder = StateGraph(QAState)

    builder.add_node("fetch_story",   fetch_story)
    builder.add_node("analyze_story", analyze_story)
    builder.add_node("features",      feature_extractor)
    builder.add_node("scenarios",     generate_scenarios)
    builder.add_node("edge_cases",    edge_case_analyst)
    builder.add_node("testcases",     generate_testcases)
    builder.add_node("automation",    automation_candidate_detector)
    builder.add_node("traceability",  traceability_matrix)
    builder.add_node("refine_testcases", refine_testcases)      # recursive enhance
    builder.add_node("human_approval", human_approval)          # interrupt lands here
    builder.add_node("push_xray",     push_xray)
    builder.add_node("report",        report_generator)

    builder.set_entry_point("fetch_story")

    # --- Adaptive entry: fast mode skips analysis and generates directly ---
    builder.add_conditional_edges(
        "fetch_story", route_mode,
        {"full": "analyze_story", "fast": "testcases"},
    )
    builder.add_edge("analyze_story", "features")
    builder.add_edge("features",      "scenarios")
    builder.add_edge("scenarios",     "edge_cases")
    builder.add_edge("edge_cases",    "testcases")
    builder.add_edge("testcases",     "automation")
    builder.add_edge("automation",    "traceability")
    builder.add_edge("traceability",  "human_approval")

    # --- Recursive gate: approve → push, refine → loop back, reject → end ---
    builder.add_conditional_edges(
        "human_approval", route_after_approval,
        {"approved": "push_xray", "refine": "refine_testcases", "rejected": "report"},
    )
    builder.add_edge("refine_testcases", "human_approval")       # the loop
    builder.add_edge("push_xray",     "report")
    builder.add_edge("report",        END)

    # Pause BEFORE the human_approval node every time it is reached (incl. loops).
    return builder.compile(
        checkpointer=_REVIEW_CHECKPOINTER,
        interrupt_before=["human_approval"],
    )


review_graph = _build_review_graph()

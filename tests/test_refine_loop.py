"""
The two behaviors this graph gained, proven on a minimal graph so they run
offline: (1) adaptive fast-path skips analysis; (2) the recursive refine loop
returns to the approval gate any number of times, then approve pushes.
"""
from typing import TypedDict, List, Dict, Any
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from app.nodes.routing import route_mode, route_after_approval


class S(TypedDict, total=False):
    mode: str
    analyzed: bool
    cases: List[Dict[str, Any]]
    approval_decision: str
    refine_count: int
    pushed: List[str]


def _build():
    def fetch(s): return {"cases": []}
    def analyze(s): return {"analyzed": True}
    def gen(s): return {"cases": [{"t": "TC1"}, {"t": "TC2"}]}
    def approval(s): return {}                       # decision injected by driver
    def refine(s): return {"cases": s["cases"] + [{"t": f"TC{len(s['cases'])+1}"}],
                           "refine_count": s.get("refine_count", 0) + 1,
                           "approval_decision": "pending"}
    def push(s): return {"pushed": [f"XR-{i+1}" for i, _ in enumerate(s["cases"])]}
    def report(s): return {}

    b = StateGraph(S)
    for name, fn in [("fetch", fetch), ("analyze", analyze), ("gen", gen),
                     ("approval", approval), ("refine", refine), ("push", push), ("report", report)]:
        b.add_node(name, fn)
    b.set_entry_point("fetch")
    b.add_conditional_edges("fetch", route_mode, {"full": "analyze", "fast": "gen"})
    b.add_edge("analyze", "gen")
    b.add_edge("gen", "approval")
    b.add_conditional_edges("approval", route_after_approval,
                            {"approved": "push", "refine": "refine", "rejected": "report"})
    b.add_edge("refine", "approval")
    b.add_edge("push", "report")
    b.add_edge("report", END)
    return b.compile(checkpointer=MemorySaver(), interrupt_before=["approval"])


def test_fast_mode_skips_analysis():
    g = _build()
    cfg = {"configurable": {"thread_id": "fast"}}
    g.invoke({"mode": "fast"}, cfg)
    st = g.get_state(cfg)
    assert st.next == ("approval",)
    assert not st.values.get("analyzed")             # analysis was skipped


def test_full_mode_runs_analysis():
    g = _build()
    cfg = {"configurable": {"thread_id": "full"}}
    g.invoke({"mode": "full"}, cfg)
    assert g.get_state(cfg).values.get("analyzed") is True


def test_recursive_refine_then_approve():
    g = _build()
    cfg = {"configurable": {"thread_id": "loop"}}
    g.invoke({"mode": "fast"}, cfg)
    # first pause: refine
    assert g.get_state(cfg).next == ("approval",)
    g.update_state(cfg, {"approval_decision": "refine"})
    g.invoke(None, cfg)
    # second pause after one refine loop
    st = g.get_state(cfg)
    assert st.next == ("approval",)
    assert st.values["refine_count"] == 1
    assert len(st.values["cases"]) == 3              # a case was added
    # now approve → push runs to completion
    g.update_state(cfg, {"approval_decision": "approved"})
    final = g.invoke(None, cfg)
    assert final["pushed"] == ["XR-1", "XR-2", "XR-3"]
    assert g.get_state(cfg).next == ()               # finished

"""
The human-in-the-loop mechanic the driver relies on: a graph compiled with
interrupt_before pauses, exposes state, accepts an injected decision, and
resumes — pushing only the approved subset. Uses a minimal standalone graph
so it runs without Ollama/Jira.
"""
import sqlite3
from typing import TypedDict, List, Dict, Any
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver


class S(TypedDict, total=False):
    cases: List[Dict[str, Any]]
    approved: List[Dict[str, Any]]
    xray: List[str]


def _build(saver):
    def gen(s): return {"cases": [{"t": "TC1"}, {"t": "TC2"}, {"t": "TC3"}]}
    def appr(s): return {"approved": s.get("approved") or s["cases"]}
    def push(s): return {"xray": [f"XR-{i+1}" for i, _ in enumerate(s.get("approved") or [])]}
    b = StateGraph(S)
    b.add_node("gen", gen); b.add_node("appr", appr); b.add_node("push", push)
    b.set_entry_point("gen"); b.add_edge("gen", "appr")
    b.add_edge("appr", "push"); b.add_edge("push", END)
    return b.compile(checkpointer=saver, interrupt_before=["appr"])


def test_pause_inject_resume_pushes_only_approved():
    g = _build(MemorySaver())
    cfg = {"configurable": {"thread_id": "t1"}}
    g.invoke({}, cfg)
    snap = g.get_state(cfg)
    assert snap.next == ("appr",)                       # paused before approval
    assert len(snap.values["cases"]) == 3
    g.update_state(cfg, {"approved": [snap.values["cases"][0], snap.values["cases"][2]]})
    final = g.invoke(None, cfg)
    assert final["xray"] == ["XR-1", "XR-2"]            # only approved subset


def test_durable_resume_across_savers(tmp_path):
    db = str(tmp_path / "ckpt.db")
    # process 1: pause and "exit"
    g1 = _build(_sqlite(db))
    cfg = {"configurable": {"thread_id": "dur"}}
    g1.invoke({}, cfg)
    assert g1.get_state(cfg).next == ("appr",)
    # process 2: fresh saver on same file resumes
    g2 = _build(_sqlite(db))
    snap = g2.get_state(cfg)
    assert snap.next == ("appr",)
    g2.update_state(cfg, {"approved": [snap.values["cases"][0]]})
    assert g2.invoke(None, cfg)["xray"] == ["XR-1"]


def _sqlite(path):
    from langgraph.checkpoint.sqlite import SqliteSaver
    return SqliteSaver(sqlite3.connect(path, check_same_thread=False))

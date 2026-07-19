"""Conversation memory: sessions, messages, decisions, recall, pending."""
import os
import tempfile
import pytest
from app.memory.store import MemoryStore


@pytest.fixture()
def store():
    path = os.path.join(tempfile.mkdtemp(), "mem.db")
    return MemoryStore(path)


def test_session_and_messages(store):
    sid = store.new_session("t")
    store.log_message(sid, "user", "work on QA-1")
    store.log_message(sid, "agent", "done", story_key="QA-1")
    hist = store.get_history(sid)
    assert [h["role"] for h in hist] == ["user", "agent"]
    assert store.last_session() == sid
    assert store.list_sessions()[0]["msgs"] == 2


def test_decisions_and_recall(store):
    sid = store.new_session()
    store.log_decision(sid, "QA-1", generated=3, approved=2, rejected=1,
                       xray_keys=["XR-1", "XR-2"], comment="subset")
    d = store.get_decisions("QA-1")
    assert d[0]["approved"] == 2 and d[0]["xray_keys"] == ["XR-1", "XR-2"]
    assert "QA-1" in store.recall_story("QA-1")
    assert store.recall_story("QA-999") == ""


def test_search_messages(store):
    sid = store.new_session()
    store.log_message(sid, "agent", "approved 2/3 for QA-1", story_key="QA-1")
    assert len(store.search_messages("approved")) == 1
    assert store.search_messages("nothing-here") == []


def test_pending_lifecycle(store):
    sid = store.new_session()
    store.add_pending("thread-1", sid, "QA-1")
    assert len(store.list_pending("QA-1")) == 1
    store.resolve_pending("thread-1")
    assert store.list_pending("QA-1") == []

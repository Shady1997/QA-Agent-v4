"""Continual learning: store approved/rejected bodies, build few-shot, export dataset."""
import os, json, tempfile
import pytest
from app.memory.store import MemoryStore


@pytest.fixture()
def store(monkeypatch):
    path = os.path.join(tempfile.mkdtemp(), "mem.db")
    st = MemoryStore(path)
    # point the global get_store() at this instance
    import app.memory.store as s
    monkeypatch.setattr(s, "_STORE", st)
    return st


APPROVED = {"title": "Login valid", "steps": ["open", "enter", "submit"],
            "expected_result": "dashboard", "priority": "High", "feature": "Auth"}
REJECTED = {"title": "vague test", "steps": [], "expected_result": "works"}


def test_examples_stored_and_retrieved(store):
    store.log_examples("s1", "QA-1", [APPROVED], [REJECTED])
    assert store.count_examples("approved") == 1
    assert store.count_examples("rejected") == 1
    ex = store.get_examples("approved")
    assert ex[0]["case"]["title"] == "Login valid"


def test_exclude_story_filter(store):
    store.log_examples("s1", "QA-1", [APPROVED], [])
    assert store.get_examples("approved", exclude_story="QA-1") == []


def test_build_learning_context(store, monkeypatch):
    monkeypatch.setenv("LEARN_FROM_MEMORY", "1")
    store.log_examples("s1", "QA-1", [APPROVED], [REJECTED])
    from app.learning.examples import build_learning_context
    ctx = build_learning_context(exclude_story="QA-2")
    assert "Human-approved examples" in ctx
    assert "Login valid" in ctx
    assert "REJECTED" in ctx


def test_export_dataset_alpaca_and_chat(store, tmp_path):
    store.log_examples("s1", "QA-1", [APPROVED], [])
    from app.learning.dataset import export_dataset
    out = str(tmp_path / "ds.jsonl")
    res = export_dataset(out_path=out, fmt="alpaca")
    assert res["count"] == 1
    row = json.loads(open(out).readline())
    assert "instruction" in row and "output" in row and "Login valid" in row["output"]

    res2 = export_dataset(out_path=str(tmp_path / "chat.jsonl"), fmt="chat")
    chat_row = json.loads(open(res2["path"]).readline())
    assert chat_row["messages"][0]["role"] == "system"
    assert chat_row["messages"][-1]["role"] == "assistant"

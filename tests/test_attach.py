"""Attach document: validates input, delegates to convert + ingest."""
import sys, types
import pytest


def test_rejects_missing_file():
    from app.rag.attach import attach_document
    res = attach_document("/no/such/file.pdf")
    assert res["ok"] is False and res["error"] == "not found"


def test_rejects_unsupported_type(tmp_path):
    f = tmp_path / "x.zip"; f.write_text("nope")
    from app.rag.attach import attach_document
    res = attach_document(str(f))
    assert res["ok"] is False and "unsupported" in res["error"]


def test_happy_path_converts_and_ingests(tmp_path, monkeypatch):
    f = tmp_path / "srs.txt"; f.write_text("The system shall allow login.")
    import app.rag.attach as attach
    # avoid touching the real resources dir
    monkeypatch.setattr(attach, "_RESOURCES", tmp_path / "resources")
    # stub the converter + ingester
    conv = types.ModuleType("app.converters.convert_to_md")
    conv._convert_single = lambda p: tmp_path / "srs.md"
    sys.modules["app.converters.convert_to_md"] = conv
    ing = types.ModuleType("app.rag.ingest")
    ing.ingest_documents = lambda force_rebuild=True: 7
    sys.modules["app.rag.ingest"] = ing

    res = attach.attach_document(str(f))
    assert res["ok"] is True and res["chunks"] == 7 and res["file"] == "srs.txt"

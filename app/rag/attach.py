"""
rag/attach.py (v6.3) — attach an SRS / PDF / DOCX to the chat.

Lets you drop a requirements document into the conversation. The file is
converted to Markdown (reusing the project converter) and ingested into the
vector store, so the very next analysis/generation retrieves from it.

Supported: .pdf .docx .txt .md .html .htm  (same as the batch converter).
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Dict

from app.utils.logger import log_step, log_success, log_warning, log_error

_RESOURCES = Path("app/resources")
_SUPPORTED = {".pdf", ".docx", ".txt", ".md", ".html", ".htm"}


def attach_document(path: str, rebuild: bool = True) -> Dict[str, object]:
    """
    Convert + ingest a single document. Returns {ok, file, chunks, error}.
    By default rebuilds the index so the new content is immediately searchable.
    """
    src = Path(os.path.expanduser(path.strip().strip('"').strip("'")))
    if not src.exists():
        log_warning(f"File not found: {src}")
        return {"ok": False, "error": "not found", "file": str(src)}
    if src.suffix.lower() not in _SUPPORTED:
        log_warning(f"Unsupported type {src.suffix} (supported: {', '.join(sorted(_SUPPORTED))})")
        return {"ok": False, "error": "unsupported type", "file": str(src)}

    try:
        # Copy into the resources dir so it is part of the corpus going forward.
        _RESOURCES.mkdir(parents=True, exist_ok=True)
        dest = _RESOURCES / src.name
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)

        # Convert just this file to markdown.
        from app.converters.convert_to_md import _convert_single
        log_step(f"Converting {src.name} → markdown")
        md_path = _convert_single(dest)
        if md_path is None:
            return {"ok": False, "error": "conversion failed", "file": str(src)}

        # Ingest (rebuild includes the new markdown alongside the existing corpus).
        from app.rag.ingest import ingest_documents
        log_step("Ingesting into the vector store")
        chunks = ingest_documents(force_rebuild=rebuild)
        log_success(f"Attached {src.name} — index now holds {chunks} chunk(s)")
        return {"ok": True, "file": src.name, "chunks": chunks}

    except Exception as e:
        log_error("attach_document", e)
        return {"ok": False, "error": str(e), "file": str(src)}

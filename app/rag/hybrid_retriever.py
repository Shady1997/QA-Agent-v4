"""
Hybrid retriever — vector search (Chroma) + BM25 reranking.

The vectorstore is lazy-initialised so importing this module doesn't
require Ollama to be running and doesn't trigger embeddings to be
loaded on cold start (the previous version created the vectorstore at
import time, which crashed when Ollama wasn't available yet).
"""
from typing import Optional

from rank_bm25 import BM25Okapi
from langchain_chroma import Chroma

from app.rag.embeddings import embeddings


CHROMA_DIR = "app/rag/vectorstore"


_vectorstore: Optional[Chroma] = None


def _get_vectorstore() -> Chroma:
    global _vectorstore
    if _vectorstore is None:
        _vectorstore = Chroma(
            persist_directory=CHROMA_DIR,
            embedding_function=embeddings,
        )
    return _vectorstore


def hybrid_search(
    query: str,
    k: int = 5,
    filter_metadata: dict | None = None,
) -> str:
    from app.utils.metrics import track, estimate_tokens
    with track("retrieval", k=k, query_tokens=estimate_tokens(query)) as _m:
        # ---------- Vector search ----------
        try:
            vector_results = _get_vectorstore().similarity_search(
                query=query, k=k, filter=filter_metadata,
            )
        except Exception:
            _m["results"] = 0
            return ""

        if not vector_results:
            _m["results"] = 0
            return ""

        _m["results"] = len(vector_results)
        corpus = [doc.page_content for doc in vector_results]

        # ---------- BM25 rerank ----------
        tokenized_corpus = [doc.split() for doc in corpus]
        bm25 = BM25Okapi(tokenized_corpus)
        bm25_scores = bm25.get_scores(query.split())

        ranked = sorted(
            zip(vector_results, bm25_scores),
            key=lambda x: x[1],
            reverse=True,
        )

    return _finalize_context("\n\n".join(doc.page_content for doc, _ in ranked[:k]))


def _finalize_context(text: str) -> str:
    """
    Treat retrieved documents as untrusted DATA before they enter a prompt.

    Always neutralizes common prompt-injection triggers (safe, deterministic).
    Optionally wraps the context in an explicit "untrusted data" block when
    RAG_WRAP_UNTRUSTED=1 (off by default so prompt shape is unchanged unless
    you opt in). See app/utils/sanitize.py.
    """
    import os
    from app.utils.sanitize import neutralize_injection, as_untrusted_block
    if not text:
        return ""
    if os.getenv("RAG_WRAP_UNTRUSTED", "0") in {"1", "true", "yes"}:
        return as_untrusted_block(text, label="CONTEXT")
    return neutralize_injection(text)

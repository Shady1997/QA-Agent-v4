"""
Embeddings with lightweight timing instrumentation (v6.2).

Wraps the OllamaEmbeddings methods so every embed call records its duration
and item count to observability (metrics event "embedding"). Behavior is
otherwise identical to the plain embeddings object.
"""
from langchain_ollama import OllamaEmbeddings

from app.utils.metrics import track

_base = OllamaEmbeddings(model="nomic-embed-text")


class _TimedEmbeddings:
    """Delegates to OllamaEmbeddings, timing the two embed entry points."""

    def __init__(self, base):
        self._base = base

    def embed_documents(self, texts, *args, **kwargs):
        with track("embedding", kind="documents") as m:
            m["items"] = len(texts) if hasattr(texts, "__len__") else None
            return self._base.embed_documents(texts, *args, **kwargs)

    def embed_query(self, text, *args, **kwargs):
        with track("embedding", kind="query") as m:
            m["items"] = 1
            return self._base.embed_query(text, *args, **kwargs)

    def __getattr__(self, name):
        # Anything else (config, async variants) falls through unchanged.
        return getattr(self._base, name)


embeddings = _TimedEmbeddings(_base)

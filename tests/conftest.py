"""
Pytest configuration.

Stubs heavy optional dependencies (Ollama, Chroma, sentence-transformers,
Playwright, Jira) with permissive stand-ins so the unit tests can import
`app.*` modules and run fast and offline. Tests that need real services are
out of scope here — these cover pure logic: routing, memory, mapping,
approval, the interrupt/resume mechanic, and metrics.
"""
import os
import sys
import types

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Keep test artifacts out of the real memory DB.
os.environ.setdefault("QA_MEMORY_DB", "/tmp/qa_test_memory.db")
os.environ.setdefault("METRICS_ENABLED", "0")


class _Any:
    """Permissive stand-in: constructible, callable, attribute-friendly."""
    def __init__(self, *a, **k): pass
    def __call__(self, *a, **k): return self
    def __getattr__(self, n): return _Any()


def _stub(name: str) -> None:
    if name in sys.modules:
        return
    m = types.ModuleType(name)
    m.__getattr__ = lambda n: _Any()   # any attribute → permissive
    sys.modules[name] = m


for _name in [
    "chromadb", "sentence_transformers", "playwright", "playwright.async_api",
    "langchain_ollama", "langchain_chroma", "langchain_community",
    "langchain_community.retrievers", "langchain_community.vectorstores",
    "fitz", "docx", "bs4", "html2text",
]:
    _stub(_name)

# Named classes some modules import explicitly at import time.
sys.modules["langchain_ollama"].ChatOllama = _Any
sys.modules["langchain_ollama"].OllamaEmbeddings = _Any
sys.modules["langchain_chroma"].Chroma = _Any
sys.modules["chromadb"].PersistentClient = _Any

# `jira` may be installed for real; only stub if missing.
try:
    import jira  # noqa: F401
except Exception:
    _stub("jira")
    sys.modules["jira"].JIRA = _Any

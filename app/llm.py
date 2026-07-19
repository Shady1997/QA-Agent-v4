"""
Ollama LLM clients with FAST / SMART selection.

Two named models:
  - FAST_MODEL  → cheap, used for the 6 analyst nodes
  - SMART_MODEL → strong, used for scenario / testcase / quality nodes

If only one model is configured, both names point to it.

Each prompt YAML can declare `model: fast` or `model: smart` to override
the default for that prompt.
"""
import os
from functools import lru_cache

from dotenv import load_dotenv
from langchain_ollama import ChatOllama


load_dotenv()


FAST_MODEL = os.getenv("FAST_MODEL") or os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
SMART_MODEL = os.getenv("SMART_MODEL") or os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_TEMPERATURE = float(os.getenv("OLLAMA_TEMPERATURE", "0"))


@lru_cache(maxsize=4)
def _build(model_name: str) -> ChatOllama:
    return ChatOllama(
        model=model_name,
        base_url=OLLAMA_BASE_URL,
        temperature=OLLAMA_TEMPERATURE,
    )


def get_llm(tier: str = "fast") -> ChatOllama:
    """
    Return a ChatOllama instance for the requested tier.

    tier: 'fast' | 'smart' (anything else → 'fast')
    """
    tier = (tier or "fast").lower().strip()
    if tier == "smart":
        return _build(SMART_MODEL)
    return _build(FAST_MODEL)


# Back-compat alias — `from app.llm import llm` still works.
llm = get_llm("smart")

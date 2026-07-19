"""
metrics.py (v6.1) — lightweight observability.

Records per-operation events (latency, approx token usage, retrieval counts,
model + prompt identifiers) to a JSONL file and offers a quick summary. No
external deps — appends structured rows you can later load into pandas/a
dashboard.

Enable/redirect with env METRICS_FILE (default: app/outputs/metrics.jsonl).
Disable entirely with METRICS_ENABLED=0.
"""
from __future__ import annotations

import os
import json
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

_ENABLED = os.getenv("METRICS_ENABLED", "1") not in {"0", "false", "no"}
_FILE = os.getenv("METRICS_FILE", "app/outputs/metrics.jsonl")
_BUFFER: List[Dict[str, Any]] = []


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 chars/token) — good enough for trend tracking."""
    return max(0, len(text or "") // 4)


def cost_usd(prompt_tokens: int, completion_tokens: int) -> float:
    """
    Estimated cost from env pricing (USD per 1k tokens). Defaults to 0 — local
    Ollama models are free, but the field is tracked so cloud models surface a
    real number without code changes.
      COST_PER_1K_PROMPT, COST_PER_1K_COMPLETION
    """
    pp = float(os.getenv("COST_PER_1K_PROMPT", "0") or 0)
    pc = float(os.getenv("COST_PER_1K_COMPLETION", "0") or 0)
    return round((prompt_tokens / 1000.0) * pp + (completion_tokens / 1000.0) * pc, 6)


def record(event: str, **fields: Any) -> None:
    if not _ENABLED:
        return
    row = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, **fields}
    _BUFFER.append(row)
    try:
        os.makedirs(os.path.dirname(_FILE) or ".", exist_ok=True)
        with open(_FILE, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, default=str) + "\n")
    except Exception:
        pass  # metrics must never break the pipeline


@contextmanager
def track(event: str, **fields: Any):
    """
    Time a block and record it:

        with track("llm_call", model=m, prompt="requirement_analyst"):
            ...
    Extra measurements can be attached via the yielded dict, e.g.
        with track("retrieval", query=q) as m:
            m["results"] = len(docs)
    """
    start = time.time()
    measure: Dict[str, Any] = {}
    try:
        yield measure
    finally:
        record(event, latency_s=round(time.time() - start, 3), **fields, **measure)


def summary() -> Dict[str, Any]:
    """Aggregate the in-memory buffer by event (count, total/avg latency, tokens)."""
    agg: Dict[str, Dict[str, float]] = {}
    for r in _BUFFER:
        a = agg.setdefault(r["event"], {"count": 0, "latency_s": 0.0, "tokens": 0})
        a["count"] += 1
        a["latency_s"] += float(r.get("latency_s", 0) or 0)
        a["tokens"] += float(r.get("total_tokens", 0) or 0)
    for a in agg.values():
        a["avg_latency_s"] = round(a["latency_s"] / a["count"], 3) if a["count"] else 0
        a["latency_s"] = round(a["latency_s"], 3)
    return agg


def print_summary() -> None:
    agg = summary()
    if not agg:
        return
    print("\n" + "-" * 60)
    print("METRICS SUMMARY")
    print("-" * 60)
    for event, a in sorted(agg.items()):
        print(f"  {event:<22} count={int(a['count']):<4} "
              f"total={a['latency_s']}s  avg={a['avg_latency_s']}s"
              f"{'  tokens=' + str(int(a['tokens'])) if a['tokens'] else ''}")
    print("-" * 60)

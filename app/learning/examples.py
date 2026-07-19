"""
learning/examples.py (v6.3) — continual learning from past approvals.

The agent "learns from the last conversation" by feeding human-APPROVED test
cases back into generation as few-shot exemplars, and by listing recently
REJECTED titles as patterns to avoid. This is retrieval-based continual
learning (no weight training) — it takes effect immediately and needs no
offline step.

build_learning_context() returns a text block that is prepended to the
retrieval context in generate_testcases, so the model mirrors the style and
structure a human already accepted.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List

_MAX_APPROVED = int(os.getenv("LEARN_FEWSHOT_APPROVED", "3"))
_MAX_REJECTED = int(os.getenv("LEARN_FEWSHOT_REJECTED", "5"))
_ENABLED = os.getenv("LEARN_FROM_MEMORY", "1") not in {"0", "false", "no"}


def _format_case(case: Dict[str, Any]) -> str:
    steps = "\n".join(f"    {i+1}. {s}" for i, s in enumerate(case.get("steps") or []))
    return (
        f"  Title: {case.get('title','')}\n"
        f"  Preconditions: {case.get('preconditions','')}\n"
        f"  Steps:\n{steps}\n"
        f"  Expected Result: {case.get('expected_result','')}\n"
        f"  Priority: {case.get('priority','Medium')}"
    )


def build_learning_context(exclude_story: str = "") -> str:
    """Few-shot exemplars from approved cases + rejected titles to avoid."""
    if not _ENABLED:
        return ""
    try:
        from app.memory.store import get_store
        store = get_store()
    except Exception:
        return ""

    approved = store.get_examples("approved", limit=_MAX_APPROVED, exclude_story=exclude_story)
    rejected = store.get_examples("rejected", limit=_MAX_REJECTED, exclude_story=exclude_story)
    if not approved and not rejected:
        return ""

    parts: List[str] = []
    if approved:
        parts.append(
            "## Human-approved examples to emulate (style, granularity, assertions)\n"
            "These were previously APPROVED by a human reviewer. Match their level of "
            "detail and their concrete, verifiable expected results.\n"
        )
        for ex in approved:
            parts.append(_format_case(ex.get("case", {})))
    if rejected:
        titles = "; ".join(f"\"{r.get('title','')}\"" for r in rejected if r.get("title"))
        if titles:
            parts.append(
                "\n## Patterns previously REJECTED (avoid repeating these)\n" + titles
            )
    return "\n\n".join(parts).strip()

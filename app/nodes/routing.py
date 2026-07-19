"""
nodes/routing.py (v6.5) — adaptive + recursive routing for the review graph.

Two pure decision functions the graph's conditional edges call. Kept free of
side effects so they are trivially unit-testable.

  • route_mode(state)            — adaptive entry: "fast" (skip analysis, generate
                                   directly) vs "full" (analyze first), based on
                                   a mode the user's chat prompt set.
  • route_after_approval(state)  — recursive gate: "approved" → push, "refine" →
                                   loop back and enhance, "rejected" → end.

parse_mode(prompt) turns a natural-language request into a mode so the chat can
make the graph adapt: "just generate tests for QA-1" → fast.
"""
from __future__ import annotations

import re
from typing import Any, Dict

# Phrases that mean "skip the deep analysis, generate cases directly".
_FAST_HINTS = [
    "skip analysis", "skip the analysis", "no analysis", "without analysis",
    "just generate", "generate directly", "direct", "directly", "quick",
    "quickly", "fast", "straight to", "don't analyze", "do not analyze",
]
# Phrases that force the full pipeline even if a fast hint appears.
_FULL_HINTS = ["full analysis", "deep analysis", "analyze fully", "thorough"]


def parse_mode(prompt: str, default: str = "full") -> str:
    """Map a user prompt to 'fast' or 'full'."""
    low = (prompt or "").lower()
    if any(h in low for h in _FULL_HINTS):
        return "full"
    if any(h in low for h in _FAST_HINTS):
        return "fast"
    return default


def route_mode(state: Dict[str, Any]) -> str:
    """Conditional edge after fetch_story: 'fast' skips analysis."""
    return "fast" if (state.get("mode") or "full").lower() == "fast" else "full"


def route_after_approval(state: Dict[str, Any]) -> str:
    """
    Conditional edge after the human_approval gate:
      approved → push_xray, refine → refine_testcases (loop), rejected → report.
    """
    decision = (state.get("approval_decision") or "rejected").strip().lower()
    if decision == "approved":
        return "approved"
    if decision == "refine":
        return "refine"
    return "rejected"


def parse_refinement(text: str) -> Dict[str, Any]:
    """
    Interpret a free-text enhancement request at the approval gate.
    Returns {"decision": "refine", "feedback": <text>} or {} if it's not one.
    """
    low = (text or "").lower().strip()
    triggers = ("enhance", "refine", "improve", "add ", "more ", "change",
                "rework", "expand", "adjust", "edit")
    if low.startswith(("e", "enhance", "refine", "improve")) or any(t in low for t in triggers):
        # strip a leading command word
        feedback = re.sub(r"^(e|enhance|refine|improve)\b[:\s]*", "", text.strip(), flags=re.IGNORECASE)
        return {"decision": "refine", "feedback": feedback or text.strip()}
    return {}

"""
chat.py — minimal natural-language router for "agent, do X" requests.

Maps freeform sentences to one of the four graphs and produces the
right initial-state overrides. Deliberately pattern-based (not LLM) so
it's deterministic and offline.

Recognized intents (regex-based):

  plan / planning / "analyze the resources" / "from documents"
      → planning graph

  story X / "analyze story Y" / "for story Z"
      → story graph (uses everything after the keyword as story text)

  execute QA-101, QA-102, ...           → execution graph, test_keys
  execute story QA-50                   → execution graph, story_key
  run tests for QA-50 / under QA-50     → same
  test / run / execute Jira QA-101      → same

  demo / run demo saucedemo / "show me the demo"
      → demo graph (default name: saucedemo)
"""
from __future__ import annotations

import re
from typing import Tuple, Dict, Any


_JIRA_KEY_RE = re.compile(r"\b[A-Z][A-Z0-9_]+-\d+\b")


def route(message: str) -> Tuple[str, Dict[str, Any]]:
    """
    Return (intent, state_overrides).

    intent is one of: "plan", "story", "execute", "demo", or "" if no match.
    """
    if not message:
        return "", {}
    text = message.strip()
    lower = text.lower()

    # ----- review (v5): work on / review a specific Jira story → Xray -----
    # Matches "work on QA-123", "review QA-123", "generate tests for QA-123".
    if any(kw in lower for kw in ["work on", "review", "approve", "push to xray", "xray"]) \
            or re.search(r"generate\s+tests?\s+for", lower):
        key = _JIRA_KEY_RE.search(text)
        if key:
            from app.nodes.routing import parse_mode
            return "review", {"story_key": key.group(0), "mode": parse_mode(text)}

    # ----- demo -----
    if "demo" in lower or "show me" in lower:
        # Try to extract demo name after "demo"
        match = re.search(r"demo\s+([a-zA-Z0-9_-]+)", lower)
        name = match.group(1) if match else "saucedemo"
        return "demo", {"demo_name": name}

    # ----- execute -----
    # Match "execute X", "run tests", "run all tests", "run the test", etc.
    _run_tests_re = re.compile(r"\brun\b.*\btests?\b")
    if (any(kw in lower for kw in ["execute", "run jira", "execute jira"])
            or _run_tests_re.search(lower)):
        # story key form
        story_match = re.search(r"(?:story|under|for)\s+([A-Z][A-Z0-9_]+-\d+)", text)
        if story_match:
            return "execute", {"story_key": story_match.group(1)}

        # explicit keys
        keys = _JIRA_KEY_RE.findall(text)
        if keys:
            return "execute", {"test_keys": keys}

    # ----- story planning -----
    if lower.startswith("analyze story") or "user story" in lower or lower.startswith("story:"):
        # Take everything after the keyword
        for kw in ["analyze story", "user story", "story:"]:
            idx = lower.find(kw)
            if idx >= 0:
                story_text = text[idx + len(kw):].strip(": ").strip()
                if story_text:
                    return "story", {"story": story_text}
        return "story", {"story": text}

    # ----- plan (default fallback for planning-ish words) -----
    if any(kw in lower for kw in [
        "plan", "analyze the", "analyse the", "from resources",
        "from documents", "from docs", "generate test cases",
    ]):
        return "plan", {}

    # No match
    return "", {}

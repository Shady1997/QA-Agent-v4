"""
demo_runner — load a packaged demo (YAML) and inject it into the
executor pipeline as test_cases_to_execute.

Available demos live in `app/demos/`. Each YAML file is a list of
test cases (TestCase schema) with their executable_steps already
written by hand — they serve as both:

  - A runnable proof that the executor works end-to-end
  - A reference for what the LLM-generated executable_steps should look like

Usage from CLI:
  python -m app.main demo saucedemo
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List

import yaml

from app.state import QAState
from app.utils.logger import log_step, log_success, log_warning, log_error


DEMOS_DIR = Path(__file__).resolve().parent.parent / "demos"


def list_available_demos() -> List[str]:
    if not DEMOS_DIR.exists():
        return []
    return sorted(p.stem for p in DEMOS_DIR.glob("*.yaml"))


def load_demo(name: str) -> List[Dict[str, Any]]:
    name = name.strip().lower()
    path = DEMOS_DIR / f"{name}.yaml"
    if not path.exists():
        available = ", ".join(list_available_demos()) or "(none)"
        raise FileNotFoundError(
            f"Demo '{name}' not found in {DEMOS_DIR}. Available: {available}"
        )
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f) or []
    if isinstance(data, dict) and "test_cases" in data:
        data = data["test_cases"]
    if not isinstance(data, list):
        raise ValueError(f"Demo '{name}' must be a list (or contain `test_cases:`)")
    return data


def demo_runner(state: QAState):
    name = state.get("demo_name", "").strip()
    if not name:
        log_warning("No demo_name provided — skipping")
        return {}

    log_step(f"Loading demo: {name}")
    try:
        cases = load_demo(name)
    except Exception as exc:
        log_error("demo_runner", exc)
        return {"test_cases_to_execute": []}

    log_success(f"Loaded {len(cases)} test case(s) from demo '{name}'")
    # Tag each case so reports can show its origin
    for case in cases:
        case.setdefault("tags", []).append(f"demo:{name}")
    return {"test_cases_to_execute": cases}

"""
execute_testcase — run each selected test case through Playwright.

For each test case in state["test_cases_to_execute"]:
  - Substitute {{placeholders}} (random data, etc.)
  - Boot a PlaywrightDriver with a per-test evidence_dir
  - Iterate executable_steps via action_handlers.run_step
  - Stop at first failure (or continue if step is `optional`)
  - Build an ExecutionResult dict
  - Append to state["executions"] + state["step_results"]

Synchronous LangGraph wrapper around asyncio.run for portability.
"""
from __future__ import annotations

import asyncio
import os
import random
import re
import string
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from app.state import QAState
from app.executor.playwright_driver import PlaywrightDriver
from app.executor.action_handlers import run_step
from app.utils.logger import log_step, log_success, log_warning, log_info, log_error, Timer


_PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")


# =========================================================
# Placeholder substitution
# =========================================================

def _rand_string(n: int = 8) -> str:
    return "".join(random.choices(string.ascii_lowercase, k=n))


def _build_placeholder_context(test_case: Dict[str, Any]) -> Dict[str, str]:
    """
    Build a context dict for {{placeholder}} substitution.
    Standard placeholders + anything the test_case already has.
    """
    ctx: Dict[str, str] = {
        "first_name":   f"FN{_rand_string(6).capitalize()}",
        "last_name":    f"LN{_rand_string(6).capitalize()}",
        "random_email": f"qa+{_rand_string(8)}@example.test",
        "random_zip":   str(random.randint(10000, 99999)),
        "timestamp":    str(int(time.time())),
        "random_int":   str(random.randint(1, 999999)),
        "random_word":  _rand_string(10),
    }
    # Allow the test case to define its own values under "vars"
    for k, v in (test_case.get("vars") or {}).items():
        ctx[k] = str(v)
    return ctx


def _substitute(obj: Any, ctx: Dict[str, str]) -> Any:
    """Recursively replace {{key}} in strings inside any structure."""
    if isinstance(obj, str):
        return _PLACEHOLDER_RE.sub(lambda m: ctx.get(m.group(1), m.group(0)), obj)
    if isinstance(obj, list):
        return [_substitute(item, ctx) for item in obj]
    if isinstance(obj, dict):
        return {k: _substitute(v, ctx) for k, v in obj.items()}
    return obj


# =========================================================
# Per-test execution
# =========================================================

async def _execute_one(
    test_case: Dict[str, Any],
    evidence_root: Path,
    test_idx: int,
) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Returns (execution_result_dict, step_results_list)."""
    title = test_case.get("title", f"test_{test_idx}")
    safe_title = re.sub(r"[^a-zA-Z0-9_-]+", "_", title)[:60]
    evidence_dir = evidence_root / f"{test_idx:03d}_{safe_title}"
    evidence_dir.mkdir(parents=True, exist_ok=True)

    ctx = _build_placeholder_context(test_case)
    steps = _substitute(test_case.get("executable_steps", []), ctx)

    started_at = datetime.now(timezone.utc).isoformat()
    started_ms = time.perf_counter() * 1000

    log_info(f"  ▶ {title} ({len(steps)} steps)")

    step_results: List[Dict[str, Any]] = []
    failed_index: int | None = None
    error_summary = ""
    final_status = "passed"

    try:
        async with PlaywrightDriver(evidence_dir=str(evidence_dir)) as drv:
            for index, step in enumerate(steps):
                result = await run_step(drv, step, step_index=index)
                step_results.append(result)

                if result["status"] in {"failed", "error"}:
                    if step.get("optional"):
                        log_warning(f"    step {index} failed (optional, continuing)")
                        continue
                    failed_index = index
                    error_summary = result.get("error_message", "")
                    final_status = "failed" if result["status"] == "failed" else "blocked"
                    # Skip remaining
                    for skipped_idx in range(index + 1, len(steps)):
                        step_results.append({
                            "step_index": skipped_idx,
                            "action": steps[skipped_idx].get("action", ""),
                            "description": steps[skipped_idx].get("description", ""),
                            "locator": steps[skipped_idx].get("locator"),
                            "status": "skipped",
                            "duration_ms": 0,
                            "error_message": "",
                            "error_type": "",
                            "evidence_paths": [],
                            "started_at": "",
                            "ended_at": "",
                        })
                    break

            trace_path = drv.trace_path if final_status != "passed" else ""
            video_path = ""  # Resolved after context closes
    except Exception as exc:
        final_status = "blocked"
        error_summary = f"driver error: {exc}"
        log_error("executor", exc)
        trace_path = ""
        video_path = ""

    # Video path resolves only after context closes
    try:
        videos = list(evidence_dir.glob("*.webm"))
        video_path = str(videos[0]) if videos else ""
    except Exception:
        pass

    duration_ms = int(time.perf_counter() * 1000 - started_ms)
    ended_at = datetime.now(timezone.utc).isoformat()

    execution = {
        "test_title":         title,
        "test_key":           test_case.get("test_key"),
        "status":             final_status,
        "started_at":         started_at,
        "ended_at":           ended_at,
        "duration_ms":        duration_ms,
        "step_results":       step_results,
        "failed_step_index":  failed_index,
        "error_summary":      error_summary,
        "evidence_dir":       str(evidence_dir),
        "trace_path":         trace_path,
        "video_path":         video_path,
        "browser":            "chromium",
        "base_url":           test_case.get("base_url"),
        # Carry the original test_case so downstream nodes (bug_analyzer)
        # have everything they need
        "_test_case":         test_case,
    }

    icon = {"passed": "✅", "failed": "❌", "blocked": "🚫", "skipped": "⏭"}[final_status]
    log_info(f"    {icon} {final_status} in {duration_ms}ms")

    return execution, step_results


# =========================================================
# Async multi-test runner
# =========================================================

async def _execute_all(
    test_cases: List[Dict[str, Any]],
    evidence_root: Path,
    concurrency: int,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:

    semaphore = asyncio.Semaphore(concurrency)

    async def _bounded(case, idx):
        async with semaphore:
            return await _execute_one(case, evidence_root, idx)

    tasks = [_bounded(c, i + 1) for i, c in enumerate(test_cases)]
    results = await asyncio.gather(*tasks, return_exceptions=False)

    executions = [r[0] for r in results]
    all_steps: List[Dict[str, Any]] = []
    for r in results:
        all_steps.extend(r[1])
    return executions, all_steps


# =========================================================
# LangGraph node entry point
# =========================================================

def execute_testcase(state: QAState):
    cases = state.get("test_cases_to_execute", []) or []
    if not cases:
        log_warning("No test cases to execute — skipping executor")
        return {
            "executions": [],
            "step_results": [],
            "execution_summary": {"total": 0, "passed": 0, "failed": 0, "blocked": 0},
        }

    log_step(f"Executing {len(cases)} test case(s)")

    run_id = state.get("run_id", "ad_hoc")
    output_dir = state.get("output_dir") or f"app/outputs/{run_id}"
    evidence_root = Path(output_dir) / "executions"
    evidence_root.mkdir(parents=True, exist_ok=True)

    concurrency = int(os.getenv("QA_EXEC_CONCURRENCY", "2"))

    with Timer("Test execution"):
        executions, step_results = asyncio.run(
            _execute_all(cases, evidence_root, concurrency)
        )

    passed  = sum(1 for e in executions if e["status"] == "passed")
    failed  = sum(1 for e in executions if e["status"] == "failed")
    blocked = sum(1 for e in executions if e["status"] == "blocked")
    summary = {
        "total":   len(executions),
        "passed":  passed,
        "failed":  failed,
        "blocked": blocked,
    }
    log_success(
        f"Execution done — total={summary['total']} "
        f"pass={passed} fail={failed} blocked={blocked}"
    )

    return {
        "executions":         executions,
        "step_results":       step_results,
        "execution_summary":  summary,
    }

"""
evidence_collector — consolidate evidence + write an execution report.

Reads from state["executions"] (and state["bugs"]) and writes:

  outputs/<run_id>/execution_report.md
  outputs/<run_id>/execution_report.json
  outputs/<run_id>/executions/<NNN_test>/  (already populated by executor)
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from app.state import QAState
from app.utils.logger import log_step, log_success, log_info


def _md_report(executions: List[Dict[str, Any]], bugs: List[Dict[str, Any]]) -> str:
    total = len(executions)
    passed = sum(1 for e in executions if e["status"] == "passed")
    failed = sum(1 for e in executions if e["status"] == "failed")
    blocked = sum(1 for e in executions if e["status"] == "blocked")
    pass_rate = (passed / total * 100) if total else 0

    lines = [
        "# Execution Report",
        "",
        f"_Generated: {datetime.now(timezone.utc).isoformat(timespec='seconds')}_",
        "",
        "## Summary",
        "",
        f"- **Total:** {total}",
        f"- **Passed:** {passed}",
        f"- **Failed:** {failed}",
        f"- **Blocked:** {blocked}",
        f"- **Pass rate:** {pass_rate:.1f}%",
        f"- **Bugs filed:** {sum(1 for b in bugs if b.get('created'))}",
        "",
        "## Per-test results",
        "",
        "| # | Test | Key | Status | Duration | Failed step | Evidence |",
        "|---|------|-----|--------|----------|-------------|----------|",
    ]
    for i, e in enumerate(executions, 1):
        status_icon = {"passed": "✅", "failed": "❌", "blocked": "🚫"}.get(e["status"], "•")
        failed_step = e.get("failed_step_index")
        failed_step_str = "—" if failed_step is None else f"step {failed_step}"
        evidence = Path(e.get("evidence_dir", "")).name or "—"
        lines.append(
            f"| {i} | {e['test_title'][:80]} | {e.get('test_key', '—')} | "
            f"{status_icon} {e['status']} | {e['duration_ms']}ms | "
            f"{failed_step_str} | `{evidence}` |"
        )

    if bugs:
        lines += [
            "",
            "## Bugs",
            "",
            "| Jira Key | Summary | Category | Severity | Linked test |",
            "|----------|---------|----------|----------|-------------|",
        ]
        for b in bugs:
            cls = b.get("classification") or {}
            lines.append(
                f"| {b.get('jira_key', '—') if b.get('created') else '_unfiled_'} | "
                f"{b['summary'][:80]} | "
                f"{cls.get('category', '—')} | "
                f"{cls.get('severity', '—')} | "
                f"{b.get('related_test_key') or b.get('related_test_title', '—')[:60]} |"
            )

    # Step-level detail for failures
    failures = [e for e in executions if e["status"] in {"failed", "blocked"}]
    if failures:
        lines += ["", "## Failure detail", ""]
        for e in failures:
            lines += [
                f"### ❌ {e['test_title']}",
                "",
                f"- Status: {e['status']}",
                f"- Duration: {e['duration_ms']}ms",
                f"- Evidence: `{e.get('evidence_dir', '')}`",
                f"- Trace: `{e.get('trace_path', '') or '_n/a_'}`",
                f"- Video: `{e.get('video_path', '') or '_n/a_'}`",
                "",
                "**Step log:**",
                "",
                "| # | Action | Status | Duration | Error |",
                "|---|--------|--------|----------|-------|",
            ]
            for step in e.get("step_results", []):
                icon = {"passed": "✅", "failed": "❌", "error": "💥",
                        "skipped": "⏭"}.get(step["status"], "•")
                err = step.get("error_message", "")[:80] or "—"
                lines.append(
                    f"| {step['step_index']} | {step['action']} | "
                    f"{icon} {step['status']} | {step['duration_ms']}ms | {err} |"
                )
            lines.append("")

    return "\n".join(lines)


def evidence_collector(state: QAState):
    executions = state.get("executions", []) or []
    bugs = state.get("bugs", []) or []

    run_id = state.get("run_id", "ad_hoc")
    output_dir = Path(state.get("output_dir") or f"app/outputs/{run_id}")
    output_dir.mkdir(parents=True, exist_ok=True)

    log_step("Generating execution report")

    # MD report
    md = _md_report(executions, bugs)
    md_path = output_dir / "execution_report.md"
    md_path.write_text(md, encoding="utf-8")
    log_info(f"  • {md_path}")

    # JSON report (strip private `_test_case`)
    json_executions = [
        {k: v for k, v in e.items() if not k.startswith("_")}
        for e in executions
    ]
    json_path = output_dir / "execution_report.json"
    json_path.write_text(
        json.dumps({
            "run_id":     run_id,
            "executions": json_executions,
            "bugs":       bugs,
            "summary":    state.get("execution_summary", {}),
        }, indent=2, default=str),
        encoding="utf-8",
    )
    log_info(f"  • {json_path}")

    log_success("Execution report saved")
    return {"output_dir": str(output_dir)}

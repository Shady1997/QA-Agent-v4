"""
eval/runner.py (v6.2) — run the evaluation suite and write a report.

Usage (via CLI): python -m app.main eval --tests path/to/test_cases.json
                 python -m app.main eval --run <run_id>
                 python -m app.main eval --retrieval labeled_queries.json

Produces eval_report.md + eval.json. Heuristic scorers are always on; pass
--judge to also run the optional LLM judge (needs Ollama).
"""
from __future__ import annotations

import os
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.eval.scorers import score_suite, score_test_case, score_scenario
from app.eval.retrieval_metrics import compute_retrieval_metrics
from app.utils.logger import log_step, log_success, log_warning


def _load_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _find_run_tests(run_id: str) -> Optional[str]:
    for name in ("test_cases.json", "testcases.json", "test_cases_structured.json"):
        p = os.path.join("app/outputs", run_id, name)
        if os.path.exists(p):
            return p
    return None


def evaluate(tests_path: str = "", run_id: str = "", context: str = "",
             retrieval_path: str = "", use_judge: bool = False) -> Dict[str, Any]:
    report: Dict[str, Any] = {"generated_at": datetime.now(timezone.utc).isoformat()}

    # ---- test-case / scenario quality ----
    if run_id and not tests_path:
        tests_path = _find_run_tests(run_id) or ""
    if tests_path and os.path.exists(tests_path):
        log_step(f"Scoring test cases: {tests_path}")
        cases = _load_json(tests_path)
        if isinstance(cases, dict):
            cases = cases.get("test_cases_structured") or cases.get("test_cases") or []
        suite = score_suite(cases, context=context)
        report["suite"] = suite
        report["per_case"] = [
            {"title": c.get("title", "?"), **score_test_case(c)} for c in cases
        ]
        log_success(f"avg_quality={suite['avg_quality']}  "
                    f"features={suite['coverage_features']}  weak={len(suite['weak_cases'])}")
        if use_judge:
            try:
                from app.eval.judge import judge_test_cases
                report["judge"] = judge_test_cases(cases, context)
            except Exception as e:
                log_warning(f"LLM judge skipped: {e}")
    else:
        log_warning("No test-cases file found to score (use --tests or --run).")

    # ---- retrieval quality ----
    if retrieval_path and os.path.exists(retrieval_path):
        log_step(f"Scoring retrieval: {retrieval_path}")
        labeled = _load_json(retrieval_path)  # [{query, relevant:[ids], k?}]
        per_query = _run_retrieval(labeled)
        report["retrieval"] = compute_retrieval_metrics(per_query, k=labeled[0].get("k", 5) if labeled else 5)
        log_success(f"retrieval: {report['retrieval']}")

    # ---- write ----
    out_dir = os.path.join("app/outputs", run_id or datetime.now(timezone.utc).strftime("eval_%Y%m%d_%H%M%S"))
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "eval.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, default=str)
    _write_md(report, os.path.join(out_dir, "eval_report.md"))
    report["output_dir"] = out_dir
    log_success(f"Eval report: {out_dir}/eval_report.md")
    return report


def _run_retrieval(labeled: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Call the real hybrid retriever for each labeled query (best-effort)."""
    per_query = []
    try:
        from app.rag.hybrid_retriever import _get_vectorstore  # type: ignore
    except Exception:
        return per_query
    for row in labeled:
        try:
            docs = _get_vectorstore().similarity_search(row["query"], k=row.get("k", 5))
            ids = [d.metadata.get("id") or d.metadata.get("source") or "" for d in docs]
        except Exception:
            ids = []
        per_query.append({"retrieved": ids, "relevant": row.get("relevant", [])})
    return per_query


def _write_md(report: Dict[str, Any], path: str) -> None:
    lines = ["# Evaluation Report", "", f"_Generated: {report.get('generated_at','')}_", ""]
    s = report.get("suite")
    if s:
        lines += [
            "## Test-case quality", "",
            f"- Cases: **{s['count']}**",
            f"- Avg quality: **{s['avg_quality']}**",
            f"- Feature coverage: **{s['coverage_features']}**",
            f"- Avg grounding: **{s['avg_grounding']}**" if s.get("avg_grounding") is not None else "",
            f"- Weak cases (<0.6): **{len(s['weak_cases'])}**", "",
        ]
        if s["weak_cases"]:
            lines += ["### Weak cases", ""]
            for w in s["weak_cases"]:
                lines.append(f"- {w['title']} — score {w['score']} — {', '.join(w['issues'])}")
            lines.append("")
    r = report.get("retrieval")
    if r:
        lines += ["## Retrieval quality", "",
                  f"- Recall@{r['k']}: **{r['recall_at_k']}**",
                  f"- Precision@{r['k']}: **{r['precision_at_k']}**",
                  f"- MRR: **{r['mrr']}**",
                  f"- Queries: {r['queries']}", ""]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(l for l in lines if l is not None))

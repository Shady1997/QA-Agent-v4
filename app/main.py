"""
CLI entry point for AI QA Agent v4.

Subcommands:
  plan       — full planning pipeline (default; behaves like v3)
  story      — planning for a single user story
  execute    — execute tests by Jira keys or story key
  demo       — run a packaged demo (e.g. saucedemo)
  chat       — natural-language router for "agent, do X" requests

Examples:
  python -m app.main plan
  python -m app.main plan --rebuild
  python -m app.main story --text "As a user I want OAuth login"
  python -m app.main execute --keys QA-101,QA-102
  python -m app.main execute --story QA-50
  python -m app.main demo --name saucedemo
  python -m app.main chat "execute story QA-50"

Back-compat: running with no subcommand still works like v3
(equivalent to `plan`).
"""
import sys
import time
import argparse
from datetime import datetime, timezone

from app.converters.convert_to_md import process_resources
from app.rag.ingest import ingest_documents
from app.graph import graph, story_graph, execution_graph, demo_graph
from app.utils.logger import log_step, log_error, log_success, log_info


# =========================================================
# Helpers
# =========================================================

def _new_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _print_banner(subcmd: str, run_id: str) -> None:
    print("=" * 60)
    print(f"AI QA AGENT v6.5 — {subcmd.upper()} — run {run_id}")
    print("=" * 60)


def _print_footer(elapsed: float) -> None:
    print(f"\nExecution time: {round(elapsed, 2)} sec")
    print("DONE")


def _initial_state(run_id: str) -> dict:
    return {
        "run_id":            run_id,
        "run_started_at":    datetime.now(timezone.utc).isoformat(),
        "output_dir":        f"app/outputs/{run_id}",
    }


# =========================================================
# Subcommand: plan
# =========================================================

def cmd_plan(args: argparse.Namespace) -> int:
    run_id = _new_run_id()
    started = time.time()
    _print_banner("plan", run_id)

    log_step("STEP 1 — Converting resources")
    process_resources()

    log_step("STEP 2 — Preparing vector database")
    chunks = ingest_documents(force_rebuild=args.rebuild)

    log_step("STEP 3 — Running planning workflow")
    state = _initial_state(run_id)
    state["chunks_indexed"] = chunks
    state["selected_agents"] = args.agents or []

    result = graph.invoke(state)

    log_step("PLANNING DONE")
    log_success(f"Outputs: {result.get('output_dir', '')}")
    log_success(f"Epics:   {len(result.get('epic_keys', []))}")
    log_success(f"Tests:   {len(result.get('jira_keys', []))}")
    _print_footer(time.time() - started)
    return 0


# =========================================================
# Subcommand: story
# =========================================================

def cmd_story(args: argparse.Namespace) -> int:
    run_id = _new_run_id()
    started = time.time()
    _print_banner("story", run_id)

    log_step("STEP 1 — Converting resources")
    process_resources()
    log_step("STEP 2 — Preparing vector database")
    chunks = ingest_documents(force_rebuild=args.rebuild)

    log_step("STEP 3 — Running story workflow")
    state = _initial_state(run_id)
    state["chunks_indexed"] = chunks
    state["story"] = args.text

    result = story_graph.invoke(state)
    log_success(f"Outputs: {result.get('output_dir', '')}")
    log_success(f"Tests:   {len(result.get('jira_keys', []))}")
    _print_footer(time.time() - started)
    return 0


# =========================================================
# Subcommand: execute
# =========================================================

def cmd_execute(args: argparse.Namespace) -> int:
    run_id = _new_run_id()
    started = time.time()
    _print_banner("execute", run_id)

    state = _initial_state(run_id)
    if args.keys:
        state["test_keys"] = [k.strip() for k in args.keys.split(",") if k.strip()]
        log_info(f"Executing keys: {state['test_keys']}")
    elif args.story:
        state["story_key"] = args.story.strip()
        log_info(f"Executing all tests linked to: {state['story_key']}")
    else:
        log_error("execute", ValueError("must provide --keys or --story"))
        return 2

    result = execution_graph.invoke(state)
    summary = result.get("execution_summary", {})
    log_success(
        f"Executed {summary.get('total', 0)} "
        f"(pass {summary.get('passed', 0)}, "
        f"fail {summary.get('failed', 0)}, "
        f"blocked {summary.get('blocked', 0)})"
    )
    log_success(f"Bugs filed: {sum(1 for b in result.get('bugs', []) if b.get('created'))}")
    log_success(f"Report:     {result.get('output_dir', '')}/execution_report.md")
    _print_footer(time.time() - started)
    return 0


# =========================================================
# Subcommand: demo
# =========================================================

def cmd_demo(args: argparse.Namespace) -> int:
    run_id = _new_run_id()
    started = time.time()
    _print_banner(f"demo:{args.name}", run_id)

    state = _initial_state(run_id)
    state["demo_name"] = args.name

    result = demo_graph.invoke(state)
    summary = result.get("execution_summary", {})
    log_success(
        f"Demo done — total={summary.get('total', 0)} "
        f"pass={summary.get('passed', 0)} "
        f"fail={summary.get('failed', 0)}"
    )
    log_success(f"Report: {result.get('output_dir', '')}/execution_report.md")
    _print_footer(time.time() - started)
    return 0


# =========================================================
# Subcommand: review  (v5 — story → analyze → generate → APPROVE → Xray)
# =========================================================

def cmd_review(args: argparse.Namespace) -> int:
    from app.chat_interactive import run_review

    started = time.time()
    _print_banner(f"review:{args.story}", _new_run_id())

    result = run_review(
        story_key=args.story.strip(),
        auto_yes=args.yes,
        test_plan=args.test_plan.strip(),
        test_execution=args.test_execution.strip(),
        srs_paths=[p for p in (args.srs or []) if p.strip()],
        mode=args.mode,
    )
    summary = result.get("approval_summary", {}) or {}
    log_success(
        f"Approved {summary.get('approved', 0)}/{summary.get('total_generated', 0)} case(s)"
    )
    log_success(f"Xray tests: {', '.join(result.get('xray_keys', []) or []) or '—'}")
    log_success(f"Output: {result.get('output_dir', '')}")
    _print_footer(time.time() - started)
    return 0


def cmd_export_dataset(args: argparse.Namespace) -> int:
    from app.learning.dataset import export_dataset
    _print_banner("export-dataset", _new_run_id())
    res = export_dataset(out_path=args.out.strip(), fmt=args.format)
    if res["count"]:
        log_success(f"Fine-tuning dataset ({res['format']}): {res['count']} rows → {res['path']}")
        log_info("Use offline with Unsloth / axolotl / an Ollama Modelfile adapter to fine-tune a local model.")
    else:
        log_info("Nothing exported yet — approve some test cases in chat first.")
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    from app.eval.runner import evaluate
    started = time.time()
    _print_banner("eval", _new_run_id())
    report = evaluate(
        tests_path=args.tests.strip(),
        run_id=args.run.strip(),
        retrieval_path=args.retrieval.strip(),
        use_judge=args.judge,
    )
    suite = report.get("suite", {})
    if suite:
        log_success(f"avg_quality={suite.get('avg_quality')}  "
                    f"weak={len(suite.get('weak_cases', []))}  "
                    f"features={suite.get('coverage_features')}")
    log_success(f"Report: {report.get('output_dir', '')}/eval_report.md")
    _print_footer(time.time() - started)
    return 0


def cmd_resume(args: argparse.Namespace) -> int:
    from app.chat_interactive import resume_review
    started = time.time()
    _print_banner("resume", _new_run_id())
    result = resume_review(story_key=args.story.strip(), auto_yes=args.yes)
    if result is not None:
        log_success(f"Xray tests: {', '.join(result.get('xray_keys', []) or []) or '—'}")
    _print_footer(time.time() - started)
    return 0


# =========================================================
# Subcommand: chat
# =========================================================

def cmd_chat(args: argparse.Namespace) -> int:
    # No message → interactive human chat (v5 REPL with approval gate).
    if not getattr(args, "message", None):
        from app.chat_interactive import repl
        return repl(auto_yes=args.yes)

    from app.chat import route

    run_id = _new_run_id()
    started = time.time()
    _print_banner("chat", run_id)

    intent, state_overrides = route(args.message)
    log_info(f"Routed to: {intent}")
    if not intent:
        log_error("chat", ValueError("could not understand request"))
        print("\nTry phrases like:")
        print("  'work on QA-123'          (fetch → analyze → approve → Xray)")
        print("  'plan from resources'")
        print("  'analyze story: ...text...'")
        print("  'execute QA-101, QA-102'")
        print("  'run demo saucedemo'")
        return 2

    # v5: the review intent runs the human-in-the-loop flow.
    if intent == "review":
        from app.chat_interactive import run_review
        run_review(state_overrides.get("story_key", ""),
                   auto_yes=args.yes, mode=state_overrides.get("mode", "full"))
        _print_footer(time.time() - started)
        return 0

    state = _initial_state(run_id)
    state.update(state_overrides)

    chosen = {
        "plan":    graph,
        "story":   story_graph,
        "execute": execution_graph,
        "demo":    demo_graph,
    }[intent]
    result = chosen.invoke(state)
    log_success(f"Output: {result.get('output_dir', '')}")
    _print_footer(time.time() - started)
    return 0


# =========================================================
# Argparse
# =========================================================

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="qa-agent", description="AI QA Agent v6.5")
    sub = p.add_subparsers(dest="cmd")

    # plan (default)
    plan_p = sub.add_parser("plan", help="Run the planning pipeline (v3 behavior)")
    plan_p.add_argument("agents", nargs="*", help="(Informational) focus agents")
    plan_p.add_argument("--rebuild", action="store_true", help="Rebuild vector DB")
    plan_p.set_defaults(func=cmd_plan)

    # story
    st = sub.add_parser("story", help="Planning for a single user story")
    st.add_argument("--text", required=True, help="The user story text")
    st.add_argument("--rebuild", action="store_true")
    st.set_defaults(func=cmd_story)

    # execute
    ex = sub.add_parser("execute", help="Execute tests by key(s) or story")
    ex.add_argument("--keys", default="", help="Comma-separated Jira test keys")
    ex.add_argument("--story", default="", help="Story key — execute all linked tests")
    ex.set_defaults(func=cmd_execute)

    # demo
    dem = sub.add_parser("demo", help="Run a packaged demo")
    dem.add_argument("--name", default="saucedemo", help="Demo name (default: saucedemo)")
    dem.set_defaults(func=cmd_demo)

    # review (v5) — story → analyze → generate → human approval → Xray
    rev = sub.add_parser(
        "review",
        help="Fetch a Jira story, generate tests, wait for approval, push to Xray",
    )
    rev.add_argument("--story", required=True, help="Jira story key, e.g. QA-123")
    rev.add_argument("--yes", action="store_true", help="Auto-approve all (skip the gate)")
    rev.add_argument("--test-plan", default="", help="Add approved tests to this Xray Test Plan key")
    rev.add_argument("--test-execution", default="", help="Add approved tests to this Xray Test Execution key")
    rev.add_argument("--srs", action="append", default=[],
                     help="Attach an SRS/PDF/DOCX before analysis (repeatable)")
    rev.add_argument("--mode", choices=["full", "fast"], default="full",
                     help="full = analyze then generate; fast = skip analysis, generate directly")
    rev.set_defaults(func=cmd_review)

    # export-dataset (v6.3) — approved cases → fine-tuning JSONL (offline training)
    exp = sub.add_parser("export-dataset",
                         help="Export human-approved cases as a fine-tuning dataset (JSONL)")
    exp.add_argument("--out", default="", help="Output path (default app/outputs/finetune_dataset.jsonl)")
    exp.add_argument("--format", choices=["alpaca", "chat"], default="alpaca", help="Dataset format")
    exp.set_defaults(func=cmd_export_dataset)

    # resume (v6) — resume a paused review from durable memory
    res = sub.add_parser("resume", help="Resume a paused review awaiting approval")
    res.add_argument("--story", default="", help="Story key (default: latest paused review)")
    res.add_argument("--yes", action="store_true", help="Auto-approve all")
    res.set_defaults(func=cmd_resume)

    # eval (v6.2) — score generated tests / scenarios / retrieval
    ev = sub.add_parser("eval", help="Evaluate output quality (test cases, retrieval)")
    ev.add_argument("--tests", default="", help="Path to a test-cases JSON to score")
    ev.add_argument("--run", default="", help="Score a prior run by run_id")
    ev.add_argument("--retrieval", default="", help="Labeled queries JSON for Recall@K/MRR")
    ev.add_argument("--judge", action="store_true", help="Also run the optional LLM judge")
    ev.set_defaults(func=cmd_eval)

    # ui (v6.4) — the simple interactive menu (also the default with no args)
    uip = sub.add_parser("ui", help="Open the simple interactive menu")
    uip.set_defaults(func=lambda a: __import__("app.ui", fromlist=["launch"]).launch())

    # chat — message optional; with no message, opens the interactive REPL
    chat = sub.add_parser("chat", help="Human chat (no message = interactive REPL)")
    chat.add_argument("message", nargs="?", default="", help="Optional one-shot request")
    chat.add_argument("--yes", action="store_true", help="Auto-approve all in review flow")
    chat.set_defaults(func=cmd_chat)

    return p


def main():
    parser = _build_parser()

    argv = sys.argv[1:]

    # No arguments → open the simple interactive UI (the friendly front door).
    if not argv:
        from app.ui import launch
        return launch()

    # A bare option (e.g. --rebuild) with no subcommand → default to plan.
    if argv[0].startswith("-") and argv[0] not in {"-h", "--help"}:
        argv = ["plan"] + argv

    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    try:
        sys.exit(main() or 0)
    except KeyboardInterrupt:
        print("\nExecution interrupted by user.")
    except Exception as e:
        log_error("MAIN", e)
        raise

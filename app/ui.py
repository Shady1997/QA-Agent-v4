"""
ui.py (v6.4) — the simple interactive interface.

Running the agent with no command opens this guided menu, so anyone on the QA
team can drive the whole workflow (story → analysis → generated tests →
approval → Xray) without memorizing CLI flags. Every option prompts for what
it needs and reuses the same functions the CLI does.

    python -m app.main            # opens this menu
    python -m app.main ui         # same, explicit
"""
from __future__ import annotations

import os
from typing import Optional

# --- tiny ANSI helpers (safe: disabled when NO_COLOR set or not a TTY) ---
_USE_COLOR = os.getenv("NO_COLOR") is None
def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text
def bold(t): return _c("1", t)
def blue(t): return _c("36", t)
def green(t): return _c("32", t)
def yellow(t): return _c("33", t)
def dim(t): return _c("2", t)


def _ask(prompt: str, default: str = "") -> str:
    try:
        val = input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        return ""
    return val or default


def _pause() -> None:
    try:
        input(dim("\n  ↵ press Enter to return to the menu"))
    except (EOFError, KeyboardInterrupt):
        pass


# ---------------------------------------------------------------------------
# Status panel — shows what's configured so users aren't surprised
# ---------------------------------------------------------------------------

def _status() -> None:
    def ok(b): return green("● ready") if b else yellow("○ not set")
    jira = all(os.getenv(k) for k in ("JIRA_URL", "JIRA_PROJECT")) and \
        (os.getenv("JIRA_API_TOKEN") and (os.getenv("JIRA_EMAIL") or os.getenv("JIRA_USERNAME")))
    xray_cloud = os.getenv("XRAY_CLIENT_ID") and os.getenv("XRAY_CLIENT_SECRET")
    deployment = (os.getenv("XRAY_DEPLOYMENT") or ("cloud" if "atlassian.net" in (os.getenv("JIRA_URL") or "") else "server"))
    xray = bool(xray_cloud) if deployment == "cloud" else jira

    approved = sessions = 0
    try:
        from app.memory.store import get_store
        st = get_store()
        approved = st.count_examples("approved")
        sessions = len(st.list_sessions(limit=1000))
    except Exception:
        pass

    print(dim("  ┌─ status ───────────────────────────────────"))
    print(f"  │ Jira        {ok(bool(jira))}   {dim(os.getenv('JIRA_URL','(no JIRA_URL)'))}")
    print(f"  │ Xray        {ok(bool(xray))}   {dim('deployment=' + deployment)}")
    print(f"  │ LLM         {dim('Ollama — ' + (os.getenv('SMART_MODEL','?')) + ' / ' + (os.getenv('FAST_MODEL','?')))}")
    print(f"  │ Memory      {green(str(sessions))} session(s), {green(str(approved))} learned example(s)")
    print(dim("  └────────────────────────────────────────────"))


# ---------------------------------------------------------------------------
# Menu actions
# ---------------------------------------------------------------------------

def _act_work_on_story() -> None:
    from app.chat_interactive import run_review
    print(bold("\n  Work on a Jira story"))
    key = _ask("  Story key (e.g. QA-123): ")
    if not key:
        print(yellow("  (cancelled)")); return
    srs = _ask("  Attach an SRS/PDF first? path or blank: ")
    srs_paths = [srs] if srs else []
    fast = _ask("  Skip full analysis and generate directly (faster)? [y/N]: ").lower() in {"y", "yes"}
    auto = _ask("  Auto-approve all generated tests? [y/N]: ").lower() in {"y", "yes"}
    print(dim("\n  Running… " + ("generate → (approval) → Xray" if fast
                                 else "fetch → analyze → generate → (approval) → Xray") + "\n"))
    try:
        run_review(key, auto_yes=auto, srs_paths=srs_paths, mode="fast" if fast else "full")
    except Exception as e:
        print(yellow(f"  error: {e}"))
    _pause()


def _act_attach() -> None:
    from app.rag.attach import attach_document
    print(bold("\n  Attach a document to the knowledge base"))
    path = _ask("  Path to .pdf/.docx/.txt/.md: ")
    if not path:
        print(yellow("  (cancelled)")); return
    res = attach_document(path)
    print(green(f"  ✅ attached {res['file']} — {res.get('chunks')} chunks")
          if res.get("ok") else yellow(f"  ⚠ {res.get('error')}"))
    _pause()


def _act_resume() -> None:
    from app.chat_interactive import resume_review
    from app.memory.store import get_store
    pend = get_store().list_pending()
    if not pend:
        print(yellow("\n  No paused reviews awaiting approval.")); _pause(); return
    print(bold("\n  Paused reviews:"))
    for p in pend:
        print(f"    • {p['story_key']}  ({p['created_at'][:19]})")
    key = _ask("  Story key to resume (blank = latest): ")
    resume_review(key)
    _pause()


def _act_history() -> None:
    from app.chat_interactive import _show_sessions, _show_decisions
    print(bold("\n  History"))
    _show_sessions()
    _show_decisions(_ask("\n  Show approvals for story (blank = all): "))
    _pause()


def _act_export() -> None:
    from app.learning.dataset import export_dataset
    print(bold("\n  Export approved cases → fine-tuning dataset"))
    fmt = _ask("  Format [alpaca/chat] (default alpaca): ", "alpaca")
    out = _ask("  Output path (blank = default): ")
    res = export_dataset(out_path=out, fmt=fmt if fmt in {"alpaca", "chat"} else "alpaca")
    if res["count"]:
        print(green(f"  ✅ {res['count']} rows → {res['path']}"))
        print(dim("  Train an offline LoRA (Unsloth/axolotl) or an Ollama Modelfile adapter with this."))
    else:
        print(yellow("  Nothing to export yet — approve some tests first."))
    _pause()


def _act_eval() -> None:
    from app.eval.runner import evaluate
    print(bold("\n  Evaluate output quality"))
    tests = _ask("  Path to a test-cases JSON (or blank to pick a run): ")
    run_id = "" if tests else _ask("  Run id (folder under app/outputs): ")
    report = evaluate(tests_path=tests, run_id=run_id)
    s = report.get("suite")
    if s:
        print(green(f"  avg_quality={s['avg_quality']}  weak={len(s['weak_cases'])}  "
                    f"features={s['coverage_features']}"))
        print(dim(f"  report: {report.get('output_dir')}/eval_report.md"))
    _pause()


def _act_chat() -> None:
    from app.chat_interactive import repl
    print(dim("\n  Entering free chat (type 'help', or 'quit' to come back)\n"))
    repl()


_MENU = [
    ("1", "Work on a Jira story  (analyze → generate → approve → Xray)", _act_work_on_story),
    ("2", "Attach an SRS / PDF document", _act_attach),
    ("3", "Resume a paused review", _act_resume),
    ("4", "History / what I approved", _act_history),
    ("5", "Export learning dataset (for offline fine-tuning)", _act_export),
    ("6", "Evaluate output quality", _act_eval),
    ("7", "Free chat mode", _act_chat),
]


def _print_menu() -> None:
    print(bold(blue("\n  What would you like to do?")))
    for num, label, _ in _MENU:
        print(f"    {bold(num)}  {label}")
    print(f"    {bold('0')}  Quit")


def launch() -> int:
    print(blue(bold("\n" + "═" * 58)))
    print(blue(bold("   AI QA Agent — interactive workspace")))
    print(blue(bold("═" * 58)))
    print(dim("   story → analysis → test cases → your approval → Xray"))
    _status()

    actions = {num: fn for num, _, fn in _MENU}
    while True:
        _print_menu()
        choice = _ask("\n  Select ▸ ")
        if choice in {"0", "q", "quit", "exit"}:
            print(dim("\n  Goodbye — your sessions and approvals are saved.\n"))
            return 0
        action = actions.get(choice)
        if action:
            try:
                action()
            except KeyboardInterrupt:
                print(yellow("\n  (interrupted — back to menu)"))
        else:
            print(yellow("  Please choose a number from the menu."))

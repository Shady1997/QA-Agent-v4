"""
chat_interactive.py (v6) — human chat with FULL conversation memory.

Everything from v5 (fetch story → analyze → generate → approve → Xray) plus a
persistent memory layer:

  • Every turn (yours and the agent's) is stored in SQLite and survives restarts.
  • Every approval outcome is remembered ("what did I approve for QA-123?").
  • A paused review (durable checkpoint) can be resumed later, even after quitting.
  • When you start work on a story, the agent recalls prior decisions on it.

REPL commands:
    work on QA-123        run the review flow (with recall of prior work)
    resume [QA-123]       resume a paused review (latest, or for a story)
    history [N]           show the last N turns of this session
    sessions              list past sessions
    recall <text>         search past messages
    what did i approve [for QA-123]
    new session           start a fresh session
    help · quit
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.graph import review_graph
from app.memory.store import get_store
from app.utils.logger import log_info, log_success, log_warning, log_error

_JIRA_KEY_RE = re.compile(r"\b[A-Z][A-Z0-9_]+-\d+\b")


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def _render_case(idx: int, tc: Dict[str, Any]) -> str:
    return (f"  [{idx:>2}] {tc.get('title', 'Untitled')}\n"
            f"        priority={tc.get('priority','—')}  type={tc.get('test_type','Functional')}"
            f"  steps={len(tc.get('steps') or [])}"
            f"  auto={'Y' if tc.get('automation_candidate') else 'N'}")


def _view_case(tc: Dict[str, Any]) -> None:
    print("\n" + "-" * 60)
    print(f"Title:        {tc.get('title', '')}")
    print(f"Feature:      {tc.get('feature', '—')}")
    print(f"Scenario:     {tc.get('scenario', '—')}")
    print(f"Preconditions:{tc.get('preconditions', '—')}")
    print(f"Test Data:    {tc.get('test_data', '—')}")
    print("Steps:")
    for i, s in enumerate(tc.get("steps") or [], 1):
        print(f"   {i}. {s}")
    print(f"Expected:     {tc.get('expected_result', '—')}")
    print("-" * 60 + "\n")


def _prompt(msg: str) -> str:
    try:
        return input(msg).strip()
    except EOFError:
        return "quit"


# ---------------------------------------------------------------------------
# Approval collection
# ---------------------------------------------------------------------------

def _collect_approval(cases: List[Dict[str, Any]], auto_yes: bool) -> Dict[str, Any]:
    if not cases:
        return {"decision": "rejected", "approved": [], "comment": "no cases generated"}

    print(f"\n  Generated {len(cases)} test case(s) for review:\n")
    for i, tc in enumerate(cases, 1):
        print(_render_case(i, tc))

    if auto_yes:
        log_info("Auto-approve (--yes) — approving all.")
        return {"decision": "approved", "approved": cases, "comment": "auto-approved"}

    while True:
        print("\n  Approve for Xray?  "
              "[a]pprove all · [s]elect e.g. 1,3,5 · [e]nhance · [v]iew N · [r]eject · [q]uit")
        choice = _prompt("  › ").lower()
        if choice in {"a", "approve", "yes", "y"}:
            return {"decision": "approved", "approved": cases, "comment": "approved all"}
        if choice in {"r", "reject", "no", "n"}:
            return {"decision": "rejected", "approved": [], "comment": "rejected"}
        if choice in {"q", "quit", "exit"}:
            return {"decision": "rejected", "approved": [], "comment": "cancelled"}
        if choice in {"e", "enhance", "refine", "improve"} or choice.startswith(("enhance", "refine", "improve")):
            feedback = _prompt("  What should I improve? ")
            if feedback:
                return {"decision": "refine", "approved": [], "feedback": feedback,
                        "comment": f"refine: {feedback[:60]}"}
            print("  (no feedback given)")
            continue
        if choice.startswith("v"):
            m = re.search(r"\d+", choice)
            if m and 0 <= int(m.group()) - 1 < len(cases):
                _view_case(cases[int(m.group()) - 1])
            else:
                print("  (index out of range)")
            continue
        if choice.startswith("s") or re.match(r"^[\d,\s]+$", choice):
            nums = [int(x) for x in re.findall(r"\d+", choice)]
            picked = [cases[i - 1] for i in nums if 1 <= i <= len(cases)]
            if picked:
                print(f"  Selected {len(picked)} case(s): {sorted(set(nums))}")
                return {"decision": "approved", "approved": picked,
                        "comment": f"approved subset {sorted(set(nums))}"}
            print("  (no valid indices)")
            continue
        print("  (didn't catch that)")


# ---------------------------------------------------------------------------
# Shared finisher: present cases at the pause, approve, resume, remember
# ---------------------------------------------------------------------------

def _finish_review(config: Dict[str, Any], story_key: str, session_id: str,
                   auto_yes: bool) -> Dict[str, Any]:
    store = get_store()

    # Loop: present → decide. On "refine" the graph loops back and re-pauses,
    # so we present again. On approve/reject it runs to the end and stops pausing.
    final: Dict[str, Any] = {}
    last_verdict: Dict[str, Any] = {"decision": "rejected", "approved": [], "comment": ""}
    while True:
        snapshot = review_graph.get_state(config)
        if not snapshot.next:                     # graph finished
            final = snapshot.values
            break

        cases = snapshot.values.get("test_cases_structured", []) or []
        passes = snapshot.values.get("refine_count", 0)
        if passes:
            print(f"\n  (refined — pass {passes})")
        verdict = _collect_approval(cases, auto_yes)
        last_verdict = verdict

        update: Dict[str, Any] = {
            "approval_decision": verdict["decision"],
            "approved_test_cases": verdict.get("approved", []),
            "approval_comment": verdict.get("comment", ""),
        }
        if verdict["decision"] == "refine":
            update["refine_feedback"] = verdict.get("feedback", "")
        review_graph.update_state(config, update)

        if verdict["decision"] != "approved" and verdict["decision"] != "refine":
            log_warning("Rejected — nothing pushed to Xray.")
        # Resume; if refine, this runs refine_testcases → human_approval (re-pauses).
        review_graph.invoke(None, config)

    keys = final.get("xray_keys", []) or []
    all_cases = final.get("test_cases_structured", []) or []
    approved_n = len(last_verdict.get("approved", []))
    # ---- remember the outcome ----
    store.log_decision(
        session_id=session_id, story_key=story_key,
        generated=len(all_cases), approved=approved_n,
        rejected=len(all_cases) - approved_n, xray_keys=keys,
        comment=last_verdict.get("comment", ""),
    )
    # ---- remember the case bodies so the agent LEARNS from this conversation ----
    approved_cases = last_verdict.get("approved", [])
    rejected_cases = [c for c in all_cases if c not in approved_cases]
    store.log_examples(session_id, story_key, approved_cases, rejected_cases)
    store.resolve_pending(config["configurable"]["thread_id"])
    agent_msg = (f"{story_key}: approved {approved_n}/{len(all_cases)} → "
                 f"Xray {', '.join(keys) if keys else 'none'}")
    store.log_message(session_id, "agent", agent_msg, story_key=story_key,
                      meta={"xray_keys": keys})
    if keys:
        log_success(f"Pushed {len(keys)} test(s) to Xray: {', '.join(keys)}")
    return final


# ---------------------------------------------------------------------------
# Review driver — fresh run
# ---------------------------------------------------------------------------

def run_review(story_key: str, auto_yes: bool = False, session_id: str = "",
               test_plan: str = "", test_execution: str = "",
               srs_paths: Optional[List[str]] = None, mode: str = "full") -> Dict[str, Any]:
    store = get_store()
    if not session_id:
        session_id = store.new_session(title=f"review {story_key}")

    # ---- attach any SRS/PDF docs to the knowledge base first ----
    for doc in (srs_paths or []):
        from app.rag.attach import attach_document
        res = attach_document(doc)
        store.log_message(session_id, "system",
                          f"attached {res.get('file')}: {'ok' if res.get('ok') else res.get('error')}",
                          story_key=story_key)

    # ---- recall prior work on this story ----
    memory = store.recall_story(story_key)
    if memory:
        print("\n🧠 " + memory + "\n")
        store.log_message(session_id, "system", memory, story_key=story_key)

    run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    thread_id = f"review-{story_key}-{run_id}"
    config = {"configurable": {"thread_id": thread_id}}
    initial: Dict[str, Any] = {
        "run_id": run_id,
        "run_started_at": datetime.now(timezone.utc).isoformat(),
        "output_dir": f"app/outputs/{run_id}",
        "story_key": story_key,
        "mode": mode,
        "xray_test_plan_key": test_plan,
        "xray_test_execution_key": test_execution,
    }

    log_info(f"Working on story {story_key} — mode={mode} "
             f"({'skip analysis, generate directly' if mode == 'fast' else 'full analysis'})")
    review_graph.invoke(initial, config)

    # Record the paused thread so it can be resumed after a restart.
    store.add_pending(thread_id, session_id, story_key)
    return _finish_review(config, story_key, session_id, auto_yes)


# ---------------------------------------------------------------------------
# Review driver — resume a paused run (durable checkpoint)
# ---------------------------------------------------------------------------

def resume_review(story_key: str = "", auto_yes: bool = False,
                  session_id: str = "") -> Optional[Dict[str, Any]]:
    store = get_store()
    pending = store.list_pending(story_key)
    if not pending:
        log_warning(f"No paused review found{f' for {story_key}' if story_key else ''}.")
        return None
    p = pending[0]
    if not session_id:
        session_id = store.last_session() or store.new_session()
    log_info(f"Resuming paused review for {p['story_key']} (thread {p['thread_id']})")
    config = {"configurable": {"thread_id": p["thread_id"]}}
    return _finish_review(config, p["story_key"], session_id, auto_yes)


# ---------------------------------------------------------------------------
# Memory query helpers used by the REPL
# ---------------------------------------------------------------------------

def _show_history(session_id: str, n: int = 20) -> None:
    hist = get_store().get_history(session_id, limit=n)
    if not hist:
        print("  (no history yet)")
        return
    print(f"\n  Last {len(hist)} turn(s):")
    for h in hist:
        tag = {"user": "you ", "agent": "bot ", "system": "sys "}.get(h["role"], h["role"])
        print(f"   {h['ts'][11:19]} {tag}▸ {h['text'][:100]}")


def _show_sessions() -> None:
    rows = get_store().list_sessions()
    if not rows:
        print("  (no sessions)")
        return
    print("\n  Sessions:")
    for r in rows:
        print(f"   {r['id']}  msgs={r['msgs']:<4} last={r['last_active_at'][:19]}  {r['title']}")


def _show_decisions(story_key: str = "") -> None:
    rows = get_store().get_decisions(story_key)
    if not rows:
        print(f"  (no approvals recorded{f' for {story_key}' if story_key else ''})")
        return
    print(f"\n  Approvals{f' for {story_key}' if story_key else ''}:")
    for d in rows:
        keys = ", ".join(d["xray_keys"]) or "none"
        print(f"   {d['ts'][:19]}  {d['story_key']}: "
              f"approved {d['approved']}/{d['generated']} → Xray: {keys}")


def _recall(query: str) -> None:
    rows = get_store().search_messages(query)
    if not rows:
        print(f"  (nothing found for '{query}')")
        return
    print(f"\n  Recall '{query}':")
    for r in rows:
        print(f"   {r['ts'][:19]} [{r['role']}] {r['text'][:100]}")


# ---------------------------------------------------------------------------
# REPL
# ---------------------------------------------------------------------------

_HELP = """
  Commands:
    work on QA-123           fetch story, generate tests, approve, push to Xray
    attach <path>            add an SRS / PDF / DOCX to the knowledge base
    resume [QA-123]          resume a paused review (latest, or for a story)
    history [N]              last N turns of this session
    sessions                 list past sessions
    recall <text>            search past messages
    what did i approve [for QA-123]
    new session              start a fresh session
    help · quit
"""


def _extract_key(text: str) -> Optional[str]:
    m = _JIRA_KEY_RE.search(text.upper())
    return m.group(0) if m else None


def repl(auto_yes: bool = False, session_id: str = "") -> int:
    store = get_store()

    # ---- session lifecycle: offer to continue the most recent session ----
    if not session_id:
        last = store.last_session()
        if last:
            ans = _prompt(f"Continue last session {last}? [Y/n] ").lower()
            session_id = last if ans in {"", "y", "yes"} else store.new_session()
        else:
            session_id = store.new_session()

    print("=" * 60)
    print(f"AI QA Agent v6.1 — human chat (memory: {session_id})")
    print("=" * 60)
    print(_HELP)

    # Surface any paused reviews waiting for a decision.
    pend = store.list_pending()
    if pend:
        print(f"  ⏸  {len(pend)} paused review(s) awaiting approval "
              f"(e.g. 'resume {pend[0]['story_key']}').")

    while True:
        msg = _prompt("\nyou ▸ ")
        if not msg:
            continue
        store.log_message(session_id, "user", msg)
        low = msg.lower()

        if low in {"quit", "exit", "q"}:
            print("bye 👋  (conversation saved)")
            return 0
        if low in {"help", "?", "h"}:
            print(_HELP); continue
        if low in {"new session", "new"}:
            session_id = store.new_session()
            log_success(f"Started new session {session_id}"); continue
        if low == "sessions":
            _show_sessions(); continue
        if low.startswith("history"):
            m = re.search(r"\d+", low)
            _show_history(session_id, int(m.group()) if m else 20); continue
        if low.startswith("recall"):
            _recall(msg[6:].strip()); continue
        if "what did i approve" in low or low.startswith("approvals"):
            _show_decisions(_extract_key(msg) or ""); continue
        if low.startswith("resume"):
            resume_review(_extract_key(msg) or "", auto_yes=auto_yes, session_id=session_id)
            continue
        if low.startswith("attach"):
            path = msg[6:].strip().strip('"').strip("'")
            if not path:
                print("  usage: attach <path-to-srs.pdf|.docx|.txt|.md>")
                continue
            from app.rag.attach import attach_document
            res = attach_document(path)
            store.log_message(session_id, "system",
                              f"attached {res.get('file')}: {'ok' if res.get('ok') else res.get('error')}")
            if res.get("ok"):
                print(f"  ✅ attached {res['file']} — searchable now ({res.get('chunks')} chunks).")
            else:
                print(f"  ⚠ could not attach: {res.get('error')}")
            continue

        key = _extract_key(msg)
        wants_review = key and (any(k in low for k in ("work on", "review", "generate", "test")) or low == key.lower())
        if wants_review:
            from app.nodes.routing import parse_mode
            mode = parse_mode(msg)          # adaptive: "just generate…" → fast
            try:
                run_review(key, auto_yes=auto_yes, session_id=session_id, mode=mode)
            except KeyboardInterrupt:
                log_warning("Interrupted — the run is paused; 'resume' to continue later.")
            except Exception as e:
                log_error("review", e)
            continue
        if key:
            if _prompt(f"  Work on {key}? [Y/n] ").lower() in {"", "y", "yes"}:
                try:
                    run_review(key, auto_yes=auto_yes, session_id=session_id)
                except Exception as e:
                    log_error("review", e)
            continue

        print("  Try: 'work on QA-123', 'history', 'what did i approve', or 'help'.")

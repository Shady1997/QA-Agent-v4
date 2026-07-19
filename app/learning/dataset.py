"""
learning/dataset.py (v6.3) — export approved cases as a fine-tuning dataset.

This is the honest bridge to *actual* fine-tuning. Real weight training on a
local model (LoRA/QLoRA via Unsloth, axolotl, or an Ollama Modelfile adapter)
is an OFFLINE job — it is not something the agent does live from a chat. This
exporter turns everything a human has approved into an instruction dataset so
that offline job is ready whenever you want to run it.

Formats:
  • alpaca — [{"instruction","input","output"}, ...]  (default)
  • chat   — [{"messages":[{role,content}...]}, ...]   (chat SFT)

CLI: python -m app.main export-dataset [--out FILE] [--format alpaca|chat]
"""
from __future__ import annotations

import os
import json
from typing import Any, Dict, List

_INSTRUCTION = (
    "You are a senior QA engineer. Generate a high-quality manual test case "
    "(title, preconditions, numbered steps, and a concrete verifiable expected "
    "result) for the following feature/story context."
)


def _case_to_output(case: Dict[str, Any]) -> str:
    steps = "\n".join(f"{i+1}. {s}" for i, s in enumerate(case.get("steps") or []))
    return (
        f"Title: {case.get('title','')}\n"
        f"Preconditions: {case.get('preconditions','')}\n"
        f"Test Data: {case.get('test_data','')}\n"
        f"Steps:\n{steps}\n"
        f"Expected Result: {case.get('expected_result','')}\n"
        f"Priority: {case.get('priority','Medium')}"
    )


def _input_for(case: Dict[str, Any]) -> str:
    feature = (case.get("feature") or "").strip()
    scenario = (case.get("scenario") or "").strip()
    if not feature and not scenario:
        return "General application behavior"
    return f"Feature: {feature}\nScenario: {scenario}".strip()


def export_dataset(out_path: str = "", fmt: str = "alpaca", limit: int = 10000) -> Dict[str, Any]:
    from app.memory.store import get_store
    from app.utils.logger import log_step, log_success, log_warning

    store = get_store()
    examples = store.get_examples("approved", limit=limit)
    if not examples:
        log_warning("No approved examples in memory yet — approve some test cases first.")
        return {"count": 0, "path": ""}

    out_path = out_path or "app/outputs/finetune_dataset.jsonl"
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)

    log_step(f"Exporting {len(examples)} approved example(s) → {fmt} JSONL")
    written = 0
    with open(out_path, "w", encoding="utf-8") as fh:
        for ex in examples:
            case = ex.get("case", {})
            output = _case_to_output(case)
            inp = _input_for(case)
            if fmt == "chat":
                row = {"messages": [
                    {"role": "system", "content": _INSTRUCTION},
                    {"role": "user", "content": inp},
                    {"role": "assistant", "content": output},
                ]}
            else:  # alpaca
                row = {"instruction": _INSTRUCTION, "input": inp, "output": output}
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            written += 1

    log_success(f"Wrote {written} rows → {out_path}")
    return {"count": written, "path": out_path, "format": fmt}

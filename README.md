# AI QA Agent

An autonomous, **human-in-the-loop** QA assistant. Point it at a Jira user
story and it reads the story, analyzes requirements against your SRS, generates
structured test cases, **shows them to you for approval**, and — only after you
approve — publishes them to **Xray** as Test issues linked back to the story.
It runs locally on **Ollama** (your data never leaves your machine), remembers
past conversations, and learns from what you approve.

> **New here? Just run `python -m app.main`** — a simple menu opens and walks
> you through everything. The rest of this guide explains each piece in detail.

---

## Table of contents

1. [What it does](#1-what-it-does)
2. [How it works (the pipeline)](#2-how-it-works-the-pipeline)
3. [Prerequisites](#3-prerequisites)
4. [Installation](#4-installation)
5. [Configuration (`.env`)](#5-configuration-env)
6. [Quick start — the simple UI](#6-quick-start--the-simple-ui)
7. [The core workflow, step by step](#7-the-core-workflow-step-by-step)
8. [Attaching an SRS / PDF](#8-attaching-an-srs--pdf)
9. [Approving test cases](#9-approving-test-cases)
10. [Memory, sessions & resume](#10-memory-sessions--resume)
11. [Learning from approvals & fine-tuning](#11-learning-from-approvals--fine-tuning)
12. [Evaluating output quality](#12-evaluating-output-quality)
13. [Command reference](#13-command-reference)
14. [Observability & metrics](#14-observability--metrics)
15. [Architecture](#15-architecture)
16. [Troubleshooting](#16-troubleshooting)
17. [FAQ](#17-faq)

---

## 1. What it does

- **Reads a Jira story** by key (e.g. `QA-123`) — summary, description, acceptance criteria.
- **Analyzes** it against your requirements docs (SRS/manuals) using hybrid RAG (vector + BM25).
- **Generates** structured test cases: features -> scenarios -> edge cases -> cases, with priority, steps, and expected results.
- **Pauses for your approval** — you approve all, pick a subset, view details, or reject.
- **Publishes to Xray** — only what you approved, as Test issues with steps, linked to the story.
- **Remembers** every conversation and approval, and **learns** from approved cases to improve future generations.

It also runs a full **test-plan mode** (generate from resources and publish Epics/Tasks to Jira), a **Playwright execution** mode, quality **evaluation**, and a **demo**.

---

## 2. How it works (the pipeline)

The story->Xray flow (the `review` graph):

```
 fetch_story -> analyze_story -> features -> scenarios -> edge_cases -> testcases
      |                                                                     |
      +- from Jira                                    (learns from past approvals)
                                                                            v
                                             +---------  PAUSE  <-- you review here
                                             |  human approval (approve / select / reject)
                                             v
                                        push_xray -> report
                                     (only approved cases)
```

- The pause is a real **LangGraph interrupt** with a durable SQLite checkpoint,
  so an unfinished approval survives a restart — you can `resume` later.
- Retrieved context is treated as **untrusted data** (prompt-injection guarded).

---

## 3. Prerequisites

| Requirement | Notes |
|---|---|
| **Python 3.10+** | `python --version` |
| **Ollama** running | Install from ollama.com, then pull models (below). This is the LLM engine — everything is local. |
| Ollama models | `ollama pull qwen2.5:7b` (smart) · `ollama pull qwen2.5:3b` (fast) · `ollama pull nomic-embed-text` (embeddings). Any Ollama chat models work; set them in `.env`. |
| **Jira** (optional) | Needed to *fetch stories* and *publish*. Without it you can still run `plan`/`demo` on local resources. |
| **Xray** (optional) | Needed to push structured Test steps. Without it, approved cases still become Jira Test issues (steps in the description). |

---

## 4. Installation

```bash
# 1. clone / unzip, then from the project root:
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate

# 2. dependencies
pip install -r requirements.txt

# 3. (only if you'll run the Playwright execution mode)
python -m playwright install chromium

# 4. configure
cp .env.example .env                 # then edit .env (see next section)

# 5. run
python -m app.main                   # opens the interactive menu
```

---

## 5. Configuration (`.env`)

Copy `.env.example` to `.env` and fill what you need. Grouped by purpose:

### LLM (Ollama) — required
```ini
SMART_MODEL=qwen2.5:7b          # deeper reasoning (analysis, generation)
FAST_MODEL=qwen2.5:3b           # quick steps
OLLAMA_BASE_URL=http://localhost:11434
```

### Jira — needed to fetch stories & publish
```ini
JIRA_URL=https://your-domain.atlassian.net   # or your Server/DC URL
JIRA_EMAIL=you@company.com                    # (Server/DC: JIRA_USERNAME)
JIRA_API_TOKEN=xxxxxxxx                        # Jira API token / PAT
JIRA_PROJECT=QA                               # project key (the "QA" in QA-123)
```

### Xray — needed to push structured test steps
```ini
XRAY_DEPLOYMENT=                 # cloud | server (blank = auto-detect from JIRA_URL)
# Cloud only (Xray -> Global Settings -> API Keys):
XRAY_CLIENT_ID=
XRAY_CLIENT_SECRET=
# Server/DC uses the JIRA_* auth above — no extra keys.
XRAY_TEST_PLAN_KEY=              # optional: add approved tests to this Test Plan
XRAY_TEST_EXECUTION_KEY=         # optional: add to this Test Execution
```

### RAG / retrieval
```ini
RAG_CHUNK_SIZE=1500
RAG_CHUNK_OVERLAP=200
RAG_WRAP_UNTRUSTED=0             # 1 = wrap retrieved context as untrusted data (stricter)
```

### Memory & learning
```ini
QA_MEMORY_DB=app/memory/qa_memory.db
LANGGRAPH_CHECKPOINT_DB=app/memory/checkpoints.db
LEARN_FROM_MEMORY=1             # feed approved cases back as few-shot examples
LEARN_FEWSHOT_APPROVED=3        # how many approved exemplars to inject
LEARN_FEWSHOT_REJECTED=5        # how many rejected titles to list as "avoid"
```

### Observability & reliability
```ini
METRICS_ENABLED=1               # write app/outputs/metrics.jsonl
COST_PER_1K_PROMPT=0            # set for cloud models to see $ cost (local = 0)
COST_PER_1K_COMPLETION=0
NODE_MAX_RETRIES=2              # per-node retry policy
NODE_RETRY_BACKOFF=1.5
```

> **Security:** secrets live only in `.env` / `mcp.json`. `.env` is git-ignored.
> Never paste credentials into prompts, scripts, or reports.

---

## 6. Quick start — the simple UI

```bash
python -m app.main
```

You'll see a status panel (what's configured) and a menu:

```
  What would you like to do?
    1  Work on a Jira story  (analyze -> generate -> approve -> Xray)
    2  Attach an SRS / PDF document
    3  Resume a paused review
    4  History / what I approved
    5  Export learning dataset (for offline fine-tuning)
    6  Evaluate output quality
    7  Free chat mode
    0  Quit
```

Pick **1**, type a story key (e.g. `QA-123`), optionally attach an SRS, and the
agent runs the whole flow, pausing so you can approve. That's the whole loop —
no flags to remember.

Prefer typing? Use **Free chat mode** (option 7) or `python -m app.main chat`:

```
you > attach ./docs/SRS.pdf
you > work on QA-123
        (review the generated cases...)
you > approve
```

---

## 7. The core workflow, step by step

1. **Fetch** — the agent pulls story `QA-123` from Jira (summary, description, acceptance criteria). *(Use the full key, `QA-123`, not just `1`.)*
2. **Recall** — it surfaces any prior work on that story ("previously approved 2/3 -> XR-1, XR-2").
3. **Analyze** — requirement analysis grounded in your SRS via hybrid retrieval.
4. **Generate** — features -> scenarios -> edge cases -> structured test cases, de-duplicated, each with steps, expected result, priority. Past approvals are injected as few-shot examples so style matches what you accept.
5. **Approve** — the run **pauses** and lists the cases. You decide (next section).
6. **Publish** — approved cases become **Xray Test** issues with manual steps, linked to `QA-123`; optionally added to a Test Plan/Execution.
7. **Report & remember** — a report is written; the decision and the case bodies are saved to memory for recall and learning.

---

## 8. Attaching an SRS / PDF

Give the agent your requirements document so analysis is grounded in it.

- **UI:** menu option **2**, or inside a story flow it asks "Attach an SRS/PDF first?".
- **Chat:** `attach ./docs/Software Requirements Specification.pdf`
- **CLI:** `python -m app.main review --story QA-123 --srs ./srs.pdf` (repeat `--srs` for several docs).

Supported: `.pdf .docx .txt .md .html`. The file is converted to Markdown and
ingested into the vector store, so the **next** analysis retrieves from it.

---

## 9. Approving test cases

When the run pauses you'll see a numbered list. Options:

| Input | Effect |
|---|---|
| `approve` / `a` | Approve **all** generated cases |
| `1,3,5` or `s 1,3,5` | Approve only those numbers |
| `enhance` / `e` | **Refine** — type feedback; the agent loops back, improves the cases, and returns to this gate (repeat as many times as you like) |
| `view 2` / `v 2` | Show the full detail of case 2, then decide |
| `reject` / `r` | Approve nothing (nothing is pushed) |
| `quit` / `q` | Cancel (the run stays paused; `resume` later) |

**Fail-closed:** if you don't explicitly approve, nothing is pushed to Xray.

### Fast vs full mode (the graph adapts to your prompt)
The graph branches on how you ask:
- **Full** (default) — fetch → analyze → generate. Best quality.
- **Fast** — skip analysis and generate cases directly. Trigger it in chat with
  phrases like *"just generate tests for QA-123"*, *"skip analysis"*, or
  *"quickly"* — or `review --story QA-123 --mode fast`, or the UI prompt.

### Enhancing generated cases (the recursive loop)
Choosing **enhance** at the gate sends your feedback back into the graph, which
loops to a refine step and regenerates, then pauses again for another review.
You can iterate as many rounds as you want before approving.

---

## 10. Memory, sessions & resume

Everything is remembered in SQLite (`app/memory/`), surviving restarts.

- **Sessions** — each chat is a session; on launch the REPL offers to continue the last one.
- `history [N]` — recent turns · `sessions` — list sessions · `recall <text>` — search past messages.
- `what did i approve [for QA-123]` — past approval outcomes with Xray keys.
- **Resume a paused approval** — menu option **3**, `resume [QA-123]`, or `python -m app.main resume --story QA-123`. Works even after you closed the app (durable checkpoint).

---

## 11. Learning from approvals & fine-tuning

**Continual learning (automatic, immediate).** Each approval stores the case
bodies. Future generations inject your **approved** cases as few-shot examples
("emulate these") and list **rejected** titles to avoid — so the agent matches
the style and rigor you accept. Control with `LEARN_*` env vars.

**Real fine-tuning (offline, optional).** Updating model weights is a separate
GPU training job — it can't happen live per conversation. Export your approved
cases as a training set and fine-tune a LoRA offline when you want:

```bash
python -m app.main export-dataset --format chat --out ft.jsonl
# then train offline with Unsloth / axolotl / an Ollama Modelfile adapter,
# and point OLLAMA to the adapted model.
```

Formats: `alpaca` (`instruction/input/output`) or `chat` (messages).

---

## 12. Evaluating output quality

Turn "looks fine" into numbers.

```bash
python -m app.main eval --run 20260718_2312        # score a prior run's tests
python -m app.main eval --tests cases.json --judge # + optional LLM judge
python -m app.main eval --retrieval labeled.json   # Recall@K / Precision@K / MRR
```

Writes `eval_report.md` + `eval.json`. Heuristic scorers (completeness,
verifiable expected results, Given/When/Then, feature coverage, a grounding /
hallucination proxy) always run; `--judge` adds a model opinion.

---

## 13. Command reference

Run with no arguments for the menu. Otherwise:

| Command | What it does |
|---|---|
| `python -m app.main` | **Open the interactive menu (default)** |
| `ui` | Same menu, explicitly |
| `chat` | Free chat REPL (memory-backed) |
| `chat "work on QA-123"` | One-shot natural-language request |
| `review --story QA-123` | Story -> analyze -> generate -> **approve** -> Xray |
| `review --story QA-123 --srs ./srs.pdf` | ...attaching a doc first |
| `review --story QA-123 --mode fast` | Skip analysis — generate cases directly |
| `review --story QA-123 --yes` | Auto-approve all (skip the gate) |
| `review --story QA-123 --test-plan QA-900` | Add approved tests to a Test Plan |
| `resume [--story QA-123]` | Resume a paused approval |
| `export-dataset [--format alpaca\|chat]` | Approved cases -> fine-tuning JSONL |
| `eval [--run ID \| --tests f.json \| --retrieval f.json]` | Score quality |
| `plan [--rebuild]` | Generate a full plan from `app/resources/` -> publish Epics/Tasks to Jira |
| `story --story "<text>"` | Analyze a pasted story (no Jira fetch) |
| `execute QA-1,QA-2` / `execute --story QA-50` | Run Playwright for those tests |
| `demo [--name saucedemo]` | Packaged demo |

---

## 14. Observability & metrics

With `METRICS_ENABLED=1`, every LLM call, retrieval, and embedding records
latency, token counts, model, cost (if priced), and retry counts to
`app/outputs/metrics.jsonl`. Load it into pandas or a dashboard, or call
`app.utils.metrics.print_summary()` for a per-run rollup.

---

## 15. Architecture

```
app/
  main.py             CLI + entry point (no args -> UI)
  ui.py               simple interactive menu
  chat_interactive.py memory-backed REPL + review driver (approval loop)
  graph.py            LangGraph graphs (plan, story, execute, demo, review)
  state.py            QAState (typed shared state)
  nodes/              pipeline nodes (fetch_story, analyze_story, generate_testcases,
                       human_approval, push_xray, report, analysts, ...)
  rag/                ingest, hybrid_retriever (vector+BM25), embeddings, attach
  jira/               jira client + xray_client (Cloud GraphQL / Server REST)
  memory/             SQLite conversation memory (sessions, messages, decisions,
                       approved/rejected examples, pending resumes)
  learning/           few-shot from approvals + fine-tuning dataset export
  eval/               quality scorers + retrieval metrics + optional LLM judge
  prompts_engine/     prompt loader + PromptRegistry (versioning/A-B)
  converters/         docx/pdf/html -> Markdown
  utils/              logger, metrics, retry, sanitize (injection guard), parser
  prompts/            YAML prompt templates
```

Key design points: hybrid RAG (vector + BM25 rerank), a real human-approval
interrupt with durable checkpoints, prompt-injection-guarded context, per-node
retries, and full conversation memory. See `CHANGELOG.md` for how each version
added these.

---

## 16. Troubleshooting

| Symptom | Fix |
|---|---|
| **"work on 1" does nothing** | Use the full Jira key: `work on QA-1`, not `1`. |
| **Story fetch fails / 401** | Check `JIRA_URL`, `JIRA_EMAIL`/`JIRA_USERNAME`, `JIRA_API_TOKEN`, `JIRA_PROJECT`. Cloud uses email+API token; Server/DC uses username+PAT. |
| **No LLM output / connection refused** | Start Ollama (`ollama serve`) and pull the models in `.env` (`ollama pull qwen2.5:7b`). |
| **Empty/weak analysis** | Attach your SRS (menu 2 / `attach`) and/or run `plan --rebuild` to build the vector store. |
| **Approved but no Xray steps** | Set `XRAY_DEPLOYMENT` and (Cloud) `XRAY_CLIENT_ID/SECRET`. Without them, cases still land as Jira Test issues with steps in the description. |
| **Xray step push errors** | Confirm your Xray API version; Server/DC uses the Raven REST path. The Test issue + story link still succeed via Jira. |
| **Acceptance criteria not detected** | The agent scans custom fields named like "acceptance/criteria". If yours differs, pin the field id. |
| **Paused run seems lost** | It isn't — `resume` (menu 3) reopens it from the durable checkpoint. |

---

## 17. FAQ

**Does it change my Jira/Xray without asking?** No. Nothing is published until
you approve, and only the cases you approve are pushed.

**Is my data sent anywhere?** No — the LLM is local via Ollama. Jira/Xray calls
go only to your configured instance.

**Can it really "learn"?** Yes, via memory: your approvals become few-shot
examples that shape future output immediately. True weight fine-tuning is an
offline job — use `export-dataset` to prepare it.

**Do I have to use the menu?** No. Everything is scriptable via the commands in
section 13; the menu just makes the common path easy.

**Where are outputs?** Generated artifacts and reports go under `app/outputs/`;
memory in `app/memory/`; metrics in `app/outputs/metrics.jsonl`.

---

*Version history and per-release details: see [`CHANGELOG.md`](CHANGELOG.md).*

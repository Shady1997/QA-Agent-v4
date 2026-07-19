# Changelog

# AI QA Agent — v6.5

Adaptive + recursive graph, and a big test-coverage expansion.

| Area | Change |
|---|---|
| Adaptive graph | The review graph now branches on the user's prompt: **fast** mode (skip analysis, generate cases directly) vs **full** mode. Driven by `parse_mode` from chat ("just generate…", "skip analysis"), the UI prompt, or `review --mode fast`. Implemented with LangGraph conditional edges after `fetch_story`. |
| Recursive refine loop | New `refine_testcases` node + an **enhance** option at the approval gate. Choosing it feeds your feedback back into the graph, which loops (`human_approval → refine_testcases → human_approval`) any number of times before you approve. `human_approval` preserves the `refine` decision; `route_after_approval` handles approve/refine/reject. |
| Tests | 46 → **75** passing. New: routing (adaptive/refine, parametrized), recursive-loop + fast-path mechanics on a minimal graph, human_approval refine branch, fetch_story AC extraction, Xray description builder, dataset/few-shot formatting, converters, UI helpers, parser + dedup. Heavy deps stubbed so all run offline. |
# 🌐 Follow Me

- 🐙 GitHub: https://github.com/Shady1997
- 💼 LinkedIn: https://www.linkedin.com/in/shady-ahmed97/
- 🚀 Upwork: https://www.upwork.com/freelancers/~0139335943dc93beb9

---

# AI QA Agent — v6.3

Adds **continual learning from past approvals** and **document attach** to the
chat. Note on terminology: this is *learning via memory* (few-shot from what
you approved) — not live weight fine-tuning, which for local models is a
separate offline job. A dataset-export command bridges to that offline path.

## What's new in v6.3

| Area | Change |
|---|---|
| 🧠 **Learns from the last conversation** | Every review now stores the **approved** (and rejected) test-case bodies in memory. `app/learning/examples.py` feeds recent **approved** cases back into `generate_testcases` as few-shot exemplars, and lists **rejected** titles to avoid. The agent visibly mirrors what you approved before — immediately, no training step. Toggle: `LEARN_FROM_MEMORY`. |
| 📎 **Attach SRS / PDF / DOCX to chat** | REPL `attach <path>` (or `review --srs file.pdf`, repeatable) converts the doc to Markdown and ingests it into the vector store, so the next analysis retrieves from it. Supports .pdf .docx .txt .md .html. |
| 🎓 **Fine-tuning dataset export** | `python -m app.main export-dataset [--format alpaca|chat]` turns approved cases into instruction-tuning JSONL for **offline** LoRA fine-tuning (Unsloth / axolotl / Ollama Modelfile). This is the honest path to *real* fine-tuning of a local model. |
| ✅ **Tests** | 46 pytest cases (was 39): + learning store, few-shot builder, dataset export (alpaca+chat), and attach (missing/unsupported/happy path). |

### New usage
```
# In the REPL (python -m app.main chat):
you ▸ attach ./docs/Software Requirements Specification.pdf
you ▸ work on QA-123          # analysis now uses the attached SRS + past approvals

# One-shot with an attached SRS:
python -m app.main review --story QA-123 --srs ./srs.pdf

# Export approved cases for offline fine-tuning:
python -m app.main export-dataset --format chat --out ft.jsonl
```

### How the "learning" works (and what it isn't)
- **Does:** persist approved/rejected cases → inject approved few-shot exemplars
  into generation → the model matches your accepted style/granularity next time.
  Retrieval-based, effective from the very next story.
- **Is not:** in-loop weight fine-tuning (impossible per-conversation for a
  hosted/local model). For *actual* fine-tuning, run `export-dataset` and train
  a LoRA adapter offline, then point Ollama at the adapted model.

---

# AI QA Agent — v6.2

Operational-maturity pass from a second architecture review (9.4/10). Targets
the weakest scores — Observability (7.8) and Testing (8.3) — and the review's
"biggest missing feature": a systematic **evaluation suite**.

## What's new in v6.2

| Area | Change |
|---|---|
| 🧪 **Evaluation suite** | New `app/eval/`. Heuristic (offline) scorers quantify quality: `score_test_case` (completeness/testability), `score_scenario` (Given/When/Then), `score_suite` (avg quality, feature coverage, weak-case list), `grounding_ratio` (cheap hallucination proxy), and pure `compute_retrieval_metrics` (Recall@K / Precision@K / MRR). Optional LLM judge (`--judge`). CLI: `python -m app.main eval --run <id>` / `--tests file.json` / `--retrieval labeled.json`. Writes `eval_report.md` + `eval.json`. |
| 📊 **Observability, extended** | Now records **cost** (env pricing per 1k tokens), **model**, **retry count**, and **embedding duration** in addition to node/LLM/retrieval latency + tokens. `_TimedEmbeddings` times every embed call. |
| 🔁 **Per-node retry policy** | New `app/utils/retry.py` `@with_retry` — configurable retries/backoff, records `node_retry` metrics. Wired onto the review-flow nodes; drop it on any node. `NODE_MAX_RETRIES`, `NODE_RETRY_BACKOFF`. |
| 🗂️ **Prompt registry** | New `PromptRegistry.get(name, version)` over the existing loader — enables prompt versioning / A-B (`prompts/name@v2.yaml` or `prompts/v2/name.yaml`) without breaking current prompts. |
| ✅ **Tests** | 39 pytest cases (was 23): + eval scorers, retrieval metrics, retry, registry, cost. |

### Evaluate output quality
```bash
python -m app.main eval --run 20260718_2312      # score a prior run's tests
python -m app.main eval --tests cases.json --judge
python -m app.main eval --retrieval labeled.json # Recall@K / MRR
```

**Already shipped ahead of this review's lists:** human approval gates (v5),
conversation memory + checkpoint/resume (v6), prompt-injection guard (v6.1),
parallel analyst fan-out (planning graph). Deliberately deferred (invasive,
low marginal value now): full dependency injection, Pydantic `AgentState`
(TypedDict already covers most benefit and avoids LangGraph merge friction),
and a full plugin system — each is a focused pass, not a quick win.

---

# AI QA Agent — v6.1

Hardening pass on v6, addressing an external architecture review (scored
9.1/10). Same features; more observable, testable, and repo-hygienic.

## What's new in v6.1

| Area | Change |
|---|---|
| 📊 **Observability** | New `app/utils/metrics.py`. Every LLM call (via `run_template`) and every retrieval (via `hybrid_search`) records latency, approx token usage, model + prompt id, and retrieved-doc counts to `app/outputs/metrics.jsonl`. `metrics.print_summary()` aggregates a run. Disable with `METRICS_ENABLED=0`. |
| 🧪 **Test suite** | New `tests/` (pytest, 22 tests, offline via stubbed deps): router intents, memory store, Xray step-mapping, the approval gate (fail-closed), the **interrupt→approve→resume** mechanic incl. durable cross-restart resume, metrics, and the injection sanitizer. Run: `pytest tests/ -q`. |
| 🧹 **Repo hygiene** | The generated Chroma DB is no longer committed (rebuilds on ingest); memory DBs and `metrics.jsonl` added to `.gitignore`. `.env` was already ignored. |
| 🛡️ **Injection guard** | New `app/utils/sanitize.py` — `neutralize_injection()` / `as_untrusted_block()` to defuse prompt-injection in ingested documents (SRS/manuals/Jira text are data, not instructions). **Now wired into retrieval**: `hybrid_search` neutralizes injection in all retrieved context; set `RAG_WRAP_UNTRUSTED=1` for the stricter untrusted-data wrapper. |

Already delivered ahead of the review's "missing enterprise features": human
approval gates (v5), persistent conversation memory + checkpoint/resume (v6).

---

# AI QA Agent — v6

Autonomous QA platform that **plans + executes + reports**, with a
**human-in-the-loop** review gate and now **full conversation memory**.
v5 added the story→approve→Xray flow; v6 makes the chat remember.

---

## What's new in v6

| Area | Improvement |
|---|---|
| 🧠 **Conversation memory (SQLite)** | Every turn — yours and the agent's — is persisted in `app/memory/qa_memory.db` and survives restarts. `app/memory/store.py` stores sessions, messages, approval decisions, and paused runs. |
| 🗂️ **Session continuity** | On launch the REPL offers to continue your last session. `sessions`, `history [N]`, and `new session` commands included. |
| ✅ **Approval recall** | Every approval outcome is remembered. Ask `what did i approve for QA-123` and get the dates, counts, and Xray keys. When you start a story, the agent surfaces prior work on it automatically. |
| ⏸️ **Durable pause/resume** | The review graph now uses a **SQLite checkpointer**, so a paused approval survives quitting. `resume [QA-123]` (REPL or `python -m app.main resume`) picks it up later — even in a fresh process. |
| 🔎 **Recall search** | `recall <text>` searches past messages across sessions. |

### v6 memory commands (REPL: `python -m app.main chat`)
```
work on QA-123           run review with recall of prior work
resume [QA-123]          resume a paused review (latest, or for a story)
history [N]              last N turns of this session
sessions                 list past sessions
recall <text>            search past messages
what did i approve [for QA-123]
new session · help · quit
```

### v6 CLI
```bash
python -m app.main chat                 # interactive, memory-backed REPL
python -m app.main resume --story QA-123 # resume a paused review
```

Memory config in `.env` (`QA_MEMORY_DB`, `LANGGRAPH_CHECKPOINT_DB`). Requires
`langgraph-checkpoint-sqlite` (added to requirements). Memory is stored as
structured rows and retrieved on demand — it is **not** dumped into every LLM
prompt, which keeps small local models (qwen2.5) reliable.

---

# AI QA Agent — v5

Autonomous QA platform that **plans + executes + reports**. v3 generated
test cases. v4 runs them, files bugs on failure, and closes the loop in
Jira. **v5 adds a human-in-the-loop: pull a Jira story, analyze it, generate
test cases, then WAIT for your approval before publishing to Xray.**

---

## What's new in v5

| Area | Improvement |
|---|---|
| 💬 **Human chat (REPL)** | `python -m app.main chat` opens an interactive prompt. Say `work on QA-123` and the agent fetches the story, analyzes it, and generates test cases. |
| 🧑‍⚖️ **Approval gate (real LangGraph interrupt)** | The new `review_graph` is compiled with `interrupt_before=["human_approval"]` + a checkpointer. It **pauses** after generating tests and shows them to you: `approve all` / `select 1,3,5` / `view N` / `reject`. |
| ✅ **Approved-only Xray push** | New `push_xray` node publishes **only** the cases you approved as Xray **Test** issues with structured steps (Action / Data / Expected), linked back to the story. Fail-closed: no approval → nothing published. |
| 🔗 **Story fetch from Jira** | New `fetch_story` node pulls a story by key (summary + description + acceptance criteria) straight from Jira. |
| 🎯 **Xray Cloud + Server/DC** | `xray_client.py` auto-detects deployment and pushes steps via GraphQL (Cloud) or the Raven REST API (Server/DC). Optional Test Plan / Test Execution association. Degrades to plain Jira Test issues (steps in description) if Xray keys aren't set. |

### v5 graph — `review_graph`
```
fetch_story → analyze_story → features → scenarios → edge_cases → testcases
  → automation → traceability → [PAUSE ▸ human approval] → push_xray → report
```

### v5 CLI
```bash
# Interactive human chat (fetch → analyze → generate → approve → Xray)
python -m app.main chat
#   you ▸ work on QA-123
#   (review the generated cases, then)  you ▸ approve

# One-shot review of a single story (prompts at the approval gate)
python -m app.main review --story QA-123
python -m app.main review --story QA-123 --yes          # auto-approve all
python -m app.main review --story QA-123 --test-plan QA-900   # add to a Test Plan

# One-shot via the router
python -m app.main chat "work on QA-123"
```

Configure Xray in `.env` (`XRAY_DEPLOYMENT`, and for Cloud `XRAY_CLIENT_ID`/
`XRAY_CLIENT_SECRET`). See `.env.example`.

---

# AI QA Agent — v4

## What's new in v4

| Area | Improvement |
|---|---|
| 🤖 **Execution layer** | New `app/executor/` runs `ExecutableStep[]` through async Playwright (chromium / firefox / webkit). Per-test browser context, video, trace.zip, full-page screenshots on every step. |
| 🧬 **Dual-format test cases** | LLM now emits BOTH human-readable `steps` (for Jira) AND machine-runnable `executable_steps` (for the executor). Same test, two consumers. |
| 🐞 **Bug analyzer** | New `bug_analyzer` node classifies each failure (UI / Locator / Assertion / API / Data / Network / Environment) using rules + LLM. |
| 🎫 **Auto-bug filing** | New `jira_bug_creator` opens a Jira Bug for every failure, links it to the test case, attaches screenshots + video + trace. |
| 🔄 **Test status updates** | New `update_test_status` posts a Pass/Fail comment + optional workflow transition on every executed Jira test. |
| 🎬 **Packaged demos** | `app/demos/saucedemo.yaml` is a runnable proof: positive checkout flow, locked-user negative, cart idempotency. |
| 💬 **Natural-language router** | `python -m app.main chat "execute story QA-50"` maps freeform requests to the right graph. |
| 🚀 **New CLI** | `plan` / `story` / `execute` / `demo` / `chat` subcommands (back-compat: no subcommand = `plan`). |

---

## v4 graphs

In addition to v3's `graph` (full planning) and `story_graph`, v4 adds:

### `execution_graph`
```
select_tests → execute_testcase → bug_analyzer → jira_bug_creator
  → update_test_status → evidence_collector → END
```

### `demo_graph`
```
demo_runner → execute_testcase → bug_analyzer → jira_bug_creator
  → evidence_collector → END
```

---

## CLI

```bash
# v3 behavior (unchanged)
python -m app.main plan
python -m app.main plan --rebuild
python -m app.main story --text "As a user I want OAuth login"

# v4 — execution
python -m app.main execute --keys QA-101,QA-102
python -m app.main execute --story QA-50
python -m app.main demo --name saucedemo

# v4 — natural language
python -m app.main chat "execute QA-101 and QA-102"
python -m app.main chat "run all tests for QA-50"
python -m app.main chat "run demo saucedemo"
python -m app.main chat "analyze story: as a user I want OAuth login"
```

---

## Test case dual format (the key v4 idea)

```json
{
  "title": "Login with valid credentials",
  "steps": [
    "Open the login page",
    "Enter valid credentials",
    "Click Login"
  ],
  "expected_result": "Dashboard is shown",
  "executable_steps": [
    {"action": "navigate", "url": "https://example.com/login"},
    {"action": "fill", "locator": "[data-test=username]", "value": "alice"},
    {"action": "fill", "locator": "[data-test=password]", "value": "{{pw}}"},
    {"action": "click", "locator": "[data-test=login-button]",
     "assertion": {"matcher": "is_visible", "locator": "[data-test=dashboard]"}}
  ]
}
```

The same JSON is:
- **Pushed to Jira** as a readable description (with the executable_steps fenced inside)
- **Re-read by the executor** later via `select_tests` → recovers the steps from the fenced block

---

## Supported actions

| Action | Required fields | Notes |
|---|---|---|
| `navigate` | `url` | Wait until DOM ready |
| `fill` | `locator`, `value` | Waits for visible first |
| `click` | `locator` | |
| `press` | `locator` (optional), `value` (key) | |
| `select` | `locator`, `value` (str or list) | |
| `check` / `uncheck` | `locator` | |
| `hover` | `locator` | |
| `wait_for` | `locator`, `value` (state) | visible/hidden/attached |
| `wait` | `value` (ms) | last resort |
| `screenshot` | `value` (label) | |
| `assert` | `assertion` block | standalone assertion step |
| `api_request` | `url`, `method`, `body`, `expect_status` | |
| `set_viewport` | `value` (`{width, height}`) | |

## Supported assertion matchers

| Matcher | What it checks |
|---|---|
| `is_visible` / `not_visible` | element visibility |
| `exists` | locator matches ≥1 element |
| `has_text` | exact text match |
| `contains_text` | substring |
| `has_value` | input value |
| `has_count` | locator count == expected |
| `has_url` / `url_contains` | page URL |
| `has_title` | page title |
| `has_attribute` | `{name, value}` or `"name=value"` |
| `is_enabled` / `is_disabled` / `is_checked` | states |

---

## Placeholders

The executor substitutes these `{{name}}` values at runtime per test:

| Placeholder | Example |
|---|---|
| `{{first_name}}` | `FNAbcdef` |
| `{{last_name}}` | `LNXyzwer` |
| `{{random_email}}` | `qa+xyz123@example.test` |
| `{{random_zip}}` | `48201` |
| `{{timestamp}}` | `1715600000` |
| `{{random_int}}` | `42` |
| `{{random_word}}` | `qwertyuiop` |

Custom values: put a `vars:` dict on the test case.

---

## Configuration (v4 env vars)

| Var | Default | Purpose |
|---|---|---|
| `QA_HEADLESS` | `1` | Set `0` to see the browser |
| `QA_EXEC_CONCURRENCY` | `2` | Parallel test executions |
| `JIRA_BUG_ISSUETYPE` | `Bug` | Issue type for auto-filed bugs |
| `JIRA_BUG_LINK_TYPE` | `Relates` | Link type bug → test |
| `JIRA_MAX_ATTACHMENT_BYTES` | 15 MB | Skip larger evidence |
| `JIRA_PASS_TRANSITION` | _(empty)_ | Workflow transition name on pass |
| `JIRA_FAIL_TRANSITION` | _(empty)_ | Workflow transition name on fail |
| `JIRA_ADD_COMMENT` | `1` | Add execution comment on test issue |

Plus all v3 vars (`JIRA_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`, `JIRA_PROJECT`, `FAST_MODEL`, `SMART_MODEL`, etc.)

---

## Outputs

```
app/outputs/<run_id>/
├── ... (v3 planning artifacts)
├── execution_report.md          ← v4
├── execution_report.json        ← v4
└── executions/                  ← v4
    ├── 001_<test_title>/
    │   ├── trace.zip
    │   ├── <video>.webm
    │   └── step01_ok.png ... stepNN_ok.png
    └── ...
```

---

## Quick start (v4)

```bash
# 1. Install
pip install -r requirements.txt
playwright install chromium

# 2. Configure Jira (optional — bugs won't be filed without it)
cp .env.example .env
# edit JIRA_URL / JIRA_EMAIL / JIRA_API_TOKEN / JIRA_PROJECT

# 3. Try the demo (no Jira needed for this step)
python -m app.main demo --name saucedemo

# 4. Watch the report
open app/outputs/<run_id>/execution_report.md
```

---

# 🌐 Follow Me

- 🐙 GitHub: https://github.com/Shady1997
- 💼 LinkedIn: https://www.linkedin.com/in/shady-ahmed97/
- 🚀 Upwork: https://www.upwork.com/freelancers/~0139335943dc93beb9

---

# AI QA Agent — v3

Autonomous QA analysis platform. Reads SRS/BRD/API documents, runs a
multi-agent analysis pipeline on local Ollama LLMs, and publishes
results to Jira as **one Epic per feature with linked test-case tasks**.

---

## What's new in v3

| Area | Improvement |
|---|---|
| ⚡ Parallel | The 6 analyst nodes (risk, security, api, accessibility, performance) run **concurrently** after `requirement_analyst` instead of sequentially — typical wall-clock savings ~50–60% |
| 🎯 Feature-first | New `feature_extractor` node identifies the product features; everything downstream is tagged with its parent feature |
| 🧩 Edge cases | New `edge_case_analyst` node produces a dedicated edge-case report; each edge case becomes a test case tagged `test_type: EdgeCase` |
| 📋 Jira Epics | Publisher now creates **one Epic per feature**, then test-case tasks linked via the `parent` field (with a `Relates` issue-link fallback) |
| 🧠 Dual model | `FAST_MODEL` (default `qwen2.5:3b`) for analysts; `SMART_MODEL` (default `qwen2.5:7b`) for generation and synthesis |
| 📑 Templates | Every prompt now lives in `prompts/*.yaml` with `name / version / model / output_schema / template` — versioned, A/B-testable, no inline prompts in node files |
| 🧪 Structured | Hybrid JSON-first parsing with tolerant text-fallback. New Pydantic models for `Feature`, `EdgeCase`, plus `feature` field on `TestCase` and `Scenario` |
| 🧹 Dedup | Embedding-based cosine similarity deduplication on test cases (default threshold 0.90) — removes near-duplicates the LLM produces |
| 📈 Reports | `features.md`, `edge_cases.md`, expanded `traceability_matrix.md` with feature + Epic columns, plus all v2 artifacts |

---

## Architecture (v3 flow)

```
resources/  (DOCX | PDF | TXT | MD | HTML)
   ↓
markdown/
   ↓
ChromaDB + BM25 (hybrid search)
   ↓
load_documents
   ↓
requirement_analyst                          [FAST_MODEL]
   ↓
   ├── risk_analyst              ───┐
   ├── security_analyst          ───┤
   ├── api_analyst               ───┤  PARALLEL FAN-OUT
   ├── accessibility_analyst     ───┤  (all FAST_MODEL)
   └── performance_analyst       ───┘
   ↓
feature_extractor                            [SMART_MODEL]
   ↓                          (4–12 features detected)
generate_scenarios                           [SMART_MODEL]
   ↓
edge_case_analyst                            [SMART_MODEL]
   ↓
generate_testcases                           [SMART_MODEL]
   ↓                          (LLM tests + edge-case tests, then dedup)
automation_candidate_detector                [free, rule-based]
   ↓
quality_reviewer                             [SMART_MODEL]
   ↓
traceability_matrix                          [free]
   ↓
publish_jira       ── creates 1 Epic per feature
   │                ── then 1 Task (or Xray Test) per test case
   │                   linked to its Epic via `parent` field
   ↓
report_generator
   ↓
outputs/<run_id>/*.md + execution_summary.json
```

---

## Quick start

```bash
# 1. Python 3.11+ and uv
pip install uv

# 2. Pull Ollama models (need both for default config; collapse to one if RAM-limited)
ollama pull qwen2.5:3b
ollama pull qwen2.5:7b
ollama pull nomic-embed-text

# 3. Create venv + install
uv venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
uv pip install -r requirements.txt

# 4. Configure
cp .env.example .env       # edit Jira creds if publishing

# 5. Drop documents
cp my-srs.docx app/resources/

# 6. Run
python -m app.main
```

After a run, look in `app/outputs/latest/`.

---

## Usage

```bash
# Run the full default flow
python -m app.main

# Force vector DB rebuild
python -m app.main --rebuild

# Analyze one Jira story instead of the SRS
python -m app.main --story "As a user I want OAuth login via Google"

# Help
python -m app.main --help
```

---

## Configuration (.env)

```bash
# Dual-model setup (16GB RAM recommended for defaults)
FAST_MODEL=qwen2.5:3b           # analyst nodes — fast and cheap
SMART_MODEL=qwen2.5:7b          # generation / synthesis nodes — higher quality

# On 8GB RAM? Set both to qwen2.5:3b
# FAST_MODEL=qwen2.5:3b
# SMART_MODEL=qwen2.5:3b

OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_TEMPERATURE=0

# RAG tuning
RAG_CHUNK_SIZE=1500
RAG_CHUNK_OVERLAP=200

# Test case dedup threshold (0.85 aggressive, 0.90 default, 0.92 conservative)
TC_DEDUP_THRESHOLD=0.90

# Jira (optional — pipeline still runs without these)
JIRA_URL=https://YOUR_DOMAIN.atlassian.net
JIRA_EMAIL=your.email@example.com
JIRA_API_TOKEN=YOUR_TOKEN
JIRA_PROJECT=QA
JIRA_USE_XRAY=0                 # set 1 to create test issues as Xray "Test"
JIRA_EPIC_ISSUETYPE=Epic        # override if your project uses a different name
```

---

## Agent registry (15 agents)

| Agent | Aliases | Tier | Phase | Purpose |
|---|---|---|---|---|
| requirement | `requirement_analyst`, `requirements` | FAST | analyze | Functional analysis, missing/ambiguous detection |
| risk | `risk_analyst`, `risks` | FAST | analyze | Business / regression / integration risks |
| security | `security_analyst` | FAST | analyze | OWASP + authn/authz |
| api | `api_analyst` | FAST | analyze | Endpoints, contracts, status codes |
| accessibility | `accessibility_analyst`, `a11y` | FAST | analyze | WCAG 2.1 + assistive tech |
| performance | `performance_analyst`, `perf` | FAST | analyze | Load / stress / soak / spike |
| **features** | `feature_extractor` | **SMART** | structure | **NEW — top-level capabilities for Epic grouping** |
| scenarios | `generate_scenarios` | SMART | generate | End-to-end QA scenarios (feature-tagged) |
| **edge_cases** | `edge_case_analyst`, `edge` | **SMART** | generate | **NEW — race / state / boundary / timing edge cases** |
| testcases | `generate_testcases`, `tests` | SMART | generate | Structured test cases + dedup |
| automation_candidates | `automation` | free | review | Rule-based automation suitability scoring |
| quality_review | `quality_reviewer` | SMART | review | Critique of generated artifacts |
| traceability | `traceability_matrix` | free | review | Feature → Requirement → Scenario → Test → Jira |
| jira | `publish_jira` | free | publish | Create Epics + linked test issues |
| report | `report_generator` | free | report | Write outputs + execution summary |

---

## Outputs

Every run produces:

```
app/outputs/
├── 20260514_103015/                   # one folder per run
│   ├── requirement_analysis.md
│   ├── risk_analysis.md
│   ├── security_analysis.md
│   ├── api_analysis.md
│   ├── accessibility_analysis.md
│   ├── performance_analysis.md
│   ├── features.md                    # NEW — table of detected features + Epic keys
│   ├── features.json                  # NEW — structured features
│   ├── scenarios.md
│   ├── scenarios_structured.json
│   ├── testcases.md
│   ├── testcases_structured.json
│   ├── edge_cases.md                  # NEW — focused edge-case report
│   ├── edge_cases.json                # NEW
│   ├── quality_review.md
│   ├── automation_candidates.md
│   ├── automation_candidates.json
│   ├── traceability_matrix.md         # now includes Feature + Epic columns
│   ├── traceability_matrix.json
│   └── execution_summary.json         # adds epic_keys, feature_count, dedup counts
└── latest/                            # mirror of the most recent run
```

`execution_summary.json` is suitable for CI ingestion / dashboards.

---

## Node documentation

### Performance Analyst

**Purpose** — Identify load / stress / spike / soak / scalability risks
*before* they hit production.

**Inputs**
- `state.requirement_analysis` (markdown blob from `requirement_analyst`)
- RAG-retrieved chunks filtered to `section_type='performance'`

**Output** (in state.`performance_analysis`) — structured markdown with sections:
- Performance Hot Paths
- Load Test Scenarios
- Stress Test Scenarios
- Spike Test Scenarios
- Soak Test Scenarios
- Scalability Risks
- Suggested KPIs and Thresholds

Each finding includes: hot path, risk, suggested workload, suggested
tool (k6 / JMeter / Gatling / Locust), suggested KPI / threshold.

**QA value** — Functional testing rarely catches performance issues. This node
makes them first-class:

- Flags database hot paths and cache-invalidation traps
- Surfaces third-party API timeout / retry chains
- Calls out queue back-pressure and async worker bottlenecks
- Turns abstract NFRs ("fast") into concrete KPIs ("p95 < 500ms")

Prevents the classic *"it worked in QA, exploded under real load"* outcome.

**Cost** — 1 LLM call on FAST_MODEL (~20–40s on qwen2.5:3b). Runs in parallel
with the other 4 analyst nodes.

---

### Automation Candidate Detector

**Purpose** — Tell the QA team which generated test cases are worth automating
*now*, which should be stabilised first, and which should stay manual.

**Inputs**
- `state.test_cases_structured` (preferred)
- `state.test_cases` (fallback raw text)

**Output** (in state.`automation_candidates`) — list of:

```json
{
  "title": "Verify successful login with valid credentials",
  "score": 0.95,
  "recommendation": "Automate",
  "rationale": ["+ api", "+ validation", "+ regression"]
}
```

**Recommendation tiers**
- `score ≥ 0.75` → **Automate**
- `0.55 ≤ score < 0.75` → **Automate after stabilization**
- `0.35 ≤ score < 0.55` → **Manual first; revisit**
- `score < 0.35` → **Keep manual**

**QA value** — Prevents wasted automation effort. Without this node, teams often:

- Try to automate captcha / 2FA / visual review tests (low ROI)
- Skip automating high-value API regression tests (high ROI)
- Blindly mark every test "automation candidate = Yes"

This node uses domain heuristics to surface the real candidates:

- **Positive signals** (boost score): `api`, `endpoint`, `status code`, `schema`,
  `boundary`, `validation`, `regression`, `json`, `database`, `calculation`,
  `rate limit`
- **Negative signals** (reduce score): `look and feel`, `subjective`,
  `manual inspection`, `exploratory`, `visual review`, `captcha`, `two factor`,
  `third party email`, `physical device`, `real payment`, `human verification`,
  `screen reader`, `accessibility audit`

**Cost** — FREE. Rule-based scoring, no LLM call. Runs in <1 second for
hundreds of test cases.

---

## Jira publishing — how Epic linking works

The publisher runs in two phases:

**Phase 1 — Epics**
For each feature detected by `feature_extractor`, the publisher creates one
issue with `issuetype = "Epic"` (overridable via `JIRA_EPIC_ISSUETYPE`). It
records a `feature_name → epic_key` mapping.

**Phase 2 — Test issues**
For each test case (structured, post-dedup):

1. Looks up the parent Epic key by `test_case.feature`
2. Creates an issue with:
   - `issuetype = "Task"` (or `"Test"` if `JIRA_USE_XRAY=1`)
   - `parent = { "key": <epic_key> }`
   - Priority from `test_case.priority`
   - Labels: `AI_QA`, `Generated`, `AutomationCandidate` (if applicable), `Type_<...>`
3. If Jira rejects the `parent` field (some classic-managed projects do),
   the issue is created without `parent` and a `Relates` issue link is added
   as a fallback so the relationship is still visible.

The result in Jira looks like:

```
EPIC  QA-101  Authentication
├── QA-102  Verify successful login with valid credentials
├── QA-103  Verify error on invalid password
├── QA-104  Verify rate-limit after 5 failed attempts
└── QA-105  [EDGE] Token expires mid-session at submit

EPIC  QA-106  Search
├── QA-107  Verify search returns results for valid query
├── QA-108  Verify empty result message for no matches
└── QA-109  Verify search handles unicode input

EPIC  QA-110  Checkout & Payment
...
```

---

## Project structure

```
qa-agent/
├── app/
│   ├── main.py                       # CLI entry point
│   ├── graph.py                      # LangGraph workflow (parallel fan-out)
│   ├── state.py                      # State shape (adds features, edge_cases, epic_map)
│   ├── llm.py                        # Dual-model client (fast/smart)
│   ├── config/agents.py              # Agent registry + alias resolver
│   ├── converters/convert_to_md.py   # docx/pdf/txt/md/html → markdown
│   ├── jira/client.py                # Lazy JIRA client
│   ├── markdown/                     # Converted markdown files (auto)
│   ├── nodes/
│   │   ├── _common.py                # Shared run_template() helper
│   │   ├── load_documents.py
│   │   ├── requirement_analyst.py    # uses requirement_analyst.yaml
│   │   ├── risk_analyst.py
│   │   ├── security_analyst.py
│   │   ├── api_analyst.py
│   │   ├── accessibility_analyst.py
│   │   ├── performance_analyst.py
│   │   ├── feature_extractor.py      # NEW
│   │   ├── generate_scenarios.py     # feature-aware
│   │   ├── edge_case_analyst.py      # NEW
│   │   ├── generate_testcases.py     # feature-aware + dedup
│   │   ├── automation_candidate_detector.py
│   │   ├── quality_reviewer.py
│   │   ├── traceability_matrix.py    # adds feature + epic columns
│   │   ├── analyze_story.py
│   │   ├── publish_jira.py           # Epic-per-feature, two-phase publish
│   │   └── report_generator.py
│   ├── outputs/                      # Per-run artifacts (auto)
│   ├── prompts_engine/loader.py      # NEW — YAML prompt loader
│   ├── rag/
│   │   ├── embeddings.py
│   │   ├── cache.py
│   │   ├── ingest.py                 # chunk_size=1500, 10 categories
│   │   ├── hybrid_retriever.py
│   │   └── bm25_store.py
│   ├── resources/                    # Put SRS/BRD/API docs here
│   ├── router/agent_router.py
│   ├── schemas/__init__.py           # adds Feature, EdgeCase
│   └── utils/
│       ├── logger.py
│       ├── output_writer.py
│       ├── parser.py                 # JSON-first hybrid parser
│       └── dedup.py                  # NEW — embedding-based dedup
├── prompts/                          # NEW — versioned YAML prompts
│   ├── requirement_analyst.yaml
│   ├── risk_analyst.yaml
│   ├── security_analyst.yaml
│   ├── api_analyst.yaml
│   ├── accessibility_analyst.yaml
│   ├── performance_analyst.yaml
│   ├── feature_extractor.yaml
│   ├── generate_scenarios.yaml
│   ├── edge_case_analyst.yaml
│   ├── generate_testcases.yaml
│   ├── quality_reviewer.yaml
│   └── analyze_story.yaml
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Editing prompts

Every prompt is a YAML file in `prompts/`:

```yaml
# prompts/requirement_analyst.yaml
name: requirement_analyst
version: 1
model: fast              # 'fast' or 'smart'
output_schema: TextBlob
template: |
  You are a senior QA requirement analyst.
  ...
  Retrieved SRS Context:
  {context}
```

To tune a prompt:

1. Edit the `template:` body
2. Bump `version:` (so you can A/B-test runs)
3. Optionally change `model:` between `fast` and `smart`
4. Re-run — no code change required

Placeholders in `{var_name}` form are substituted from the node's call to
`run_template()`. Missing variables render as empty strings (don't crash).

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `Out of memory` from Ollama | Set both models to `qwen2.5:3b`: `FAST_MODEL=qwen2.5:3b` AND `SMART_MODEL=qwen2.5:3b` |
| Vector DB rebuilds every run | Don't pass `--rebuild`; cache lives at `app/rag/vectorstore/` |
| Jira auth fails | Verify `JIRA_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`, `JIRA_PROJECT` |
| Epics not created, but tasks are | Your project may not support the issue type `Epic` — set `JIRA_EPIC_ISSUETYPE` to whatever your project uses (`Initiative`, `Capability`, etc.) |
| Tasks not linked to Epics | Watch the log: if "Parent field rejected" appears, the publisher fell back to `Relates` links — they're visible under the test issue's "Linked Issues" section |
| `feature_extractor` returns 0 features | The SRS is too short / generic. The node falls back to a single "Core Functionality" feature so the rest of the flow doesn't break |
| Dedup is too aggressive | Raise `TC_DEDUP_THRESHOLD` in `.env` (e.g., `0.92` or `0.95`) |
| `ChatOllama` errors | `ollama serve` must be running; `ollama list` must show both your fast and smart models |

---

## What's deliberately NOT in v3 (still on the roadmap)

These were on the original feedback list but explicitly left for a later pass:

| Item | Why deferred |
|---|---|
| Full Xray test executions / test sets | Xray's API is a separate beast — multi-day project on its own. v3 supports Light Xray (issue type = Test) via `JIRA_USE_XRAY=1` |
| HTML dashboard | Separate frontend concern. The `.json` outputs are dashboard-ready |
| Coverage / hallucination / requirement-coverage metrics | Useful at scale; adding them now without real-world data would be guesswork |
| Async I/O everywhere | Mostly overlaps with parallel execution (which v3 has). Real wins only after JIRA REST round-trips dominate |
| Human review workflow | Out of scope for a local CLI tool — better fit for the future web UI |
| CI/CD pipeline configs | Platform-specific. v3 produces a `execution_summary.json` that any CI can read |

---

## License

MIT — fork, modify, send a PR.

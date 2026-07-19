# Packaged Demos

Each `.yaml` file in this folder is a list of TestCase objects with
hand-written `executable_steps` that the v4 executor can run end-to-end.

These demos serve **two purposes**:

1. **Proof** — run them to confirm the executor + bug analyzer + Jira
   integration all work in your environment.
2. **Reference** — they're the gold standard for what the LLM should
   produce. If the LLM-generated `executable_steps` look very different
   from these, your prompt or model probably needs tuning.

## Available demos

| Name | What it covers | Site |
|---|---|---|
| `saucedemo` | Login (positive + negative), add-to-cart, checkout, assert order confirmation | https://www.saucedemo.com/ |

## Run

```bash
python -m app.main demo --name saucedemo

# Or via chat:
python -m app.main chat "run demo saucedemo"
```

## Output

```
app/outputs/<run_id>/
├── execution_report.md
├── execution_report.json
└── executions/
    ├── 001_SauceDemo_-_Successful_product_purchase/
    │   ├── trace.zip
    │   ├── *.webm        (video)
    │   └── step01_ok.png ... step17_ok.png
    ├── 002_SauceDemo_-_Locked_user_shows_error_message/
    └── 003_SauceDemo_-_Add_and_remove_item_keeps_cart_at_zero/
```

If any test fails, the bug_analyzer will draft a Bug and (with Jira
credentials configured) `jira_bug_creator` will file it and attach
the trace + screenshots.

## Adding your own demo

```yaml
# app/demos/my_app.yaml
- title: "My app — login smoke"
  feature: "Auth"
  base_url: "https://my.app/"
  automation_candidate: true
  executable_steps:
    - action: navigate
      url: "https://my.app/"
    - action: fill
      locator: "#email"
      value: "{{random_email}}"
    - action: click
      locator: "role=button[name=/sign in/i]"
      assertion:
        matcher: has_url
        expected: "/dashboard"
```

Then:
```bash
python -m app.main demo --name my_app
```

"""
Executor subpackage — runs ExecutableStep[] through a real browser/API.

  playwright_driver  — async browser lifecycle, context, page management
  action_handlers    — one async function per ActionType
  locator_resolver   — resolve "data-test=foo" / "role=button" / etc.
  assertion_engine   — implement every AssertionSpec.matcher
"""
from app.executor.playwright_driver import PlaywrightDriver
from app.executor.action_handlers import run_step
from app.executor.locator_resolver import resolve_locator
from app.executor.assertion_engine import run_assertion

__all__ = [
    "PlaywrightDriver",
    "run_step",
    "resolve_locator",
    "run_assertion",
]

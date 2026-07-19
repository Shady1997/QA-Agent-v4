"""
Action handlers — one async function per ExecutableStep.action.

Each handler:
  - Receives the driver + step (already templated/substituted by caller).
  - Performs its side effect.
  - Optionally runs an inline `assertion`.
  - Returns a StepResult dict (status, error, evidence_paths).

Errors are CAUGHT and returned as failed/error StepResult — the executor
loop, not the handler, decides whether to stop.
"""
from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timezone
from typing import Any, Dict

import httpx
from playwright.async_api import TimeoutError as PWTimeoutError

from app.executor.locator_resolver import resolve_locator
from app.executor.assertion_engine import run_assertion
from app.executor.playwright_driver import PlaywrightDriver
from app.utils.logger import log_info, log_warning


# =========================================================
# Public entry point
# =========================================================

async def run_step(
    driver: PlaywrightDriver,
    step: Dict[str, Any],
    step_index: int,
) -> Dict[str, Any]:
    """
    Run one step. `step` is a dict matching ExecutableStep schema.

    Returns StepResult-shaped dict.
    """
    action = (step.get("action") or "").lower()
    description = step.get("description", "")
    locator_str = step.get("locator")
    started_at = datetime.now(timezone.utc).isoformat()
    started_ms = time.perf_counter() * 1000
    evidence_paths: list[str] = []

    handler = _HANDLERS.get(action)
    if not handler:
        return _result(
            step_index, action, description, locator_str,
            status="error",
            duration_ms=0,
            error_message=f"unknown action: {action!r}",
            error_type="UnknownAction",
            evidence_paths=[],
            started_at=started_at,
        )

    try:
        await handler(driver, step)

        # Inline assertion (if any)
        inline_assert = step.get("assertion")
        if inline_assert:
            passed, msg = await run_assertion(
                driver.page,
                matcher=inline_assert.get("matcher", ""),
                expected=inline_assert.get("expected"),
                locator=inline_assert.get("locator") or locator_str,
                timeout_ms=int(inline_assert.get("timeout_ms", 5000)),
            )
            if not passed:
                # Capture screenshot at failure
                shot = await driver.screenshot(f"step{step_index:02d}_fail")
                if shot:
                    evidence_paths.append(shot)
                return _result(
                    step_index, action, description, locator_str,
                    status="failed",
                    duration_ms=int(time.perf_counter() * 1000 - started_ms),
                    error_message=f"assertion failed: {msg}",
                    error_type="AssertionError",
                    evidence_paths=evidence_paths,
                    started_at=started_at,
                )

        # Optional evidence on success
        if step.get("capture_evidence", True) and driver.page is not None and action != "screenshot":
            shot = await driver.screenshot(f"step{step_index:02d}_ok")
            if shot:
                evidence_paths.append(shot)

        return _result(
            step_index, action, description, locator_str,
            status="passed",
            duration_ms=int(time.perf_counter() * 1000 - started_ms),
            evidence_paths=evidence_paths,
            started_at=started_at,
        )

    except PWTimeoutError as exc:
        shot = await driver.screenshot(f"step{step_index:02d}_timeout")
        if shot:
            evidence_paths.append(shot)
        return _result(
            step_index, action, description, locator_str,
            status="failed",
            duration_ms=int(time.perf_counter() * 1000 - started_ms),
            error_message=str(exc).splitlines()[0],
            error_type="TimeoutError",
            evidence_paths=evidence_paths,
            started_at=started_at,
        )
    except Exception as exc:
        shot = await driver.screenshot(f"step{step_index:02d}_error")
        if shot:
            evidence_paths.append(shot)
        return _result(
            step_index, action, description, locator_str,
            status="error",
            duration_ms=int(time.perf_counter() * 1000 - started_ms),
            error_message=str(exc).splitlines()[0] if str(exc) else type(exc).__name__,
            error_type=type(exc).__name__,
            evidence_paths=evidence_paths,
            started_at=started_at,
        )


# =========================================================
# Individual handlers
# =========================================================

async def _act_navigate(drv: PlaywrightDriver, step: Dict[str, Any]) -> None:
    url = step.get("url") or step.get("value")
    if not url:
        raise ValueError("navigate requires `url`")
    timeout = int(step.get("timeout_ms", 30000))
    await drv.page.goto(url, wait_until="domcontentloaded", timeout=timeout)


async def _act_fill(drv: PlaywrightDriver, step: Dict[str, Any]) -> None:
    locator_str = step.get("locator")
    if not locator_str:
        raise ValueError("fill requires `locator`")
    value = step.get("value", "")
    timeout = int(step.get("timeout_ms", 10000))
    loc = resolve_locator(drv.page, locator_str)
    await loc.first.wait_for(state="visible", timeout=timeout)
    await loc.first.fill(str(value))


async def _act_click(drv: PlaywrightDriver, step: Dict[str, Any]) -> None:
    locator_str = step.get("locator")
    if not locator_str:
        raise ValueError("click requires `locator`")
    timeout = int(step.get("timeout_ms", 10000))
    loc = resolve_locator(drv.page, locator_str)
    await loc.first.wait_for(state="visible", timeout=timeout)
    await loc.first.click(timeout=timeout)


async def _act_press(drv: PlaywrightDriver, step: Dict[str, Any]) -> None:
    locator_str = step.get("locator")
    key = str(step.get("value", "Enter"))
    if locator_str:
        await resolve_locator(drv.page, locator_str).first.press(key)
    else:
        await drv.page.keyboard.press(key)


async def _act_select(drv: PlaywrightDriver, step: Dict[str, Any]) -> None:
    locator_str = step.get("locator")
    if not locator_str:
        raise ValueError("select requires `locator`")
    value = step.get("value")
    loc = resolve_locator(drv.page, locator_str)
    if isinstance(value, list):
        await loc.first.select_option(value)
    else:
        await loc.first.select_option(str(value))


async def _act_check(drv: PlaywrightDriver, step: Dict[str, Any]) -> None:
    locator_str = step.get("locator")
    if not locator_str:
        raise ValueError("check requires `locator`")
    await resolve_locator(drv.page, locator_str).first.check()


async def _act_uncheck(drv: PlaywrightDriver, step: Dict[str, Any]) -> None:
    locator_str = step.get("locator")
    if not locator_str:
        raise ValueError("uncheck requires `locator`")
    await resolve_locator(drv.page, locator_str).first.uncheck()


async def _act_hover(drv: PlaywrightDriver, step: Dict[str, Any]) -> None:
    locator_str = step.get("locator")
    if not locator_str:
        raise ValueError("hover requires `locator`")
    await resolve_locator(drv.page, locator_str).first.hover()


async def _act_wait_for(drv: PlaywrightDriver, step: Dict[str, Any]) -> None:
    """wait_for an element by visible/hidden/attached."""
    locator_str = step.get("locator")
    state = step.get("value") or "visible"
    timeout = int(step.get("timeout_ms", 15000))
    if locator_str:
        await resolve_locator(drv.page, locator_str).first.wait_for(
            state=state, timeout=timeout
        )
    else:
        # Wait for a load state instead
        await drv.page.wait_for_load_state(state, timeout=timeout)


async def _act_wait(drv: PlaywrightDriver, step: Dict[str, Any]) -> None:
    """Pure sleep, in milliseconds (last resort)."""
    ms = int(step.get("value", step.get("timeout_ms", 1000)))
    await asyncio.sleep(ms / 1000)


async def _act_screenshot(drv: PlaywrightDriver, step: Dict[str, Any]) -> None:
    label = step.get("value") or step.get("description") or "manual"
    label = str(label).replace(" ", "_")[:40]
    await drv.screenshot(label)


async def _act_assert(drv: PlaywrightDriver, step: Dict[str, Any]) -> None:
    """
    Standalone assertion step. Looks for either `assertion` block OR
    flat `matcher`/`expected`/`locator` fields on the step itself.
    """
    spec = step.get("assertion") or {
        "matcher": step.get("matcher"),
        "expected": step.get("expected"),
        "locator": step.get("locator"),
        "timeout_ms": int(step.get("timeout_ms", 5000)),
    }
    passed, msg = await run_assertion(
        drv.page,
        matcher=spec.get("matcher", ""),
        expected=spec.get("expected"),
        locator=spec.get("locator"),
        timeout_ms=int(spec.get("timeout_ms", 5000)),
    )
    if not passed:
        raise AssertionError(msg)


async def _act_api_request(drv: PlaywrightDriver, step: Dict[str, Any]) -> None:
    """Make an HTTP call. Optionally assert status/jsonpath."""
    method = (step.get("method") or "GET").upper()
    url = step.get("url") or step.get("value")
    if not url:
        raise ValueError("api_request requires `url`")
    headers = step.get("headers") or {}
    body = step.get("body") or step.get("value")
    timeout = int(step.get("timeout_ms", 15000)) / 1000

    async with httpx.AsyncClient(timeout=timeout) as client:
        kwargs = {"headers": headers}
        if body is not None:
            if isinstance(body, (dict, list)):
                kwargs["json"] = body
            else:
                kwargs["content"] = body
        response = await client.request(method, url, **kwargs)

    # Stash response on the step so any inline assertion / next steps can use it
    step["_response_status"] = response.status_code
    step["_response_text"] = response.text

    # Built-in status assertion if specified
    expected_status = step.get("expect_status")
    if expected_status is not None and response.status_code != int(expected_status):
        raise AssertionError(
            f"API {method} {url} → {response.status_code}, expected {expected_status}"
        )


async def _act_set_viewport(drv: PlaywrightDriver, step: Dict[str, Any]) -> None:
    value = step.get("value", {})
    if isinstance(value, dict):
        await drv.page.set_viewport_size({
            "width":  int(value.get("width", 1280)),
            "height": int(value.get("height", 800)),
        })


_HANDLERS = {
    "navigate":      _act_navigate,
    "fill":          _act_fill,
    "click":         _act_click,
    "press":         _act_press,
    "select":        _act_select,
    "check":         _act_check,
    "uncheck":       _act_uncheck,
    "hover":         _act_hover,
    "wait_for":      _act_wait_for,
    "wait":          _act_wait,
    "screenshot":    _act_screenshot,
    "assert":        _act_assert,
    "api_request":   _act_api_request,
    "set_viewport":  _act_set_viewport,
}


# =========================================================
# Result builder
# =========================================================

def _result(
    step_index: int, action: str, description: str, locator: str | None,
    status: str, duration_ms: int = 0,
    error_message: str = "", error_type: str = "",
    evidence_paths: list[str] | None = None,
    started_at: str = "",
) -> Dict[str, Any]:
    return {
        "step_index":     step_index,
        "action":         action,
        "description":    description,
        "locator":        locator,
        "status":         status,
        "duration_ms":    duration_ms,
        "error_message":  error_message,
        "error_type":     error_type,
        "evidence_paths": evidence_paths or [],
        "started_at":     started_at,
        "ended_at":       datetime.now(timezone.utc).isoformat(),
    }

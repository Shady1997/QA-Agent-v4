"""
Assertion engine — map AssertionSpec.matcher → real Playwright check.

Returns (passed: bool, message: str). Never raises — assertion failures
are *expected* outcomes and must be representable as data.
"""
from __future__ import annotations

import re
from typing import Any, Optional

from playwright.async_api import Page, expect

from app.executor.locator_resolver import resolve_locator


async def run_assertion(
    page: Page,
    matcher: str,
    expected: Any = None,
    locator: Optional[str] = None,
    timeout_ms: int = 5000,
) -> tuple[bool, str]:
    """
    Execute one assertion.

    Returns (passed, message_for_logs).
    """
    matcher = (matcher or "").strip().lower()
    timeout = max(100, int(timeout_ms))

    try:
        # ---- visibility / presence ----

        if matcher == "is_visible":
            loc = _require_locator(page, locator)
            await expect(loc).to_be_visible(timeout=timeout)
            return True, f"visible: {locator}"

        if matcher == "not_visible" or matcher == "is_hidden":
            loc = _require_locator(page, locator)
            await expect(loc).to_be_hidden(timeout=timeout)
            return True, f"hidden: {locator}"

        if matcher == "exists":
            loc = _require_locator(page, locator)
            await expect(loc).to_have_count(_gte(1), timeout=timeout) if False else None
            count = await loc.count()
            if count >= 1:
                return True, f"exists: {locator} (count={count})"
            return False, f"does not exist: {locator}"

        # ---- text ----

        if matcher == "has_text":
            loc = _require_locator(page, locator)
            await expect(loc).to_have_text(expected, timeout=timeout)
            return True, f"text equals: {expected!r}"

        if matcher == "contains_text":
            loc = _require_locator(page, locator)
            await expect(loc).to_contain_text(str(expected), timeout=timeout)
            return True, f"contains: {expected!r}"

        # ---- value (inputs) ----

        if matcher == "has_value":
            loc = _require_locator(page, locator)
            await expect(loc).to_have_value(str(expected), timeout=timeout)
            return True, f"value: {expected!r}"

        # ---- counts ----

        if matcher == "has_count":
            loc = _require_locator(page, locator)
            await expect(loc).to_have_count(int(expected), timeout=timeout)
            return True, f"count={expected}"

        # ---- URL ----

        if matcher == "has_url":
            await expect(page).to_have_url(_maybe_regex(expected), timeout=timeout)
            return True, f"url matches: {expected!r}"

        if matcher == "url_contains":
            # Manual check to give a clean message
            current = page.url
            if str(expected) in current:
                return True, f"url contains {expected!r} (url={current})"
            return False, f"url {current!r} does not contain {expected!r}"

        # ---- title ----

        if matcher == "has_title":
            await expect(page).to_have_title(_maybe_regex(expected), timeout=timeout)
            return True, f"title matches: {expected!r}"

        # ---- attribute ----

        if matcher == "has_attribute":
            loc = _require_locator(page, locator)
            attr_name = ""
            attr_val = expected
            if isinstance(expected, dict) and "name" in expected:
                attr_name = expected["name"]
                attr_val = expected.get("value")
            elif isinstance(expected, str) and "=" in expected:
                attr_name, attr_val = expected.split("=", 1)
            if not attr_name:
                return False, "has_attribute requires {name, value} or 'name=value'"
            if attr_val is None:
                await expect(loc).to_have_attribute(attr_name, re.compile(r".*"), timeout=timeout)
            else:
                await expect(loc).to_have_attribute(attr_name, _maybe_regex(attr_val), timeout=timeout)
            return True, f"attr {attr_name}={attr_val!r}"

        # ---- enabled / disabled / checked ----

        if matcher == "is_enabled":
            loc = _require_locator(page, locator)
            await expect(loc).to_be_enabled(timeout=timeout)
            return True, f"enabled: {locator}"

        if matcher == "is_disabled":
            loc = _require_locator(page, locator)
            await expect(loc).to_be_disabled(timeout=timeout)
            return True, f"disabled: {locator}"

        if matcher == "is_checked":
            loc = _require_locator(page, locator)
            await expect(loc).to_be_checked(timeout=timeout)
            return True, f"checked: {locator}"

        return False, f"unknown matcher: {matcher!r}"

    except AssertionError as exc:
        # Playwright's expect() raises AssertionError on failure
        return False, str(exc).splitlines()[0] if str(exc) else "assertion failed"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


# =========================================================
# Helpers
# =========================================================

def _require_locator(page: Page, locator_str: Optional[str]):
    """Resolve locator or raise a clear error."""
    if not locator_str:
        raise ValueError("assertion requires a locator")
    loc = resolve_locator(page, locator_str)
    if loc is None:
        raise ValueError(f"could not resolve locator: {locator_str!r}")
    return loc


def _maybe_regex(value):
    """Convert /pattern/flags → compiled regex; else passthrough."""
    if not isinstance(value, str):
        return value
    match = re.match(r"^/(.+)/([gimsux]*)$", value)
    if not match:
        return value
    pattern, flags = match.group(1), match.group(2)
    py_flags = 0
    if "i" in flags:
        py_flags |= re.IGNORECASE
    if "s" in flags:
        py_flags |= re.DOTALL
    return re.compile(pattern, py_flags)


def _gte(_):
    return None

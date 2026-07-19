"""
Locator resolver — turn a string into a Playwright Locator.

Supported syntaxes (in priority order — matches the LLM prompt rules):

    "[data-test=login-button]"     → CSS attr selector (kept as-is)
    "data-test=login-button"       → → "[data-test=login-button]"
    "role=button[name=/login/i]"   → page.get_by_role("button", name=...)
    "role=button"                  → page.get_by_role("button")
    "label=Username"               → page.get_by_label("Username")
    "text=Sign in"                 → page.get_by_text("Sign in")
    "placeholder=Email"            → page.get_by_placeholder("Email")
    "alt=Logo"                     → page.get_by_alt_text("Logo")
    "title=Close"                  → page.get_by_title("Close")
    "testid=email"                 → page.get_by_test_id("email")
    "xpath=//button[.='Login']"    → CSS xpath
    "#login"                       → CSS id
    ".btn-primary"                 → CSS class
    "button.primary"               → CSS as-is

Anything else is treated as a raw CSS/Playwright selector.
"""
from __future__ import annotations

import re
from typing import Optional

from playwright.async_api import Locator, Page


_ROLE_RE = re.compile(r"^role=([a-zA-Z]+)(?:\[name=(.+)\])?$")
_REGEX_RE = re.compile(r"^/(.+)/([gimsux]*)$")


def _maybe_regex(value: str):
    """Convert /foo/i syntax → compiled regex; else return string."""
    match = _REGEX_RE.match(value)
    if not match:
        return value
    pattern, flags = match.group(1), match.group(2)
    py_flags = 0
    if "i" in flags:
        py_flags |= re.IGNORECASE
    if "s" in flags:
        py_flags |= re.DOTALL
    return re.compile(pattern, py_flags)


def resolve_locator(page: Page, locator: str) -> Optional[Locator]:
    """
    Resolve a locator string against `page`.

    Returns a Playwright Locator. The caller is expected to await
    `.click()` / `.fill()` / `.wait_for()` etc. on it.

    Returns None only when `locator` is empty/None.
    """
    if not locator:
        return None
    loc = locator.strip()

    # data-test=... bare form → wrap in CSS attr brackets
    if loc.startswith("data-test=") and not loc.startswith("[data-test"):
        value = loc.split("=", 1)[1]
        return page.locator(f"[data-test={value!r}]".replace("'", '"'))

    # role=X[name=...]
    role_match = _ROLE_RE.match(loc)
    if role_match:
        role = role_match.group(1)
        name_part = role_match.group(2)
        if name_part is None:
            return page.get_by_role(role)
        return page.get_by_role(role, name=_maybe_regex(name_part))

    # role= without bracket form
    if loc.startswith("role="):
        return page.get_by_role(loc.split("=", 1)[1])

    # label=, text=, placeholder=, alt=, title=, testid=, xpath=
    if loc.startswith("label="):
        return page.get_by_label(_maybe_regex(loc.split("=", 1)[1]))
    if loc.startswith("text="):
        return page.get_by_text(_maybe_regex(loc.split("=", 1)[1]))
    if loc.startswith("placeholder="):
        return page.get_by_placeholder(_maybe_regex(loc.split("=", 1)[1]))
    if loc.startswith("alt="):
        return page.get_by_alt_text(_maybe_regex(loc.split("=", 1)[1]))
    if loc.startswith("title="):
        return page.get_by_title(_maybe_regex(loc.split("=", 1)[1]))
    if loc.startswith("testid="):
        return page.get_by_test_id(loc.split("=", 1)[1])
    if loc.startswith("xpath="):
        return page.locator(loc)  # playwright handles xpath= prefix natively

    # Plain CSS (#id, .class, [attr=val], tag, descendants, etc.)
    return page.locator(loc)

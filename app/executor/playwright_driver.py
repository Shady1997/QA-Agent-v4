"""
Async Playwright driver — owns the browser lifecycle for one test execution.

Responsibilities:
  - Launch chromium with sensible defaults (headless toggle via env)
  - Create a fresh BrowserContext per test (cookies/storage isolation)
  - Record video + trace per test
  - Expose the active Page to action handlers
  - Clean up everything in `aclose()` even on exceptions

Usage:
    async with PlaywrightDriver(evidence_dir="outputs/run/exec/tc01") as drv:
        await drv.page.goto("https://example.com")
        ...
    # On exit: trace.zip, video.webm, last_screenshot.png in evidence_dir
"""
from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Optional

from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    async_playwright,
)

from app.utils.logger import log_info, log_warning


DEFAULT_VIEWPORT = {"width": 1280, "height": 800}


class PlaywrightDriver:
    """One driver instance == one test execution == one BrowserContext."""

    def __init__(
        self,
        evidence_dir: str,
        headless: Optional[bool] = None,
        browser_name: str = "chromium",
        viewport: Optional[dict] = None,
        record_video: bool = True,
        record_trace: bool = True,
        slow_mo_ms: int = 0,
    ):
        self.evidence_dir = Path(evidence_dir)
        self.evidence_dir.mkdir(parents=True, exist_ok=True)

        # Defaults to headless unless QA_HEADLESS=0
        env_headless = os.getenv("QA_HEADLESS", "1") not in {"0", "false", "no"}
        self.headless = headless if headless is not None else env_headless
        self.browser_name = browser_name
        self.viewport = viewport or DEFAULT_VIEWPORT
        self.record_video = record_video
        self.record_trace = record_trace
        self.slow_mo_ms = slow_mo_ms

        self._pw = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None

    # -------- context manager --------

    async def __aenter__(self) -> "PlaywrightDriver":
        await self.astart()
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.aclose()

    # -------- lifecycle --------

    async def astart(self) -> None:
        self._pw = await async_playwright().start()

        browser_type = getattr(self._pw, self.browser_name, None)
        if browser_type is None:
            log_warning(f"Unknown browser '{self.browser_name}', falling back to chromium")
            browser_type = self._pw.chromium

        self.browser = await browser_type.launch(
            headless=self.headless,
            slow_mo=self.slow_mo_ms,
        )

        ctx_kwargs = {"viewport": self.viewport}
        if self.record_video:
            ctx_kwargs["record_video_dir"] = str(self.evidence_dir)
            ctx_kwargs["record_video_size"] = self.viewport

        self.context = await self.browser.new_context(**ctx_kwargs)

        if self.record_trace:
            await self.context.tracing.start(
                screenshots=True,
                snapshots=True,
                sources=False,
            )

        self.page = await self.context.new_page()

        # Disable animations (cuts flake; matches our visual-regression skill)
        await self.page.add_init_script(
            "(() => { const s=document.createElement('style'); "
            "s.textContent='*,*::before,*::after{animation:none!important;"
            "transition:none!important;}'; document.documentElement.appendChild(s); })();"
        )

        log_info(
            f"Browser ready ({self.browser_name}, headless={self.headless}) "
            f"→ evidence_dir={self.evidence_dir}"
        )

    async def aclose(self) -> None:
        # Stop tracing first so we get a valid trace.zip
        if self.context and self.record_trace:
            try:
                trace_path = self.evidence_dir / "trace.zip"
                await self.context.tracing.stop(path=str(trace_path))
            except Exception as exc:
                log_warning(f"Trace stop failed: {exc}")

        if self.context:
            try:
                await self.context.close()
            except Exception as exc:
                log_warning(f"Context close failed: {exc}")

        if self.browser:
            try:
                await self.browser.close()
            except Exception as exc:
                log_warning(f"Browser close failed: {exc}")

        if self._pw:
            try:
                await self._pw.stop()
            except Exception:
                pass

    # -------- helpers --------

    async def screenshot(self, label: str = "step") -> str:
        if not self.page:
            return ""
        path = self.evidence_dir / f"{label}.png"
        try:
            await self.page.screenshot(path=str(path), full_page=True)
            return str(path)
        except Exception as exc:
            log_warning(f"Screenshot '{label}' failed: {exc}")
            return ""

    @property
    def trace_path(self) -> str:
        return str(self.evidence_dir / "trace.zip")

    @property
    def video_path(self) -> str:
        # Playwright assigns a random filename; resolve after close
        try:
            videos = list(self.evidence_dir.glob("*.webm"))
            return str(videos[0]) if videos else ""
        except Exception:
            return ""

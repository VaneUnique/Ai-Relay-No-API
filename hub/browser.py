"""One Chrome, one tab per provider.

Two modes:
  * launch  - a dedicated persistent profile (`hubprofile/`), fully automated
  * attach  - drive the user's real Chrome over CDP (`--attach`), which carries
              the trust signals a brand-new profile lacks
"""

from __future__ import annotations

import asyncio
from typing import Any

from .config import Settings

CHROME_HINT = (
    "Close every Chrome window, then relaunch it with:\n"
    '  & "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" '
    "--remote-debugging-port=9222\n"
    "then retry."
)


class BrowserError(RuntimeError):
    pass


class BrowserHub:
    """Owns the browser lifetime and hands out a stable tab per provider."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._pw: Any = None
        self._ctx: Any = None
        self._browser: Any = None
        self._attached = False
        self._pages: dict[str, Any] = {}
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        if self._ctx is not None:
            return
        async with self._lock:
            if self._ctx is not None:
                return
            from playwright.async_api import async_playwright

            self._pw = await async_playwright().start()
            try:
                if self.settings.attach:
                    await self._attach(self.settings.attach)
                else:
                    self._ctx = await self._launch()
                    self._ctx.on("close", self._forget)
                # Playwright exposes navigator.webdriver. Google's AI endpoints can
                # fail a session that looks scripted, so mask it before any page JS.
                await self._ctx.add_init_script(
                    "Object.defineProperty(navigator, 'webdriver', { get: () => undefined });"
                )
            except BaseException:
                # A failed attach must not leave a half-started driver behind.
                self._ctx = None
                await self._stop_driver()
                raise

    async def _attach(self, endpoint: str) -> None:
        try:
            self._browser = await self._pw.chromium.connect_over_cdp(endpoint)
        except Exception as exc:  # noqa: BLE001 - surfaced verbatim
            raise BrowserError(
                f"Could not attach to Chrome at {endpoint}.\n{CHROME_HINT}\n"
                f"Underlying error: {exc}"
            ) from exc
        self._attached = True
        contexts = self._browser.contexts
        self._ctx = contexts[0] if contexts else await self._browser.new_context()
        self._ctx.on("close", self._forget)

    async def _launch(self) -> Any:
        options = dict(
            user_data_dir=str(self.settings.profile_dir),
            # Background mode: keep a real window (Gemini's Neon mode refuses
            # headless sessions) but start it minimized and never raise it.
            headless=self.settings.headless,
            viewport={"width": 1280, "height": 900},
            args=[
                "--disable-blink-features=AutomationControlled",
                "--hide-crash-restore-bubble",
                "--no-first-run",
            ]
            + (
                ["--start-minimized"]
                if getattr(self.settings, "background_mode", False)
                and not self.settings.headless
                else []
            ),
            ignore_default_args=["--enable-automation"],
        )
        try:
            return await self._pw.chromium.launch_persistent_context(
                channel="chrome", **options
            )
        except Exception as exc:  # noqa: BLE001 - surfaced verbatim to the user
            raise BrowserError(
                "Could not launch Chrome with the hub profile.\n"
                "  Is Google Chrome installed? Try `python -m hub doctor`.\n"
                f"  Underlying error: {exc}"
            ) from exc

    def _forget(self, *_args) -> None:
        self._ctx = None
        self._pages.clear()

    async def page_for(self, slug: str) -> Any:
        await self.start()
        async with self._lock:
            page = self._pages.get(slug)
            if page is None or page.is_closed():
                page = await self._ctx.new_page()
                self._pages[slug] = page
            return page

    async def open_tabs(self) -> dict[str, Any]:
        pages = {}
        for slug, cfg in self.settings.selectors.items():
            page = await self.page_for(slug)
            await page.bring_to_front()
            if page.url in ("", "about:blank"):
                await page.goto(cfg["url"], wait_until="domcontentloaded")
            pages[slug] = page
        return pages

    async def close(self) -> None:
        if self._attached:
            # Never close the user's browser; only the tabs we opened.
            for page in list(self._pages.values()):
                try:
                    if not page.is_closed():
                        await page.close()
                except Exception:  # noqa: BLE001
                    pass
            self._pages.clear()
            self._ctx = None
            self._browser = None
            self._attached = False
            await self._stop_driver()
            return
        if self._ctx is not None:
            try:
                await self._ctx.close()
            finally:
                self._ctx = None
                self._pages.clear()
        await self._stop_driver()

    async def _stop_driver(self) -> None:
        if self._pw is not None:
            try:
                await self._pw.stop()
            finally:
                self._pw = None

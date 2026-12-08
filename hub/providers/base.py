"""The part every site needs: compose, submit, wait for the answer to settle."""

from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from dataclasses import dataclass
from typing import Callable

from ..browser import BrowserHub
from ..config import Settings

log = logging.getLogger("hub.provider")


async def _notify(progress, text: str) -> None:
    """Progress callbacks may be sync or async; failures never abort a turn."""
    if progress is None:
        return
    try:
        result = progress(text)
        if asyncio.iscoroutine(result):
            await result
    except Exception:  # noqa: BLE001
        log.exception("progress callback failed")


class ProviderError(RuntimeError):
    """A provider could not complete a turn. `kind` drives the UI message."""

    def __init__(self, provider: str, kind: str, message: str):
        super().__init__(f"{provider}: {kind}: {message}")
        self.provider = provider
        self.kind = kind  # login | limit | selector | timeout | focus | model
        self.message = message


@dataclass
class Reply:
    provider: str
    text: str
    seconds: float


class BaseProvider:
    slug = ""
    label = ""

    def __init__(self, hub: BrowserHub, settings: Settings):
        self.hub = hub
        self.settings = settings
        self.cfg = settings.selectors[self.slug]
        self._lock = asyncio.Lock()  # one turn in flight per tab, always

    # -- selector plumbing ------------------------------------------------
    def _sel(self, key: str) -> list[str]:
        value = self.cfg[key]
        return [value] if isinstance(value, str) else list(value)

    async def _page(self):
        page = await self.hub.page_for(self.slug)
        if page.url in ("", "about:blank"):
            await page.goto(self.cfg["url"], wait_until="domcontentloaded")
            await asyncio.sleep(1.5)
        return page

    async def _first(self, page, key: str, timeout: int = 20_000):
        """First selector in the fallback list that becomes visible."""
        selectors = self._sel(key)
        budget = max(1_500, timeout // len(selectors))
        for selector in selectors:
            try:
                locator = page.locator(selector).first
                await locator.wait_for(state="visible", timeout=budget)
                return locator
            except Exception:  # noqa: BLE001 - fall through to next candidate
                continue
        raise ProviderError(
            self.slug,
            "selector",
            f"none of these matched {key}: {selectors}",
        )

    async def _count(self, page) -> int:
        selector = json.dumps(self.cfg["answer_count"])
        return await page.evaluate(
            f"() => document.querySelectorAll({selector}).length"
        )

    async def _last_text(self, page) -> str:
        """Text of the newest answer, preferring its inner body if configured.

        `answer_body` matters when the turn container adds chrome around the
        reply (ChatGPT prepends a "ChatGPT said:" header, for example).
        """
        return await page.evaluate(
            """([countSelector, bodySelector]) => {
                const nodes = document.querySelectorAll(countSelector);
                const node = nodes[nodes.length - 1];
                if (!node) return '';
                if (bodySelector) {
                    // Wait for the body element itself. Falling back to the turn
                    // container here captures its header ("ChatGPT") while the
                    // answer is still streaming.
                    const body = node.querySelector(bodySelector);
                    return body ? (body.innerText || '').trim() : '';
                }
                return (node.innerText || '').trim();
            }""",
            [self.cfg["answer_count"], self.cfg.get("answer_body") or ""],
        )

    # -- hook for site-specific tidying -----------------------------------
    def clean(self, text: str) -> str:
        return text.strip()

    # -- diagnostics ------------------------------------------------------
    async def _diagnose(self, page, fallback: str) -> ProviderError:
        for selector in self._sel("logged_out"):
            try:
                if await page.locator(selector).first.is_visible():
                    return ProviderError(
                        self.slug,
                        "login",
                        "you are signed out — run `python -m hub login`",
                    )
            except Exception:  # noqa: BLE001
                continue
        try:
            body = (await page.evaluate("() => document.body.innerText"))[-4000:]
        except Exception:  # noqa: BLE001
            body = ""
        for phrase in self.cfg.get("limits", []):
            if phrase.lower() in body.lower():
                return ProviderError(
                    self.slug, "limit", f"the site says: {phrase!r}"
                )
        return ProviderError(self.slug, "timeout", fallback)

    # -- the actual moves -------------------------------------------------
    def _profile_hint(self) -> str | None:
        """Identifies the Chrome instance this app launched, by the profile
        directory name in its command line. Attach mode drives the user's own
        browser, where no such marker exists."""
        if self.settings.attach:
            return None
        return self.settings.profile_dir.name

    def _site_hint(self) -> str:
        """Which tab the keystrokes are meant for; the focus guard checks it."""
        return "gemini" if self.slug == "gemini" else self.slug

    async def new_chat(self) -> None:
        page = await self._page()
        background = getattr(self.settings, "background_mode", False)
        for selector in self._sel("new_chat"):
            try:
                button = page.locator(selector).first
                if await button.is_visible(timeout=1_500):
                    if background:
                        # DOM click: a CDP mouse-down would activate (raise)
                        # the minimized background window.
                        await button.evaluate("el => el.click()")
                    else:
                        await button.click(timeout=5_000)
                    await asyncio.sleep(0.8)
                    return
            except Exception:  # noqa: BLE001
                continue
        await page.goto(self.cfg["url"], wait_until="domcontentloaded")
        await asyncio.sleep(1.2)

    async def health(self) -> dict:
        page = await self._page()
        info = {"provider": self.slug, "label": self.label, "url": page.url}
        try:
            await self._first(page, "composer")
            info["composer"] = "ok"
        except ProviderError:
            info["composer"] = "missing"
        info["signed_in"] = True
        for selector in self._sel("logged_out"):
            if await self._visible(page, selector):
                info["signed_in"] = False
                break
        info["turns_seen"] = await self._count(page)
        return info

    async def _visible(self, page, selector: str) -> bool:
        try:
            return await page.locator(selector).first.is_visible(timeout=500)
        except Exception:  # noqa: BLE001
            return False

    async def _composer_text(self, page) -> str:
        """Current text in the input box; '' if the box is gone (post-send)."""
        try:
            box = await self._first(page, "composer", timeout=4_000)
            return (await box.inner_text()).strip()
        except ProviderError:
            return ""

    async def _type_humanly(self, page, text: str, typing: dict) -> None:
        """Type with real key events, in chunks, with uneven pauses.

        `keyboard.insert_text` delivers the whole prompt as one synthetic input
        event with no keystrokes at all. Google's consumer endpoints treat that
        as a script signal and answer with a canned error within seconds, while
        the same account typing the same text by hand answers normally.
        """
        low = float(typing.get("min_ms", 9))
        high = float(typing.get("max_ms", 26))
        chunk = max(1, int(typing.get("chunk", 32)))
        lines = text.split("\n")
        for index, line in enumerate(lines):
            if index:
                await page.keyboard.press("Shift+Enter")  # newline, not send
            for start in range(0, len(line), chunk):
                await page.keyboard.type(
                    line[start : start + chunk],
                    delay=random.uniform(low, high),
                )
                await asyncio.sleep(random.uniform(0.01, 0.06))

    async def _compose(self, page, text: str) -> None:
        typing = self.cfg.get("typing") or {}
        if getattr(self.settings, "background_mode", False):
            # No clicks anywhere: a CDP mouse-down activates the browser
            # window (restores/foregrounds it), which is exactly what
            # background mode must never do. Keyboard events don't.
            await self._compose_cdp(page, text, typing)
            return
        if typing.get("method") == "os":
            await self._compose_os(page, text, typing)
            return
        box = await self._first(page, "composer")
        await box.click()
        await page.keyboard.press("Control+A")
        await page.keyboard.press("Delete")
        if typing:
            await self._type_humanly(page, text, typing)
        else:
            await page.keyboard.insert_text(text)  # paste-like, one input event
        await asyncio.sleep(0.4)
        if typing and typing.get("enter_to_send"):
            await page.keyboard.press("Enter")
        else:
            for selector in self._sel("send"):
                try:
                    button = page.locator(selector).first
                    if await button.is_visible(timeout=1_000) and await button.is_enabled():
                        await button.click(timeout=3_000)
                        break
                except Exception:  # noqa: BLE001
                    continue
            else:
                await page.keyboard.press("Enter")

        # A click can miss while the site is still hydrating. If the text is
        # still sitting in the box, the message was never submitted.
        for _ in range(4):
            await asyncio.sleep(0.7)
            if not await self._composer_text(page):
                return
        await page.keyboard.press("Enter")

    async def _compose_cdp(self, page, text: str, typing: dict) -> None:
        """Compose with CDP key events only — no OS focus, no clicks.

        Verified live against Gemini focused, minimized and headless:
        JS-focus the composer (no synthetic mousedown), then type in human
        chunks via CDP. The Chrome window can stay hidden behind a game.
        """
        box = await self._first(page, "composer")
        await box.evaluate(
            "el => { el.scrollIntoView({block: 'center'}); el.focus(); }"
        )
        focused = await box.evaluate(
            "el => el === document.activeElement || el.contains(document.activeElement)"
        )
        if not focused:
            await asyncio.sleep(0.3)
            await box.evaluate("el => el.focus()")
            focused = await box.evaluate(
                "el => el === document.activeElement || el.contains(document.activeElement)"
            )
        if not focused:
            raise ProviderError(
                self.slug, "focus", "the composer would not take focus (background mode)"
            )
        await page.keyboard.press("Control+A")
        await page.keyboard.press("Delete")
        await self._type_humanly(page, text, typing)
        await asyncio.sleep(0.4)
        await page.keyboard.press("Enter")
        for _ in range(4):
            await asyncio.sleep(0.7)
            if not await self._composer_text(page):
                return
        await page.keyboard.press("Enter")

    async def _focus_browser(self, wininput) -> str:
        last: Exception | None = None
        hint = self._profile_hint()
        site = self._site_hint()
        for _ in range(6):
            try:
                title = await asyncio.to_thread(
                    wininput.focus_browser_window, hint, site
                )
                if await asyncio.to_thread(
                    wininput.foreground_is_browser, hint, site
                ):
                    return title
                last = wininput.NotFocused(
                    f"foreground is {wininput.foreground_title()!r}"
                )
            except wininput.NotFocused as exc:
                last = exc
            await asyncio.sleep(0.8)
        raise ProviderError(self.slug, "focus", str(last))

    async def _compose_os(self, page, text: str, typing: dict) -> None:
        """Compose with OS-level keystrokes instead of CDP ones.

        CDP keystrokes are `isTrusted` but arrive with a null
        `sourceCapabilities`, which page scripts can test. `SendInput` looks
        like the real keyboard, at the cost of needing the window focused.
        """
        try:
            from .. import wininput
        except (ImportError, OSError) as exc:  # not Windows
            raise ProviderError(
                self.slug, "selector", f"OS-level typing is unavailable: {exc}"
            ) from None
        await page.bring_to_front()
        title = await self._focus_browser(wininput)
        log.info("%s: typing in %r", self.slug, title)
        box = await self._first(page, "composer")
        # Focus with JS, not a click: a CDP-dispatched mousedown is another
        # synthetic input event (null sourceCapabilities) that page scripts can
        # flag. focus() emits no input event at all.
        await box.evaluate(
            "el => { el.scrollIntoView({block: 'center'}); el.focus(); }"
        )
        focused = await box.evaluate(
            "el => el === document.activeElement || el.contains(document.activeElement)"
        )
        if not focused:
            # Never fall back to a CDP click here: a synthetic mousedown is
            # exactly what makes Gemini answer with its canned refusal.
            await asyncio.sleep(0.3)
            await box.evaluate("el => el.focus()")
            focused = await box.evaluate(
                "el => el === document.activeElement || el.contains(document.activeElement)"
            )
        if not focused:
            raise ProviderError(
                self.slug, "focus", "the composer would not take focus"
            )
        low = float(typing.get("min_ms", 9))
        high = float(typing.get("max_ms", 26))
        hint = self._profile_hint()
        site = self._site_hint()
        # Clear any cancel left by an earlier shutdown in this process, then
        # type; the thread checks this flag between every character.
        wininput.begin_typing()
        for attempt in range(1, 4):
            try:
                await asyncio.to_thread(wininput.select_all_and_clear, hint, site)
                await asyncio.to_thread(wininput.type_text, text, low, high, hint, site)
                await asyncio.sleep(0.4)
                await asyncio.to_thread(wininput.press_enter, hint, site)
                break
            except wininput.NotFocused as exc:
                # Another window stole focus mid-type. Refocus and start over;
                # the composer is cleared at the top of every attempt.
                if attempt == 3:
                    raise ProviderError(
                        self.slug,
                        "focus",
                        f"could not hold the browser window for typing — {exc}",
                    ) from None
                log.warning("%s: focus lost mid-type (%s); retrying", self.slug, exc)
                await asyncio.sleep(0.8)
                await page.bring_to_front()
                await self._focus_browser(wininput)
        for _ in range(4):
            await asyncio.sleep(0.7)
            if not await self._composer_text(page):
                return
        try:
            await asyncio.to_thread(wininput.press_enter, hint, site)
        except wininput.NotFocused as exc:
            raise ProviderError(
                self.slug,
                "focus",
                f"the prompt was typed but could not be submitted — {exc}",
            ) from None

    async def ask(
        self, text: str, progress: Callable[[str], object] | None = None
    ) -> Reply:
        """One user-visible turn, with a retry when the site itself errors.

        `progress` receives the newest partial text while the answer streams.
        """
        async with self._lock:
            attempts = 1 + max(0, int(self.cfg.get("retries", 0)))
            for attempt in range(1, attempts + 1):
                try:
                    return await self._ask_once(text, progress)
                except ProviderError as exc:
                    if exc.kind not in ("model", "focus") or attempt >= attempts:
                        raise
                    log.warning(
                        "%s returned a site error (%s); retrying in the same chat",
                        self.slug,
                        exc.message,
                    )
                    await asyncio.sleep(2.0)
            raise AssertionError("unreachable")

    async def _ask_once(
        self, text: str, progress: Callable[[str], object] | None = None
    ) -> Reply:
        page = await self._page()
        before = await self._count(page)
        await self._compose(page, text)
        started = time.monotonic()
        body = self.clean(await self._await_reply(page, before, progress))
        # A site-side failure can arrive as a normal-looking reply bubble.
        # Never let that masquerade as a draft.
        lowered = body.lower()
        for phrase in self.cfg.get("errors", []):
            if phrase.lower() in lowered:
                hint = self.cfg.get("error_hint")
                detail = f"the site returned an error instead of an answer: {body[:160]!r}"
                if hint:
                    detail += f" — {hint}"
                raise ProviderError(self.slug, "model", detail)
        return Reply(self.slug, body, time.monotonic() - started)

    async def _generating(self, page) -> bool:
        """True while the site shows its own stop button (i.e. still streaming)."""
        for selector in self._sel("stop"):
            try:
                if await page.locator(selector).first.is_visible(timeout=200):
                    return True
            except Exception:  # noqa: BLE001
                continue
        return False

    async def _await_reply(
        self, page, before: int, progress: Callable[[str], object] | None = None
    ) -> str:
        started = time.monotonic()
        hard_deadline = started + self.settings.reply_timeout
        start_deadline = started + self.settings.reply_start_timeout

        # Gemini does not create the answer element until its first tokens
        # arrive; a reasoning model can take minutes to get there. So the
        # "still working" signal (its stop button) extends the deadline.
        while await self._count(page) <= before:
            now = time.monotonic()
            if now > hard_deadline:
                raise await self._diagnose(
                    page, f"no answer after {now - started:.0f}s"
                )
            if now > start_deadline:
                if await self._generating(page):
                    start_deadline = now + 30.0
                else:
                    raise await self._diagnose(
                        page, "no answer appeared — the send may have failed"
                    )
            await asyncio.sleep(0.5)

        last = ""
        stable = 0
        while stable < self.settings.settle_polls:
            await asyncio.sleep(self.settings.settle_interval)
            current = await self._last_text(page)
            if not current:
                # Skeleton bubble exists but nothing has been written yet.
                stable = 0
                last = ""
            elif current == last:
                stable += 1
                if stable and await self._generating(page):
                    # Text paused mid-answer; the site still says it is working.
                    stable = 0
            else:
                stable = 0
                last = current
            await _notify(progress, current)
            if time.monotonic() > hard_deadline:
                raise await self._diagnose(
                    page,
                    f"answer still growing after {time.monotonic() - started:.0f}s",
                )
        if not last:
            raise await self._diagnose(page, "the answer bubble stayed empty")
        return last

    async def reset(self) -> None:
        await self.new_chat()

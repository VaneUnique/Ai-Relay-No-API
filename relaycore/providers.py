"""Browser-backed model adapters for the desktop app.

Reuses the proven `hub/` automation (Playwright + the persistent Chrome
profile). Adds what the app needs: per-stage Gemini modes, progress callbacks
and a focus warning before OS-level typing.

Gemini mode switching deliberately avoids synthetic mouse events. A CDP click
on this account is enough to make Gemini answer with a canned refusal, so the
picker is opened and driven with real OS keystrokes instead — unless
background mode is on, where CDP key events alone (verified live, focused
and minimized) drive the picker in a window that is never raised. Fully
headless Chrome is *not* used: Gemini's Neon mode refuses headless sessions.
"""

from __future__ import annotations

import asyncio
import re
from typing import Awaitable, Callable

from hub.browser import BrowserHub
from hub.config import load_settings
from hub.providers import build_all
from hub.providers.base import ProviderError

from .models import LABELS, Sender
from .orchestrator import RelayError

Progress = Callable[[str], Awaitable[None] | None]
Emit = Callable[[str, dict], None]

PICKER = "button[aria-label^='Open mode picker']"
PICKER_PREFIX = re.compile(r"^Open mode picker,\s*(currently\s*)?", re.IGNORECASE)
MENU_ITEMS = (
    "[role='menuitemradio'], button[role='menuitemradio']"
)
MODES = {
    Sender.HYDROGEN: "hydrogen",
    Sender.NEON: "neon",
}
# Internal key names -> CDP keyboard key names (background mode).
CDP_KEYS = {
    "home": "Home",
    "down": "ArrowDown",
    "up": "ArrowUp",
    "enter": "Enter",
    "esc": "Escape",
}


def _wininput():
    from hub import wininput

    return wininput


class BrowserProviders:
    """One Chrome window, one tab per site, modes switched per stage."""

    def __init__(self, store, emit: Emit):
        self.store = store
        self.emit = emit
        self._hub: BrowserHub | None = None
        self._providers: dict = {}
        self._start_lock = asyncio.Lock()
        self._last_discovered: list[dict] = []
        self._hint: str | None = None
        self._started_background = False

    # -- lifecycle --------------------------------------------------------
    @property
    def started(self) -> bool:
        return self._hub is not None

    def _background(self) -> bool:
        """Background mode: hidden headless Chrome, CDP keys only, no focus
        theft. Read live so toggling the setting applies cleanly (start()
        restarts the hub when the mode flips)."""
        try:
            return bool(self.store.settings().get("background_mode"))
        except Exception:  # noqa: BLE001 - a broken store must not kill a run
            return False

    async def start(self) -> None:
        wanted_background = self._background()
        if self._hub is not None and wanted_background != self._started_background:
            # The running Chrome was launched the other way (visible vs
            # headless) and the typing strategy must match how it started.
            await self.stop()
        if self._hub is not None:
            return
        async with self._start_lock:
            if self._hub is not None:
                return
            self.emit("provider_status", {"status": "starting"})
            settings = load_settings(background_mode=wanted_background)
            hub = BrowserHub(settings)
            try:
                await hub.start()
            except Exception as exc:  # noqa: BLE001
                self.emit("provider_status", {"status": "error", "error": str(exc)})
                raise RelayError(f"could not start Chrome: {exc}") from exc
            self._hub = hub
            self._started_background = wanted_background
            self._providers = build_all(hub, settings)
            self._hint = None if settings.attach else settings.profile_dir.name
            if wanted_background and not settings.attach:
                # Create both tabs *before* minimizing: creating a tab later
                # activates its target, which restores/foregrounds a minimized
                # window (verified live). Pre-created, later CDP driving —
                # picker, compose, replies — never raises the window again.
                for slug in list(self._providers):
                    try:
                        await hub.page_for(slug)
                    except Exception:  # noqa: BLE001 - ask() retries later
                        pass
                try:
                    minimized = await asyncio.to_thread(
                        _wininput().minimize_profile_windows, self._hint
                    )
                    if minimized:
                        self.emit(
                            "provider_status",
                            {"status": "background", "minimized": minimized},
                        )
                except Exception:  # noqa: BLE001 - CDP works either way
                    pass
            self.emit("provider_status", {"status": "ready"})

    async def stop(self) -> None:
        # Real keystrokes run on a worker thread that asyncio cannot cancel:
        # signal it before Chrome disappears, so no key reaches a new window.
        self.cancel_typing()
        if self._hub is not None:
            await self._hub.close()
            self._hub = None
            self._providers = {}

    def cancel_typing(self) -> None:
        try:
            _wininput().cancel_typing()
        except Exception:  # noqa: BLE001 - non-Windows or import problem
            pass

    async def health(self) -> list[dict]:
        await self.start()
        rows = []
        for slug, provider in self._providers.items():
            try:
                rows.append(await provider.health())
            except Exception as exc:  # noqa: BLE001
                rows.append({"provider": slug, "error": str(exc)})
        return rows

    async def open_sites(self) -> dict:
        await self.start()
        pages = await self._hub.open_tabs()
        return {slug: page.url for slug, page in pages.items()}

    # -- stages -----------------------------------------------------------
    async def ask(
        self,
        sender: Sender,
        stage,
        prompt: str,
        on_progress: Progress,
    ):
        if sender is not Sender.GPT:
            # Missing mode mapping is a configuration error: fail before
            # launching Chrome or warning about the keyboard.
            self._require_mapping(sender)
        await self.start()
        try:
            if sender is Sender.GPT:
                reply = await self._providers["chatgpt"].ask(prompt, on_progress)
                return reply.text, reply.seconds

            # Foreground mode: Gemini needs the real keyboard both for the
            # mode picker and for the prompt, so warn first — the user's
            # window is about to lose focus. Background mode drives
            # everything over CDP in a hidden headless Chrome and warns
            # about nothing, because nothing takes focus.
            if not self._background():
                label = LABELS[sender]
                self.emit(
                    "focus_required",
                    {
                        "sender": sender.value,
                        "label": label,
                        "message": (
                            f"{label} is about to type in Chrome. "
                            "Leave the Chrome window alone until this stage finishes."
                        ),
                    },
                )
            if self._background():
                # Keep the window down even if something raised it since the
                # hub started; CDP driving does not need it visible. (Fully
                # headless would also work for Hydrogen/GPT, but Neon refuses
                # headless sessions, so the minimized real window stays.)
                try:
                    await asyncio.to_thread(
                        _wininput().minimize_profile_windows, self._hint
                    )
                except Exception:  # noqa: BLE001 - CDP works either way
                    pass
            await self._ensure_mode(sender)
            reply = await self._providers["gemini"].ask(prompt, on_progress)
            return reply.text, reply.seconds
        except ProviderError as exc:
            raise RelayError(str(exc)) from exc

    async def new_conversation(self) -> None:
        await self.start()
        if "gemini" in self._providers:
            await self._providers["gemini"].new_chat()
        if "chatgpt" in self._providers:
            await self._providers["chatgpt"].new_chat()

    # -- focus plumbing ---------------------------------------------------
    async def _focus_chrome(self, page) -> object:
        wininput = _wininput()
        last: Exception | str | None = None
        for _ in range(8):
            try:
                await page.bring_to_front()
                await asyncio.to_thread(
                    wininput.focus_browser_window, self._hint, "gemini"
                )
                if await asyncio.to_thread(
                    wininput.foreground_is_browser, self._hint, "gemini"
                ):
                    return wininput
                title = await asyncio.to_thread(wininput.foreground_title)
                last = f"foreground is {title!r}"
            except wininput.NotFocused as exc:
                last = str(exc)
            await asyncio.sleep(0.6)
        raise RelayError(
            "could not bring Chrome to the foreground for keyboard input"
            + (f": {last}" if last else "")
        )

    async def _press(self, page, wininput, name: str) -> None:
        if self._background():
            # CDP key event: reaches the page regardless of which window has
            # OS focus, and never steals it.
            await page.keyboard.press(CDP_KEYS.get(name, name))
            return
        for attempt in range(3):
            try:
                await asyncio.to_thread(wininput.press_named, name, self._hint, "gemini")
                return
            except wininput.NotFocused as exc:
                if attempt == 2:
                    raise RelayError(
                        f"lost keyboard focus while driving Gemini: {exc}"
                    ) from exc
                await self._focus_chrome(page)
                await asyncio.sleep(0.15)

    # -- Gemini modes -----------------------------------------------------
    def _mapping(self) -> dict:
        return self.store.mode_mapping()

    def _same_mode(self, wanted: str, current: str | None) -> bool:
        """Picker shows a short name ("Neon"); menu options are descriptive
        ("Deeper analysis 4 Neon New"). Both directions count."""
        if not current:
            return False
        wanted_l = wanted.strip().lower()
        current_l = current.strip().lower()
        if not wanted_l or not current_l:
            return False
        return wanted_l in current_l or current_l in wanted_l

    def _require_mapping(self, sender: Sender) -> str:
        slot = MODES[sender]
        wanted = (self._mapping().get(slot) or "").strip()
        if not wanted:
            raise RelayError(
                f"no Gemini mode is mapped for {LABELS[sender]}. Open Settings → "
                "Gemini modes, discover the modes on your account and assign one."
            )
        return wanted

    async def _ensure_mode(self, sender: Sender) -> None:
        wanted = self._require_mapping(sender)
        page = await self._providers["gemini"]._page()
        current = await self._current_mode(page)
        if self._same_mode(wanted, current):
            return
        await self._select_mode(wanted)

    async def _select_mode(self, wanted: str) -> None:
        gemini = self._providers["gemini"]
        page = await gemini._page()
        wininput = None if self._background() else await self._focus_chrome(page)

        last_error: str | None = None
        for strategy in ("relative", "home"):
            try:
                await self._open_picker(page, wininput)
            except RelayError as exc:
                last_error = str(exc)
                await self._escape(page, wininput)
                await asyncio.sleep(0.3)
                continue
            try:
                options = await self._wait_modes(page)
                if not options:
                    last_error = "the Gemini picker opened but no mode items were found"
                    await self._escape(page, wininput)
                    continue
                match, index = self._match_mode(options, wanted)
                if match is None:
                    last_error = (
                        f"Gemini mode {wanted!r} is not in the picker; available: "
                        f"{[o['label'] for o in options]}"
                    )
                    break
                if strategy == "home":
                    key, steps = "down", index
                else:
                    checked = next(
                        (i for i, o in enumerate(options) if o.get("checked")), 0
                    )
                    if index >= checked:
                        key, steps = "down", index - checked
                    else:
                        key, steps = "up", checked - index

                if strategy == "home":
                    await self._press(page, wininput, "home")
                for _ in range(steps):
                    await asyncio.sleep(0.07)
                    await self._press(page, wininput, key)
                await asyncio.sleep(0.1)
                await self._press(page, wininput, "enter")
            except RelayError as exc:
                last_error = str(exc)
                await self._escape(page, wininput)
                continue
            except Exception as exc:  # noqa: BLE001 - menu markup surprises
                last_error = f"{type(exc).__name__}: {exc}"
                await self._escape(page, wininput)
                continue

            await asyncio.sleep(0.4)
            current = await self._wait_mode(page, wanted)
            if self._same_mode(wanted, current):
                self.emit("mode_changed", {"mode": current, "label": wanted})
                return
            last_error = f"picker still shows {current!r} instead of {wanted!r}"

        raise RelayError(
            last_error or f"could not switch Gemini to {wanted!r}"
        )

    def _match_mode(self, options: list[dict], wanted: str) -> tuple[dict | None, int]:
        for index, option in enumerate(options):
            if option["label"].strip() == wanted.strip():
                return option, index
        needle = wanted.strip().lower()
        for index, option in enumerate(options):
            label = option["label"].strip().lower()
            if needle in label or label in needle:
                return option, index
        return None, -1

    async def _wait_modes(self, page, timeout: float = 3.0) -> list[dict]:
        """The menu animates in; reading once catches an empty list."""
        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            options = await self._read_modes(page)
            if options:
                return options
            if asyncio.get_running_loop().time() > deadline:
                return []
            await asyncio.sleep(0.2)

    async def _wait_mode(
        self, page, wanted: str, timeout: float = 3.5
    ) -> str | None:
        """The picker label lags the menu click; read until it updates."""
        deadline = asyncio.get_running_loop().time() + timeout
        current = None
        while True:
            current = await self._current_mode(page)
            if self._same_mode(wanted, current):
                return current
            if asyncio.get_running_loop().time() > deadline:
                return current
            await asyncio.sleep(0.25)

    async def _menu_open(self, page) -> bool:
        # Prefer the container, but fall back to the items themselves so a
        # renamed custom element does not cause Enter to toggle the menu shut.
        for selector in ("gem-menu", MENU_ITEMS):
            try:
                if await page.locator(selector).first.is_visible(timeout=300):
                    return True
            except Exception:  # noqa: BLE001
                continue
        return False

    async def _open_picker(self, page, wininput) -> None:
        picker = page.locator(PICKER).first
        try:
            visible = await picker.is_visible(timeout=5_000)
        except Exception:  # noqa: BLE001
            visible = False
        if not visible:
            raise RelayError(
                "the Gemini mode picker is not visible — open Gemini and make "
                "sure the account is signed in"
            )
        if await self._menu_open(page):
            return
        try:
            await picker.evaluate(
                "el => { el.scrollIntoView({block: 'center'}); el.focus(); }"
            )
        except Exception as exc:  # noqa: BLE001
            raise RelayError(f"could not focus the Gemini mode picker: {exc}") from exc
        focused = await picker.evaluate(
            "el => el === document.activeElement || el.contains(document.activeElement)"
        )
        if not focused:
            raise RelayError("the Gemini mode picker would not take focus")
        await asyncio.sleep(0.15)
        await self._press(page, wininput, "enter")
        for _ in range(10):
            await asyncio.sleep(0.2)
            if await self._menu_open(page):
                return
        raise RelayError("the Gemini mode menu did not open")

    async def _escape(self, page, wininput) -> None:
        try:
            if self._background():
                await page.keyboard.press(CDP_KEYS["esc"])
            else:
                await asyncio.to_thread(
                    wininput.press_named, "esc", self._hint, "gemini"
                )
        except Exception:  # noqa: BLE001 - best effort
            pass

    async def _current_mode(self, page) -> str | None:
        for _ in range(8):
            try:
                label = await page.locator(PICKER).first.get_attribute("aria-label")
                if label:
                    cleaned = PICKER_PREFIX.sub("", label).strip()
                    return cleaned or None
            except Exception:  # noqa: BLE001
                pass
            await asyncio.sleep(0.3)
        return None

    async def _read_modes(self, page) -> list[dict]:
        rows = await page.evaluate(
            """(selector) => {
              const out = [];
              for (const n of document.querySelectorAll(selector)) {
                if (n.getAttribute('role') !== 'menuitemradio') continue;
                const rect = n.getBoundingClientRect();
                // Closed submenus keep their items in the DOM at zero size.
                if (rect.width < 2 || rect.height < 2) continue;
                const label = (n.getAttribute('aria-label') || n.innerText || '')
                  .replace(/\\s+/g, ' ')
                  .trim();
                if (!label) continue;
                out.push({
                  label,
                  checked:
                    n.getAttribute('aria-checked') === 'true' ||
                    n.getAttribute('aria-selected') === 'true',
                });
              }
              return out;
            }""",
            MENU_ITEMS,
        )
        self._last_discovered = rows
        return rows

    async def discover_modes(self) -> list[dict]:
        await self.start()
        gemini = self._providers["gemini"]
        page = await gemini._page()
        wininput = None if self._background() else await self._focus_chrome(page)
        current = (await self._current_mode(page) or "").strip()
        await self._open_picker(page, wininput)
        try:
            options = await self._wait_modes(page)
        finally:
            await self._escape(page, wininput)
        if not options:
            raise RelayError(
                "the Gemini picker opened but no modes were readable; the page "
                "markup may have changed"
            )
        for option in options:
            option["selected"] = (
                bool(current) and current.lower() in option["label"].lower()
            ) or option.get("checked", False)
        return options

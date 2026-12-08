"""Gemini web UI adapter. Gemini renders custom elements, so a little tidying."""

from __future__ import annotations

import re

from .base import BaseProvider

_LEADING = re.compile(r"^(Gemini said|You said)\s*", re.IGNORECASE)
_MODE_PREFIX = re.compile(r"^Open mode picker,\s*(currently\s*)?", re.IGNORECASE)


class Gemini(BaseProvider):
    slug = "gemini"
    label = "Google / Gemini"

    def clean(self, text: str) -> str:
        text = _LEADING.sub("", text.strip())
        # Model chooser chips and "Show code"/thinking chrome land above the body.
        lines = [
            line
            for line in text.splitlines()
            if line.strip().lower() not in ("show drafts", "show code")
        ]
        return "\n".join(lines).strip()

    async def health(self) -> dict:
        info = await super().health()
        info["mode"] = None
        try:
            page = await self._page()
            picker = page.locator("button[aria-label^='Open mode picker']").first
            if await picker.is_visible(timeout=2_000):
                label = await picker.get_attribute("aria-label") or ""
                info["mode"] = _MODE_PREFIX.sub("", label).strip() or None
        except Exception:  # noqa: BLE001 - purely informational
            pass
        return info

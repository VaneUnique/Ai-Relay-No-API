"""Provider registry. Add a site by adding a module here plus a selectors entry."""

from __future__ import annotations

from ..browser import BrowserHub
from ..config import Settings
from .base import BaseProvider, ProviderError, Reply
from .chatgpt import ChatGPT
from .gemini import Gemini

PROVIDERS: dict[str, type[BaseProvider]] = {
    ChatGPT.slug: ChatGPT,
    Gemini.slug: Gemini,
}


def build_all(hub: BrowserHub, settings: Settings) -> dict[str, BaseProvider]:
    return {slug: cls(hub, settings) for slug, cls in PROVIDERS.items()}


__all__ = [
    "BaseProvider",
    "ProviderError",
    "Reply",
    "PROVIDERS",
    "build_all",
]

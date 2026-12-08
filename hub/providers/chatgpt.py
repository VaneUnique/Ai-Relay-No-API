"""ChatGPT web UI adapter."""

from __future__ import annotations

import re

from .base import BaseProvider

# The turn container prefixes the reply with a speaker label.
_HEADER = re.compile(r"^ChatGPT said:\s*", re.IGNORECASE)
_FOOTER = re.compile(
    r"\s*ChatGPT can make mistakes\.?(\s*Check important info\.?)?\s*$", re.IGNORECASE
)


class ChatGPT(BaseProvider):
    slug = "chatgpt"
    label = "OpenAI / ChatGPT"

    def clean(self, text: str) -> str:
        text = _HEADER.sub("", text.strip())
        text = _FOOTER.sub("", text)
        return text.strip()

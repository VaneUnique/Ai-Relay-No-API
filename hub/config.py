"""Paths, defaults and selector loading for the hub."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    # Inside a PyInstaller build, __file__ lives in the temporary _MEIPASS
    # folder. The Chrome profile must survive app updates, so keep it in the
    # user's data folder instead.
    ROOT = Path(
        os.environ.get("AI_RELAY_HOME")
        or (Path(os.environ.get("APPDATA") or Path.home()) / "AI Relay")
    )
else:
    ROOT = HUB_DIR.parent
SELECTORS_FILE = HUB_DIR / "selectors.json"


@dataclass
class Settings:
    host: str = "127.0.0.1"
    port: int = 8765
    # When set, drive the user's real Chrome over CDP instead of launching one.
    attach: str | None = None
    # The Chrome profile is where "no API" lives: sign in once, cookies persist.
    profile_dir: Path = ROOT / "hubprofile"
    transcript_dir: Path = ROOT / "transcripts"
    headless: bool = False
    # True: run Chrome as a minimized window (never raised, never focused)
    # driven purely over CDP — no focus theft, so relays can run while the
    # user games or works elsewhere. (Not headless: Gemini's Neon mode
    # refuses headless sessions but answers CDP input in a real window.)
    background_mode: bool = False
    # A reply counts as finished when its text stops changing for N polls.
    settle_polls: int = 4
    settle_interval: float = 0.8
    # Gemini's Pro mode can think for well over a minute before any text shows.
    reply_start_timeout: float = 240.0
    reply_timeout: float = 600.0
    first_provider: str = "chatgpt"
    rounds: int = 1
    approve_each: bool = False
    # True: keep the conversation that is already open (default).
    # False: click New chat at the start of every run.
    reuse_chat: bool = True
    selectors: dict = field(default_factory=dict)


def load_selectors(path: Path | None = None) -> dict:
    path = path or SELECTORS_FILE
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def marker_path(settings: "Settings") -> Path:
    """Written by `login` once both tabs are actually authenticated."""
    return settings.profile_dir / "signed-in.json"


def load_settings(**overrides) -> Settings:
    settings = Settings()
    for key, value in overrides.items():
        if value is not None and hasattr(settings, key):
            setattr(settings, key, value)
    if settings.attach and settings.attach.isdigit():
        settings.attach = f"http://127.0.0.1:{settings.attach}"
    settings.profile_dir.mkdir(parents=True, exist_ok=True)
    settings.transcript_dir.mkdir(parents=True, exist_ok=True)
    settings.selectors = load_selectors()
    return settings

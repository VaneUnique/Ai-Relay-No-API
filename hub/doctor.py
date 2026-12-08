"""Preflight: packages, Chrome, profile, selectors, optionally the live pages."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

from .config import Settings, load_settings, marker_path

OK = "[ ok ]"
WARN = "[warn]"
FAIL = "[fail]"

REQUIRED_KEYS = (
    "url",
    "composer",
    "send",
    "answer",
    "answer_count",
    "new_chat",
    "logged_out",
)


def find_chrome() -> str | None:
    candidates = [
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
        / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
        / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", ""))
        / "Google/Chrome/Application/chrome.exe",
    ]
    for path in candidates:
        if str(path) and path.exists():
            return str(path)
    return None


def run_doctor(settings: Settings | None = None, live: bool = False) -> int:
    settings = settings or load_settings()
    failures = 0

    def report(mark: str, text: str, detail: str = "") -> None:
        nonlocal failures
        if mark == FAIL:
            failures += 1
        print(f"{mark} {text}" + (f"\n       {detail}" if detail else ""))

    print("relay hub doctor\n")

    if sys.version_info >= (3, 10):
        report(OK, f"python {sys.version.split()[0]}")
    else:
        report(FAIL, "python too old", "need 3.10 or newer")

    for module, hint in (
        ("playwright", "pip install playwright"),
        ("fastapi", "pip install fastapi"),
        ("uvicorn", "pip install uvicorn"),
    ):
        if importlib.util.find_spec(module):
            report(OK, f"{module} installed")
        else:
            report(FAIL, f"{module} missing", hint)

    chrome = find_chrome()
    if chrome:
        report(OK, "chrome found", chrome)
    else:
        report(
            FAIL,
            "chrome not found",
            "install Google Chrome, or set channel='chrome' to your own",
        )

    try:
        selectors = settings.selectors
    except Exception as exc:  # noqa: BLE001
        report(FAIL, "selectors.json unreadable", str(exc))
        selectors = {}
    for slug, cfg in selectors.items():
        missing = [key for key in REQUIRED_KEYS if key not in cfg]
        if missing:
            report(FAIL, f"selectors[{slug}] missing keys", ", ".join(missing))
        else:
            report(OK, f"selectors[{slug}] complete")

    cookies = settings.profile_dir / "Default" / "Network" / "Cookies"
    marker = marker_path(settings)
    if marker.exists():
        try:
            marked = json.loads(marker.read_text(encoding="utf-8"))
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(marked["at"]))
            report(OK, f"profile signed in (verified {when})", str(settings.profile_dir))
        except (OSError, ValueError, KeyError):
            report(WARN, "sign-in marker unreadable", "rerun: python -m hub login")
    elif cookies.exists():
        report(
            WARN,
            "profile exists but sign-in was never verified",
            "run: python -m hub login",
        )
    else:
        report(
            WARN,
            "hub profile not created yet",
            "run: python -m hub login",
        )

    if live:
        print("\nlive probe (opens a visible Chrome window)…")
        asyncio.run(_live(settings, report))

    print()
    if failures:
        print(f"{failures} problem(s) to fix.")
    else:
        print("plumbing looks fine.")
    return 1 if failures else 0


async def _live(settings: Settings, report) -> None:
    from .browser import BrowserHub
    from .providers import build_all

    hub = BrowserHub(settings)
    try:
        await hub.start()
    except Exception as exc:  # noqa: BLE001
        report(FAIL, "browser did not start", str(exc))
        return
    try:
        for slug, provider in build_all(hub, settings).items():
            try:
                health = await provider.health()
            except Exception as exc:  # noqa: BLE001
                report(FAIL, f"{slug} probe", str(exc))
                continue
            mark = OK if health["signed_in"] and health["composer"] == "ok" else WARN
            mode = f" mode={health['mode']}" if health.get("mode") else ""
            report(
                mark,
                f"{slug} live: signed_in={health['signed_in']} "
                f"composer={health['composer']} turns={health['turns_seen']}{mode}",
                health["url"],
            )
            if health["composer"] != "ok":
                report(
                    FAIL,
                    f"{slug} composer selector is dead",
                    "update hub/selectors.json — the site changed its markup",
                )
    finally:
        await hub.close()

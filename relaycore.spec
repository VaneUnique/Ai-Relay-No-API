# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the AI Relay sidecar (onedir, no console window flash).

The Playwright driver, Node runtime and selectors are bundled so the packaged
Electron app has no Python or Node dependency on the target machine.
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH)

datas, binaries, hiddenimports = collect_all("playwright")

datas += [(str(ROOT / "hub" / "selectors.json"), "hub")]

hiddenimports += [
    "hub.providers.chatgpt",
    "hub.providers.gemini",
    "hub.wininput",
    "sqlite3",
]

a = Analysis(
    ["sidecar_entry.py"],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["fastapi", "uvicorn", "starlette", "httpx", "pytest"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="relaycore",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="relaycore",
)

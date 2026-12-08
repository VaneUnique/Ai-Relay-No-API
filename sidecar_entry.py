"""Entry point for the frozen relay sidecar (PyInstaller)."""

from __future__ import annotations

import sys

from relaycore.bridge import main

if __name__ == "__main__":
    sys.exit(main())

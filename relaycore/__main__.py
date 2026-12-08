"""`python -m relaycore` runs the sidecar; `python -m relaycore selftest` tests it."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "selftest":
        from .selftest import main as run_selftest

        return run_selftest()
    from .bridge import main as run_bridge

    return run_bridge(argv)


if __name__ == "__main__":
    sys.exit(main())

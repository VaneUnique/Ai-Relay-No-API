"""`python -m hub login|serve|doctor`."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import threading
import time
import webbrowser


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m hub",
        description="Two-model relay over your logged-in ChatGPT and Gemini tabs.",
    )
    sub = parser.add_subparsers(dest="cmd")

    serve = sub.add_parser("serve", help="start the hub UI (default)")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--no-open", action="store_true")
    serve.add_argument("--headless", action="store_true")
    serve.add_argument(
        "--new-chat",
        action="store_true",
        help="start every run in a fresh conversation (default: reuse the open one)",
    )
    serve.add_argument(
        "--attach",
        nargs="?",
        const="http://127.0.0.1:9222",
        default=None,
        help="drive your own Chrome over CDP (default port 9222) instead of launching one",
    )

    sub.add_parser("login", help="open both sites once so the profile keeps your session")

    doctor = sub.add_parser("doctor", help="check browser, packages, selectors")
    doctor.add_argument("--live", action="store_true", help="open the sites and probe them")

    sub.add_parser("selftest", help="browser-free checks of the relay logic")

    args = parser.parse_args(argv)
    cmd = args.cmd or "serve"

    from .config import load_settings

    if cmd == "serve":
        return _serve(args)
    if cmd == "login":
        return asyncio.run(_login(load_settings()))
    if cmd == "doctor":
        from .doctor import run_doctor

        return run_doctor(settings=load_settings(), live=args.live)
    if cmd == "selftest":
        from .selftest import main as run_selftest

        return run_selftest()
    parser.print_help()
    return 2


def _serve(args) -> int:
    import uvicorn

    from .config import load_settings
    from .server import create_app

    settings = load_settings(
        host=args.host,
        port=args.port,
        headless=getattr(args, "headless", False),
        attach=getattr(args, "attach", None),
        reuse_chat=not getattr(args, "new_chat", False),
    )
    app = create_app(settings)
    url = f"http://{settings.host}:{settings.port}/"
    if not getattr(args, "no_open", False):
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    print(f"hub listening on {url}")
    if settings.attach:
        print(f"browser: attached to your Chrome at {settings.attach}")
    else:
        print(f"browser profile: {settings.profile_dir}")
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")
    return 0


async def _login(settings) -> int:
    from .browser import BrowserHub
    from .config import marker_path
    from .providers import build_all

    hub = BrowserHub(settings)
    try:
        await hub.start()
        pages = await hub.open_tabs()
        print("\nTwo tabs are open in the hub Chrome window:")
        for slug, page in pages.items():
            print(f"  {slug:<8} {page.url}")
        print(
            "\nSign in to both, including 2FA if you use it. This is the only "
            "manual step:\nthe cookies are saved in\n"
            f"  {settings.profile_dir}\n"
        )
        await asyncio.to_thread(input, "Press Enter once both tabs show you signed in: ")
        print("\nChecking the tabs…")
        results = {}
        for slug, provider in build_all(hub, settings).items():
            health = await provider.health()
            results[slug] = health
            print(
                f"  {slug:<8} signed_in={health['signed_in']} "
                f"composer={health['composer']} url={health['url']}"
            )
        ready = results and all(
            h.get("signed_in") and h.get("composer") == "ok" for h in results.values()
        )
        if ready:
            marker_path(settings).write_text(
                json.dumps({"at": time.time(), "providers": list(results)}, indent=2),
                encoding="utf-8",
            )
            print("  sign-in verified and marked.")
        else:
            print(
                "  not fully signed in yet — finish the login in that window and "
                "rerun `python -m hub login`."
            )
    finally:
        await hub.close()
    print("\nProfile saved. Start the hub with:  python -m hub serve")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Line-delimited JSON bridge: Electron owns the window, this owns the work.

Protocol
  request  {"id": 7, "cmd": "run", ...}
  response {"id": 7, "ok": true, "data": {...}}
  event    {"event": "stage_progress", "data": {...}}

Requests are handled concurrently so `stop` works while a relay is running.
Nothing listens on a port: the sidecar only talks over stdin/stdout.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import threading
from pathlib import Path

from .models import LABELS, MODE_LABELS, RelayMode, sequence
from .orchestrator import Orchestrator, RelayError
from .providers import BrowserProviders
from .storage import Storage

log = logging.getLogger("relaycore.bridge")

_write_lock = threading.Lock()


def send(payload: dict) -> None:
    line = json.dumps(payload, ensure_ascii=False)
    with _write_lock:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()


def emit(event: str, data: dict) -> None:
    send({"event": event, "data": data})


def default_data_dir() -> Path:
    explicit = os.environ.get("AI_RELAY_DATA")
    if explicit:
        return Path(explicit)
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "AI Relay"


class Backend:
    def __init__(self, store: Storage, provider: BrowserProviders):
        self.store = store
        self.provider = provider
        self.orchestrator = Orchestrator(provider, store, emit)
        self.task: asyncio.Task | None = None

    def state(self) -> dict:
        return {
            "busy": self.task is not None and not self.task.done(),
            "settings": self.store.settings(),
            "mode_mapping": self.store.mode_mapping(),
            "modes": [
                {
                    "id": mode.value,
                    "label": MODE_LABELS[mode],
                    "stages": [
                        {
                            "sender": stage.sender.value,
                            "label": LABELS[stage.sender],
                            "role": stage.role,
                            "title": stage.title,
                        }
                        for stage in sequence(mode)
                    ],
                }
                for mode in RelayMode
            ],
        }

    async def run(self, payload: dict) -> dict:
        if self.task is not None and not self.task.done():
            raise RelayError("a relay is already running")
        prompt = (payload.get("prompt") or "").strip()
        if not prompt:
            raise RelayError("the prompt is empty")
        try:
            mode = RelayMode(payload.get("mode") or "advanced")
        except ValueError:
            raise RelayError(f"unknown relay mode: {payload.get('mode')!r}") from None

        conversation_id = payload.get("conversation_id")
        new_chat = bool(payload.get("new_chat"))

        async def runner() -> None:
            try:
                await self.orchestrator.run(
                    prompt, mode, conversation_id, new_chat=new_chat
                )
            except asyncio.CancelledError:
                emit(
                    "run_finished",
                    {"status": "stopped", "error": "stopped", "final_text": ""},
                )
                raise
            except Exception as exc:  # noqa: BLE001 - reported, never fatal
                log.exception("relay crashed")
                emit(
                    "run_finished",
                    {
                        "status": "error",
                        "error": str(exc) or type(exc).__name__,
                        "final_text": "",
                    },
                )

        self.task = asyncio.create_task(runner())
        return {"accepted": True}

    async def handle(self, request: dict) -> dict:
        cmd = request.get("cmd")
        if cmd in ("discover_modes", "open_sites", "set_mode") and self.task is not None and not self.task.done():
            raise RelayError("stop the relay before changing tabs or Gemini modes")
        if cmd == "ping":
            return {"pong": True}
        if cmd == "state":
            return self.state()
        if cmd == "run":
            return await self.run(request)
        if cmd == "stop":
            self.orchestrator.request_stop()
            return {"stopping": True}
        if cmd == "history":
            return {"conversations": self.store.list_conversations()}
        if cmd == "conversation":
            data = self.store.get_conversation(request.get("id") or "")
            if data is None:
                raise RelayError("unknown conversation")
            return data
        if cmd == "delete":
            removed = self.store.delete_conversation(request.get("id") or "")
            return {"removed": removed}
        if cmd == "settings":
            if "patch" in request:
                return {"settings": self.store.update_settings(request["patch"])}
            return {"settings": self.store.settings()}
        if cmd == "set_mode":
            slot = request.get("slot")
            if slot not in ("hydrogen", "neon"):
                raise RelayError(f"unknown Gemini mode slot: {slot!r}")
            label = request.get("label")
            if label is not None and not isinstance(label, str):
                raise RelayError("the Gemini mode label must be text")
            mapping = self.store.set_mode_mapping(
                slot, (label or "").strip() or None
            )
            emit("mode_mapping", mapping)
            return {"mode_mapping": mapping}
        if cmd == "discover_modes":
            return {"options": await self.provider.discover_modes()}
        if cmd == "open_sites":
            return {"pages": await self.provider.open_sites()}
        if cmd == "health":
            return {"providers": await self.provider.health()}
        if cmd == "shutdown":
            return {"shutting_down": True}
        raise RelayError(f"unknown command: {cmd!r}")

    async def stop_all(self) -> None:
        # App quit/restart: cancel the in-flight turn instead of waiting it out.
        # The orchestrator marks the message stopped; Chrome must be closed so
        # the profile is not left locked for the next launch.
        self.provider.cancel_typing()  # stop real keystrokes immediately
        if self.task is not None and not self.task.done():
            self.task.cancel()
            try:
                await asyncio.wait_for(self.task, timeout=5)
            except (asyncio.CancelledError, asyncio.TimeoutError):
                pass
        await self.provider.stop()


async def serve(store: Storage, provider: BrowserProviders) -> int:
    backend = Backend(store, provider)
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    def reader() -> None:
        try:
            for line in sys.stdin:
                loop.call_soon_threadsafe(queue.put_nowait, line)
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    threading.Thread(target=reader, daemon=True).start()
    emit("ready", {"version": "1.0"})
    send({"event": "state", "data": backend.state()})

    pending: set[asyncio.Task] = set()

    async def answer(request: dict) -> None:
        request_id = request.get("id")
        try:
            data = await backend.handle(request)
        except Exception as exc:  # noqa: BLE001
            log.warning("request %s failed: %s", request.get("cmd"), exc)
            send({"id": request_id, "ok": False, "error": str(exc)})
            return
        send({"id": request_id, "ok": True, "data": data})

    while True:
        line = await queue.get()
        if line is None:
            break
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError as exc:
            log.warning("bad request: %s", exc)
            send({"ok": False, "error": "invalid JSON"})
            continue
        if request.get("cmd") == "shutdown":
            await answer(request)
            break
        task = asyncio.create_task(answer(request))
        pending.add(task)
        task.add_done_callback(pending.discard)

    tasks = list(pending)
    for task in tasks:
        task.cancel()
    if tasks:
        # Let cancelled handlers unwind before the database closes, so no task
        # resumes into a closed SQLite connection on the way out.
        await asyncio.gather(*tasks, return_exceptions=True)
    await backend.stop_all()
    store.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    data_dir = default_data_dir()
    for i, arg in enumerate(argv):
        if arg == "--data-dir" and i + 1 < len(argv):
            data_dir = Path(argv[i + 1])
    # Electron reads line-delimited JSON. Force UTF-8 and flush every line so
    # non-ASCII prompts survive the pipe in a frozen build.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
    if "--selftest" in argv:
        # Lets a packaged build prove its own modules load before the app does.
        from .selftest import main as selftest_main

        return selftest_main()
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    store = Storage(data_dir / "relay.db")
    provider = BrowserProviders(store, emit)
    try:
        return asyncio.run(serve(store, provider))
    except KeyboardInterrupt:
        return 0

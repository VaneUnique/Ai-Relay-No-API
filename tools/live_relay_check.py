"""Drive the packaged relay engine through one live Full Debate run.

This is a developer harness, not part of the app: it speaks the sidecar's
line-delimited JSON protocol over stdin/stdout and asserts the run's shape.

Usage (from the repo root, with Chrome closed):

    python -X utf8 tools/live_relay_check.py [--exe PATH] [--mode MODE] [--background]

The engine is a packaged build by default (`--exe` overrides it), pointed at
the repository's signed-in `hubprofile` via AI_RELAY_HOME and given a
throwaway SQLite database, so a test never touches the installed app's data.
It types with real keystrokes: do not touch the keyboard or move focus while
it runs. With `--background` it instead patches background mode on (minimized
background Chrome, CDP keys only): nothing may take focus, no focus prompt may
fire, and the harness samples the foreground window throughout to prove it —
you may keep using the machine, as long as you don't focus Chrome yourself.
The first 20 seconds are a startup grace period (Chrome's launch momentarily
foregrounds its window before the pre-created tabs are minimized); after
that, zero tolerance — any Chrome foreground sample fails the run.
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EXE = ROOT / "dist-sidecar" / "relaycore" / "relaycore.exe"

PROMPT = (
    "A shop sells boxes of 12 pencils. It has 47 full boxes and 9 loose "
    "pencils. How many pencils are there in total? Show the arithmetic in "
    "one or two sentences."
)


class Engine:
    def __init__(self, exe: Path, data_dir: Path):
        self.exe = exe
        self.events: queue.Queue[dict] = queue.Queue()
        self.stderr: list[str] = []
        env = dict(os.environ)
        env["AI_RELAY_HOME"] = str(ROOT)
        env["PYTHONIOENCODING"] = "utf-8"
        self.proc = subprocess.Popen(
            [str(exe), "--data-dir", str(data_dir)],
            cwd=str(ROOT),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
        )
        self.seq = 0
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()

    def _read_stdout(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                self.events.put(json.loads(line))
            except json.JSONDecodeError:
                print(f"[non-json] {line}")

    def _read_stderr(self) -> None:
        assert self.proc.stderr is not None
        for line in self.proc.stderr:
            line = line.rstrip()
            if line:
                self.stderr.append(line)
                print(f"  [engine] {line}")

    def send(self, cmd: str, timeout: float = 60.0, **payload) -> dict:
        if not self.proc.stdin:
            raise RuntimeError("stdin is closed")
        self.seq += 1
        request = {"id": self.seq, "cmd": cmd, **payload}
        self.proc.stdin.write(json.dumps(request) + "\n")
        self.proc.stdin.flush()
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"{cmd} did not answer in {timeout}s")
            message = self.events.get(timeout=remaining)
            if message.get("id") == request["id"]:
                if not message.get("ok"):
                    raise RuntimeError(f"{cmd} failed: {message.get('error')}")
                return message.get("data") or {}
            # Out-of-band event while waiting: keep it for the event loop.
            self.events.put(message)

    def next_event(self, timeout: float) -> dict:
        return self.events.get(timeout=timeout)

    def shutdown(self) -> None:
        try:
            self.send("shutdown", timeout=15)
        except Exception:
            pass
        try:
            self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["taskkill", "/pid", str(self.proc.pid), "/T", "/F"],
                capture_output=True,
            )


def _foreground_title() -> str:
    import ctypes

    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", default=str(DEFAULT_EXE))
    parser.add_argument("--mode", default="full_debate")
    parser.add_argument("--prompt", default=PROMPT)
    parser.add_argument(
        "--background",
        action="store_true",
        help="run in minimized background mode; assert focus is never stolen",
    )
    args = parser.parse_args()

    exe = Path(args.exe)
    if not exe.exists():
        print(f"missing engine: {exe}")
        return 2

    data_dir = Path(tempfile.mkdtemp(prefix="relay-live-"))
    print(f"engine: {exe}")
    print(f"data:   {data_dir}")
    engine = Engine(exe, data_dir)
    failures: list[str] = []
    sampler_stop = threading.Event()
    chrome_focus_seen: list[tuple[float, str]] = []
    sampler: threading.Thread | None = None
    try:
        # -- wait for the engine's first state -----------------------------
        deadline = time.monotonic() + 90
        while True:
            event = engine.next_event(timeout=max(1, deadline - time.monotonic()))
            if event.get("event") == "state":
                modes = event["data"].get("modes", [])
                print(f"ready · {len(modes)} modes · "
                      f"mapping={event['data'].get('mode_mapping')}")
                break
            if event.get("event") == "ready":
                continue

        state = engine.send("state")
        mapping = state.get("mode_mapping") or {}
        if args.background:
            patched = engine.send(
                "settings", patch={"background_mode": True}
            ).get("settings") or {}
            if patched.get("background_mode") is not True:
                failures.append("background_mode patch did not stick")
            print("background mode: on (expecting zero focus theft)")

            def _sample() -> None:
                started_at = time.monotonic()
                while not sampler_stop.is_set():
                    title = _foreground_title()
                    if "Google Chrome" in title:
                        chrome_focus_seen.append(
                            (round(time.monotonic() - started_at), title)
                        )
                    sampler_stop.wait(0.5)

            sampler = threading.Thread(target=_sample, daemon=True)
            sampler.start()
        if not mapping.get("hydrogen") or not mapping.get("neon"):
            # A fresh test database starts unmapped. Read the real picker and
            # bind the two named modes exactly as Settings would.
            print("mapping empty — discovering Gemini modes…")
            options = engine.send("discover_modes", timeout=180).get("options") or []
            labels = [option.get("label") or "" for option in options]
            print(f"discovered: {labels}")
            picks = {}
            for slot, needle in (("hydrogen", "hydrogen"), ("neon", "neon")):
                match = next(
                    (label for label in labels if needle in label.lower()), None
                )
                if match:
                    engine.send("set_mode", slot=slot, label=match)
                    picks[slot] = match
            mapping = picks or mapping
            print(f"assigned: {mapping}")
        if not mapping.get("hydrogen") or not mapping.get("neon"):
            failures.append("Gemini mode mapping is incomplete")
            raise RuntimeError("cannot run without both Gemini mode slots")

        print(f"\n=== running {args.mode} ===\n")
        started = time.monotonic()
        engine.send("run", prompt=args.prompt, mode=args.mode)

        finished = None
        stages_done: list[str] = []
        stage_times: dict[str, float] = {}
        mode_changes: list[str] = []
        focus_events = 0
        while finished is None:
            event = engine.next_event(timeout=900)
            name = event.get("event")
            data = event.get("data") or {}
            if name == "stage_started":
                print(f"→ {data.get('label')}: {data.get('title')}")
            elif name == "stage_finished":
                stages_done.append(data.get("stage_id"))
                stage_times[data.get("stage_id")] = data.get("seconds")
                text = (data.get("text") or "").strip().replace("\n", " ")
                print(f"  ✓ {data.get('stage_id')} in {data.get('seconds')}s: "
                      f"{text[:160]}")
            elif name == "stage_failed":
                print(f"  ✗ {data.get('stage_id')}: {data.get('error')}")
            elif name == "mode_changed":
                mode_changes.append(data.get("mode"))
                print(f"  · Gemini mode → {data.get('mode')}")
            elif name == "focus_required":
                focus_events += 1
            elif name == "provider_status":
                print(f"  · chrome: {data.get('status')} {data.get('error') or ''}")
            elif name == "run_finished":
                finished = data
            # Remaining progress events are intentionally quiet.

        elapsed = time.monotonic() - started
        print(f"\nfinished: {finished.get('status')} in {elapsed:.0f}s")
        if args.background:
            sampler_stop.set()
            if sampler is not None:
                sampler.join(timeout=2)
            if focus_events:
                failures.append(
                    f"background run emitted {focus_events} focus prompt(s)"
                )
            if chrome_focus_seen:
                late = [s for s in chrome_focus_seen if s[0] >= 20]
                early = len(chrome_focus_seen) - len(late)
                if late:
                    first = "; ".join(f"{t}s {title}" for t, title in late[:8])
                    failures.append(
                        f"Chrome took the foreground during a background run "
                        f"({len(late)} late samples after {early} startup-grace "
                        f"samples; first late: {first})"
                    )
                else:
                    print(
                        f"foreground: {early} startup-grace sample(s) only, "
                        "none after 20s"
                    )
            else:
                print("foreground stayed off Chrome for the whole run")
        if finished.get("error"):
            print(f"error: {finished['error']}")
            failures.append(f"run finished with {finished.get('status')}: {finished['error']}")

        expected = {
            "standard": ["h1", "g1"],
            "advanced": ["h1", "g1", "n1"],
            "full_debate": ["h1", "n1", "g1", "n2"],
        }[args.mode]
        if stages_done != expected:
            failures.append(f"stages were {stages_done}, expected {expected}")
        if finished.get("final_sender") != "gemini_neon" and args.mode != "standard":
            failures.append(f"final sender is {finished.get('final_sender')}")

        # -- history must hold exactly what the user saw --------------------
        conversation = engine.send(
            "conversation", conversation_id=finished.get("conversation_id")
        )
        messages = conversation.get("messages") or []
        stage_messages = [m for m in messages if m.get("stage_id")]
        print(f"\nhistory: {len(messages)} messages, "
              f"{len(stage_messages)} stage turns, mode={conversation.get('mode')}")
        if conversation.get("mode") != args.mode:
            failures.append(f"stored mode is {conversation.get('mode')}")
        if [m["stage_id"] for m in stage_messages] != expected:
            failures.append("stored stage turns differ from the live run")
        final_text = (finished.get("final_text") or "").strip()
        if final_text and (conversation.get("final_text") or "").strip() != final_text:
            failures.append("stored final_text differs from the live final answer")
        if stage_messages:
            last = stage_messages[-1]
            if last.get("status") != "done" or not (last.get("content") or "").strip():
                failures.append("the final turn is not a completed answer")

        print(f"mode switches: {mode_changes or 'none'} · focus prompts: {focus_events}")
        print(f"timings: {stage_times}")
    except Exception as exc:  # noqa: BLE001
        failures.append(f"{type(exc).__name__}: {exc}")
        print(f"\nFAILED: {exc}")
    finally:
        sampler_stop.set()
        engine.shutdown()

    if failures:
        print("\nFAIL")
        for failure in failures:
            print(f" - {failure}")
        print(f"\nengine stderr tail:\n" + "\n".join(engine.stderr[-30:]))
        return 1

    print("\nPASS — live run, stage order, final authority, and history all agree.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

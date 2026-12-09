"""Drive the packaged engine through one live Chat Mode discussion.

Developer harness, not part of the app. It reuses the relay harness' sidecar
client and speaks the same line-delimited JSON protocol, but runs a two-model
discussion and asserts the chat-specific contract: independent turns, parsed
statuses, a deterministic summary, and a conversation that round-trips through
storage.

Usage (from the repo root, with Chrome closed):

    python -X utf8 tools/live_chat_check.py [--exe PATH] [--background]
        [--participants gemini_hydrogen,gpt_free] [--rounds 2]

With `--background`, background mode is patched on and the harness asserts that
no chat turn pulls Chrome to the foreground after the 20s startup grace.
Do not touch the keyboard or move focus while it runs.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import threading
import time
from pathlib import Path

from live_relay_check import Engine, _foreground_title

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EXE = ROOT / "dist-sidecar" / "relaycore" / "relaycore.exe"

PROMPT = (
    "Should a small team start with a single shared cache or one cache per "
    "service? Give one recommendation and the main trade-off in two sentences."
)

ALLOWED = {"agree", "disagree", "revise", "needs_information", "complete"}


def _need_mapping(engine: Engine) -> dict:
    state = engine.send("state")
    mapping = state.get("mode_mapping") or {}
    if mapping.get("hydrogen") and mapping.get("neon"):
        return mapping
    print("mapping empty — discovering Gemini modes…")
    options = engine.send("discover_modes", timeout=180).get("options") or []
    labels = [option.get("label") or "" for option in options]
    print(f"discovered: {labels}")
    for slot, needle in (("hydrogen", "hydrogen"), ("neon", "neon")):
        match = next(
            (label for label in labels if needle in label.lower()), None
        )
        if match:
            engine.send("set_mode", slot=slot, label=match)
            mapping[slot] = match
    return mapping


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", default=str(DEFAULT_EXE))
    parser.add_argument("--prompt", default=PROMPT)
    parser.add_argument("--background", action="store_true")
    parser.add_argument(
        "--participants", default="gemini_hydrogen,gpt_free"
    )
    parser.add_argument("--rounds", type=int, default=2)
    args = parser.parse_args()

    exe = Path(args.exe)
    if not exe.exists():
        print(f"missing engine: {exe}")
        return 2

    participants = [p.strip() for p in args.participants.split(",") if p.strip()]
    if len(participants) < 2:
        print("need at least two participants")
        return 2

    data_dir = Path(tempfile.mkdtemp(prefix="chat-live-"))
    print(f"engine: {exe}")
    print(f"data:   {data_dir}")
    print(f"participants: {participants} · rounds: {args.rounds}")
    engine = Engine(exe, data_dir)
    failures: list[str] = []
    sampler_stop = threading.Event()
    chrome_focus_seen: list[tuple[float, str]] = []

    try:
        deadline = time.monotonic() + 90
        while True:
            event = engine.next_event(timeout=max(1, deadline - time.monotonic()))
            if event.get("event") == "state":
                break
            if event.get("event") == "ready":
                continue

        mapping = _need_mapping(engine)
        if not mapping.get("hydrogen"):
            failures.append("Gemini Hydrogen mapping is missing")
            raise RuntimeError("cannot run without the Hydrogen slot")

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

            threading.Thread(target=_sample, daemon=True).start()

        print(f"\n=== chat: {', '.join(participants)} ===\n")
        started = time.monotonic()
        engine.send(
            "chat_run",
            prompt=args.prompt,
            participants=participants,
            max_rounds=args.rounds,
            max_seconds=600,
            stop_on_consensus=True,
        )

        finished = None
        turns: list[dict] = []
        rounds_seen: list[int] = []
        status_updates: list[dict] = []
        focus_events = 0
        while finished is None:
            event = engine.next_event(timeout=900)
            name = event.get("event")
            data = event.get("data") or {}
            if name == "chat_round_started":
                rounds_seen.append(data.get("round"))
                print(f"→ round {data.get('round')}")
            elif name == "chat_turn_started":
                print(f"  · {data.get('label')} is answering")
            elif name == "chat_turn_finished":
                turns.append(data)
                print(
                    f"  ✓ {data.get('label')} round {data.get('round')} "
                    f"[{data.get('status')}] in {data.get('seconds')}s: "
                    f"{(data.get('text') or '')[:110]}"
                )
            elif name == "chat_turn_failed":
                print(f"  ✗ {data.get('sender')}: {data.get('error')}")
            elif name == "chat_status":
                status_updates.append(data)
                print(
                    f"  · statuses {data.get('statuses')} "
                    f"consensus={data.get('consensus')}"
                )
            elif name == "chat_circular":
                print(f"  · circular discussion detected at round {data.get('round')}")
            elif name == "focus_required":
                focus_events += 1
            elif name == "provider_status":
                print(f"  · chrome: {data.get('status')} {data.get('error') or ''}")
            elif name == "chat_finished":
                finished = data

        elapsed = time.monotonic() - started
        print(f"\nfinished: {finished.get('status')} in {elapsed:.0f}s "
              f"(stop: {finished.get('stop_reason')}, "
              f"rounds: {finished.get('rounds')})")

        if args.background:
            sampler_stop.set()
            if focus_events:
                failures.append(
                    f"background chat emitted {focus_events} focus prompt(s)"
                )
            late = [sample for sample in chrome_focus_seen if sample[0] >= 20]
            if late:
                first = "; ".join(f"{t}s {title}" for t, title in late[:8])
                failures.append(
                    f"Chrome took the foreground during a background chat: {first}"
                )
            else:
                print("foreground stayed off Chrome for the whole chat")

        if finished.get("error"):
            failures.append(
                f"chat finished with {finished.get('status')}: "
                f"{finished.get('error')}"
            )
        if finished.get("status") != "done":
            failures.append(f"chat status is {finished.get('status')}, not done")
        if finished.get("rounds", 0) < 2:
            failures.append("the discussion stopped before a cross-review round")

        expected_turns = (finished.get("rounds") or 0) * len(participants)
        if len(turns) != expected_turns:
            failures.append(
                f"{len(turns)} turns arrived, expected {expected_turns}"
            )
        statuses = [turn.get("status") for turn in turns]
        if any(status not in ALLOWED for status in statuses):
            failures.append(f"unknown chat status in {statuses}")

        summary = (finished.get("summary") or "").strip()
        if not summary:
            failures.append("the chat produced no summary")
        if "### Final positions" not in summary:
            failures.append("the summary does not quote final positions")

        conversation = engine.send(
            "conversation", conversation_id=finished.get("conversation_id")
        )
        messages = conversation.get("messages") or []
        chat_turns = [m for m in messages if m.get("role") == "chat"]
        print(
            f"\nhistory: {len(messages)} messages, {len(chat_turns)} chat turns, "
            f"mode={conversation.get('mode')}"
        )
        if conversation.get("mode") != "chat":
            failures.append(f"stored mode is {conversation.get('mode')}")
        if len(chat_turns) != len(turns):
            failures.append(
                f"stored {len(chat_turns)} chat turns, saw {len(turns)}"
            )
        if any(not message.get("chat_status") for message in chat_turns):
            failures.append("a stored chat turn has no structured status")
        if len({message.get("round") for message in chat_turns}) < 2:
            failures.append("stored turns do not span two rounds")
        if (conversation.get("final_text") or "").strip() != summary:
            failures.append("stored final_text differs from the emitted summary")

        print(f"statuses: {statuses}")
        print(f"consensus: {finished.get('consensus')} · focus prompts: {focus_events}")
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

    print("\nPASS — live chat, statuses, summary, and history all agree.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Browser-free checks: `python -m relaycore selftest`.

Covers the invariants that matter most: exact pipeline sequences, prompt
preservation, final-answer authority, failure isolation, the single-run lock,
streaming persistence and crash reconciliation.
"""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from .models import LABELS, RelayMode, Sender, sequence
from .orchestrator import BusyError, Orchestrator, RelayError
from .storage import Storage


class FakeProvider:
    def __init__(self, fail_on: str | None = None, gate: asyncio.Event | None = None):
        self.fail_on = fail_on
        self.gate = gate
        self.calls: list[dict] = []
        self.new_chats = 0
        self.fail_new_chat = False
        self.progress: list[str] = []

    async def ask(self, sender, stage, prompt, on_progress):
        self.calls.append(
            {"sender": sender, "stage": stage.id, "prompt": prompt}
        )
        if self.gate is not None:
            await self.gate.wait()
        if self.fail_on == stage.id:
            raise RuntimeError("provider exploded")
        text = f"answer-{stage.id}"
        if on_progress is not None:
            for cut in (2, 5, len(text)):
                self.progress.append(text[:cut])
                result = on_progress(text[:cut])
                if asyncio.iscoroutine(result):
                    await result
        await asyncio.sleep(0)
        return text, 0.25

    async def new_conversation(self):
        self.new_chats += 1
        if self.fail_new_chat:
            raise RuntimeError("new chat failed")

    async def discover_modes(self):
        return [{"label": "Everyday help (4 Hydrogen)", "selected": True}]


def _store() -> Storage:
    return Storage(Path(tempfile.mkdtemp()) / "relay.db")


def _rig(fail_on: str | None = None, gate: asyncio.Event | None = None):
    store = _store()
    provider = FakeProvider(fail_on=fail_on, gate=gate)
    events: list[tuple[str, dict]] = []
    orch = Orchestrator(provider, store, lambda e, d: events.append((e, d)))
    return store, provider, orch, events


async def _run() -> int:
    failures = 0

    def check(name: str, ok: bool, detail: str = "") -> None:
        nonlocal failures
        failures += 0 if ok else 1
        print(f"{'[ ok ]' if ok else '[fail]'} {name}" + (f" — {detail}" if detail and not ok else ""))

    # -- pipeline definitions -------------------------------------------
    standard = sequence(RelayMode.STANDARD)
    check(
        "standard is Hydrogen -> GPT",
        [(s.sender, s.role) for s in standard]
        == [(Sender.HYDROGEN, "draft"), (Sender.GPT, "final")],
    )
    advanced = sequence(RelayMode.ADVANCED)
    check(
        "advanced is Hydrogen -> GPT -> Neon",
        [s.sender for s in advanced]
        == [Sender.HYDROGEN, Sender.GPT, Sender.NEON],
    )
    debate = sequence(RelayMode.FULL_DEBATE)
    check(
        "full debate is Hydrogen -> Neon -> GPT -> Neon",
        [s.sender for s in debate]
        == [Sender.HYDROGEN, Sender.NEON, Sender.GPT, Sender.NEON],
    )
    check(
        "stage ids are unique per pipeline",
        len({s.id for s in debate}) == len(debate),
    )

    # -- prompt preservation + final authority ----------------------------
    original = 'Explain {braces} and "quotes" exactly as written.'
    for mode in RelayMode:
        store, provider, orch, events = _rig()
        result = await orch.run(original, mode)
        check(
            f"{mode.value}: every stage prompt contains the original",
            all(original in call["prompt"] for call in provider.calls),
        )
        draft = next(c for c in provider.calls if c["stage"] == "h1")
        check(f"{mode.value}: draft prompt is the original verbatim", draft["prompt"] == original)
        last_stage = sequence(mode)[-1]
        check(
            f"{mode.value}: final answer comes from the last stage",
            result["final_text"] == f"answer-{last_stage.id}"
            and result["final_sender"] == last_stage.sender.value,
        )
        check(f"{mode.value}: status done", result["status"] == "done")
        check(
            f"{mode.value}: stage count matches pipeline",
            len(provider.calls) == len(sequence(mode)),
        )
        finished = [e for e, _ in events if e == "stage_finished"]
        check(
            f"{mode.value}: one finished event per stage",
            len(finished) == len(sequence(mode)),
        )
        stored = store.get_conversation(result["conversation_id"])
        check(
            f"{mode.value}: turns persisted with final text",
            stored is not None
            and any(
                m["stage_id"] == last_stage.id
                and m["content"] == f"answer-{last_stage.id}"
                and m["status"] == "done"
                for m in stored["messages"]
            ),
        )
        check(
            f"{mode.value}: user prompt persisted first",
            stored["messages"][0]["sender"] == Sender.USER.value
            and stored["messages"][0]["content"] == original,
        )

    # -- failure isolation -------------------------------------------------
    store, provider, orch, events = _rig(fail_on="g1")
    result = await orch.run("task", RelayMode.ADVANCED)
    check("failure stops the pipeline", result["status"] == "error")
    check(
        "failure does not run later stages",
        [c["stage"] for c in provider.calls] == ["h1", "g1"],
    )
    check("failure message is surfaced", "exploded" in (result["error"] or ""))
    stored = store.get_conversation(result["conversation_id"])
    errored = [m for m in stored["messages"] if m["status"] == "error"]
    check("failed stage persisted as error", len(errored) == 1)
    check(
        "conversation records the error",
        bool(stored.get("error")),
    )

    # -- single-run lock ---------------------------------------------------
    gate = asyncio.Event()
    store, provider, orch, events = _rig(gate=gate)
    task = asyncio.create_task(orch.run("task", RelayMode.STANDARD))
    await asyncio.sleep(0.01)
    try:
        await orch.run("second", RelayMode.STANDARD)
        busy = False
    except BusyError:
        busy = True
    gate.set()
    await task
    check("a second relay is rejected while one runs", busy)

    # -- empty answers -----------------------------------------------------
    class EmptyProvider(FakeProvider):
        async def ask(self, sender, stage, prompt, on_progress):
            self.calls.append(
                {"sender": sender, "stage": stage.id, "prompt": prompt}
            )
            return "   ", 0.1

    store = _store()
    events = []
    orch = Orchestrator(
        EmptyProvider(), store, lambda e, d: events.append((e, d))
    )
    result = await orch.run("task", RelayMode.STANDARD)
    check(
        "empty answers are treated as failures",
        result["status"] == "error" and "empty" in (result["error"] or ""),
    )

    # -- storage -----------------------------------------------------------
    store = _store()
    conv = store.create_conversation("A title", "advanced")
    message_id = store.add_message(
        conv, Sender.HYDROGEN.value, "h1", "draft", "", "running"
    )
    store.update_message(message_id, content="partial", status="done", seconds=1.234)
    data = store.get_conversation(conv)
    check(
        "message update round-trips",
        data["messages"][0]["content"] == "partial"
        and data["messages"][0]["status"] == "done"
        and data["messages"][0]["seconds"] == 1.2,
    )
    check("conversation listing includes it", store.list_conversations()[0]["id"] == conv)
    check("delete removes conversation", store.delete_conversation(conv))
    check("deleted conversation is gone", store.get_conversation(conv) is None)
    check("settings have defaults", store.settings()["mode"] == "advanced")
    patched = store.update_settings({"mode": "full_debate", "reuse_chat": False})
    check(
        "settings patch persists",
        patched["mode"] == "full_debate" and patched["reuse_chat"] is False,
    )
    check("unknown settings are ignored", "nonsense" not in store.update_settings({"nonsense": 1}))
    check(
        "background mode defaults off and sounds on",
        store.settings()["background_mode"] is False
        and store.settings()["sounds"] is True,
    )
    patched = store.update_settings({"background_mode": True, "sounds": False})
    check(
        "background/sounds settings persist",
        patched["background_mode"] is True and patched["sounds"] is False,
    )
    from .providers import CDP_KEYS

    check(
        "cdp key map covers every picker key",
        CDP_KEYS
        == {
            "home": "Home",
            "down": "ArrowDown",
            "up": "ArrowUp",
            "enter": "Enter",
            "esc": "Escape",
        },
    )
    store.set_mode_mapping("hydrogen", "Everyday help (4 Hydrogen)")
    check(
        "mode mapping round-trips",
        store.mode_mapping()["hydrogen"] == "Everyday help (4 Hydrogen)",
    )

    # -- Gemini mode label matching (short picker name vs menu label) ------
    from .providers import BrowserProviders, PICKER_PREFIX

    class _ModeStore:
        def mode_mapping(self):
            return {}

    modes = BrowserProviders(_ModeStore(), lambda e, d: None)
    check(
        "picker label prefix is stripped",
        PICKER_PREFIX.sub("", "Open mode picker, currently Neon").strip() == "Neon",
    )
    check(
        "picker label without 'currently' is still stripped",
        PICKER_PREFIX.sub("", "Open mode picker, Hydrogen").strip() == "Hydrogen",
    )
    check(
        "short picker name matches the long menu label",
        modes._same_mode("Deeper analysis 4 Neon New", "Neon"),
    )
    check(
        "long menu label matches the short picker name",
        modes._same_mode("Neon", "Deeper analysis 4 Neon New"),
    )
    check(
        "different Gemini modes never match",
        not modes._same_mode("Deeper analysis 4 Neon New", "Hydrogen"),
    )
    try:
        modes._require_mapping(Sender.HYDROGEN)
        unmapped_raised = False
    except Exception:
        unmapped_raised = True
    check("an unmapped Gemini slot fails before any typing", unmapped_raised)
    options = [
        {"label": "Auto Adapts to your needs"},
        {"label": "Everyday help 4 Hydrogen"},
        {"label": "Deeper analysis 4 Neon New"},
    ]
    match, index = modes._match_mode(options, "Deeper analysis 4 Neon New")
    check(
        "mode menu index drives the keyboard steps",
        index == 2 and match is not None and match["label"] == options[2]["label"],
    )

    # -- bridge validates the Gemini mode slots ----------------------------
    from .bridge import Backend, RelayError as BridgeRelayError

    backend = Backend(store, FakeProvider())
    for slot in ("nope", "", None):
        try:
            await backend.handle({"cmd": "set_mode", "slot": slot, "label": "x"})
            rejected = False
        except BridgeRelayError:
            rejected = True
        check(f"bridge rejects unknown Gemini slot {slot!r}", rejected)

    # -- crash reconciliation ----------------------------------------------
    conv = store.create_conversation("crashed", "standard")
    store.add_message(conv, Sender.GPT.value, "g1", "final", "half", "running")
    reconciled = store.reconcile()
    data = store.get_conversation(conv)
    check("orphaned messages are reconciled", reconciled >= 1)
    check(
        "orphan becomes error with a reason",
        data["messages"][0]["status"] == "error" and "interrupted" in data["error"],
    )

    # -- soft stop ---------------------------------------------------------
    gate = asyncio.Event()
    store, provider, orch, events = _rig(gate=gate)
    task = asyncio.create_task(orch.run("task", RelayMode.FULL_DEBATE))
    await asyncio.sleep(0.01)
    orch.request_stop()
    gate.set()
    result = await task
    check(
        "stop takes effect between stages",
        result["status"] == "stopped"
        and [c["stage"] for c in provider.calls] == ["h1"],
    )
    stored = store.get_conversation(result["conversation_id"])
    check(
        "a stopped run is recorded in history",
        "stopped" in (stored["error"] or ""),
    )

    # -- new chat flag -----------------------------------------------------
    store, provider, orch, events = _rig()
    await orch.run("task", RelayMode.STANDARD, new_chat=True)
    check("new_chat asks the provider for a fresh conversation", provider.new_chats == 1)

    store, provider, orch, events = _rig()
    provider.fail_new_chat = True
    result = await orch.run("task", RelayMode.STANDARD, new_chat=True)
    check(
        "a failed new chat aborts before any stage runs",
        result["status"] == "error" and provider.calls == [],
    )
    check(
        "a failed new chat is recorded in history",
        bool(store.get_conversation(result["conversation_id"])["error"]),
    )

    # -- follow-up runs ----------------------------------------------------
    store, provider, orch, events = _rig()
    first = await orch.run("task", RelayMode.STANDARD)
    await orch.run("follow-up", RelayMode.FULL_DEBATE, first["conversation_id"])
    check(
        "conversation mode follows the latest run",
        store.get_conversation(first["conversation_id"])["mode"] == "full_debate",
    )
    check(
        "a follow-up stays in the same conversation",
        len(store.list_conversations()) == 1,
    )
    stale = await orch.run("task", RelayMode.STANDARD, "missing-conversation")
    check(
        "a stale conversation id starts a fresh conversation",
        stale["conversation_id"] != "missing-conversation"
        and store.get_conversation(stale["conversation_id"]) is not None,
    )

    # -- empty prompt ------------------------------------------------------
    store, provider, orch, events = _rig()
    try:
        await orch.run("   ", RelayMode.STANDARD)
        rejected = False
    except RelayError:
        rejected = True
    check("empty prompt is rejected", rejected)

    return failures


def main() -> int:
    failures = asyncio.run(_run())
    print()
    print("relaycore selftest passed." if not failures else f"{failures} check(s) failed.")
    return 1 if failures else 0

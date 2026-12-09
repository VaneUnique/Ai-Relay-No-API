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


class FakeChatProvider:
    """Scripted multi-model provider: every sender/round is deterministic."""

    def __init__(
        self,
        script: dict | None = None,
        fail_on: set[Sender] | None = None,
        gate: asyncio.Event | None = None,
        default_status: str = "AGREE",
        delay: float = 0.0,
    ):
        self.script = script or {}
        self.fail_on = fail_on or set()
        self.gate = gate
        self.default_status = default_status
        self.delay = delay
        self.calls: list[dict] = []
        self.new_chats = 0
        self.progress: list[str] = []

    def _text(self, sender: Sender, round_no: int) -> str:
        value = self.script.get((sender, round_no))
        if value is None:
            value = self.script.get(sender)
        if callable(value):
            value = value(round_no)
        if value is None:
            value = (
                f"Round {round_no}: {sender.value} gives its own distinct "
                "analysis of the task."
            )
            value += f"\n\nSTATUS: {self.default_status}"
        return value

    async def ask(self, sender, stage, prompt, on_progress):
        round_no = int(stage.id.split("-", 1)[0].lstrip("r"))
        self.calls.append(
            {"sender": sender, "round": round_no, "stage": stage.id, "prompt": prompt}
        )
        if self.gate is not None:
            await self.gate.wait()
        if self.delay:
            await asyncio.sleep(self.delay)
        if sender in self.fail_on:
            raise RuntimeError("participant exploded")
        text = self._text(sender, round_no)
        if on_progress is not None:
            for cut in (3, len(text)):
                self.progress.append(text[:cut])
                result = on_progress(text[:cut])
                if asyncio.iscoroutine(result):
                    await result
        await asyncio.sleep(0)
        return text, 0.2

    async def new_conversation(self):
        self.new_chats += 1

    async def discover_modes(self):
        return []


def _chat_rig(
    script: dict | None = None,
    fail_on: set[Sender] | None = None,
    gate: asyncio.Event | None = None,
    default_status: str = "AGREE",
):
    from .chat import ChatOrchestrator

    store = _store()
    provider = FakeChatProvider(
        script=script, fail_on=fail_on, gate=gate, default_status=default_status
    )
    events: list[tuple[str, dict]] = []
    chat = ChatOrchestrator(provider, store, lambda e, d: events.append((e, d)))
    return store, provider, chat, events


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

    # =====================================================================
    # Chat mode (multi-model discussion)
    # =====================================================================
    from .chat import (
        ChatOrchestrator,
        ChatStatus,
        ChatBusyError,
        parse_status,
        unresolved_count,
    )

    # -- 1/2: round 1 independence, later rounds see the transcript --------
    script = {
        (Sender.HYDROGEN, 1): "Hydrogen proposes the alpha plan.\n\nSTATUS: COMPLETE",
        (Sender.GPT, 1): "GPT proposes the beta plan.\n\nSTATUS: COMPLETE",
        (Sender.NEON, 1): "Neon proposes the gamma plan.\n\nSTATUS: COMPLETE",
        (Sender.HYDROGEN, 2): "Hydrogen accepts after review.\n\nSTATUS: AGREE",
        (Sender.GPT, 2): "GPT accepts after review.\n\nSTATUS: AGREE",
        (Sender.NEON, 2): "Neon accepts after review.\n\nSTATUS: AGREE",
    }
    store, provider, chat, events = _chat_rig(script=script)
    result = await chat.run(
        "Original task exactly as written.",
        [Sender.HYDROGEN, Sender.GPT, Sender.NEON],
        max_rounds=4,
    )
    round_one = [c for c in provider.calls if c["round"] == 1]
    round_two = [c for c in provider.calls if c["round"] == 2]
    check(
        "chat: round 1 prompts never contain a same-round answer",
        all(
            "Hydrogen proposes" not in call["prompt"]
            and "GPT proposes" not in call["prompt"]
            and "Neon proposes" not in call["prompt"]
            for call in round_one
        ),
    )
    check(
        "chat: every turn prompt keeps the original verbatim",
        all("Original task exactly as written." in call["prompt"] for call in provider.calls),
    )
    check(
        "chat: round 2 prompts include the other models' round 1 answers",
        all(
            "Hydrogen proposes" in call["prompt"]
            and "GPT proposes" in call["prompt"]
            and "Neon proposes" in call["prompt"]
            for call in round_two
        ),
    )
    check(
        "chat: consensus stops the discussion at round 2",
        result["stop_reason"] == "consensus"
        and result["rounds"] == 2
        and result["consensus"] is True
        and result["status"] == "done",
    )
    check(
        "chat: one turn per participant per round was persisted",
        len(store.get_conversation(result["conversation_id"])["messages"]) >= 1 + 1 + 6 + 1,
    )
    stored = store.get_conversation(result["conversation_id"])
    check(
        "chat: rounds and statuses round-trip through storage",
        any(
            m["round"] == 2 and m["chat_status"] == "agree" for m in stored["messages"]
        ),
    )
    check(
        "chat: summary is stored as the conversation's final text",
        "Discussion summary" in (stored["final_text"] or "")
        and "No consensus" not in (stored["final_text"] or ""),
    )
    status_events = [d for e, d in events if e == "chat_status"]
    check(
        "chat: consensus is reported as an event, not inferred by the UI",
        status_events and status_events[-1]["consensus"] is True,
    )

    # -- 3: no forced consensus; remaining disagreements are reported ------
    disagree = {
        (Sender.HYDROGEN, 1): "Hydrogen answer A.\n\nSTATUS: COMPLETE",
        (Sender.GPT, 1): "GPT answer B.\n\nSTATUS: COMPLETE",
        Sender.HYDROGEN: "Hydrogen still prefers A.\n\nSTATUS: DISAGREE",
        Sender.GPT: "GPT still prefers B.\n\nSTATUS: DISAGREE",
    }
    store, provider, chat, events = _chat_rig(script=disagree)
    result = await chat.run(
        "Pick a plan.", [Sender.HYDROGEN, Sender.GPT], max_rounds=2
    )
    stored = store.get_conversation(result["conversation_id"])
    check(
        "chat: disagreement is preserved, never turned into consensus",
        result["consensus"] is False
        and result["stop_reason"] == "max_rounds"
        and result["status"] == "done",
    )
    check(
        "chat: summary lists the remaining disagreement",
        "Remaining disagreements" in (stored["final_text"] or "")
        and "No consensus" in (stored["final_text"] or ""),
    )

    # -- 4: max rounds is a hard, reported limit ---------------------------
    check("chat: round limit caps the discussion", result["rounds"] == 2)

    # -- 5: timeout stops the run and reports it ---------------------------
    gate = asyncio.Event()
    store, provider, chat, events = _chat_rig(gate=gate)
    result = await chat.run(
        "Slow task", [Sender.HYDROGEN, Sender.GPT], max_rounds=3, max_seconds=1
    )
    check(
        "chat: the wall-clock limit stops the discussion",
        result["status"] == "stopped"
        and result["stop_reason"] == "timeout"
        and "time limit" in (result["error"] or ""),
    )
    gate.set()

    # -- 6: manual stop ----------------------------------------------------
    gate = asyncio.Event()
    store, provider, chat, events = _chat_rig(gate=gate)
    task = asyncio.create_task(
        chat.run("Task", [Sender.HYDROGEN, Sender.GPT], max_rounds=4)
    )
    await asyncio.sleep(0.01)
    chat.request_stop()
    gate.set()
    result = await task
    check(
        "chat: manual stop is recorded and never presented as a clean finish",
        result["stop_reason"] == "manual"
        and result["status"] == "stopped"
        and result["rounds"] == 1,
    )
    check(
        "chat: a stopped discussion records an error in history",
        "stopped" in (store.get_conversation(result["conversation_id"])["error"] or ""),
    )

    # -- 7: one failed model does not kill the discussion ------------------
    store, provider, chat, events = _chat_rig(
        script=script, fail_on={Sender.GPT}
    )
    result = await chat.run(
        "Original task exactly as written.",
        [Sender.HYDROGEN, Sender.GPT, Sender.NEON],
        max_rounds=4,
    )
    stored = store.get_conversation(result["conversation_id"])
    check(
        "chat: a failed participant does not end the discussion",
        result["consensus"] is True
        and result["stop_reason"] == "consensus"
        and Sender.GPT.value in result["failed"],
    )
    check(
        "chat: the failure is visible in the transcript and summary",
        any(
            m["sender"] == Sender.GPT.value
            and m["status"] == "error"
            and m["chat_status"] == "failed"
            for m in stored["messages"]
        )
        and "Failed participants" in (stored["final_text"] or ""),
    )

    # -- 8: repeated arguments stop a circular discussion ------------------
    store, provider, chat, events = _chat_rig(default_status="DISAGREE")
    result = await chat.run(
        "Circular task",
        [Sender.HYDROGEN, Sender.GPT],
        max_rounds=6,
        stop_on_consensus=False,
    )
    check(
        "chat: circular arguments stop early instead of spinning",
        result["stop_reason"] == "circular" and result["rounds"] == 3,
    )

    # -- 9: open-ended discussion runs the full round budget ---------------
    def varying(round_no):
        filler = {
            1: "alpha beta gamma delta epsilon",
            2: "zeta eta theta iota kappa",
            3: "lambda mu nu xi omicron",
        }.get(round_no, "unusual words")
        return f"Round {round_no}: {filler}.\n\nSTATUS: AGREE"

    store, provider, chat, events = _chat_rig(
        script={Sender.HYDROGEN: varying, Sender.GPT: varying}
    )
    result = await chat.run(
        "Talk it through",
        [Sender.HYDROGEN, Sender.GPT],
        max_rounds=3,
        stop_on_consensus=False,
    )
    check(
        "chat: open-ended mode keeps going even when everyone agrees",
        result["rounds"] == 3
        and result["stop_reason"] == "max_rounds"
        and result["status"] == "done",
    )

    # -- 10: a single participant still finishes cleanly -------------------
    store, provider, chat, events = _chat_rig()
    result = await chat.run("Solo task", [Sender.GPT], max_rounds=3)
    check(
        "chat: one model runs one independent round and stops",
        result["rounds"] == 1
        and result["stop_reason"] == "single"
        and result["status"] == "done",
    )

    # -- 11: follow-up message starts a new cycle in the same conversation -
    store, provider, chat, events = _chat_rig(script=script)
    first = await chat.run(
        "First cycle", [Sender.HYDROGEN, Sender.GPT], max_rounds=1
    )
    second = await chat.run(
        "Second cycle",
        [Sender.HYDROGEN, Sender.GPT],
        conversation_id=first["conversation_id"],
        max_rounds=1,
    )
    stored = store.get_conversation(first["conversation_id"])
    prompts = [
        m["content"]
        for m in stored["messages"]
        if m["role"] == "prompt"
    ]
    check(
        "chat: a new message is a new cycle in the same conversation",
        second["conversation_id"] == first["conversation_id"]
        and len(store.list_conversations()) == 1
        and prompts == ["First cycle", "Second cycle"],
    )
    check(
        "chat: the conversation mode is recorded as chat",
        stored["mode"] == "chat",
    )

    # -- 12: status parsing is strict and honest ---------------------------
    check(
        "chat: status accepts markdown and case variations",
        parse_status("**STATUS:** AGREE") is ChatStatus.AGREE
        and parse_status("status: disagree — because") is ChatStatus.DISAGREE
        and parse_status("Status: Needs more information") is ChatStatus.NEEDS_INFORMATION
        and parse_status("STATUS: REVISE") is ChatStatus.REVISE,
    )
    check(
        "chat: the last status line wins",
        parse_status("STATUS: COMPLETE\nSTATUS: DISAGREE") is ChatStatus.DISAGREE,
    )
    check(
        "chat: a missing status line is not agreement",
        parse_status("I think this is fine.") is None,
    )
    check(
        "chat: unresolved statuses are counted for the UI",
        unresolved_count(
            {"a": "disagree", "b": "revise", "c": "agree", "d": "needs_information"}
        )
        == 3,
    )

    # -- chat concurrency + bridge validation ------------------------------
    gate = asyncio.Event()
    store, provider, chat, events = _chat_rig(gate=gate)
    running = asyncio.create_task(
        chat.run("Busy", [Sender.HYDROGEN, Sender.GPT], max_rounds=2)
    )
    await asyncio.sleep(0.01)
    try:
        await chat.run("Second", [Sender.HYDROGEN], max_rounds=1)
        busy = False
    except ChatBusyError:
        busy = True
    gate.set()
    await running
    check("chat: a second discussion is rejected while one runs", busy)

    from .bridge import Backend, RelayError as BridgeRelayError

    backend = Backend(store, FakeChatProvider())
    state = backend.state()
    check(
        "chat: bridge state exposes mode, participants and settings",
        state["app_mode"] in ("relay", "chat")
        and len(state["chat_participants"]) == 3
        and state["settings"]["chat_max_rounds"] == 3,
    )
    try:
        await backend.handle(
            {"cmd": "chat_run", "prompt": "x", "participants": ["nope"]}
        )
        rejected = False
    except (BridgeRelayError, Exception):
        rejected = True
    check("chat: bridge rejects unknown participant ids", rejected)
    try:
        await backend.handle({"cmd": "chat_run", "prompt": "   "})
        rejected = False
    except Exception:
        rejected = True
    check("chat: bridge rejects an empty chat prompt", rejected)

    listed = store.list_conversations()
    fetched = await backend.handle(
        {"id": 99, "cmd": "conversation", "conversation_id": listed[0]["id"]}
    )
    check(
        "chat: a conversation can be opened without breaking request ids",
        fetched["id"] == listed[0]["id"] and bool(fetched["messages"]),
    )

    return failures


def main() -> int:
    failures = asyncio.run(_run())
    print()
    print("relaycore selftest passed." if not failures else f"{failures} check(s) failed.")
    return 1 if failures else 0

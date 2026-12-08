"""The orchestrator: fixed pipelines, preserved prompt, live events.

Invariants:
  * the original prompt is included verbatim in every stage prompt;
  * a conversation never runs two relays at once;
  * every stage is persisted before and updated during execution, so a crash
    never loses a reply that the user already saw;
  * the final stage is the authority: its text is the app's final answer.
"""

from __future__ import annotations

import asyncio
import time
from typing import Awaitable, Callable, Protocol

from .models import (
    LABELS,
    MODE_LABELS,
    Sender,
    RelayMode,
    Stage,
    sequence,
)

Emit = Callable[[str, dict], None]


class RelayError(RuntimeError):
    pass


class BusyError(RelayError):
    pass


class StageProvider(Protocol):
    async def ask(
        self,
        sender: Sender,
        stage: Stage,
        prompt: str,
        on_progress: Callable[[str], Awaitable[None] | None],
    ) -> tuple[str, float]:
        """Return (answer_text, seconds)."""

    async def new_conversation(self) -> None: ...

    async def discover_modes(self) -> list[dict]: ...


def _block(original: str) -> str:
    return f"Task:\n{original}\n\n"


def critique_prompt(original: str, answer: str) -> str:
    return (
        _block(original)
        + "Another model answered:\n"
        + answer.strip()
        + "\n\nReview that answer. List what is wrong or missing in at most 5 "
        "short bullets, then state one concrete improvement. Do not rewrite it."
    )


def review_prompt(original: str, answer: str) -> str:
    return (
        _block(original)
        + "Another model answered:\n"
        + answer.strip()
        + "\n\nGive your own independent analysis of that answer: what is right, "
        "what is wrong, and what is missing. Be specific and concise."
    )


def dual_critique_prompt(original: str, first: str, second: str) -> str:
    return (
        _block(original)
        + "Answer A:\n"
        + first.strip()
        + "\n\nReview B:\n"
        + second.strip()
        + "\n\nEvaluate both answers. Point out errors and disagreements, and say "
        "which position is better supported. Do not write the final answer."
    )


def final_prompt(original: str, answer: str, critique: str) -> str:
    return (
        _block(original)
        + "Answer:\n"
        + answer.strip()
        + "\n\nCritique:\n"
        + critique.strip()
        + "\n\nWrite the final answer to the task, fixing anything the critique "
        "got right. Output only the final answer."
    )


def debate_final_prompt(
    original: str, answer: str, review: str, critique: str
) -> str:
    return (
        _block(original)
        + "Answer A:\n"
        + answer.strip()
        + "\n\nReview B:\n"
        + review.strip()
        + "\n\nCritique C:\n"
        + critique.strip()
        + "\n\nWeigh the competing arguments and write the final answer to the "
        "task. Output only the final answer."
    )


def build_prompt(
    mode: RelayMode, stage: Stage, original: str, answers: dict[str, str]
) -> str:
    """Every stage gets the original prompt; earlier answers are labeled."""
    if stage.role == "draft":
        return original
    if mode is RelayMode.STANDARD:
        # Hydrogen draft -> GPT review+final
        return (
            _block(original)
            + "Another model answered:\n"
            + answers["h1"].strip()
            + "\n\nReview it critically, then write the final answer to the task. "
            "Fix any errors. Output only the final answer."
        )
    if mode is RelayMode.ADVANCED:
        if stage.role == "critique":
            return critique_prompt(original, answers["h1"])
        return final_prompt(original, answers["h1"], answers["g1"])
    # Full debate
    if stage.role == "review":
        return review_prompt(original, answers["h1"])
    if stage.role == "critique":
        return dual_critique_prompt(original, answers["h1"], answers["n1"])
    return debate_final_prompt(
        original, answers["h1"], answers["n1"], answers["g1"]
    )


class Orchestrator:
    def __init__(
        self,
        provider: StageProvider,
        store,
        emit: Emit | None = None,
    ):
        self.provider = provider
        self.store = store
        self.emit = emit or (lambda _event, _data: None)
        self._lock = asyncio.Lock()
        self._stop = asyncio.Event()

    # -- control ---------------------------------------------------------
    @property
    def busy(self) -> bool:
        return self._lock.locked()

    def request_stop(self) -> None:
        self._stop.set()

    async def discover_modes(self) -> list[dict]:
        return await self.provider.discover_modes()

    # -- run -------------------------------------------------------------
    async def run(
        self,
        prompt: str,
        mode: RelayMode,
        conversation_id: str | None = None,
        new_chat: bool = False,
    ) -> dict:
        if self._lock.locked():
            raise BusyError("a relay is already running")
        async with self._lock:
            self._stop.clear()
            return await self._run(prompt, mode, conversation_id, new_chat)

    async def _run(
        self,
        prompt: str,
        mode: RelayMode,
        conversation_id: str | None,
        new_chat: bool,
    ) -> dict:
        prompt = prompt.strip()
        if not prompt:
            raise RelayError("the prompt is empty")

        stages = sequence(mode)
        if conversation_id and self.store.get_conversation(conversation_id) is None:
            # The row was deleted from under an open window: never attach turns
            # to a conversation that history cannot show.
            conversation_id = None
        if conversation_id:
            self.store.set_conversation_mode(conversation_id, mode.value)
        conversation_id = conversation_id or self.store.create_conversation(
            title=_title(prompt), mode=mode.value
        )
        self.store.add_message(
            conversation_id, Sender.USER.value, None, "prompt", prompt, "done"
        )
        self.store.add_message(
            conversation_id,
            Sender.ORCHESTRATOR.value,
            None,
            "plan",
            _plan_text(mode, stages),
            "done",
        )

        self.emit(
            "run_started",
            {
                "conversation_id": conversation_id,
                "mode": mode.value,
                "mode_label": MODE_LABELS[mode],
                "prompt": prompt,
                "stages": [
                    {
                        "id": s.id,
                        "sender": s.sender.value,
                        "label": LABELS[s.sender],
                        "title": s.title,
                        "role": s.role,
                        "status": "pending",
                    }
                    for s in stages
                ],
            },
        )

        error: str | None = None
        if new_chat:
            try:
                await self.provider.new_conversation()
            except asyncio.CancelledError:
                self.store.set_conversation_error(
                    conversation_id, "stopped before the final stage finished"
                )
                raise
            except Exception as exc:  # noqa: BLE001 - reported as a run error
                error = _error_text(exc)
                self.store.set_conversation_error(conversation_id, error)

        answers: dict[str, str] = {}
        final_stage: Stage | None = None
        final_text = ""

        for stage in stages:
            if error is not None:
                break
            if self._stop.is_set():
                error = "stopped"
                break
            message_id = self.store.add_message(
                conversation_id,
                stage.sender.value,
                stage.id,
                stage.role,
                "",
                "running",
            )
            self.emit(
                "stage_started",
                {
                    "stage_id": stage.id,
                    "sender": stage.sender.value,
                    "label": LABELS[stage.sender],
                    "title": stage.title,
                    "message_id": message_id,
                },
            )

            async def on_progress(text: str, _mid=message_id, _sid=stage.id) -> None:
                self.store.update_message(_mid, content=text)
                self.emit(
                    "stage_progress",
                    {"stage_id": _sid, "message_id": _mid, "text": text},
                )

            stage_prompt = build_prompt(mode, stage, prompt, answers)
            started = time.monotonic()
            try:
                text, seconds = await self.provider.ask(
                    stage.sender, stage, stage_prompt, on_progress
                )
            except asyncio.CancelledError:
                self.store.update_message(
                    message_id, status="stopped", seconds=time.monotonic() - started
                )
                # App quit or engine restart cancelled the turn: history must
                # say so, not keep the previous run's clean finish.
                self.store.set_conversation_error(
                    conversation_id, "stopped before the final stage finished"
                )
                raise
            except Exception as exc:  # noqa: BLE001 - surfaced to the UI
                error = _error_text(exc)
                self.store.update_message(
                    message_id, status="error", seconds=time.monotonic() - started
                )
                self.store.set_conversation_error(conversation_id, error)
                self.emit(
                    "stage_failed",
                    {
                        "stage_id": stage.id,
                        "message_id": message_id,
                        "error": error,
                    },
                )
                break

            text = text.strip()
            if not text:
                error = f"{LABELS[stage.sender]} returned an empty answer"
                self.store.update_message(
                    message_id, status="error", seconds=seconds
                )
                self.emit(
                    "stage_failed",
                    {"stage_id": stage.id, "message_id": message_id, "error": error},
                )
                break

            answers[stage.id] = text
            final_stage = stage
            final_text = text
            self.store.update_message(
                message_id, content=text, status="done", seconds=seconds
            )
            self.emit(
                "stage_finished",
                {
                    "stage_id": stage.id,
                    "message_id": message_id,
                    "text": text,
                    "seconds": round(seconds, 1),
                },
            )

        status = "done" if error is None else ("stopped" if error == "stopped" else "error")
        if status == "done":
            self.store.finish_conversation(conversation_id, final_text)
        elif status == "stopped":
            # History must not look like a clean finish when the user stopped it.
            self.store.set_conversation_error(
                conversation_id, "stopped before the final stage finished"
            )
        self.emit(
            "run_finished",
            {
                "conversation_id": conversation_id,
                "status": status,
                "error": error,
                "final_text": final_text,
                "final_sender": (
                    final_stage.sender.value if final_stage is not None else None
                ),
                "final_label": (
                    LABELS[final_stage.sender] if final_stage is not None else None
                ),
            },
        )
        return {
            "conversation_id": conversation_id,
            "status": status,
            "error": error,
            "final_text": final_text,
            "final_sender": (
                final_stage.sender.value if final_stage is not None else None
            ),
        }


def _title(prompt: str) -> str:
    line = " ".join(prompt.split())
    return line if len(line) <= 70 else line[:67] + "…"


def _plan_text(mode: RelayMode, stages: tuple[Stage, ...]) -> str:
    order = " → ".join(LABELS[s.sender] for s in stages)
    return f"{MODE_LABELS[mode]}: {order}"


def _error_text(exc: Exception) -> str:
    message = str(exc).strip() or type(exc).__name__
    return message

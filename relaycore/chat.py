"""Multi-model chat: independent round 1, cross-model discussion afterwards.

This is a *separate strategy* next to the fixed relay pipelines. The relay
orchestrator keeps its exact behaviour; chat only borrows the provider
protocol, the event bridge and SQLite storage.

Invariants:
  * every turn prompt contains the original prompt verbatim;
  * round 1 is independent: no participant sees a same-round answer;
  * later rounds include the whole visible transcript, labelled by model/round;
  * agreement is only claimed from a structured ``STATUS:`` line — never from
    text similarity, and never invented by the orchestrator;
  * a failed model is isolated: the remaining models keep discussing;
  * every limit (rounds, wall-clock time, manual stop) is explicit and
    reported, so the UI never presents a truncated chat as a clean finish.
"""

from __future__ import annotations

import asyncio
import re
import time
from enum import Enum
from typing import Awaitable, Callable, Protocol

from .models import LABELS, Sender, Stage

Emit = Callable[[str, dict], None]

PARTICIPANTS: tuple[Sender, ...] = (Sender.HYDROGEN, Sender.GPT, Sender.NEON)
DEFAULT_MAX_ROUNDS = 3
DEFAULT_MAX_SECONDS = 600.0
MAX_ROUNDS_CAP = 8
MIN_MAX_SECONDS = 1.0
MAX_MAX_SECONDS = 7200.0


class ChatError(RuntimeError):
    pass


class ChatBusyError(ChatError):
    pass


class ChatStatus(str, Enum):
    AGREE = "agree"
    DISAGREE = "disagree"
    REVISE = "revise"
    NEEDS_INFORMATION = "needs_information"
    COMPLETE = "complete"
    FAILED = "failed"


STATUS_LABELS: dict[ChatStatus, str] = {
    ChatStatus.AGREE: "Agree",
    ChatStatus.DISAGREE: "Disagree",
    ChatStatus.REVISE: "Revise",
    ChatStatus.NEEDS_INFORMATION: "Needs information",
    ChatStatus.COMPLETE: "Complete",
    ChatStatus.FAILED: "Failed",
}

# Statuses that mean "I accept the current shared position".
ACCEPTING = {ChatStatus.AGREE, ChatStatus.COMPLETE}
# Statuses that keep the discussion open.
UNRESOLVED = {
    ChatStatus.DISAGREE,
    ChatStatus.REVISE,
    ChatStatus.NEEDS_INFORMATION,
}
_UNRESOLVED_VALUES = {status.value for status in UNRESOLVED}


class ChatProvider(Protocol):
    async def ask(
        self,
        sender: Sender,
        stage: Stage,
        prompt: str,
        on_progress: Callable[[str], Awaitable[None] | None],
    ) -> tuple[str, float]:
        """Return (answer_text, seconds)."""

    async def new_conversation(self) -> None: ...


STATUS_RE = re.compile(
    r"(?im)^[\s>*_#\-]*status[\s*_]*:[\s*_]*([A-Za-z][A-Za-z _\-]*)"
)

_ALIASES = {
    "agree": ChatStatus.AGREE,
    "agreed": ChatStatus.AGREE,
    "accept": ChatStatus.AGREE,
    "accepted": ChatStatus.AGREE,
    "disagree": ChatStatus.DISAGREE,
    "disagreed": ChatStatus.DISAGREE,
    "object": ChatStatus.DISAGREE,
    "objection": ChatStatus.DISAGREE,
    "revise": ChatStatus.REVISE,
    "revised": ChatStatus.REVISE,
    "revision": ChatStatus.REVISE,
    "needs information": ChatStatus.NEEDS_INFORMATION,
    "need information": ChatStatus.NEEDS_INFORMATION,
    "needs more information": ChatStatus.NEEDS_INFORMATION,
    "need more information": ChatStatus.NEEDS_INFORMATION,
    "needs info": ChatStatus.NEEDS_INFORMATION,
    "need info": ChatStatus.NEEDS_INFORMATION,
    "information needed": ChatStatus.NEEDS_INFORMATION,
    "incomplete": ChatStatus.NEEDS_INFORMATION,
    "complete": ChatStatus.COMPLETE,
    "completed": ChatStatus.COMPLETE,
    "done": ChatStatus.COMPLETE,
    "resolved": ChatStatus.COMPLETE,
}


def parse_status(text: str) -> ChatStatus | None:
    """Read the last structured ``STATUS:`` line, tolerating markdown.

    A trailing explanation after the status word is allowed; the first known
    status alias wins. Returns ``None`` when the model ignored the format — the
    caller decides how honest to be about that (never guesses agreement).
    """
    found: ChatStatus | None = None
    for match in STATUS_RE.finditer(text or ""):
        raw = " ".join(
            match.group(1).lower().replace("-", " ").replace("_", " ").split()
        )
        for alias in sorted(_ALIASES, key=len, reverse=True):
            if raw == alias or raw.startswith(alias + " "):
                found = _ALIASES[alias]
                break
    return found


def status_menu() -> str:
    return (
        "STATUS: AGREE | DISAGREE | REVISE | NEEDS_INFORMATION | COMPLETE\n"
        "AGREE = you accept the current shared position; "
        "DISAGREE = you reject it and give your reason; "
        "REVISE = you want to change your own answer; "
        "NEEDS_INFORMATION = something essential is missing; "
        "COMPLETE = the task is fully resolved by your own answer."
    )


def round_one_prompt(original: str, label: str) -> str:
    return (
        f"Task:\n{original}\n\n"
        f"You are {label} in a multi-model discussion. Answer the task "
        "independently and completely now. Do not assume or invent answers from "
        "other models. Treat this as a fresh, independent answer: ignore any "
        "earlier messages that may be open in this chat window. Be concrete and "
        "concise.\n\n"
        "End with exactly one line in this form (the app reads it):\n"
        + status_menu()
    )


def discussion_prompt(
    original: str, label: str, round_no: int, transcript: str
) -> str:
    return (
        f"Task:\n{original}\n\n"
        f"Discussion so far (rounds 1-{round_no - 1}):\n{transcript}\n\n"
        f"You are {label}. Continue the discussion. Do not repeat your earlier "
        "text verbatim. Point out errors or missing points, defend or change "
        "your position, and correct yourself if another model is right. "
        "Agreement must be genuine: never claim consensus you do not hold. You "
        "may disagree; there is no requirement to converge.\n\n"
        "Write your contribution (and, if it changed, your current best "
        "answer), then end with exactly one line:\n"
        + status_menu()
    )


def format_transcript(history: dict[int, list[dict]]) -> str:
    blocks: list[str] = []
    for round_no in sorted(history):
        for turn in history[round_no]:
            status = STATUS_LABELS.get(turn["status"], turn["status"].value)
            blocks.append(
                f"--- Round {turn['round']} · {LABELS[turn['sender']]} · "
                f"{status} ---\n{turn['text'].strip()}"
            )
    return "\n\n".join(blocks)


def _one_line(text: str, limit: int = 160) -> str:
    line = " ".join((text or "").split())
    return line if len(line) <= limit else line[: limit - 1] + "…"


def _excerpt(text: str, limit: int = 420) -> str:
    body = (text or "").strip()
    # Drop the machine-readable status line from the quoted excerpt.
    lines = [ln for ln in body.splitlines() if not STATUS_RE.match(ln)]
    body = " ".join(" ".join(lines).split())
    return body if len(body) <= limit else body[: limit - 1] + "…"


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", (text or "").lower()))


def _similar(a: set[str], b: set[str], threshold: float = 0.82) -> bool:
    if not a or not b:
        return False
    return len(a & b) / len(a | b) >= threshold


def build_summary(
    original: str,
    participants: tuple[Sender, ...],
    latest: dict[Sender, dict],
    failed: set[Sender],
    rounds: int,
    stop_reason: str,
    consensus: bool,
) -> str:
    """Deterministic summary assembled from real turns only.

    The orchestrator is a coordinator, not an author: this quotes each
    participant's own final position, lists structured objections, and states
    the stop reason. It never merges texts or invents agreement.
    """
    outcome = {
        "consensus": "Consensus reported by every active participant.",
        "max_rounds": f"No consensus after {rounds} round(s); the round limit was reached.",
        "circular": "Stopped early: the discussion became circular.",
        "timeout": "Stopped early: the time limit was reached.",
        "manual": "Stopped by the user before the discussion finished.",
        "participants_failed": "Stopped early: no participant produced a turn.",
        "single": "Only one model participated; no cross-model discussion was needed.",
    }.get(stop_reason, f"Stopped: {stop_reason}.")
    if consensus and stop_reason == "max_rounds":
        outcome = (
            f"Consensus reported. The open-ended discussion reached its "
            f"{rounds}-round limit."
        )
    elif consensus and stop_reason == "circular":
        outcome = (
            "Consensus reported; the discussion stopped because it had become "
            "circular."
        )

    lines = [
        "## Discussion summary",
        "",
        f"**Task:** {_one_line(original)}",
        "",
        f"**Outcome:** {outcome}",
        "",
        "### Final positions",
    ]
    for sender in participants:
        if sender in failed:
            lines.append(
                f"- **{LABELS[sender]}** — failed; no usable turn, so no claim "
                "is made about its position."
            )
        elif sender in latest:
            info = latest[sender]
            label = STATUS_LABELS.get(info["status"], info["status"].value)
            lines.append(
                f"- **{LABELS[sender]}** — {label} (round {info['round']}): "
                f"{_excerpt(info['text'])}"
            )
        else:
            lines.append(f"- **{LABELS[sender]}** — no turn recorded.")

    lines += ["", "### Agreed solution"]
    agreeing = [
        sender
        for sender in participants
        if sender in latest and latest[sender]["status"] in ACCEPTING
    ]
    if consensus and agreeing:
        lines.append(
            "All active participants reported AGREE or COMPLETE. Their own final "
            "positions are quoted above; the orchestrator did not rewrite or "
            "merge them, so the transcript remains the authority."
        )
    else:
        lines.append(
            "No consensus was reported. The positions above and the full "
            "transcript record what each model actually argued."
        )

    unresolved = [
        sender
        for sender in participants
        if sender in latest and latest[sender]["status"] in UNRESOLVED
    ]
    lines += ["", "### Remaining disagreements"]
    if unresolved:
        for sender in unresolved:
            info = latest[sender]
            label = STATUS_LABELS.get(info["status"], info["status"].value)
            lines.append(f"- **{LABELS[sender]}** — {label}: {_excerpt(info['text'], 240)}")
    else:
        lines.append("None reported by the active participants.")

    revisions = [
        sender
        for sender in participants
        if sender in latest and latest[sender]["round"] > 1
    ]
    if revisions:
        lines += ["", "### Corrections and revisions"]
        for sender in revisions:
            info = latest[sender]
            label = STATUS_LABELS.get(info["status"], info["status"].value)
            lines.append(
                f"- **{LABELS[sender]}** — latest position in round "
                f"{info['round']} ({label})."
            )

    if failed:
        lines += [
            "",
            "### Failed participants",
            "- "
            + ", ".join(LABELS[sender] for sender in participants if sender in failed)
            + " did not complete a turn. The discussion continued without them.",
        ]

    lines += [
        "",
        f"*{rounds} round(s) recorded. Full transcript above; nothing was edited by the orchestrator.*",
    ]
    return "\n".join(lines)


def _title(prompt: str) -> str:
    line = " ".join(prompt.split())
    return line if len(line) <= 70 else line[:67] + "…"


def _error_text(exc: Exception) -> str:
    return str(exc).strip() or type(exc).__name__


class ChatOrchestrator:
    def __init__(
        self,
        provider: ChatProvider,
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

    # -- run -------------------------------------------------------------
    async def run(
        self,
        prompt: str,
        participants: list[Sender] | tuple[Sender, ...],
        conversation_id: str | None = None,
        new_chat: bool = False,
        max_rounds: int = DEFAULT_MAX_ROUNDS,
        max_seconds: float = DEFAULT_MAX_SECONDS,
        stop_on_consensus: bool = True,
    ) -> dict:
        if self._lock.locked():
            raise ChatBusyError("a chat is already running")
        async with self._lock:
            self._stop.clear()
            return await self._run(
                prompt,
                participants,
                conversation_id,
                new_chat,
                max_rounds,
                max_seconds,
                stop_on_consensus,
            )

    async def _run(
        self,
        prompt: str,
        participants: list[Sender] | tuple[Sender, ...],
        conversation_id: str | None,
        new_chat: bool,
        max_rounds: int,
        max_seconds: float,
        stop_on_consensus: bool,
    ) -> dict:
        prompt = prompt.strip()
        if not prompt:
            raise ChatError("the prompt is empty")

        wanted = set(participants)
        selected = tuple(sender for sender in PARTICIPANTS if sender in wanted)
        if not selected:
            raise ChatError("choose at least one model for the discussion")

        try:
            rounds_limit = int(max_rounds)
        except (TypeError, ValueError):
            rounds_limit = DEFAULT_MAX_ROUNDS
        rounds_limit = max(1, min(MAX_ROUNDS_CAP, rounds_limit))
        try:
            seconds_limit = float(max_seconds)
        except (TypeError, ValueError):
            seconds_limit = DEFAULT_MAX_SECONDS
        seconds_limit = max(MIN_MAX_SECONDS, min(MAX_MAX_SECONDS, seconds_limit))

        # A single participant cannot discuss; finish after its first answer.
        single = len(selected) == 1
        if single:
            rounds_limit = 1

        if conversation_id and self.store.get_conversation(conversation_id) is None:
            conversation_id = None
        if conversation_id:
            self.store.set_conversation_mode(conversation_id, "chat")
        conversation_id = conversation_id or self.store.create_conversation(
            title=_title(prompt), mode="chat"
        )
        self.store.add_message(
            conversation_id, Sender.USER.value, None, "prompt", prompt, "done"
        )
        plan = (
            "Chat · "
            + " · ".join(LABELS[sender] for sender in selected)
            + f" · up to {rounds_limit} round(s) · "
            + ("stops on agreement" if stop_on_consensus else "open-ended")
        )
        self.store.add_message(
            conversation_id,
            Sender.ORCHESTRATOR.value,
            None,
            "plan",
            plan,
            "done",
        )

        self.emit(
            "chat_started",
            {
                "conversation_id": conversation_id,
                "prompt": prompt,
                "max_rounds": rounds_limit,
                "max_seconds": seconds_limit,
                "stop_on_consensus": stop_on_consensus,
                "participants": [
                    {"sender": sender.value, "label": LABELS[sender]}
                    for sender in selected
                ],
            },
        )

        error: str | None = None
        if new_chat:
            try:
                await self.provider.new_conversation()
            except asyncio.CancelledError:
                self.store.set_conversation_error(
                    conversation_id, "stopped before the discussion finished"
                )
                raise
            except Exception as exc:  # noqa: BLE001 - reported as a run error
                error = _error_text(exc)
                self.store.set_conversation_error(conversation_id, error)

        latest: dict[Sender, dict] = {}
        first_status: dict[Sender, ChatStatus] = {}
        history: dict[int, list[dict]] = {}
        failed: set[Sender] = set()
        active: list[Sender] = list(selected)
        last_seen: dict[Sender, tuple[ChatStatus, set[str]]] = {}
        stagnant: dict[Sender, int] = {sender: 0 for sender in selected}
        consensus = False
        stop_reason: str | None = None
        deadline = time.monotonic() + seconds_limit
        rounds_done = 0

        for round_no in range(1, rounds_limit + 1):
            if error is not None:
                break
            if self._stop.is_set():
                stop_reason = "manual"
                break
            if time.monotonic() >= deadline:
                stop_reason = "timeout"
                break

            self.emit(
                "chat_round_started",
                {
                    "round": round_no,
                    "max_rounds": rounds_limit,
                    "participants": [sender.value for sender in active],
                },
            )
            round_turns: list[dict] = []
            succeeded: list[Sender] = []

            for sender in list(active):
                if self._stop.is_set():
                    stop_reason = "manual"
                    break
                if time.monotonic() >= deadline:
                    stop_reason = "timeout"
                    break

                stage = Stage(
                    f"r{round_no}-{sender.value}",
                    sender,
                    "chat",
                    f"Round {round_no}",
                )
                message_id = self.store.add_message(
                    conversation_id,
                    sender.value,
                    stage.id,
                    "chat",
                    "",
                    "running",
                    round_no=round_no,
                )
                self.emit(
                    "chat_turn_started",
                    {
                        "round": round_no,
                        "sender": sender.value,
                        "label": LABELS[sender],
                        "message_id": message_id,
                    },
                )

                async def on_progress(
                    text: str, _mid=message_id, _round=round_no, _sender=sender
                ) -> None:
                    self.store.update_message(_mid, content=text)
                    self.emit(
                        "chat_turn_progress",
                        {
                            "round": _round,
                            "sender": _sender.value,
                            "message_id": _mid,
                            "text": text,
                        },
                    )

                turn_prompt = (
                    round_one_prompt(prompt, LABELS[sender])
                    if round_no == 1
                    else discussion_prompt(
                        prompt,
                        LABELS[sender],
                        round_no,
                        format_transcript(history),
                    )
                )
                started = time.monotonic()
                try:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise asyncio.TimeoutError
                    text, seconds = await asyncio.wait_for(
                        self.provider.ask(
                            sender, stage, turn_prompt, on_progress
                        ),
                        timeout=remaining,
                    )
                except asyncio.TimeoutError:
                    self.store.update_message(
                        message_id,
                        status="stopped",
                        seconds=time.monotonic() - started,
                        chat_status=ChatStatus.FAILED.value,
                    )
                    self._cancel_typing()
                    self.emit(
                        "chat_turn_failed",
                        {
                            "round": round_no,
                            "sender": sender.value,
                            "message_id": message_id,
                            "error": "the time limit was reached",
                        },
                    )
                    stop_reason = "timeout"
                    break
                except asyncio.CancelledError:
                    self.store.update_message(
                        message_id,
                        status="stopped",
                        seconds=time.monotonic() - started,
                    )
                    self.store.set_conversation_error(
                        conversation_id, "stopped before the discussion finished"
                    )
                    raise
                except Exception as exc:  # noqa: BLE001 - one model must not end it
                    failure = _error_text(exc)
                    self.store.update_message(
                        message_id,
                        status="error",
                        seconds=time.monotonic() - started,
                        chat_status=ChatStatus.FAILED.value,
                    )
                    failed.add(sender)
                    latest[sender] = {
                        "round": round_no,
                        "text": "",
                        "status": ChatStatus.FAILED,
                        "message_id": message_id,
                    }
                    self.emit(
                        "chat_turn_failed",
                        {
                            "round": round_no,
                            "sender": sender.value,
                            "message_id": message_id,
                            "error": failure,
                        },
                    )
                    continue

                text = text.strip()
                if not text:
                    self.store.update_message(
                        message_id,
                        status="error",
                        seconds=seconds,
                        chat_status=ChatStatus.FAILED.value,
                    )
                    failed.add(sender)
                    latest[sender] = {
                        "round": round_no,
                        "text": "",
                        "status": ChatStatus.FAILED,
                        "message_id": message_id,
                    }
                    self.emit(
                        "chat_turn_failed",
                        {
                            "round": round_no,
                            "sender": sender.value,
                            "message_id": message_id,
                            "error": f"{LABELS[sender]} returned an empty answer",
                        },
                    )
                    continue

                status = parse_status(text)
                if status is None:
                    # Missing format is not agreement. On the first independent
                    # answer we mark COMPLETE (the model answered its own task);
                    # from round 2 on, an unstated position stays unresolved.
                    status = (
                        ChatStatus.COMPLETE
                        if round_no == 1
                        else ChatStatus.NEEDS_INFORMATION
                    )
                first_status.setdefault(sender, status)
                latest[sender] = {
                    "round": round_no,
                    "text": text,
                    "status": status,
                    "message_id": message_id,
                }
                round_turns.append(
                    {
                        "round": round_no,
                        "sender": sender,
                        "text": text,
                        "status": status,
                    }
                )
                succeeded.append(sender)
                self.store.update_message(
                    message_id,
                    content=text,
                    status="done",
                    seconds=seconds,
                    chat_status=status.value,
                )
                self.emit(
                    "chat_turn_finished",
                    {
                        "round": round_no,
                        "sender": sender.value,
                        "label": LABELS[sender],
                        "message_id": message_id,
                        "text": text,
                        "seconds": round(seconds, 1),
                        "status": status.value,
                        "status_label": STATUS_LABELS[status],
                    },
                )

            history[round_no] = round_turns
            rounds_done = round_no

            if stop_reason in ("manual", "timeout"):
                break

            if not succeeded:
                error = (
                    f"no participant produced a turn in round {round_no}"
                    if round_no > 1
                    else "every participant failed before producing a turn"
                )
                stop_reason = "participants_failed"
                break

            # Drop failed participants; the rest keep the discussion alive.
            active = [sender for sender in active if sender in succeeded]

            statuses = {
                sender.value: latest[sender]["status"].value
                for sender in active
                if sender in latest
            }
            consensus = (
                round_no >= 2
                and len(active) >= 2
                and all(
                    latest[sender]["status"] in ACCEPTING for sender in active
                )
            )
            self.emit(
                "chat_status",
                {
                    "round": round_no,
                    "statuses": statuses,
                    "consensus": consensus,
                    "active": [sender.value for sender in active],
                    "failed": [sender.value for sender in failed],
                },
            )

            if consensus and stop_on_consensus and round_no >= 2:
                stop_reason = "consensus"
                break

            # Circular-argument detection: repeated text with an unchanged
            # status across two consecutive rounds means the models are no
            # longer adding information. This is a stop guard, not consensus.
            if round_no >= 2:
                for sender in active:
                    info = latest[sender]
                    words = _words(info["text"])
                    previous = last_seen.get(sender)
                    if (
                        previous is not None
                        and previous[0] is info["status"]
                        and _similar(previous[1], words)
                    ):
                        stagnant[sender] += 1
                    else:
                        stagnant[sender] = 0
                    last_seen[sender] = (info["status"], words)
            if (
                round_no >= 3
                and active
                and all(stagnant[sender] >= 1 for sender in active)
            ):
                stop_reason = "circular"
                self.emit(
                    "chat_circular",
                    {
                        "round": round_no,
                        "participants": [sender.value for sender in active],
                    },
                )
                break

            if round_no >= rounds_limit:
                stop_reason = "max_rounds"
                break

        if stop_reason is None:
            stop_reason = "max_rounds" if rounds_done else "participants_failed"
        if single and stop_reason in ("max_rounds", None):
            stop_reason = "single"

        stopped = stop_reason in ("manual", "timeout")
        status = "error" if error is not None else ("stopped" if stopped else "done")
        if stopped and error is None:
            error = (
                "stopped by the user"
                if stop_reason == "manual"
                else "the time limit was reached before consensus"
            )

        summary = ""
        summary_message_id = None
        if latest:
            summary = build_summary(
                prompt,
                selected,
                latest,
                failed,
                rounds_done,
                stop_reason or "stopped",
                consensus,
            )
            summary_message_id = self.store.add_message(
                conversation_id,
                Sender.ORCHESTRATOR.value,
                None,
                "summary",
                summary,
                "done",
            )
            self.store.finish_conversation(conversation_id, summary)
        if error is not None:
            self.store.set_conversation_error(conversation_id, error)

        self.emit(
            "chat_finished",
            {
                "conversation_id": conversation_id,
                "status": status,
                "stop_reason": stop_reason,
                "error": error,
                "rounds": rounds_done,
                "consensus": consensus,
                "summary": summary,
                "summary_message_id": summary_message_id,
                "failed": [sender.value for sender in failed],
                "participants": [
                    {
                        "sender": sender.value,
                        "label": LABELS[sender],
                        "status": (
                            latest[sender]["status"].value
                            if sender in latest
                            else ChatStatus.FAILED.value
                        ),
                        "status_label": (
                            STATUS_LABELS[latest[sender]["status"]]
                            if sender in latest
                            else STATUS_LABELS[ChatStatus.FAILED]
                        ),
                        "round": (
                            latest[sender]["round"] if sender in latest else None
                        ),
                        "message_id": (
                            latest[sender]["message_id"]
                            if sender in latest
                            else None
                        ),
                    }
                    for sender in selected
                ],
            },
        )
        return {
            "conversation_id": conversation_id,
            "status": status,
            "stop_reason": stop_reason,
            "error": error,
            "rounds": rounds_done,
            "consensus": consensus,
            "failed": [sender.value for sender in failed],
            "summary": summary,
        }

    def _cancel_typing(self) -> None:
        cancel = getattr(self.provider, "cancel_typing", None)
        if callable(cancel):
            try:
                cancel()
            except Exception:  # noqa: BLE001 - best effort
                pass


def unresolved_count(statuses: dict[str, str]) -> int:
    return sum(1 for value in statuses.values() if value in _UNRESOLVED_VALUES)

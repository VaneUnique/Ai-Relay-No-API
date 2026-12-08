"""Browser-free checks of the relay logic: `python -m hub selftest`."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import Any

from .gate import Relay, critique_prompt, revise_prompt
from .jobs import JobManager
from .providers.base import ProviderError, Reply


class FakeProvider:
    def __init__(self, slug: str, label: str, fail: bool = False):
        self.slug = slug
        self.label = label
        self.fail = fail
        self.prompts: list[str] = []
        self.new_chats = 0

    async def new_chat(self) -> None:
        self.new_chats += 1

    async def ask(self, text: str) -> Reply:
        self.prompts.append(text)
        if self.fail:
            raise ProviderError(self.slug, "limit", "quota")
        await asyncio.sleep(0)
        return Reply(self.slug, f"reply-{len(self.prompts)}", 0.0)


def _rig(
    rounds: int = 1,
    approve: bool = False,
    fail: bool = False,
    reuse_chat: bool = True,
):
    jobs = JobManager(Path(tempfile.mkdtemp()))
    providers: dict[str, Any] = {
        "chatgpt": FakeProvider("chatgpt", "OpenAI / ChatGPT", fail),
        "gemini": FakeProvider("gemini", "Google / Gemini"),
    }
    job = jobs.create(
        prompt='json {"a": 1} and {braces}',
        first="chatgpt",
        rounds=rounds,
        approve_each=approve,
        reuse_chat=reuse_chat,
    )
    return jobs, Relay(providers, jobs), job, providers


async def _run() -> int:
    failures = 0

    def check(name: str, ok: bool) -> None:
        nonlocal failures
        failures += 0 if ok else 1
        print(f"{'[ ok ]' if ok else '[fail]'} {name}")

    critique = critique_prompt('{"a": 1} {braces}', "draft {}")
    check("critique prompt keeps braces", '{"a": 1}' in critique and "draft {}" in critique)
    revise = revise_prompt("{x}", "{y}", "{z}")
    check("revise prompt keeps braces", "{x}" in revise and "{z}" in revise)

    jobs, relay, job, _ = _rig(rounds=2)
    await relay.run(job)
    check("rounds=2 completes", job.status == "done" and len(job.turns) == 5)
    check(
        "role order",
        [t["role"] for t in job.turns]
        == ["draft", "critique", "revise", "critique", "revise"],
    )
    check("author goes first", job.turns[0]["provider"] == "chatgpt")
    check("reviewer alternates in", job.turns[1]["provider"] == "gemini")
    stored = jobs.read(job.id)
    check("transcript persisted", stored is not None and stored["status"] == "done")

    jobs, relay, job, _ = _rig(rounds=0)
    await relay.run(job)
    check("rounds=0 is draft only", job.status == "done" and len(job.turns) == 1)

    jobs, relay, job, providers = _rig(rounds=1)
    await relay.run(job)
    check(
        "reuses the open chat by default",
        providers["chatgpt"].new_chats == 0 and providers["gemini"].new_chats == 0,
    )

    jobs, relay, job, providers = _rig(rounds=1, reuse_chat=False)
    await relay.run(job)
    check(
        "starts a fresh chat when reuse is off",
        providers["chatgpt"].new_chats == 1 and providers["gemini"].new_chats == 1,
    )

    jobs, relay, job, _ = _rig(rounds=1, fail=True)
    await relay.run(job)
    check(
        "provider error surfaces",
        job.status == "error" and "quota" in (job.error or ""),
    )

    jobs, relay, job, _ = _rig(rounds=3, approve=True)
    task = asyncio.create_task(relay.run(job))
    gates, last_turns = 0, -1
    for _ in range(20_000):
        if task.done():
            break
        await asyncio.sleep(0)
        if job.status == "waiting" and len(job.turns) != last_turns:
            gates += 1
            last_turns = len(job.turns)
            job.approve_event.set()
    await task
    check(
        "every hop waits for approval",
        gates == len(job.turns) == 7 and job.status == "done",
    )

    jobs, relay, job, _ = _rig(rounds=3, approve=True)
    task = asyncio.create_task(relay.run(job))
    for _ in range(20_000):
        if len(job.turns) >= 1:
            break
        await asyncio.sleep(0)
    job.stop_event.set()
    job.approve_event.set()
    await task
    check("stop releases the gate", job.status == "stopped")

    # A cancelled typing thread must stop before the next character — even if
    # some Chrome window happens to be focused on the test machine.
    from . import wininput

    wininput.cancel_typing()
    try:
        wininput.type_text("x", profile_hint="hubprofile", site="gemini")
        cancelled_raised = False
    except wininput.NotFocused:
        cancelled_raised = True
    check("cancelled typing stops before any keystroke", cancelled_raised)
    wininput.begin_typing()

    # Background mode is opt-in and flows into the launch options.
    from .config import load_settings

    check("background mode defaults off", load_settings().background_mode is False)
    check(
        "background mode override sticks",
        load_settings(background_mode=True).background_mode is True,
    )
    from .providers.base import BaseProvider

    check(
        "cdp compose exists for background mode",
        callable(getattr(BaseProvider, "_compose_cdp", None)),
    )

    return failures


def main() -> int:
    failures = asyncio.run(_run())
    print()
    print("selftest passed." if not failures else f"{failures} check(s) failed.")
    return 1 if failures else 0

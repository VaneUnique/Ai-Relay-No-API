"""The relay gate: draft -> critique -> revise, with a human gate between hops.

Odd hops go to the drafting model, even hops to the reviewer. `rounds` is the
number of critique cycles, so total model messages = 1 + 2 * rounds.
"""

from __future__ import annotations

import asyncio
import logging

from .jobs import Job, JobManager
from .providers.base import BaseProvider, ProviderError

log = logging.getLogger("hub.gate")


def critique_prompt(task: str, draft: str) -> str:
    # Deliberately plain: heavy ALL-CAPS scaffolding makes the consumer web
    # models flaky. f-string, not .format(): drafts contain braces.
    return (
        f"Task: {task}\n\n"
        f"A previous answer was:\n{draft}\n\n"
        "In at most 5 short bullets, say what is wrong or missing. Then give "
        "your own improved answer to the task."
    )


def revise_prompt(task: str, draft: str, critique: str) -> str:
    return (
        f"Task: {task}\n\n"
        f"Your earlier answer was:\n{draft}\n\n"
        f"Another model reviewed it:\n{critique}\n\n"
        "Rewrite your answer, fixing anything the review got right. Reply with "
        "the final answer only."
    )


class Relay:
    def __init__(self, providers: dict[str, BaseProvider], jobs: JobManager):
        self.providers = providers
        self.jobs = jobs
        self._slot = asyncio.Semaphore(1)  # one relay at a time, keeps tabs sane

    @staticmethod
    def other(slug: str) -> str:
        return "gemini" if slug == "chatgpt" else "chatgpt"

    def launch(self, job: Job) -> None:
        job.task = asyncio.create_task(self._guarded(job))

    async def _guarded(self, job: Job) -> None:
        async with self._slot:
            await self.run(job)

    async def run(self, job: Job) -> None:
        author = job.first
        reviewer = self.other(author)
        try:
            job.status = "running"
            job.touch()
            self.jobs.persist(job)

            if not job.reuse_chat:
                await self.providers[author].new_chat()
                await self.providers[reviewer].new_chat()

            draft = await self._hop(job, author, "draft", job.prompt, 0)
            latest = draft["text"]
            if not await self._gate(job):
                return

            for cycle in range(1, job.rounds + 1):
                if job.stopped:
                    return
                critique = await self._hop(
                    job,
                    reviewer,
                    "critique",
                    critique_prompt(job.prompt, latest),
                    cycle,
                )
                if not await self._gate(job):
                    return

                revised = await self._hop(
                    job,
                    author,
                    "revise",
                    revise_prompt(job.prompt, latest, critique["text"]),
                    cycle,
                )
                latest = revised["text"]
                if not await self._gate(job):
                    return

            job.status = "done"
        except ProviderError as exc:
            job.status = "error"
            job.error = exc.message
            log.warning("job %s failed: %s", job.id, exc)
        except asyncio.CancelledError:
            job.status = "stopped"
            log.info("job %s cancelled", job.id)
        except Exception as exc:  # noqa: BLE001 - keep the server alive
            job.status = "error"
            job.error = f"{type(exc).__name__}: {exc}"
            log.exception("job %s crashed", job.id)
        finally:
            if job.stopped and job.status not in ("done", "error"):
                job.status = "stopped"
            job.touch()
            self.jobs.persist(job)

    async def _hop(
        self, job: Job, slug: str, role: str, prompt: str, cycle: int
    ) -> dict:
        if job.stopped:
            raise asyncio.CancelledError
        job.status = "running"
        job.touch()
        provider = self.providers[slug]
        reply = await provider.ask(prompt)
        turn = job.add_turn(
            cycle, slug, provider.label, role, reply.text, reply.seconds
        )
        self.jobs.persist(job)
        return turn

    async def _gate(self, job: Job) -> bool:
        """Return False when the run should stop."""
        if job.stopped:
            return False
        if not job.approve_each:
            return True
        job.approve_event.clear()
        job.status = "waiting"
        job.touch()
        self.jobs.persist(job)
        waiter = asyncio.create_task(job.approve_event.wait())
        stopper = asyncio.create_task(job.stop_event.wait())
        _, pending = await asyncio.wait(
            {waiter, stopper}, return_when=asyncio.FIRST_COMPLETED
        )
        for task in pending:
            task.cancel()
        if job.stopped:
            return False
        job.status = "running"
        job.touch()
        self.jobs.persist(job)
        return True

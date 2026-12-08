"""In-memory jobs plus a JSON transcript per run."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Job:
    prompt: str
    first: str = "chatgpt"
    rounds: int = 1
    approve_each: bool = False
    # Reuse whatever conversation is already open instead of clicking New chat.
    # Starting fresh on every run litters both sidebars with half-finished chats.
    reuse_chat: bool = True
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    status: str = "queued"  # queued|running|waiting|done|error|stopped
    turns: list[dict] = field(default_factory=list)
    error: str | None = None
    created: float = field(default_factory=time.time)
    updated: float = field(default_factory=time.time)
    stop_event: asyncio.Event = field(default_factory=asyncio.Event)
    approve_event: asyncio.Event = field(default_factory=asyncio.Event)
    task: Any = None

    @property
    def stopped(self) -> bool:
        return self.stop_event.is_set()

    def add_turn(
        self,
        round_no: int,
        provider: str,
        label: str,
        role: str,
        text: str,
        seconds: float | None = None,
    ) -> dict:
        turn = {
            "n": len(self.turns) + 1,
            "round": round_no,
            "provider": provider,
            "label": label,
            "role": role,
            "text": text,
            "seconds": None if seconds is None else round(seconds, 1),
            "at": time.time(),
        }
        self.turns.append(turn)
        self.touch()
        return turn

    def touch(self) -> None:
        self.updated = time.time()

    def public(self) -> dict:
        return {
            "id": self.id,
            "prompt": self.prompt,
            "first": self.first,
            "rounds": self.rounds,
            "approve_each": self.approve_each,
            "reuse_chat": self.reuse_chat,
            "status": self.status,
            "turns": self.turns,
            "error": self.error,
            "created": self.created,
            "updated": self.updated,
        }


class JobManager:
    def __init__(self, transcript_dir: Path):
        self.dir = transcript_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.jobs: dict[str, Job] = {}
        self._reconcile()

    def _reconcile(self) -> None:
        """A crash mid-run leaves 'queued'/'running' transcripts that never
        finish, so the UI waits on them forever. Mark them interrupted."""
        for path in self.dir.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if data.get("status") not in ("queued", "running", "waiting"):
                continue
            data["status"] = "error"
            data["finished"] = True
            data["error"] = data.get("error") or (
                "interrupted: the hub stopped while this run was in progress"
            )
            tmp = path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            tmp.replace(path)

    def create(self, **kwargs) -> Job:
        job = Job(**kwargs)
        self.jobs[job.id] = job
        self.persist(job)
        return job

    def get(self, job_id: str) -> Job | None:
        return self.jobs.get(job_id)

    def persist(self, job: Job) -> None:
        payload = job.public()
        payload["finished"] = job.status in ("done", "error", "stopped")
        path = self.dir / f"{job.id}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        tmp.replace(path)

    def history(self, limit: int = 40) -> list[dict]:
        rows = []
        for path in sorted(
            self.dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
        )[:limit]:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            rows.append(
                {
                    "id": data.get("id", path.stem),
                    "prompt": (data.get("prompt") or "")[:120],
                    "status": data.get("status"),
                    "updated": data.get("updated"),
                    "turns": len(data.get("turns") or []),
                }
            )
        return rows

    def read(self, job_id: str) -> dict | None:
        path = self.dir / f"{job_id}.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

"""Local HTTP surface: one page, four endpoints, no auth needed (loopback only)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .browser import BrowserHub
from .config import HUB_DIR, Settings, load_settings
from .gate import Relay
from .jobs import JobManager
from .providers import PROVIDERS, build_all

log = logging.getLogger("hub.server")


class JobIn(BaseModel):
    prompt: str
    first: str = "chatgpt"
    rounds: int = 1
    approve_each: bool = False
    reuse_chat: bool = True


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        hub = BrowserHub(settings)
        jobs = JobManager(settings.transcript_dir)
        providers = build_all(hub, settings)
        app.state.hub = hub
        app.state.jobs = jobs
        app.state.providers = providers
        app.state.relay = Relay(providers, jobs)
        app.state.startup_error = None
        try:
            await hub.start()
        except Exception as exc:  # noqa: BLE001 - report instead of dying
            app.state.startup_error = str(exc)
            log.error("browser did not start: %s", exc)
        try:
            yield
        finally:
            await hub.close()

    app = FastAPI(title="Relay hub", lifespan=lifespan)
    index = HUB_DIR / "static" / "index.html"

    @app.get("/")
    async def home() -> FileResponse:
        return FileResponse(index, media_type="text/html")

    @app.get("/api/state")
    async def state(request: Request) -> dict:
        return {
            "providers": [
                {"slug": slug, "label": cls.label} for slug, cls in PROVIDERS.items()
            ],
            "first": settings.first_provider,
            "rounds": settings.rounds,
            "approve_each": settings.approve_each,
            "reuse_chat": settings.reuse_chat,
            "profile": str(settings.profile_dir),
            "startup_error": request.app.state.startup_error,
        }

    @app.get("/api/health")
    async def health(request: Request) -> dict:
        rows = []
        for slug, provider in request.app.state.providers.items():
            try:
                rows.append(await provider.health())
            except Exception as exc:  # noqa: BLE001
                rows.append(
                    {"provider": slug, "label": provider.label, "error": str(exc)}
                )
        return {"providers": rows}

    @app.post("/api/jobs", status_code=201)
    async def create_job(payload: JobIn, request: Request) -> dict:
        if request.app.state.startup_error:
            raise HTTPException(503, request.app.state.startup_error)
        if not payload.prompt.strip():
            raise HTTPException(400, "prompt is empty")
        if payload.first not in request.app.state.providers:
            raise HTTPException(400, f"first must be one of {list(PROVIDERS)}")
        if not 0 <= payload.rounds <= 5:
            raise HTTPException(400, "rounds must be between 0 and 5")
        job = request.app.state.jobs.create(
            prompt=payload.prompt.strip(),
            first=payload.first,
            rounds=payload.rounds,
            approve_each=payload.approve_each,
            reuse_chat=payload.reuse_chat,
        )
        request.app.state.relay.launch(job)
        return job.public()

    @app.get("/api/jobs/{job_id}")
    async def read_job(job_id: str, request: Request) -> dict:
        job = request.app.state.jobs.get(job_id)
        if job is None:
            stored = request.app.state.jobs.read(job_id)
            if stored is None:
                raise HTTPException(404, "unknown job")
            return stored
        return job.public()

    @app.post("/api/jobs/{job_id}/approve")
    async def approve(job_id: str, request: Request) -> dict:
        job = _job_or_404(request, job_id)
        job.approve_event.set()
        return {"ok": True, "status": job.status}

    @app.post("/api/jobs/{job_id}/stop")
    async def stop(job_id: str, request: Request) -> dict:
        job = _job_or_404(request, job_id)
        job.stop_event.set()
        job.approve_event.set()  # release the gate so it can notice the stop
        return {"ok": True, "status": job.status}

    @app.post("/api/jobs/{job_id}/kill")
    async def kill(job_id: str, request: Request) -> dict:
        job = _job_or_404(request, job_id)
        job.stop_event.set()
        job.approve_event.set()
        if job.task is not None and not job.task.done():
            job.task.cancel()
        return {"ok": True, "status": "stopping"}

    @app.get("/api/history")
    async def history(request: Request) -> dict:
        return {"jobs": request.app.state.jobs.history()}

    @app.post("/api/providers/{slug}/newchat")
    async def new_chat(slug: str, request: Request) -> dict:
        provider = request.app.state.providers.get(slug)
        if provider is None:
            raise HTTPException(404, "unknown provider")
        await provider.new_chat()
        return {"ok": True}

    return app


def _job_or_404(request: Request, job_id: str):
    job = request.app.state.jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "unknown job")
    return job


app = create_app()

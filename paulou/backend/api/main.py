"""FastAPI application (Architecture Spec: backend/api/main.py).

The backend only calls `PaulouPipeline` (Decision Log D13); `core/` and
`stages/` know nothing about it. Run (from the package directory):

    uvicorn backend.api.main:create_default_app --factory --port 8000
"""

import logging
import threading
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.dependencies import AppState, build_rate_limiters
from backend.api.reports import delete_expired
from backend.api.routers import attempts, guide, health, reports, sentences
from backend.api.settings import Settings
from backend.api.store import SentenceStore

if TYPE_CHECKING:
    from pipeline import PaulouPipeline

logger = logging.getLogger("paulou.api")


def _frontend_files():
    """StaticFiles that makes browsers check index.html on every visit (D82).
    Without a Cache-Control header they may keep showing the old app after a
    deployment. The files under assets/ have a hash in their name, so an old
    copy of them is never wrong. Imported here: only the Space needs it."""
    from fastapi.staticfiles import StaticFiles

    class FrontendFiles(StaticFiles):
        def file_response(self, full_path, *args, **kwargs):
            response = super().file_response(full_path, *args, **kwargs)
            if str(full_path).endswith(".html"):
                response.headers["Cache-Control"] = "no-cache"
            return response

    return FrontendFiles


def create_app(
    pipeline: "PaulouPipeline",
    settings: Settings,
    calibrated: bool,
    warm_up: bool = True,
) -> FastAPI:
    """`calibrated` says whether `pipeline.phone_stats` is a real table. The
    warm-up runs in a background thread so the server accepts requests at
    once and `/api/health` reports `warming_up` until the model is loaded."""
    state = AppState(
        pipeline=pipeline,
        settings=settings,
        store=SentenceStore(settings.store_capacity),
        calibrated=calibrated,
        rate_limiters=build_rate_limiters(settings),  # D71
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if warm_up:
            threading.Thread(target=state.warm_up, name="warm-up", daemon=True).start()
        else:
            state.ready.set()
        if settings.reports_enabled:  # D80: nothing is kept longer than promised
            state.background.submit(delete_expired, settings.reports_dir)
        yield
        state.background.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(title="Paulou API", lifespan=lifespan)
    app.state.paulou = state
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    for router in (health.router, sentences.router, attempts.router, guide.router, reports.router):
        app.include_router(router, prefix="/api")
    if settings.static_dir is not None:
        # D75: one container (Hugging Face Space) -- this app also serves the
        # built frontend. Mounted last, so /api/* always reaches the routers.
        # With docker compose, nginx serves the frontend and this stays unset.
        app.mount("/", _frontend_files()(directory=settings.static_dir, html=True), name="frontend")
    return app


def create_default_app() -> FastAPI:
    from backend.api.phone_stats import load_phone_stats
    from backend.api.pipeline_factory import build_pipeline

    logging.basicConfig(level=logging.INFO)
    settings = Settings.from_env()
    calibrated = settings.phone_stats_path is not None
    phone_stats = load_phone_stats(settings.phone_stats_path) if calibrated else {}
    if not calibrated:
        logger.warning(
            "No PAULOU_PHONE_STATS_PATH: scoring uses PLACEHOLDER calibration; "
            "the API reports calibrated=false and no numeric scores (D24, D50, D53)."
        )
    pipeline = build_pipeline(settings, phone_stats)
    return create_app(pipeline, settings, calibrated=calibrated)

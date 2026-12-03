"""Willow AI service: IDM-VTON virtual try-on over REST.

Run:  uvicorn app.main:app --port 8000      (docs at http://localhost:8000/docs)
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import health_router, router
from app.config import Settings, get_settings
from app.engines.base import EngineError, TryOnEngine
from app.engines.factory import create_engine
from app.services.body import PoseDetector
from app.services.catalog import CatalogError, WillowCatalogClient
from app.services.storage import ResultStorage
from app.services.tryon_service import TryOnService, TryOnValidationError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("willow_ai")


def create_app(settings: Settings | None = None, engine: TryOnEngine | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        eng = engine or create_engine(settings)
        log.info("Try-on engine: %s", eng.capabilities().model)
        eng.load()
        app.state.settings = settings
        app.state.tryon_service = TryOnService(
            engine=eng,
            catalog=WillowCatalogClient(settings.willow_api_base_url),
            storage=ResultStorage(settings.output_dir, settings.public_base_url, settings.result_ttl_hours),
            max_upload_bytes=settings.max_upload_mb * 1024 * 1024,
            max_concurrent_jobs=settings.max_concurrent_jobs,
            job_ttl_seconds=settings.result_ttl_hours * 3600,
            clean_garment_background=settings.clean_garment_background,
            keep_rest_of_photo=settings.keep_rest_of_photo,
            pose_detector=PoseDetector(settings.pose_model_path) if settings.long_garment_mask else None,
        )
        yield
        app.state.tryon_service.shutdown()

    app = FastAPI(
        title="Willow AI - Virtual Try-On",
        version="0.1.0",
        description="IDM-VTON powered virtual try-on for Willow products.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(health_router)
    app.include_router(router)

    @app.exception_handler(TryOnValidationError)
    async def _validation(_: Request, exc: TryOnValidationError):
        return JSONResponse(status_code=422, content={"detail": str(exc), "retryable": False})

    @app.exception_handler(CatalogError)
    async def _catalog(_: Request, exc: CatalogError):
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc), "retryable": False})

    @app.exception_handler(EngineError)
    async def _engine(_: Request, exc: EngineError):
        return JSONResponse(
            status_code=503 if exc.retryable else 502,
            content={"detail": str(exc), "retryable": exc.retryable},
        )

    return app


app = create_app()

"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI

from app.api.routes_reasons import router as reasons_router

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    application = FastAPI(title="Member space candidate reasons", version="1.0.0")
    application.include_router(reasons_router, prefix=API_PREFIX)

    @application.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()

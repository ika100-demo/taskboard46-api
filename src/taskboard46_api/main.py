"""FastAPI entry point for taskboard46-api."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse, Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from . import __version__
from .logging_config import configure_logging
from .metrics import MetricsMiddleware
from .tasks.postgres import PostgresTaskStore
from .tasks.router import router as tasks_router
from .tasks.router import storage_unavailable_handler
from .tasks.store import StorageUnavailableError, TaskRepository, get_task_store
from .tracing import configure_tracing, tracing_enabled

configure_logging(level=os.environ.get("LOG_LEVEL", "INFO"))
if tracing_enabled():
    configure_tracing()


class HealthResponse(BaseModel):
    status: str


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url:
        raise RuntimeError("DATABASE_URL is not set")
    store = PostgresTaskStore(database_url)
    store.open()
    app.state.task_store = store
    try:
        yield
    finally:
        store.close()


def create_app() -> FastAPI:
    """Build the application; its lifespan opens the Postgres store."""
    application = FastAPI(title="taskboard46-api", version=__version__, lifespan=_lifespan)
    application.add_middleware(MetricsMiddleware)
    if tracing_enabled():
        FastAPIInstrumentor.instrument_app(application)
    application.add_exception_handler(StorageUnavailableError, storage_unavailable_handler)
    application.include_router(tasks_router)

    @application.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        """Liveness probe: 200 as long as the process is responding."""
        return HealthResponse(status="ok")

    @application.get("/ready", response_model=HealthResponse)
    def ready(store: Annotated[TaskRepository, Depends(get_task_store)]) -> Response:
        """Readiness probe: 200 when the database answers, else 503."""
        if store.ping():
            return JSONResponse({"status": "ready"})
        return JSONResponse({"status": "not ready"}, status_code=503)

    @application.get("/ping")
    def ping() -> dict[str, str]:
        """Simple ping endpoint."""
        return {"pong": "taskboard46-api"}

    @application.get("/metrics")
    def metrics() -> Response:
        """Prometheus scrape endpoint."""
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()

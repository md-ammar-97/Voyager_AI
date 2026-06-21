"""
Voyager AI — FastAPI application entry point.
"""

# ruff: noqa: E402

import logging
import time
import uuid
from contextlib import asynccontextmanager

from dotenv import load_dotenv
load_dotenv()  # populate os.environ from .env before any os.getenv() calls

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db import close_db, init_db
from app.redis_client.plan_state_store import get_redis
from app.api.v1.plans import router as plans_router
from app.api.v1.events import router as events_router
from app.api.v1.group import router as group_router
from app.api.v1.in_trip import router as in_trip_router
from app.api.v1.b2b import router as b2b_router
from app.mcp.server import mcp_router
from app.middleware.api_key_auth import ApiKeyAuthMiddleware

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer(),
        ]
    )
    logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    try:
        await init_db()
        logger.info("database.initialized")
    except Exception as exc:
        logger.warning("database.init_failed", error=str(exc))

    try:
        r = await get_redis()
        await r.ping()
        logger.info("redis.connected")
    except Exception as exc:
        logger.warning("redis.connection_failed", error=str(exc))

    # Start delivery worker
    from app.delivery.service import DeliveryService
    delivery_svc = DeliveryService()
    try:
        await delivery_svc.start()
        logger.info("delivery_service.started")
        app.state.delivery_service = delivery_svc
    except Exception as exc:
        logger.warning("delivery_service.start_failed", error=str(exc))

    yield

    # Stop delivery worker
    if hasattr(app.state, "delivery_service"):
        await app.state.delivery_service.stop()
    await close_db()
    logger.info("shutdown.complete")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Voyager AI",
        description="AI Travel Planner — Multi-Agent System",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.environment != "production" else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(ApiKeyAuthMiddleware)

    # Locale detection middleware
    @app.middleware("http")
    async def locale_middleware(request: Request, call_next):
        from app.i18n.locale import detect_locale
        accept_lang = request.headers.get("Accept-Language")
        locale = detect_locale(accept_language_header=accept_lang)
        request.state.locale = locale
        return await call_next(request)

    # Distributed trace middleware
    @app.middleware("http")
    async def trace_middleware(request: Request, call_next):
        trace_id = request.headers.get("X-Trace-Id") or str(uuid.uuid4())
        request.state.trace_id = trace_id
        t0 = time.monotonic()
        response = await call_next(request)
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        response.headers["X-Trace-Id"] = trace_id
        logger.info(
            "http.request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            elapsed_ms=elapsed_ms,
            trace_id=trace_id,
        )
        return response

    # Global error handler
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.error("unhandled_exception", path=request.url.path, error=str(exc), exc_info=exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "An internal error occurred. Please try again."},
        )

    app.include_router(plans_router)
    app.include_router(events_router)
    app.include_router(group_router)
    app.include_router(in_trip_router)
    app.include_router(b2b_router)
    app.include_router(mcp_router)

    # Patch OpenAPI schema for ChatGPT compatibility at startup
    from app.mcp.openapi_patch import patch_openapi_schema

    @app.on_event("startup")
    async def _patch_openapi() -> None:
        try:
            schema = app.openapi()
            patched = patch_openapi_schema(schema)
            app.openapi_schema = patched
        except Exception as exc:
            logger.warning("openapi_patch.failed", error=str(exc))

    @app.get("/health")
    async def health():
        return {"status": "ok", "version": "0.1.0"}

    return app


app = create_app()

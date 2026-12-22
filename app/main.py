"""FastAPI application factory.   Run:  uvicorn app.main:app --reload      then open  /docs"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import get_settings
from app.deps import Services, build_services
from app.middleware import (
    BodySizeLimitMiddleware,
    RateLimitMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)
from app.routes import ask, feedback, health, ingest, sections, v1
from observability.logging import request_id_var, setup_logging

log = logging.getLogger("app")

DESCRIPTION = """
Ask questions about Indian law in plain English or Hinglish. Answers are built **only** from the indexed Acts
(BNS, BNSS, BSA, Consumer Protection Act, IT Act, RTI Act, Model Tenancy Act) and always carry section citations.
General information, not legal advice.
"""


def create_app(services: Services | None = None) -> FastAPI:
    settings = services.settings if services else get_settings()
    setup_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if getattr(app.state, "services", None) is None:
            app.state.services = build_services(settings)
            log.info("services ready: %d sections", len(app.state.services.docstore))
        yield

    app = FastAPI(title="NyayaSearch API", version=settings.app_version, description=DESCRIPTION, lifespan=lifespan)
    if services:
        app.state.services = services

    # Middleware: the LAST one added is the OUTERMOST (runs first).
    app.add_middleware(BodySizeLimitMiddleware, upload_max_bytes=settings.max_upload_mb * 1_000_000)
    app.add_middleware(RateLimitMiddleware, per_minute=settings.rate_limit_per_minute,
                       trust_proxy_header=settings.trusted_proxy_header, trusted_proxy_hops=settings.trusted_proxy_hops)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                       allow_methods=["GET", "POST"], allow_headers=["*"], expose_headers=["X-Request-ID"])

    for module in (ask, sections, feedback, ingest, health, v1):
        app.include_router(module.router)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        body = {"detail": exc.detail}
        if request.url.path.startswith("/v1"):                       # v1: one error envelope, `detail` kept for old clients
            body["error"] = {"code": exc.status_code, "message": str(exc.detail), "request_id": request_id_var.get()}
        return JSONResponse(body, status_code=exc.status_code, headers=getattr(exc, "headers", None))

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("unhandled error")
        return JSONResponse({"detail": "Internal error", "request_id": request_id_var.get()}, status_code=500)

    return app


app = create_app()

from contextlib import asynccontextmanager
from re import compile as compile_pattern
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.errors import install_error_handlers, logger, render_unexpected_error
from app.db.session import dispose_engine


REQUEST_ID = compile_pattern(r"[A-Za-z0-9._-]{1,80}")


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        yield
    finally:
        dispose_engine()


def create_app() -> FastAPI:
    application = FastAPI(title=settings.app_name, lifespan=lifespan)
    install_error_handlers(application)

    @application.middleware("http")
    async def track_request(request: Request, call_next):
        supplied = request.headers.get("X-Request-ID", "")
        request_id = supplied if REQUEST_ID.fullmatch(supplied) else uuid4().hex
        request.state.request_id = request_id
        try:
            response = await call_next(request)
        except Exception as error:
            response = render_unexpected_error(request, error)

        response.headers["X-Request-ID"] = request_id
        route = request.scope.get("route")
        logger.info(
            "request_id=%s method=%s route=%s status=%d",
            request_id,
            request.method,
            getattr(route, "path", "<unmatched>"),
            response.status_code,
        )
        return response

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    application.include_router(api_router)

    @application.get("/")
    def read_root():
        return {
            "app": settings.app_name,
            "database": "TiDB",
            "api": "/api/v1",
            "docs": "/docs",
        }

    return application


app = create_app()

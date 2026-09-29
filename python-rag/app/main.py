from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.auth.service_jwt import ReplayGuard, ServiceAuthError, ServiceJwtValidator
from app.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    runtime_settings = settings or get_settings()
    application = FastAPI(title="Agent Employee Python RAG", version="0.1.0")
    application.state.jwt_validator = (
        ServiceJwtValidator(runtime_settings, ReplayGuard()) if runtime_settings.jwt_secret else None
    )
    application.state.acknowledgements = {}
    application.include_router(router)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "UP"}

    @application.exception_handler(ServiceAuthError)
    async def service_auth_error_handler(request: Request, exc: ServiceAuthError) -> JSONResponse:
        return JSONResponse(
            status_code=403 if exc.code == "FORBIDDEN" else 400 if exc.code == "INVALID_ARGUMENT" else 401,
            content={
                "request_id": request.headers.get("X-Request-Id", "unknown"),
                "code": exc.code,
                "message": exc.message,
            },
        )

    return application


app = create_app()

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app.api.v1 import auth, health


async def _problem(_: Request, exc: Exception) -> JSONResponse:
    """Errors as RFC 9457 problem+json (plan section 6)."""
    assert isinstance(exc, HTTPException)
    return JSONResponse(
        {"type": "about:blank", "title": exc.detail, "status": exc.status_code},
        status_code=exc.status_code,
        media_type="application/problem+json",
        headers=exc.headers,
    )


def create_app() -> FastAPI:
    app = FastAPI(
        title="Billing Consolidation Portal",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.add_exception_handler(HTTPException, _problem)
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(auth.router, prefix="/api/v1")
    return app

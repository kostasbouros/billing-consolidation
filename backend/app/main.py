from fastapi import FastAPI

from app.api.v1 import health


def create_app() -> FastAPI:
    app = FastAPI(
        title="Billing Consolidation Portal",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.include_router(health.router, prefix="/api/v1")
    return app

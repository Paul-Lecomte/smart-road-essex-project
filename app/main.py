"""
SmartRoad FastAPI Application.

Main entry point for the REST API.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as api_router
from app.core.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    settings = get_settings()

    # Validate required secrets
    warnings = settings.validate_secrets()
    for warning in warnings:
        print(f"WARNING: {warning}")

    # Initialize repository (creates tables, seeds data)
    from app.repositories.sqlite_repository import SQLiteRepository

    repo = SQLiteRepository()
    repo.initialize()

    # Initialize global service instances
    from app.services.advisory_service import get_advisory_service
    from app.services.authentication import get_authentication_service
    from app.services.authorization import get_authorization_service
    from app.services.device_service import get_device_service
    from app.services.security_pipeline import get_security_pipeline
    from app.services.traffic_engine import get_traffic_engine

    get_authentication_service(repo)
    get_authorization_service(repo)
    get_device_service(repo)
    get_security_pipeline(repo)
    get_traffic_engine(repo)
    get_advisory_service(repo)

    print("SmartRoad API started successfully")

    yield

    # Shutdown
    repo.close()
    print("SmartRoad API shut down")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="SmartRoad API",
        description="Secure Traffic Advisory Dashboard API",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # CORS configuration
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.debug else [],  # Restrict in production
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include API router
    app.include_router(api_router)

    return app


# Create the app instance
app = create_app()


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug,
    )

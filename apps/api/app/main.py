from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from .auth import SupabaseVerifier
from .config import Settings
from .profile_routes import router as profile_router
from .riasec_routes import router as riasec_router
from .academic_routes import router as academic_router
from .assessment_routes import router as assessment_router
from .recommendation_routes import router as recommendation_router
from .rag_routes import router as rag_router
from .admin_routes import router as admin_router
from .dashboard_routes import router as dashboard_router


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["ready", "unavailable"]


def create_app(settings: Settings, probe: Callable[[], None] | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if probe is None:
            app.state.engine = create_engine(
                settings.database_url,
                pool_pre_ping=True,
                connect_args={"connect_timeout": 3, "options": "-c statement_timeout=3000"},
            )
        try:
            yield
        finally:
            if probe is None:
                app.state.engine.dispose()

    app = FastAPI(title="CareerNova API", version="0.2.0", lifespan=lifespan)
    app.state.verifier = SupabaseVerifier(settings.supabase_url) if settings.supabase_url else None
    app.state.settings = settings
    app.include_router(profile_router)
    app.include_router(riasec_router)
    app.include_router(assessment_router)
    app.include_router(academic_router)
    app.include_router(recommendation_router)
    app.include_router(rag_router)
    app.include_router(admin_router)
    app.include_router(dashboard_router)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.web_origin],
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.get("/api/v1/health", responses={503: {"model": Health}})
    def health(response: Response) -> Health:
        response.headers["Cache-Control"] = "no-store"
        try:
            if probe is None:
                with app.state.engine.connect() as connection:
                    connection.execute(text("SELECT '[1,2,3]'::vector"))
            else:
                probe()
        except SQLAlchemyError:
            response.status_code = 503
            return Health(status="degraded", database="unavailable")
        return Health(status="ok", database="ready")

    return app


app = create_app(Settings())

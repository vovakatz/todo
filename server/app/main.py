from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app import auth

from app.config import Settings
from app.db import make_engine, make_session_factory, run_migrations
from app.seed import seed_initial_admin


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = make_engine(settings.database_path)
    session_factory = make_session_factory(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        run_migrations(settings.database_path)
        with session_factory.begin() as session:
            seed_initial_admin(session, settings.initial_admin_email)
        yield
        engine.dispose()

    app = FastAPI(title=settings.app_name, lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.oauth = auth.build_oauth(settings)

    app.add_middleware(auth.JsonOnlyMiddleware)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        session_cookie=auth.SESSION_COOKIE,
        max_age=auth.SESSION_MAX_AGE,
        same_site="lax",
        https_only=settings.https,
    )
    app.include_router(auth.router)

    @app.get("/healthz")
    def healthz() -> dict:
        return {"ok": True}

    @app.get("/api/config")
    def config() -> dict:
        return {"app_name": settings.app_name}

    return app

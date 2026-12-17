import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app import auth, events
from app.api import board, cards, columns, members
from app.backup import backup_loop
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
        app.state.broadcaster.attach_loop(asyncio.get_running_loop())
        backups = asyncio.create_task(backup_loop(settings)) if settings.backups_enabled else None
        yield
        if backups:
            backups.cancel()
        engine.dispose()

    app = FastAPI(title=settings.app_name, lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.oauth = auth.build_oauth(settings)
    app.state.broadcaster = events.Broadcaster()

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
    app.include_router(events.router)
    app.include_router(board.router)
    app.include_router(cards.router)
    app.include_router(columns.router)
    app.include_router(members.router)

    @app.get("/healthz")
    def healthz() -> dict:
        return {"ok": True}

    @app.get("/api/config")
    def config() -> dict:
        return {"app_name": settings.app_name}

    if settings.static_dir is not None:
        _serve_web_app(app, settings.static_dir)

    return app


def _serve_web_app(app: FastAPI, static_dir) -> None:
    """Serve the built React app: hashed files under /assets, other files in the
    build folder (favicon), and index.html for every other page (/, /settings)."""
    root = static_dir.resolve()
    index = root / "index.html"
    app.mount("/assets", StaticFiles(directory=root / "assets", check_dir=False), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def web_app(path: str):
        if path.split("/", 1)[0] in ("api", "auth", "healthz"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (root / path).resolve()
        if path and candidate.is_file() and root in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

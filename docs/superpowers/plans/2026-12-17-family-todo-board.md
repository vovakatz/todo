# Family ToDo Board Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the family kanban board in the spec: a FastAPI + SQLite server with Google sign-in, a React board with priority-constrained drag and drop and live updates, shipped as one container for a Synology NAS.

**Architecture:** `server/` is a FastAPI app: sync SQLAlchemy 2 on SQLite, Alembic migrations, Authlib Google OpenID Connect, Starlette signed-cookie sessions, an in-memory Server-Sent Events broadcaster. `web/` is a Vite + React + TypeScript single-page app, built to static files that the server serves. Every database transaction starts with `BEGIN IMMEDIATE`, so a card's version check and its change are atomic.

**Tech Stack:** Python 3.12, uv, FastAPI, uvicorn, SQLAlchemy 2, Alembic, Authlib, pydantic-settings, pytest, anyio; Node 22, React 19, TypeScript, Vite, dnd-kit, Vitest; Docker buildx.

**Spec:** `docs/superpowers/specs/2026-12-17-family-todo-board-design.md`

## Global Constraints

- Repo root `/Users/vladimirkatz/Dev/ToDo`; server code in `server/`, front end in `web/`. Run server commands from `server/` with `uv run`.
- Python 3.12 (`server/.python-version`); Node 22 in the Docker build stage.
- Settings from env (and `server/.env` in dev): `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `SESSION_SECRET` (≥ 32 chars), `BASE_URL`, `INITIAL_ADMIN_EMAIL`, `DATABASE_PATH` (default `/data/todo.db`), `APP_NAME` (default `Family ToDo`). `.env` files are never committed.
- OIDC scopes exactly `openid email profile`; redirect URI is always `{BASE_URL}/auth/callback`, never derived from request headers.
- Session cookie `todo_session`: signed, HttpOnly, SameSite=Lax, Secure when `BASE_URL` starts with `https://`, `Max-Age` 2592000 (30 days), re-sent on every response (rolling).
- SQLite: `journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=5000`, every transaction `BEGIN IMMEDIATE`.
- Timestamps stored as UTC and serialized ISO-8601 with offset; deadlines are `YYYY-MM-DD` dates.
- Exact copy:
  - `VERSION_CONFLICT` = `Your version is outdated, please get the latest version before continuing.`
  - `CARD_DELETED` = `This card was deleted`
  - Not allowed page: `This Google account ({email}) isn't on the family list. Ask an admin to add it.`
- Limits: card title 1–200 chars after strip, single line; description ≤ 5000 chars; column name 1–50 chars after strip.
- Seed data (migration `0001`): columns Backlog (position 0), In Progress (1), Done (2, `counts_as_done`); priorities Urgent rank 1 `#d93025`, High rank 2 `#f29900`, Normal rank 3 color `NULL` `is_default`, Low rank 4 `#9aa0a6`.
- No code path deletes a card row. Members are deactivated, never deleted.
- Exactly one uvicorn worker (the SSE broadcast is in memory); the Dockerfile and compose file say so in a comment.
- SSE: `Content-Type: text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`, heartbeat comment every 25 s.
- POST/PUT/PATCH/DELETE to `/api/*` and `/auth/logout` must have `Content-Type: application/json`, else 415.
- The front end reads priority names, ranks and colors from `/api/board`; nothing in `web/` hard-codes them.
- Each task ends with one commit; messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **A card assigned to a since-removed member is edited** (title only) → the save succeeds, the assignee stays, and the board still shows their name. Test in Task 4.
2. **A deadline viewed west of UTC** → `2026-12-20` shows as Dec 20, never Dec 19, and "overdue" uses the viewer's local today. Tests in Task 9 run under `TZ=America/Los_Angeles`.
3. **A card dropped into an empty column, or into a column that has no cards of its priority** → it lands there without error. Tests in Task 5 (server) and Task 9 (`resolveDrop`).
4. **A phone locked for several minutes, then reopened** → the board refreshes on its own (visibility change plus EventSource reconnect) and doesn't show stale cards. Manual check in Task 10 and in the final checklist.
5. **Long unbroken text in a title or description** (a pasted URL, a 200-character word) → it wraps inside the card and dialog on a 360 px wide screen, and the page never scrolls sideways because of it. Manual checks in Tasks 10 and 11.

---

### Task 1: Repository, server skeleton, database and migrations

**Files:**
- Create: `.gitignore`, `README.md`, `server/pyproject.toml`, `server/.python-version`, `server/alembic.ini`, `server/migrations/env.py`, `server/migrations/script.py.mako`, `server/migrations/versions/0001_initial.py`, `server/app/__init__.py`, `server/app/config.py`, `server/app/db.py`, `server/app/models.py`, `server/app/seed.py`, `server/app/main.py`
- Test: `server/tests/conftest.py`, `server/tests/test_foundation.py`

**Interfaces:**
- Produces:
  - `app.config.Settings(BaseSettings)`, env file `.env`, `extra="ignore"`. Fields: `google_client_id: str`, `google_client_secret: str`, `session_secret: str` (min 32), `base_url: str` (trailing `/` stripped), `initial_admin_email: str | None = None`, `database_path: Path = Path("/data/todo.db")`, `app_name: str = "Family ToDo"`, `static_dir: Path | None = None`, `backups_enabled: bool = True`, `backup_keep: int = 14`, `sse_heartbeat_seconds: float = 25.0`. Properties: `https -> bool`, `backup_dir -> Path` (= `database_path.parent / "backups"`).
  - `app.db`: `make_engine(database_path: Path) -> Engine`, `make_session_factory(engine: Engine) -> sessionmaker[Session]`, `get_db(request: Request) -> Iterator[Session]` (FastAPI dependency; uses `request.app.state.session_factory`; routes call `db.commit()` themselves; the session is closed at teardown), `utcnow() -> datetime` (aware UTC), `run_migrations(database_path: Path) -> None`. Because every transaction takes the write lock, tests must never call the app while holding a `dbs.begin()` block open.
  - `app.models`: `Base`, `UtcDateTime` (TypeDecorator: stores naive UTC, returns aware UTC), and models:
    - `Member` (`members`): `id`, `email` (unique), `display_name`, `avatar_url` (nullable), `is_admin`, `active`, `created_at`, `last_login_at` (nullable).
    - `Priority` (`priorities`): `id`, `name`, `rank` (unique), `color` (nullable), `is_default`.
    - `BoardColumn` (`board_columns`): `id`, `name`, `position`, `counts_as_done`.
    - `Card` (`cards`): `id`, `title`, `description` (nullable), `deadline` (Date, nullable), `priority_id`, `assignee_id` (nullable), `column_id`, `position`, `version` (default 1), `created_by_id`, `created_at`, `updated_at`, `deleted_at` (nullable), `deleted_by_id` (nullable). Foreign keys to `members`, `priorities` and `board_columns`, plus index `ix_cards_group (column_id, priority_id, position)`.
  - `app.seed.seed_initial_admin(db: Session, email: str | None) -> Member | None`. Inserts an active admin (email stripped and lower-cased, `display_name` = local part) only when `members` is empty; otherwise returns `None`.
  - `app.main.create_app(settings: Settings | None = None) -> FastAPI`. `settings=None` means `Settings()`. Sets `app.state.settings`, `.engine` and `.session_factory`. The lifespan runs `run_migrations` and then `seed_initial_admin`. Routes: `GET /healthz` → `{"ok": true}`, `GET /api/config` → `{"app_name": ...}`.
  - `tests/conftest.py` fixtures:
    - `settings` (`Settings(_env_file=None, google_client_id="cid", google_client_secret="secret", session_secret="s"*40, base_url="https://testserver", initial_admin_email="admin@example.com", database_path=tmp_path/"todo.db", backups_enabled=False, sse_heartbeat_seconds=0.05)`)
    - `app`
    - `client` (a `TestClient(app, base_url="https://testserver", headers={"Content-Type": "application/json"})` used as a context manager)
    - `dbs` (= `app.state.session_factory`; tests use `with dbs.begin() as s:`)
    - `anyio_backend` → `"asyncio"`

- [ ] **Step 1: Initialize the repo and the server project**

```bash
cd /Users/vladimirkatz/Dev/ToDo && git init -b main
mkdir -p server && cd server && uv init --bare --python 3.12 && echo 3.12 > .python-version
uv add fastapi "uvicorn[standard]" authlib httpx itsdangerous "sqlalchemy>=2" alembic pydantic-settings email-validator
uv add --dev pytest anyio
```

`.gitignore`: `.env`, `**/.venv/`, `web/node_modules/`, `web/dist/`, `*.db`, `*.db-wal`, `*.db-shm`, `__pycache__/`, `server/data/`, `*.tar`. Add `[tool.pytest.ini_options] testpaths = ["tests"]` to `pyproject.toml`.

- [ ] **Step 2: Write the failing tests** in `server/tests/test_foundation.py`

```python
def test_seeded_columns_and_priorities(client, dbs):
    with dbs.begin() as s:
        cols = s.scalars(select(BoardColumn).order_by(BoardColumn.position)).all()
        assert [(c.name, c.position, c.counts_as_done) for c in cols] == [
            ("Backlog", 0, False), ("In Progress", 1, False), ("Done", 2, True)]
        prios = s.scalars(select(Priority).order_by(Priority.rank)).all()
        assert [(p.name, p.rank, p.color, p.is_default) for p in prios] == [
            ("Urgent", 1, "#d93025", False), ("High", 2, "#f29900", False),
            ("Normal", 3, None, True), ("Low", 4, "#9aa0a6", False)]

def test_initial_admin_seeded_once(client, dbs):
    with dbs.begin() as s:
        assert [(m.email, m.is_admin, m.active, m.display_name)
                for m in s.scalars(select(Member))] == [("admin@example.com", True, True, "admin")]
        assert seed_initial_admin(s, "other@example.com") is None

def test_seed_normalizes_email(tmp_path):
    run_migrations(tmp_path / "x.db")
    factory = make_session_factory(make_engine(tmp_path / "x.db"))
    with factory.begin() as s:
        assert seed_initial_admin(s, "  Mom@Gmail.COM ").email == "mom@gmail.com"

def test_sqlite_pragmas(client, dbs):
    with dbs.begin() as s:
        assert s.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert s.execute(text("PRAGMA foreign_keys")).scalar() == 1

def test_datetimes_come_back_utc_aware(client, dbs):
    with dbs.begin() as s:
        assert s.scalars(select(Member)).one().created_at.tzinfo == timezone.utc

def test_healthz_and_config(client):
    assert client.get("/healthz").json() == {"ok": True}
    assert client.get("/api/config").json() == {"app_name": "Family ToDo"}
```

- [ ] **Step 3: Run the tests to confirm they fail**

Run: `cd server && uv run pytest -q`
Expected: FAIL (`ModuleNotFoundError: No module named 'app'` or similar).

- [ ] **Step 4: Implement config, db, models, migration, seed and `create_app`**

`make_engine`: set the pragmas in a `connect` event listener, and follow SQLAlchemy's pysqlite recipe for transactions: set `dbapi_connection.isolation_level = None` on connect, then run `exec_driver_sql("BEGIN IMMEDIATE")` in the engine's `begin` event. `run_migrations`: build an Alembic `Config` in code, with `script_location` set to the `migrations` folder next to the `app` package and `sqlalchemy.url` pointing at the file, then call `command.upgrade(cfg, "head")`. Use `render_as_batch=True` in `env.py`. Migration `0001` creates the four tables and the index, and inserts the seed rows listed in Global Constraints.

- [ ] **Step 5: Run the tests to confirm they pass**

Run: `cd server && uv run pytest -q`
Expected: 6 passed.

- [ ] **Step 6: Commit** (include the spec and this plan)

```bash
git add .gitignore README.md server docs
git commit -m "feat: server skeleton, SQLite models and initial migration"
```

---

### Task 2: Google sign-in, sessions and access control

**Files:**
- Create: `server/app/auth.py`, `server/app/api/__init__.py`, `server/app/api/schemas.py`, `server/.env.example`, `docs/DEPLOY.md` (section 1, Google Cloud setup)
- Modify: `server/app/main.py`, `server/tests/conftest.py`
- Test: `server/tests/test_auth.py`

**Interfaces:**
- Consumes: `Settings`, `get_db`, `Member`, `utcnow` (Task 1).
- Produces:
  - `app.api.schemas.MemberOut`: `id: int`, `email: str`, `display_name: str`, `avatar_url: str | None`, `is_admin: bool`, `active: bool`, `last_login_at: datetime | None` (`from_attributes=True`).
  - `app.auth.build_oauth(settings: Settings) -> OAuth`. Registers client `google` with `server_metadata_url="https://accounts.google.com/.well-known/openid-configuration"` and scope `openid email profile`. Stored on `app.state.oauth`.
  - `app.auth.display_name_from_claims(claims: Mapping[str, Any]) -> str` returns `given_name`, else `name`, else the email's local part.
  - `app.auth.sign_in_from_google(db: Session, claims: Mapping[str, Any]) -> Member | None`. Returns `None` unless `email_verified` is true and the lower-cased email matches an active member. On success, updates `display_name`, `avatar_url` (from `picture`) and `last_login_at`.
  - `app.auth.current_member(request: Request, db: Session = Depends(get_db)) -> Member` raises 401 `{"detail": "Not signed in"}`. If the session's member is missing or inactive, it also clears the session.
  - `app.auth.require_admin(member: Member = Depends(current_member)) -> Member` raises 403 `{"detail": "Admins only"}`.
  - `app.auth.router`:
    - `GET /auth/login`: `authorize_redirect(request, f"{base_url}/auth/callback")`.
    - `GET /auth/callback`: on success, sets `session["member_id"]` and returns 302 to `/`. If the member isn't allowed, returns 403 HTML with the not-allowed copy (email HTML-escaped) and a link to `/auth/login`. On `OAuthError`, returns 400 HTML "Sign-in failed." with a retry link.
    - `POST /auth/logout`: clears the session and returns 204.
  - `GET /api/me` → `MemberOut`.
  - `app.auth.JsonOnlyMiddleware` (pure ASGI) returns 415 `{"detail": "Use application/json"}`. Middleware order in `create_app`: SessionMiddleware (`session_cookie="todo_session"`, `max_age=2592000`, `same_site="lax"`, `https_only=settings.https`), then `JsonOnlyMiddleware`.
  - conftest additions:
    - `login(client, email, **claims) -> Response`: monkeypatches `app.state.oauth.google.authorize_access_token` to return `{"userinfo": {"email": email, "email_verified": True, **claims}}`, then calls `GET /auth/callback` without following redirects.
    - `add_member(email, *, is_admin=False, active=True) -> int`
    - `new_client() -> TestClient`: same app, same base URL and headers, no lifespan.
    - `as_member(email, *, is_admin=False) -> TestClient`: adds the member if missing, then returns a signed-in `new_client()`.
    - `admin_client`: `client` signed in as `admin@example.com`.

- [ ] **Step 1: Write the failing tests** in `server/tests/test_auth.py`

```python
def test_api_requires_sign_in(client):
    assert client.get("/api/me").status_code == 401

def test_login_uses_base_url_redirect(client, app, monkeypatch):
    seen = {}
    async def fake(request, redirect_uri): seen["uri"] = redirect_uri; return RedirectResponse("https://accounts.google.com/x")
    monkeypatch.setattr(app.state.oauth.google, "authorize_redirect", fake)
    client.get("/auth/login", follow_redirects=False)
    assert seen["uri"] == "https://testserver/auth/callback"

def test_allowed_member_signs_in(client, login):
    r = login(client, "Admin@Example.com", given_name="Vova", picture="https://p/x.jpg")
    assert r.status_code == 302 and r.headers["location"] == "/"
    me = client.get("/api/me").json()
    assert (me["email"], me["display_name"], me["avatar_url"]) == ("admin@example.com", "Vova", "https://p/x.jpg")
    assert me["last_login_at"] is not None

def test_session_cookie_flags(client, login):
    cookie = login(client, "admin@example.com").headers["set-cookie"].lower()
    assert all(f in cookie for f in ("todo_session=", "httponly", "samesite=lax", "secure", "max-age=2592000"))

def test_stranger_gets_friendly_403(client, login):
    r = login(client, "stranger@example.com")
    assert r.status_code == 403 and "stranger@example.com" in r.text and "family list" in r.text
    assert client.get("/api/me").status_code == 401

def test_unverified_email_rejected(client, login):
    assert login(client, "admin@example.com", email_verified=False).status_code == 403

def test_inactive_member_rejected(client, login, add_member):
    add_member("kid@example.com", active=False)
    assert login(client, "kid@example.com").status_code == 403

def test_display_name_fallbacks():
    assert display_name_from_claims({"given_name": "Anna", "name": "Anna K", "email": "a@x.com"}) == "Anna"
    assert display_name_from_claims({"name": "Anna K", "email": "a@x.com"}) == "Anna K"
    assert display_name_from_claims({"email": "anna.k@x.com"}) == "anna.k"

def test_deactivation_signs_member_out(as_member, dbs):
    mom = as_member("mom@example.com")
    assert mom.get("/api/me").status_code == 200
    with dbs.begin() as s: s.scalars(select(Member).filter_by(email="mom@example.com")).one().active = False
    assert mom.get("/api/me").status_code == 401
    with dbs.begin() as s: s.scalars(select(Member).filter_by(email="mom@example.com")).one().active = True
    assert mom.get("/api/me").status_code == 401   # session was cleared

def test_logout(admin_client):
    assert admin_client.post("/auth/logout", json={}).status_code == 204
    assert admin_client.get("/api/me").status_code == 401

def test_mutations_require_json(admin_client):
    r = admin_client.post("/auth/logout", content="x", headers={"Content-Type": "text/plain"})
    assert r.status_code == 415
```

- [ ] **Step 2: Run the tests to confirm they fail**

Run: `cd server && uv run pytest tests/test_auth.py -q`
Expected: FAIL (import errors or 404s).

- [ ] **Step 3: Implement `app/auth.py` and `app/api/schemas.py`, and wire them into `create_app`**

- [ ] **Step 4: Write `server/.env.example` and `docs/DEPLOY.md` §1 "Google sign-in key"**

`.env.example` lists every setting from Global Constraints. Its comments: generate `SESSION_SECRET` with `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`. Dev values: `BASE_URL=http://localhost:5173`, `DATABASE_PATH=./data/dev.db`.

DEPLOY.md §1, click by click in Google Cloud Console:
1. Create a project.
2. Google Auth Platform → Branding: set the app name and support email.
3. Audience: External, then **Publish app**. Basic sign-in scopes need no review. In Testing mode, every family member would also have to be added as a test user.
4. Clients → Create client → Web application. Authorized redirect URIs: `https://todo.vova.synology.me/auth/callback`, `http://localhost:5173/auth/callback` (dev with Vite) and `http://localhost:8000/auth/callback` (a local container).
5. Copy the client ID and secret into `.env`.

- [ ] **Step 5: Run all server tests**

Run: `cd server && uv run pytest -q`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add server docs/DEPLOY.md
git commit -m "feat: Google sign-in with family allow-list and sessions"
```

---

### Task 3: Live-update broadcaster and SSE stream

**Files:**
- Create: `server/app/events.py`
- Modify: `server/app/main.py` (`app.state.broadcaster`; the lifespan calls `attach_loop(asyncio.get_running_loop())`; include the router)
- Test: `server/tests/test_events.py`

**Interfaces:**
- Consumes: `current_member` (Task 2).
- Produces:
  - `Broadcaster`:
    - `attach_loop(loop: asyncio.AbstractEventLoop) -> None`
    - `subscribe() -> asyncio.Queue[str]`
    - `unsubscribe(q: asyncio.Queue[str]) -> None`
    - `publish(event: str = "board-changed") -> None`: safe from any thread (uses `loop.call_soon_threadsafe`); does nothing before `attach_loop`.
  - `async def event_stream(queue, is_disconnected: Callable[[], Awaitable[bool]], heartbeat_seconds: float) -> AsyncIterator[str]`:
    - yields `": connected\n\n"` first
    - then `f"event: {name}\ndata: {{}}\n\n"` for each queued event
    - or `": ping\n\n"` when `heartbeat_seconds` pass with no event
    - stops once `is_disconnected()` returns true
  - `SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}`
  - `notify_board_changed(request: Request) -> None` calls `request.app.state.broadcaster.publish()`.
  - `GET /api/events`: a `StreamingResponse` with `media_type="text/event-stream"`, `headers=SSE_HEADERS` and heartbeat from settings. It unsubscribes in `finally`. **Important:** this route must not use the `get_db` dependency, because every transaction takes SQLite's write lock (`BEGIN IMMEDIATE`), and a session held open for the life of the stream would block every write. Instead, it checks the signed-in member with its own short session (`with request.app.state.session_factory.begin() as s:`) before streaming, and returns 401 the same way `current_member` does.

- [ ] **Step 1: Write the failing tests** in `server/tests/test_events.py`

```python
async def never(): return False
async def always(): return True

@pytest.mark.anyio
async def test_stream_delivers_published_events():
    b = Broadcaster(); b.attach_loop(asyncio.get_running_loop()); q = b.subscribe()
    gen = event_stream(q, never, heartbeat_seconds=5)
    assert await anext(gen) == ": connected\n\n"
    b.publish()
    assert await anext(gen) == "event: board-changed\ndata: {}\n\n"

@pytest.mark.anyio
async def test_stream_sends_heartbeat():
    b = Broadcaster(); b.attach_loop(asyncio.get_running_loop())
    gen = event_stream(b.subscribe(), never, heartbeat_seconds=0.01)
    await anext(gen)
    assert await anext(gen) == ": ping\n\n"

@pytest.mark.anyio
async def test_publish_from_worker_thread():
    b = Broadcaster(); b.attach_loop(asyncio.get_running_loop()); q = b.subscribe()
    await asyncio.to_thread(b.publish)
    assert await asyncio.wait_for(q.get(), 1) == "board-changed"

@pytest.mark.anyio
async def test_stream_stops_when_client_disconnects():
    b = Broadcaster(); b.attach_loop(asyncio.get_running_loop())
    gen = event_stream(b.subscribe(), always, heartbeat_seconds=0.01)
    await anext(gen)
    with pytest.raises(StopAsyncIteration): await anext(gen)

def test_events_require_sign_in(client):
    assert client.get("/api/events").status_code == 401

def test_sse_headers():
    assert SSE_HEADERS == {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
```

- [ ] **Step 2: Run the tests to confirm they fail**

Run: `cd server && uv run pytest tests/test_events.py -q`
Expected: FAIL (ImportError).

- [ ] **Step 3: Implement `app/events.py` and wire it into `create_app`**

- [ ] **Step 4: Run all server tests**

Run: `cd server && uv run pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add server && git commit -m "feat: SSE broadcaster for live board updates"
```

---

### Task 4: Board read, and card create/read/edit/delete with versions

**Files:**
- Create: `server/app/api/board.py`, `server/app/api/cards.py`, `server/app/ordering.py`
- Modify: `server/app/api/schemas.py`, `server/app/main.py`, `server/tests/conftest.py`
- Test: `server/tests/test_cards.py`

**Interfaces:**
- Consumes: `current_member`, `MemberOut` (Task 2); `notify_board_changed` (Task 3); models and `utcnow` (Task 1).
- Produces:
  - Schemas:
    - `PriorityOut{id, name, rank, color: str | None, is_default}`
    - `ColumnOut{id, name, position, counts_as_done}`
    - `CardOut{id, title, description: str | None, deadline: date | None, priority_id, assignee_id: int | None, column_id, position, version, created_by_id, created_at: datetime}`
    - `BoardOut{columns: list[ColumnOut], priorities: list[PriorityOut], members: list[MemberOut], cards: list[CardOut]}`
    - `CardCreate{title: str, description: str | None = None, deadline: date | None = None, priority_id: int | None = None, assignee_id: int | None = None, column_id: int}`
    - `CardUpdate{version: int, title, description, deadline, priority_id, assignee_id, column_id}`: all optional. Use `model_fields_set` to tell "absent" from `null`. `null` clears `description`, `deadline` and `assignee_id`; `null` for `title`, `priority_id` or `column_id` → 422.
    - Validators: title stripped, 1–200 chars, no `\n` or `\r`. Description `""` becomes `None`; max 5000.
  - `app.ordering`:
    - `group_cards(db: Session, column_id: int, priority_id: int, exclude_id: int | None = None) -> list[Card]`: non-deleted cards, ordered by `position`, then `id`.
    - `place_at_bottom(db: Session, card: Card, column_id: int, priority_id: int) -> None`: sets `column_id`, `priority_id` and `position` = (max in group) + 1.
  - `app.api.cards`:
    - `VERSION_CONFLICT`, `CARD_DELETED` (exact copy from Global Constraints)
    - `load_card_for_change(db: Session, card_id: int, version: int) -> Card`: 404 `"Card not found"` for an unknown id, 404 `CARD_DELETED` for a deleted card, 409 `VERSION_CONFLICT` when the version differs.
    - `bump(card: Card) -> None`: `version += 1`, `updated_at = utcnow()`.
  - Routes (all require `current_member`; every mutation commits, then calls `notify_board_changed`):
    - `GET /api/board` → `BoardOut`. Columns ordered by position; priorities by rank; cards that aren't deleted, ordered by column position, then priority rank, then position, then id. Members: active members plus any member referenced as assignee or creator by a card that isn't deleted.
    - `GET /api/cards/{id}` → `CardOut` (404 rules as above).
    - `POST /api/cards` → 201 `CardOut`: `version` 1, default priority when omitted, `created_by` = the signed-in member, placed with `place_at_bottom`.
    - `PATCH /api/cards/{id}` → `CardOut`. If the priority or column changes, the card goes to `place_at_bottom` of its new group. Then `bump`.
    - `DELETE /api/cards/{id}?version=N` → 204. Sets `deleted_at` and `deleted_by_id`, then `bump`.
    - Validation (422): an assignee is checked only when `assignee_id` is in the request, and must be an active member (`"Assignee must be an active family member"`). Column and priority must exist.
  - conftest additions:
    - `cols` (name → id)
    - `prios` (name → id)
    - `make_card(client, title, column="Backlog", priority="Normal", **fields) -> dict`
    - `titles(client, column="Backlog") -> list[str]` (board order)

- [ ] **Step 1: Write the failing tests** in `server/tests/test_cards.py`

```python
def test_empty_board(admin_client):
    b = admin_client.get("/api/board").json()
    assert [c["name"] for c in b["columns"]] == ["Backlog", "In Progress", "Done"]
    assert [p["rank"] for p in b["priorities"]] == [1, 2, 3, 4]
    assert [m["email"] for m in b["members"]] == ["admin@example.com"] and b["cards"] == []

def test_create_card_defaults(admin_client, make_card, prios):
    c = make_card(admin_client, "  Fix garage door ")
    me = admin_client.get("/api/me").json()
    assert (c["title"], c["version"], c["priority_id"], c["assignee_id"], c["created_by_id"]) == \
           ("Fix garage door", 1, prios["Normal"], None, me["id"])
    assert datetime.fromisoformat(c["created_at"]).tzinfo is not None

@pytest.mark.parametrize("bad", [{"title": ""}, {"title": "a" * 201}, {"title": "a\nb"},
                                 {"title": "ok", "description": "x" * 5001}, {"title": "ok", "column_id": 999}])
def test_create_validation(admin_client, cols, bad):
    assert admin_client.post("/api/cards", json={"column_id": cols["Backlog"], **bad}).status_code == 422

def test_create_rejects_inactive_assignee(admin_client, add_member, cols):
    kid = add_member("kid@example.com", active=False)
    r = admin_client.post("/api/cards", json={"title": "x", "column_id": cols["Backlog"], "assignee_id": kid})
    assert r.status_code == 422

def test_new_cards_go_to_bottom_of_their_group(admin_client, make_card, titles):
    make_card(admin_client, "A"); make_card(admin_client, "B"); make_card(admin_client, "U", priority="Urgent")
    assert titles(admin_client) == ["U", "A", "B"]

def test_edit_bumps_version(admin_client, make_card):
    c = make_card(admin_client, "Old")
    r = admin_client.patch(f"/api/cards/{c['id']}", json={"version": 1, "title": "New"})
    assert r.status_code == 200 and r.json()["version"] == 2
    assert admin_client.get(f"/api/cards/{c['id']}").json()["title"] == "New"

def test_second_save_from_same_version_is_refused(admin_client, as_member, make_card):
    c = make_card(admin_client, "Shared"); mom = as_member("mom@example.com")
    assert admin_client.patch(f"/api/cards/{c['id']}", json={"version": 1, "title": "Mine"}).status_code == 200
    r = mom.patch(f"/api/cards/{c['id']}", json={"version": 1, "title": "Hers"})
    assert r.status_code == 409 and r.json()["detail"] == VERSION_CONFLICT
    assert mom.get(f"/api/cards/{c['id']}").json()["title"] == "Mine"

def test_null_clears_optional_fields_only(admin_client, make_card):
    c = make_card(admin_client, "x", description="d", deadline="2026-12-20")
    r = admin_client.patch(f"/api/cards/{c['id']}", json={"version": 1, "description": None, "deadline": None})
    assert (r.json()["description"], r.json()["deadline"]) == (None, None)
    assert admin_client.patch(f"/api/cards/{c['id']}", json={"version": 2, "title": None}).status_code == 422

def test_priority_change_goes_to_bottom_of_new_group(admin_client, make_card, titles, prios):
    make_card(admin_client, "H1", priority="High"); make_card(admin_client, "H2", priority="High")
    n1 = make_card(admin_client, "N1")
    admin_client.patch(f"/api/cards/{n1['id']}", json={"version": 1, "priority_id": prios["High"]})
    assert titles(admin_client) == ["H1", "H2", "N1"]

def test_column_change_goes_to_bottom_of_group(admin_client, make_card, titles, cols):
    make_card(admin_client, "X", column="In Progress"); c = make_card(admin_client, "C")
    r = admin_client.patch(f"/api/cards/{c['id']}", json={"version": 1, "column_id": cols["In Progress"]})
    assert r.json()["version"] == 2 and titles(admin_client, "In Progress") == ["X", "C"]

def test_editing_card_of_removed_assignee(admin_client, add_member, make_card, dbs):   # Review Focus 1
    mom = add_member("mom@example.com"); c = make_card(admin_client, "x", assignee_id=mom)
    with dbs.begin() as s: s.get(Member, mom).active = False
    r = admin_client.patch(f"/api/cards/{c['id']}", json={"version": 1, "title": "y"})
    assert r.status_code == 200 and r.json()["assignee_id"] == mom
    members = admin_client.get("/api/board").json()["members"]
    assert any(m["id"] == mom and m["active"] is False for m in members)

def test_soft_delete(admin_client, make_card, dbs):
    c = make_card(admin_client, "Gone"); me = admin_client.get("/api/me").json()
    assert admin_client.delete(f"/api/cards/{c['id']}?version=1").status_code == 204
    with dbs.begin() as s:
        row = s.get(Card, c["id"])
        assert row.deleted_at is not None and row.deleted_by_id == me["id"] and row.version == 2
    assert admin_client.get("/api/board").json()["cards"] == []
    for r in (admin_client.get(f"/api/cards/{c['id']}"),
              admin_client.patch(f"/api/cards/{c['id']}", json={"version": 2, "title": "z"})):
        assert r.status_code == 404 and r.json()["detail"] == CARD_DELETED

def test_stale_delete_refused(admin_client, make_card):
    c = make_card(admin_client, "x")
    admin_client.patch(f"/api/cards/{c['id']}", json={"version": 1, "title": "y"})
    assert admin_client.delete(f"/api/cards/{c['id']}?version=1").status_code == 409
    assert len(admin_client.get("/api/board").json()["cards"]) == 1

def test_mutations_notify(admin_client, app, make_card, monkeypatch):
    calls = []; monkeypatch.setattr(app.state.broadcaster, "publish", lambda *a: calls.append(1))
    c = make_card(admin_client, "x")
    admin_client.patch(f"/api/cards/{c['id']}", json={"version": 1, "title": "y"})
    admin_client.delete(f"/api/cards/{c['id']}?version=2")
    assert len(calls) == 3
```

- [ ] **Step 2: Run the tests to confirm they fail**

Run: `cd server && uv run pytest tests/test_cards.py -q`
Expected: FAIL (404 on `/api/board`, ImportError).

- [ ] **Step 3: Implement the schemas, `app/ordering.py` (`group_cards`, `place_at_bottom`), `app/api/board.py` and `app/api/cards.py`, and register the routers**

- [ ] **Step 4: Run all server tests**

Run: `cd server && uv run pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add server && git commit -m "feat: board and card API with versions and soft delete"
```

---

### Task 5: Dragging cards (move endpoint and priority-group rules)

**Files:**
- Modify: `server/app/ordering.py`, `server/app/api/cards.py`, `server/app/api/schemas.py`
- Test: `server/tests/test_move.py`

**Interfaces:**
- Consumes: `group_cards`, `load_card_for_change`, `bump`, `notify_board_changed` (Tasks 3–4).
- Produces:
  - `CardMove{version: int, column_id: int, before_card_id: int | None = None}`
  - `app.ordering.place_before(db: Session, card: Card, column_id: int, before_card_id: int | None) -> None`. Raises `ValueError` when `before_card_id` is the card itself, or a card that is deleted or in another column (the route maps this to 422). Rule:

    ```
    group  = group_cards(db, column_id, card.priority_id, exclude_id=card.id)
    target = before card or None
    index  = len(group)              if target is None                         # bottom of own group
           = group.index(target)     if target.priority_id == card.priority_id
           = 0                       if rank(target) < rank(card)              # dropped among higher priority → top of own group
           = len(group)              otherwise                                 # dropped among lower priority → bottom of own group
    insert card at index, set card.column_id, renumber the group 0..n-1
    (neighbors' positions only; their versions are NOT bumped)
    ```
  - `POST /api/cards/{id}/move` → `CardOut`: `load_card_for_change`, then `place_before`, `bump`, commit, notify.

- [ ] **Step 1: Write the failing tests** in `server/tests/test_move.py`. A fixture `backlog` creates, in order, U1 (Urgent), H1, H2 (High), N1, N2, N3 (Normal) and L1 (Low) in Backlog, and returns title → card dict. A helper `move(client, card, column_id, before=None)` posts with the card's current version.

```python
def test_reorder_within_group_bumps_only_moved_card(admin_client, backlog, titles, cols):
    move(admin_client, backlog["N3"], cols["Backlog"], before=backlog["N1"]["id"])
    assert titles(admin_client) == ["U1", "H1", "H2", "N3", "N1", "N2", "L1"]
    versions = {c["title"]: c["version"] for c in admin_client.get("/api/board").json()["cards"]}
    assert (versions["N3"], versions["N1"], versions["N2"]) == (2, 1, 1)

def test_no_before_means_bottom_of_group(admin_client, backlog, titles, cols):
    move(admin_client, backlog["N1"], cols["Backlog"])
    assert titles(admin_client) == ["U1", "H1", "H2", "N2", "N3", "N1", "L1"]

def test_drop_among_higher_priority_snaps_to_top_of_group(admin_client, backlog, titles, cols):
    move(admin_client, backlog["N3"], cols["Backlog"], before=backlog["H1"]["id"])
    assert titles(admin_client) == ["U1", "H1", "H2", "N3", "N1", "N2", "L1"]

def test_drop_among_lower_priority_snaps_to_bottom_of_group(admin_client, backlog, titles, cols):
    move(admin_client, backlog["N1"], cols["Backlog"], before=backlog["L1"]["id"])
    assert titles(admin_client) == ["U1", "H1", "H2", "N2", "N3", "N1", "L1"]

def test_move_to_other_column_keeps_priority(admin_client, backlog, titles, cols, prios):
    r = move(admin_client, backlog["H1"], cols["In Progress"])
    assert r.json()["priority_id"] == prios["High"] and titles(admin_client, "In Progress") == ["H1"]
    assert "H1" not in titles(admin_client)

def test_move_into_empty_column(admin_client, backlog, titles, cols):          # Review Focus 3
    assert move(admin_client, backlog["N1"], cols["Done"]).status_code == 200
    assert titles(admin_client, "Done") == ["N1"]

def test_move_into_column_without_its_group(admin_client, backlog, make_card, titles, cols):   # Review Focus 3
    lx = make_card(admin_client, "LX", column="In Progress", priority="Low")
    move(admin_client, backlog["U1"], cols["In Progress"], before=lx["id"])
    assert titles(admin_client, "In Progress") == ["U1", "LX"]

def test_stale_move_refused(admin_client, backlog, titles, cols):
    n1 = backlog["N1"]
    admin_client.patch(f"/api/cards/{n1['id']}", json={"version": 1, "title": "N1"})
    r = admin_client.post(f"/api/cards/{n1['id']}/move", json={"version": 1, "column_id": cols["Done"]})
    assert r.status_code == 409 and r.json()["detail"] == VERSION_CONFLICT
    assert titles(admin_client, "Done") == []

def test_bad_before_card(admin_client, backlog, make_card, cols):
    other = make_card(admin_client, "O", column="Done")
    n1 = backlog["N1"]
    for before in (other["id"], n1["id"]):
        r = admin_client.post(f"/api/cards/{n1['id']}/move",
                              json={"version": 1, "column_id": cols["Backlog"], "before_card_id": before})
        assert r.status_code == 422

def test_deleted_cards_are_ignored(admin_client, backlog, cols, dbs):
    admin_client.delete(f"/api/cards/{backlog['N2']['id']}?version=1")
    move(admin_client, backlog["N3"], cols["Backlog"], before=backlog["N1"]["id"])
    with dbs.begin() as s:
        live = [c for c in s.scalars(select(Card).where(Card.deleted_at.is_(None),
                Card.priority_id == backlog["N1"]["priority_id"]).order_by(Card.position))]
        assert [c.title for c in live] == ["N3", "N1"] and [c.position for c in live] == [0, 1]

def test_moving_deleted_card_is_404(admin_client, backlog, cols):
    admin_client.delete(f"/api/cards/{backlog['N1']['id']}?version=1")
    r = admin_client.post(f"/api/cards/{backlog['N1']['id']}/move", json={"version": 2, "column_id": cols["Done"]})
    assert r.status_code == 404
```

- [ ] **Step 2: Run the tests to confirm they fail**

Run: `cd server && uv run pytest tests/test_move.py -q`
Expected: FAIL (404/405 on `/move`).

- [ ] **Step 3: Implement `place_before` and the move route**

- [ ] **Step 4: Run all server tests**

Run: `cd server && uv run pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add server && git commit -m "feat: drag moves constrained to priority groups"
```

---

### Task 6: Column management API

**Files:**
- Create: `server/app/api/columns.py`
- Modify: `server/app/api/schemas.py`, `server/app/main.py`
- Test: `server/tests/test_columns.py`

**Interfaces:**
- Consumes: `require_admin`, `ColumnOut`, `place_at_bottom`, `bump`, `notify_board_changed`.
- Produces:
  - Schemas: `ColumnCreate{name}`, `ColumnUpdate{name: str | None, counts_as_done: bool | None}`, `ColumnMove{direction: Literal["left", "right"]}`. Names are stripped and must be 1–50 chars.
  - Routes (all `require_admin`; every mutation notifies):
    - `POST /api/columns` → 201 `ColumnOut`, appended last.
    - `PATCH /api/columns/{id}` → `ColumnOut`.
    - `POST /api/columns/{id}/move` → `list[ColumnOut]` (all columns, in order). Swaps with the neighbor; at an edge nothing changes.
    - `DELETE /api/columns/{id}?move_cards_to={id}` → 204. Rules:
      - Removing the last column → 400 `"Can't remove the last column"`.
      - `move_cards_to` equal to the column itself, or unknown → 422.
      - Visible cards present and `move_cards_to` missing → 422 `"Choose where to move the cards"`.
      - Visible cards go to `place_at_bottom` of their own priority group in the destination, keeping their relative order, and each gets `bump`.
      - Soft-deleted cards only get `column_id` = the destination (or the first remaining column when none is given), with no bump.
      - The column row is deleted, and the remaining positions are renumbered 0..n-1.

- [ ] **Step 1: Write the failing tests** in `server/tests/test_columns.py`

```python
def test_columns_are_admin_only(as_member, cols):
    mom = as_member("mom@example.com"); b = cols["Backlog"]
    assert mom.post("/api/columns", json={"name": "X"}).status_code == 403
    assert mom.patch(f"/api/columns/{b}", json={"name": "X"}).status_code == 403
    assert mom.post(f"/api/columns/{b}/move", json={"direction": "right"}).status_code == 403
    assert mom.delete(f"/api/columns/{b}").status_code == 403

def test_add_rename_and_done_flag(admin_client):
    c = admin_client.post("/api/columns", json={"name": " Waiting "}).json()
    assert (c["name"], c["position"], c["counts_as_done"]) == ("Waiting", 3, False)
    c = admin_client.patch(f"/api/columns/{c['id']}", json={"name": "On hold", "counts_as_done": True}).json()
    assert (c["name"], c["counts_as_done"]) == ("On hold", True)

@pytest.mark.parametrize("name", ["", "   ", "x" * 51])
def test_column_name_validation(admin_client, name):
    assert admin_client.post("/api/columns", json={"name": name}).status_code == 422

def test_move_left_right_and_edges(admin_client, cols):
    names = lambda r: [c["name"] for c in r.json()]
    assert names(admin_client.post(f"/api/columns/{cols['Done']}/move", json={"direction": "left"})) == ["Backlog", "Done", "In Progress"]
    assert names(admin_client.post(f"/api/columns/{cols['Backlog']}/move", json={"direction": "left"})) == ["Backlog", "Done", "In Progress"]

def test_remove_empty_column(admin_client, cols):
    assert admin_client.delete(f"/api/columns/{cols['In Progress']}").status_code == 204
    assert [(c["name"], c["position"]) for c in admin_client.get("/api/board").json()["columns"]] == [("Backlog", 0), ("Done", 1)]

def test_remove_needs_destination_when_cards_visible(admin_client, make_card, cols):
    make_card(admin_client, "x")
    assert admin_client.delete(f"/api/columns/{cols['Backlog']}").status_code == 422
    assert admin_client.delete(f"/api/columns/{cols['Backlog']}?move_cards_to={cols['Backlog']}").status_code == 422

def test_remove_moves_cards_to_bottom_of_groups(admin_client, make_card, titles, cols):
    n1 = make_card(admin_client, "N1"); make_card(admin_client, "N2"); make_card(admin_client, "U1", priority="Urgent")
    nx = make_card(admin_client, "NX", column="In Progress")
    admin_client.delete(f"/api/columns/{cols['Backlog']}?move_cards_to={cols['In Progress']}")
    assert titles(admin_client, "In Progress") == ["U1", "NX", "N1", "N2"]
    v = {c["title"]: c["version"] for c in admin_client.get("/api/board").json()["cards"]}
    assert (v["N1"], v["U1"], v["NX"]) == (2, 2, 1)

def test_remove_moves_soft_deleted_cards_too(admin_client, make_card, cols, dbs):
    gone = make_card(admin_client, "gone"); admin_client.delete(f"/api/cards/{gone['id']}?version=1")
    assert admin_client.delete(f"/api/columns/{cols['Backlog']}?move_cards_to={cols['Done']}").status_code == 204
    with dbs.begin() as s:
        row = s.get(Card, gone["id"])
        assert row.column_id == cols["Done"] and row.deleted_at is not None

def test_cannot_remove_last_column(admin_client, cols):
    admin_client.delete(f"/api/columns/{cols['In Progress']}"); admin_client.delete(f"/api/columns/{cols['Done']}")
    assert admin_client.delete(f"/api/columns/{cols['Backlog']}").status_code == 400
```

- [ ] **Step 2: Run the tests to confirm they fail**

Run: `cd server && uv run pytest tests/test_columns.py -q`
Expected: FAIL (404/405).

- [ ] **Step 3: Implement `app/api/columns.py` and register it**

- [ ] **Step 4: Run all server tests**

Run: `cd server && uv run pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add server && git commit -m "feat: admin column management"
```

---

### Task 7: Family members API

**Files:**
- Create: `server/app/api/members.py`
- Modify: `server/app/api/schemas.py`, `server/app/main.py`
- Test: `server/tests/test_members.py`

**Interfaces:**
- Consumes: `require_admin`, `MemberOut`, `notify_board_changed`.
- Produces:
  - Schemas: `MemberCreate{email: EmailStr}` (stripped and lower-cased), `MemberUpdate{is_admin: bool}`.
  - Routes (all `require_admin`; mutations notify):
    - `GET /api/members` → active members ordered by `display_name`.
    - `POST /api/members` → 201 `MemberOut`:
      - New email: `display_name` = local part, `is_admin=False`.
      - Inactive email: the same row is reactivated with `is_admin=False`.
      - Active email: 409 `"Already on the family list"`.
    - `PATCH /api/members/{id}` → `MemberOut`.
    - `DELETE /api/members/{id}` → 204; sets `active=False`.
    - Any change that would leave no active admin → 400 `"There must be at least one admin"`.

- [ ] **Step 1: Write the failing tests** in `server/tests/test_members.py`

```python
def test_members_are_admin_only(as_member):
    mom = as_member("mom@example.com")
    assert mom.get("/api/members").status_code == 403
    assert mom.post("/api/members", json={"email": "x@example.com"}).status_code == 403

def test_add_member_normalizes(admin_client):
    r = admin_client.post("/api/members", json={"email": " Mom@Example.COM "})
    assert r.status_code == 201
    assert (r.json()["email"], r.json()["display_name"], r.json()["is_admin"]) == ("mom@example.com", "mom", False)

def test_add_duplicate_and_invalid(admin_client):
    admin_client.post("/api/members", json={"email": "mom@example.com"})
    assert admin_client.post("/api/members", json={"email": "MOM@example.com"}).status_code == 409
    assert admin_client.post("/api/members", json={"email": "not-an-email"}).status_code == 422

def test_remove_signs_out_and_keeps_cards(admin_client, as_member, make_card, dbs):
    mom = as_member("mom@example.com"); make_card(mom, "Mom's card")
    mom_id = mom.get("/api/me").json()["id"]
    assert admin_client.delete(f"/api/members/{mom_id}").status_code == 204
    assert mom.get("/api/me").status_code == 401
    assert [c["title"] for c in admin_client.get("/api/board").json()["cards"]] == ["Mom's card"]
    assert mom_id not in [m["id"] for m in admin_client.get("/api/members").json()]

def test_readd_reactivates_same_row(admin_client, add_member):
    kid = add_member("kid@example.com", active=False)
    r = admin_client.post("/api/members", json={"email": "kid@example.com"})
    assert (r.json()["id"], r.json()["active"]) == (kid, True)

def test_last_admin_guards(admin_client, add_member):
    me = admin_client.get("/api/me").json()["id"]
    assert admin_client.patch(f"/api/members/{me}", json={"is_admin": False}).status_code == 400
    assert admin_client.delete(f"/api/members/{me}").status_code == 400
    dad = add_member("dad@example.com")
    assert admin_client.patch(f"/api/members/{dad}", json={"is_admin": True}).json()["is_admin"] is True
    assert admin_client.patch(f"/api/members/{me}", json={"is_admin": False}).status_code == 200
```

- [ ] **Step 2: Run the tests to confirm they fail**

Run: `cd server && uv run pytest tests/test_members.py -q`
Expected: FAIL (404).

- [ ] **Step 3: Implement `app/api/members.py` and register it**

- [ ] **Step 4: Run all server tests**

Run: `cd server && uv run pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add server && git commit -m "feat: admin family member management"
```

---

### Task 8: Daily database backups

**Files:**
- Create: `server/app/backup.py`
- Modify: `server/app/main.py`. When `settings.backups_enabled`, the lifespan starts `backup_loop` as a task and cancels it on shutdown.
- Test: `server/tests/test_backup.py`

**Interfaces:**
- Consumes: `Settings`, `run_migrations`.
- Produces:
  - `backup_once(db_path: Path, backup_dir: Path, keep: int, today: date) -> Path | None`. Creates `backup_dir` if missing. Writes `todo-{today:%Y-%m-%d}.db` with `VACUUM INTO` over a plain `sqlite3` connection, or returns `None` if that file already exists. Then deletes the oldest `todo-*.db` files (by name) beyond `keep`.
  - `async def backup_loop(settings: Settings, interval_seconds: float = 3600) -> None`. Loops forever: runs `backup_once` with `date.today()` in `asyncio.to_thread`, logs any exception, sleeps.

- [ ] **Step 1: Write the failing tests** in `server/tests/test_backup.py`

```python
def test_backup_is_a_consistent_copy(tmp_path):
    db = tmp_path / "todo.db"; run_migrations(db)
    out = backup_once(db, tmp_path / "backups", keep=14, today=date(2026, 12, 17))
    assert out.name == "todo-2026-12-17.db"
    con = sqlite3.connect(out)
    assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert con.execute("SELECT count(*) FROM board_columns").fetchone()[0] == 3

def test_backup_skips_existing_day(tmp_path):
    db = tmp_path / "todo.db"; run_migrations(db)
    backup_once(db, tmp_path / "b", 14, date(2026, 12, 17))
    assert backup_once(db, tmp_path / "b", 14, date(2026, 12, 17)) is None

def test_backup_keeps_last_14(tmp_path):
    db = tmp_path / "todo.db"; run_migrations(db)
    for i in range(16): backup_once(db, tmp_path / "b", 14, date(2026, 12, 1) + timedelta(days=i))
    names = sorted(p.name for p in (tmp_path / "b").glob("todo-*.db"))
    assert len(names) == 14 and names[0] == "todo-2026-12-03.db"
```

- [ ] **Step 2: Run the tests to confirm they fail**

Run: `cd server && uv run pytest tests/test_backup.py -q`
Expected: FAIL (ImportError).

- [ ] **Step 3: Implement `app/backup.py` and start it from the lifespan**

- [ ] **Step 4: Run all server tests**

Run: `cd server && uv run pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add server && git commit -m "feat: daily SQLite backups"
```

---

### Task 9: Front-end scaffold, API client, ordering and date helpers, sign-in

**Files:**
- Create: `web/` from the Vite `react-ts` template (remove the template's demo content), `web/vite.config.ts`, `web/src/types.ts`, `web/src/api.ts`, `web/src/ordering.ts`, `web/src/dates.ts`, `web/src/App.tsx`, `web/src/components/SignIn.tsx`, `web/src/components/Header.tsx`, `web/src/styles.css`
- Test: `web/src/ordering.test.ts`, `web/src/dates.test.ts`

**Interfaces:**
- Consumes: the JSON shapes from Tasks 2–7: `MemberOut`, `PriorityOut`, `ColumnOut`, `CardOut`, `BoardOut`, `/api/config`, `/api/me`, `/auth/login`, `/auth/logout`.
- Produces:
  - `types.ts`: `Member`, `Priority`, `Column`, `Card`, `Board`, with the same snake_case field names as the server's JSON.
  - `api.ts`:
    - `class ApiError extends Error { status: number; detail: string }`
    - `api<T>(method: "GET" | "POST" | "PATCH" | "DELETE", path: string, body?: unknown): Promise<T>`. Always sends `Content-Type: application/json`. A 204 resolves to `undefined`. A non-2xx response throws `ApiError`, with `detail` taken from the JSON `detail` when it's a string. A 401 also calls the handler registered with `setUnauthorizedHandler`.
    - `setUnauthorizedHandler(fn: () => void): void`
  - `ordering.ts` (`RankOf = (priorityId: number) => number`):
    - `sortColumnCards(cards: Card[], columnId: number, rankOf: RankOf): Card[]`: by rank, then `position`, then `id`.
    - `resolveDrop(targetCards: Card[], dragged: Card, insertIndex: number, rankOf: RankOf): number | null`. `targetCards` is the sorted target column without the dragged card; the result is the `before_card_id` to send. Rule:

      ```
      after = targetCards[insertIndex]
      if after and after.priority_id == dragged.priority_id → after.id
      if after and rankOf(after.priority_id) < rankOf(dragged.priority_id)
            → id of the first card in targetCards with dragged.priority_id, else null
      otherwise → null
      ```
    - `applyMove(cards: Card[], draggedId: number, columnId: number, beforeCardId: number | null, rankOf: RankOf): Card[]` returns new cards in which `sortColumnCards` shows the dragged card where the server will put it.
  - `dates.ts`:
    - `todayLocal(now?: Date): string`: `YYYY-MM-DD` from local getters, never `toISOString`.
    - `isOverdue(deadline: string | null, countsAsDone: boolean, today: string): boolean`
    - `formatDeadline(deadline: string, locale?: string): string`: parses into `new Date(y, m - 1, d)`, formatted as `{month: "short", day: "numeric", year: "numeric"}`.
    - `formatCreatedAt(iso: string, locale?: string): string`
  - `App.tsx`:
    - Loads `/api/config` and `/api/me`. On 401 it renders `<SignIn appName>`: the app name and a "Sign in with Google" link to `/auth/login`.
    - Otherwise it renders `<Header>`: the app name and a menu with "Settings" (admins only) and "Sign out" (`POST /auth/logout`, then reload).
    - Below the header, the view is `"board" | "settings"`; `/settings` maps to settings, using `history.pushState` and `popstate`.
    - Calls `document.title = appName`.
  - `vite.config.ts`: dev proxy `/api` and `/auth` → `http://localhost:8000`. `package.json` scripts: `"test": "TZ=America/Los_Angeles vitest"` and `"build": "tsc -b && vite build"`.

- [ ] **Step 1: Scaffold the front end**

```bash
cd /Users/vladimirkatz/Dev/ToDo && npm create vite@latest web -- --template react-ts
cd web && npm install && npm install @dnd-kit/core @dnd-kit/sortable @dnd-kit/utilities && npm install -D vitest
```

- [ ] **Step 2: Write the failing tests**

```ts
// ordering.test.ts  — priorities 1=Urgent(rank1) 2=High(2) 3=Normal(3) 4=Low(4); card(id, prio, column=1, position)
const rankOf = (p: number) => p;
test("same-group neighbour is kept", () =>
  expect(resolveDrop([H1, N1, N2], N3, 1, rankOf)).toBe(N1.id));
test("dropped above higher priority snaps to top of own group", () =>
  expect(resolveDrop([U1, H1, N1, N2], N3, 0, rankOf)).toBe(N1.id));
test("dropped below lower priority goes to bottom of own group", () =>
  expect(resolveDrop([N1, L1], N2, 2, rankOf)).toBeNull());
test("empty column", () => expect(resolveDrop([], N1, 0, rankOf)).toBeNull());          // Review Focus 3
test("own group absent, dropped among higher", () =>
  expect(resolveDrop([U1, L1], N1, 0, rankOf)).toBeNull());
test("sortColumnCards orders by rank, position, id", () =>
  expect(sortColumnCards([N2, L1, U1, N1], 1, rankOf).map(c => c.id)).toEqual([U1.id, N1.id, N2.id, L1.id]));
test("applyMove places the card where the server will", () => {
  const moved = applyMove([U1, N1, N2, N3], N3.id, 1, N1.id, rankOf);
  expect(sortColumnCards(moved, 1, rankOf).map(c => c.id)).toEqual([U1.id, N3.id, N1.id, N2.id]);
});
test("applyMove to another column", () => {
  const moved = applyMove([N1, N2], N1.id, 2, null, rankOf);
  expect(sortColumnCards(moved, 2, rankOf).map(c => c.id)).toEqual([N1.id]);
});

// dates.test.ts  — runs with TZ=America/Los_Angeles (Review Focus 2)
test("deadline keeps its calendar date", () => expect(formatDeadline("2026-12-20", "en-US")).toBe("Dec 20, 2026"));
test("today is the local date late in the evening", () =>
  expect(todayLocal(new Date(2026, 11, 17, 23, 30))).toBe("2026-12-17"));
test("overdue", () => {
  expect(isOverdue("2026-12-16", false, "2026-12-17")).toBe(true);
  expect(isOverdue("2026-12-17", false, "2026-12-17")).toBe(false);
  expect(isOverdue("2026-12-16", true, "2026-12-17")).toBe(false);
  expect(isOverdue(null, false, "2026-12-17")).toBe(false);
});
```

- [ ] **Step 3: Run the tests to confirm they fail**

Run: `cd web && npm test -- --run`
Expected: FAIL (modules not found).

- [ ] **Step 4: Implement `types.ts`, `api.ts`, `ordering.ts`, `dates.ts`, `App.tsx`, `SignIn.tsx`, `Header.tsx` and base `styles.css`**

Use the stylesheet's base layer: system font stack, 16 px body, a full-height app shell, and a header bar. Write `todayLocal`'s padding by hand.

- [ ] **Step 5: Run the tests and the type-checked build**

Run: `cd web && npm test -- --run && npm run build`
Expected: all tests pass; the build writes `web/dist/`.

- [ ] **Step 6: Manual check (needs the Google client from DEPLOY.md §1 in `server/.env`; if the user hasn't created it yet, ask them, and skip this check until they have)**

Run the server with `cd server && uv run uvicorn app.main:create_app --factory --reload --port 8000`, then `cd web && npm run dev`, and open `http://localhost:5173`. Expected:
- Signed out, the page shows "Sign in with Google".
- Signing in as the admin shows the header with the app name.
- A Google account that isn't on the list sees the not-allowed page.

- [ ] **Step 7: Commit**

```bash
git add web && git commit -m "feat: web scaffold, API client, ordering and date helpers, sign-in"
```

---

### Task 10: Board view with live updates

**Files:**
- Create: `web/src/useBoard.ts`, `web/src/components/Board.tsx`, `web/src/components/Column.tsx`, `web/src/components/CardTile.tsx`, `web/src/components/Avatar.tsx`, `web/src/components/Toast.tsx`
- Modify: `web/src/App.tsx`, `web/src/styles.css`

**Interfaces:**
- Consumes: `api`, `Board`, `sortColumnCards`, `isOverdue`, `todayLocal`, `formatDeadline` (Task 9); `GET /api/board`, `GET /api/events` (Tasks 3–4).
- Produces:
  - `useBoard(): { board: Board | null; reload: () => Promise<void>; setCards: (update: (cards: Card[]) => Card[]) => void }`. It opens `EventSource("/api/events")` and reloads, debounced by 150 ms, on:
    - a `board-changed` event
    - the EventSource `open` event (including reconnects)
    - `visibilitychange` to visible

    It closes the EventSource on unmount.
  - `<Avatar member?: Member size?: number>`: an `<img referrerPolicy="no-referrer">` that falls back to initials on error; shows "–" when there's no member.
  - `<CardTile card column priority assignee onOpen(card)>`:
    - left stripe `4px solid priority.color ?? transparent`
    - shows the priority's name when its rank is the board's lowest rank (Urgent today, without hard-coding it)
    - deadline via `formatDeadline`, with class `overdue` when `isOverdue(card.deadline, column.counts_as_done, todayLocal())`
    - the assignee's `Avatar`
    - title with `overflow-wrap: anywhere`
  - `<Column column cards onOpenCard onAddCard(columnId)>`: a header with the name and card count, a list body, and a "+ Add card" button. Task 12 makes the body a drop target; Task 13 adds the admin header menu.
  - `<Toast message onDone>`: a transient message (about 4 s), used by Task 12.
  - `<Board>` composes the columns from `board.columns` and `sortColumnCards`. Layout:
    - `.board`: `display: flex; overflow-x: auto; scroll-snap-type: x mandatory`
    - `.column`: `flex: 0 0 min(85vw, 320px); scroll-snap-align: center`
    - ≥ 900 px: no snapping
    - nothing may widen the page beyond the viewport

- [ ] **Step 1: Implement the hook and components**

- [ ] **Step 2: Type-check and build**

Run: `cd web && npm test -- --run && npm run build`
Expected: pass.

- [ ] **Step 3: Manual check, signed in, in browser dev tools at 360 px width and on a desktop width**

- The three columns show.
- On the narrow width, each column snaps into place.
- Insert a card with a 200-character unbroken title (via `curl` with the session cookie, or the dialog once Task 11 is in). It wraps inside its card (Review Focus 5).
- With two browser windows open, a change in one shows in the other within ~2 s.
- Stop and start the server: the board recovers on its own.
- Switch tabs and come back: the board refetches (Review Focus 4, desktop approximation).

- [ ] **Step 4: Commit**

```bash
git add web && git commit -m "feat: board view with live updates"
```

---

### Task 11: Card dialog (create, edit, delete, version conflicts)

**Files:**
- Create: `web/src/components/CardDialog.tsx`
- Modify: `web/src/components/Board.tsx`, `web/src/styles.css`

**Interfaces:**
- Consumes: `api`, `ApiError`, `useBoard().reload`, `formatCreatedAt`; `POST/GET/PATCH/DELETE /api/cards` (Task 4).
- Produces: `<CardDialog mode: "create" | "edit"; card?: Card; columnId?: number; board: Board; onClose(): void>`.
  - **Fields:** title (required, max 200), description (textarea, max 5000), deadline (`<input type="date">`), priority select (from `board.priorities`, default `is_default`), assignee select ("Unassigned" plus active members; if the card's current assignee is inactive, include them as a disabled, selected option), and column select.
  - In edit mode, a read-only line: `Created by {name} · {formatCreatedAt(created_at)}`.
  - **Create:** `POST`, then close.
  - **Save in edit mode:** `PATCH` with `version` plus only the fields that changed, then close.
  - **409:** shows `err.detail` (the version-conflict copy) and a **Get latest version** button. The typed values stay in the fields until the button is pressed. Pressing it runs `GET /api/cards/{id}`, replaces the field values and the version, and hides the message.
  - **404:** shows "This card was deleted" with a Close button only.
  - **Delete:** an in-dialog confirmation ("Delete this card?" with Cancel and Delete), then `DELETE ?version=`, then close.
  - Other errors show `err.detail` inline.
  - Full-screen sheet on phones (< 600 px); centered dialog on desktop. Inputs are 16 px (no iOS zoom), tap targets ≥ 44 px, `overflow-wrap: anywhere` for long text.
- Board wiring: tapping a card opens edit mode; "+ Add card" opens create mode with that column.

- [ ] **Step 1: Implement `CardDialog` and wire it into `Board`**

- [ ] **Step 2: Type-check and build**

Run: `cd web && npm test -- --run && npm run build`
Expected: pass.

- [ ] **Step 3: Manual check in two browser windows signed in as the same admin (versions are per card, not per person)**

- Create a card with every field filled.
- Open it in both windows and save a title change in window A. Saving in window B shows the exact conflict message and keeps B's typed text. "Get latest version" loads A's title.
- Delete the card in A. Saving it in B shows "This card was deleted".
- Changing the priority or column in the dialog moves the card to the bottom of the new group.
- At 360 px, a long URL in the description wraps inside the dialog (Review Focus 5).

- [ ] **Step 4: Commit**

```bash
git add web && git commit -m "feat: card dialog with version conflict handling"
```

---

### Task 12: Drag and drop

**Files:**
- Modify: `web/src/components/Board.tsx`, `web/src/components/Column.tsx`, `web/src/components/CardTile.tsx`, `web/src/styles.css`

**Interfaces:**
- Consumes: `resolveDrop`, `applyMove`, `sortColumnCards` (Task 9); `useBoard().setCards/reload`, `Toast` (Task 10); `POST /api/cards/{id}/move` (Task 5).
- Produces:
  - **DndContext and sensors:** `MouseSensor({activationConstraint: {distance: 5}})`, `TouchSensor({activationConstraint: {delay: 250, tolerance: 8}})` and `KeyboardSensor`, with auto-scroll on.
  - **Drop targets:** each column is a `SortableContext` (vertical list strategy) over its sorted card ids. The list body also uses `useDroppable({id: "column-" + id})`, so empty columns accept drops.
  - **`onDragOver`:** works out the target column and `insertIndex` from `over` (a card, or the column body meaning "end"), calls `resolveDrop`, then `setCards(applyMove(...))` for optimistic placement.
  - **`onDragEnd`:**
    - Sends `POST /move` with `{version, column_id, before_card_id}` from the last resolved target.
    - Success: replaces the card from the response.
    - 409: `Toast` with `err.detail`, then `reload()`.
    - 404 or other errors: `reload()`.
  - **`onDragCancel`:** `reload()`.
  - **Drag overlay:** shows the card being dragged. Cards use `touch-action: manipulation`, so a short swipe still scrolls the column and the board.

- [ ] **Step 1: Implement drag and drop**

- [ ] **Step 2: Type-check, test and build**

Run: `cd web && npm test -- --run && npm run build`
Expected: pass.

- [ ] **Step 3: Manual check: desktop mouse, plus touch emulation in Chrome dev tools at 360 px**

- Reorder within a group.
- Drag a Normal card above the High cards: it lands at the top of Normal.
- Drag it below the Low cards: it lands at the bottom of Normal.
- Drag into an empty column (Review Focus 3).
- Drag to a column that is off-screen: the board auto-scrolls.
- A quick swipe scrolls instead of dragging; a long-press drags.
- Make a stale move (edit the card in another window first): the card snaps back and the conflict toast shows.

- [ ] **Step 4: Commit**

```bash
git add web && git commit -m "feat: drag and drop within priority groups"
```

---

### Task 13: Column admin controls on the board

**Files:**
- Create: `web/src/components/ColumnMenu.tsx`, `web/src/components/RemoveColumnDialog.tsx`, `web/src/components/TextPromptDialog.tsx`
- Modify: `web/src/components/Column.tsx`, `web/src/components/Board.tsx`

**Interfaces:**
- Consumes: `api`; column routes (Task 6); `me.is_admin` (passed down from `App`).
- Produces:
  - `<ColumnMenu column isFirst isLast onChanged()>` (admins only), a menu button on the column header with:
    - **Rename:** opens `TextPromptDialog`, then `PATCH name`.
    - **Move left / Move right:** disabled at the edges; `POST /move`.
    - **Counts as done:** a checkmark toggle; `PATCH counts_as_done`.
    - **Remove:** with no visible cards, an in-app confirmation then `DELETE`. Otherwise `RemoveColumnDialog`: "Move its N cards to: [column ▾]", then `DELETE ?move_cards_to=`.
    - Hidden when only one column exists.
  - `<TextPromptDialog title initial maxLength onSubmit(value)>`: reused by "+ Add column", which appears after the last column for admins only (`POST /api/columns`).
  - API errors show `err.detail` inline.

- [ ] **Step 1: Implement the column controls**

- [ ] **Step 2: Type-check and build**

Run: `cd web && npm test -- --run && npm run build`
Expected: pass.

- [ ] **Step 3: Manual check**

- As admin: add "Waiting", rename it, move it left and right, mark it as done (cards with past deadlines in it stop showing red), and remove it with cards in it (they land in the chosen column at the bottom of their groups).
- As a non-admin (a second Google account added through the API, or after Task 14): no column menu and no "+ Add column".

- [ ] **Step 4: Commit**

```bash
git add web && git commit -m "feat: admin column controls on the board"
```

---

### Task 14: Settings page (family members)

**Files:**
- Create: `web/src/components/Settings.tsx`
- Modify: `web/src/App.tsx`

**Interfaces:**
- Consumes: `api`, `Avatar`; member routes (Task 7).
- Produces: `<Settings me: Member onBack()>`.
  - Lists active members: avatar, name, email, last sign-in (local time, or "Never"), an admin toggle, and a Remove button with in-app confirmation.
  - An "Add family member" email field with an Add button.
  - Server errors show `err.detail` inline (409 duplicate, 400 last-admin guard, 422 invalid email).
  - Removing yourself is allowed when you're not the last admin; afterwards the app shows the sign-in page (via the 401 handler).
  - Non-admins who open `/settings` see the board instead.

- [ ] **Step 1: Implement `Settings` and its route in `App`**

- [ ] **Step 2: Type-check and build**

Run: `cd web && npm test -- --run && npm run build`
Expected: pass.

- [ ] **Step 3: Manual check**

- Add a second Google account and sign in with it in a private window: it sees the board, with no Settings item and no column menus.
- Remove it: its next action shows the sign-in page, and its cards stay on the board.
- Trying to demote the only admin shows "There must be at least one admin".

- [ ] **Step 4: Commit**

```bash
git add web && git commit -m "feat: settings page for family members"
```

---

### Task 15: Serving the built app, Docker image, compose file and deployment guide

**Files:**
- Create: `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `scripts/build-image.sh`
- Modify: `server/app/main.py` (static files and SPA fallback), `docs/DEPLOY.md` (sections 2–6), `README.md`
- Test: `server/tests/test_static.py`

**Interfaces:**
- Consumes: `create_app`, `Settings.static_dir` (Task 1).
- Produces:
  - **Static serving** when `settings.static_dir` is set: `/assets/*` comes from `static_dir/assets`. Any other GET outside `/api`, `/auth` and `/healthz` returns `index.html`. Unknown `/api/...` paths still return JSON 404.
  - **`Dockerfile`:**
    - Stage `web` (`node:22-alpine`): `npm ci`, then `npm run build`.
    - Runtime stage (`python:3.12-slim`): installs server dependencies with uv (`uv sync --frozen --no-dev`), copies `server/` and `web/dist` → `/app/static`.
    - `ENV STATIC_DIR=/app/static DATABASE_PATH=/data/todo.db`, `EXPOSE 8000`.
    - `HEALTHCHECK` using Python `urllib` against `/healthz`.
    - `CMD` runs uvicorn `app.main:create_app --factory --host 0.0.0.0 --port 8000 --workers 1 --proxy-headers --forwarded-allow-ips "*"`, with the comment `# One worker on purpose: live updates are broadcast in memory.`
  - **`docker-compose.yml`:**
    - Service `todo`, `image: family-todo:latest`, `container_name: family-todo`, `restart: unless-stopped`.
    - `ports: ["127.0.0.1:8000:8000"]`, `volumes: ["/volume1/docker/family-todo/data:/data"]`, `env_file: .env`.
    - `environment: INITIAL_ADMIN_EMAIL: vovakats@gmail.com, BASE_URL: https://todo.vova.synology.me`.
    - The same one-worker comment as the Dockerfile.
  - **`scripts/build-image.sh <amd64|arm64>`:** `docker buildx build --platform linux/$1 -t family-todo:latest -o type=docker,dest=family-todo-$1.tar .`
  - **`docs/DEPLOY.md`** sections 2–6, click by click:
    1. (§2) How to find the NAS CPU type: DSM → Info Center → CPU, or `uname -m` over SSH; `x86_64` means amd64, `aarch64` means arm64.
    2. (§3) DSM certificate covering `todo.vova.synology.me`: Control Panel → Security → Certificate, "Include wildcard" for the synology.me DDNS name.
    3. (§4) DSM reverse proxy: Login Portal → Advanced → Reverse Proxy, source `HTTPS todo.vova.synology.me 443`, destination `HTTP localhost 8000`. Assign the certificate under Certificate → Settings. Fallback: `https://vova.synology.me:8443`, plus a router port forward and a matching Google redirect URI.
    4. (§5) Container Manager: create `/volume1/docker/family-todo/data`; put `docker-compose.yml` and `.env` in `/volume1/docker/family-todo/`; Image → Add → Add from file (the `.tar`); Project → Create from the existing `docker-compose.yml`; start it; open `https://todo.vova.synology.me`.
    5. (§6) Updating (build a new `.tar`, import it, restart the Project; data and migrations carry over), backups (Hyper Backup should include `/volume1/docker/family-todo/data`, which has `backups/`), and restoring a soft-deleted card (`UPDATE cards SET deleted_at = NULL, deleted_by_id = NULL WHERE id = …`).

- [ ] **Step 1: Write the failing tests** in `server/tests/test_static.py`. Fixture `static_client`: a `TestClient` (used as a context manager) for `create_app(settings)`, where `settings` has `static_dir` set to a `tmp_path` folder holding `index.html` (`<div id=root>`) and `assets/app.js`.

```python
def test_spa_fallback(static_client):
    assert "<div id=root>" in static_client.get("/").text
    assert "<div id=root>" in static_client.get("/settings").text
    assert static_client.get("/assets/app.js").status_code == 200

def test_api_404_stays_json(static_client):
    r = static_client.get("/api/nope")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")
```

- [ ] **Step 2: Run the tests to confirm they fail**

Run: `cd server && uv run pytest tests/test_static.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement static serving; write the `Dockerfile`, `.dockerignore`, `docker-compose.yml`, build script, `DEPLOY.md` §2–6 and README dev instructions**

`.dockerignore`: `**/node_modules`, `**/.venv`, `**/.env`, `**/*.db*`, `web/dist`, `.git`, `*.tar`.

- [ ] **Step 4: Run the full test suites**

Run: `cd server && uv run pytest -q && cd ../web && npm test -- --run`
Expected: all pass.

- [ ] **Step 5: Build for both architectures and smoke-test the image**

```bash
docker buildx build --platform linux/amd64 -t family-todo:amd64-test --load .
docker buildx build --platform linux/arm64 -t family-todo:arm64-test --load .
docker run -d --name todo-smoke -p 127.0.0.1:8001:8000 -v "$PWD/server/data/smoke:/data" \
  -e GOOGLE_CLIENT_ID=x -e GOOGLE_CLIENT_SECRET=x -e SESSION_SECRET=$(python3 -c "print('s'*40)") \
  -e BASE_URL=http://localhost:8001 -e INITIAL_ADMIN_EMAIL=admin@example.com family-todo:arm64-test
sleep 5 && curl -s localhost:8001/healthz && curl -s localhost:8001/ | grep -c 'id="root"' && ls server/data/smoke
docker rm -f todo-smoke
```

Expected: both builds succeed; `{"ok":true}`; `1`; `todo.db` and `backups/` exist.

- [ ] **Step 6: Commit**

```bash
git add . && git commit -m "feat: Docker image, compose file and Synology deployment guide"
```

- [ ] **Step 7: Hand over for deployment and the final phone checklist**

The user follows `docs/DEPLOY.md` on the NAS. Then, on a real phone at `https://todo.vova.synology.me`:
- Sign in with Google.
- Add a card.
- Long-press and drag it to another column.
- Edit it while a second device has it open: the conflict message appears.
- Lock the phone for 5 minutes, change a card from the laptop, then unlock: the change shows up within seconds (Review Focus 4).
- Confirm nothing scrolls sideways except the column strip (Review Focus 5).

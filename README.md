# Family ToDo

A shared, Trello-style board for the family: Google sign-in for an allowed list of
family members, cards grouped by priority, drag and drop, live updates, one SQLite file.

- Design: `docs/superpowers/specs/2026-12-17-family-todo-board-design.md`
- Deploying to the Synology NAS: `docs/DEPLOY.md`

## Layout

- `server/`: FastAPI app (Python 3.12, uv). API, Google sign-in, SQLite, live updates.
- `web/`: React + TypeScript app (Vite). Built into static files that the server serves.
- `Dockerfile`, `docker-compose.yml`, `scripts/build-image.sh`: the NAS container.

## Local development

You need the Google sign-in key from `docs/DEPLOY.md` section 1.

```bash
# API server on :8000
cd server
cp .env.example .env          # fill in the Google key, SESSION_SECRET and INITIAL_ADMIN_EMAIL
uv run uvicorn app.main:create_app --factory --reload --port 8000

# Web app on :5173 (proxies /api and /auth to :8000), in a second terminal
cd web
npm install
npm run dev
```

Open <http://localhost:5173>.

## Tests

```bash
cd server && uv run pytest -q
cd web && npm test -- --run && npm run build
```

## Run the production image locally

```bash
docker build -t family-todo:dev .
docker run --rm -p 8000:8000 -v "$PWD/server/data/local:/data" \
  --env-file server/.env -e BASE_URL=http://localhost:8000 -e DATABASE_PATH=/data/todo.db \
  family-todo:dev
```

Open <http://localhost:8000>.

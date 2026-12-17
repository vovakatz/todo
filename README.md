# Family ToDo

A shared, Trello-style board for the family: Google sign-in for an allowed list of
family members, cards grouped by priority, live updates, one SQLite file.

- Design: `docs/superpowers/specs/2026-12-17-family-todo-board-design.md`
- Deployment to the Synology NAS: `docs/DEPLOY.md`

## Server (development)

```bash
cd server
uv run pytest -q          # tests
```

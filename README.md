**English** | [Português](README.pt-BR.md)

# Job Buddy

A local app that gathers job listings from several sources in one place, stores each listing once,
and tracks every application on a kanban board.

> Work in progress. Steps 1 to 3 of 8 are done: the skeleton, the database and API, and the kanban board with the retro desktop theme.

## What it will do

- Collect listings from Gmail job alerts (LinkedIn, Glassdoor, Indeed) and public APIs and feeds
  (Himalayas, Gupy, We Work Remotely), on demand and every 4 hours.
- Score each listing against a profile (GO, GO with caveats, NO-GO) with rules kept in a config file.
- Read company replies in Gmail (rejections, interviews, assessments) and suggest the new status
  for you to confirm.
- Show everything on a kanban board with drag and drop.

Everything runs on `127.0.0.1`. Gmail access is read-only and the token stays in the system keychain.

## Stack

| Layer    | Technology                                    |
| -------- | --------------------------------------------- |
| Frontend | React, Vite, TypeScript, TanStack Query, dnd-kit, Radix UI |
| Backend  | Python 3.12, FastAPI, Pydantic                |
| Database | SQLite, SQLAlchemy 2.0, Alembic                 |
| Tests    | pytest, Vitest                                |
| Quality  | Ruff, ESLint, Prettier, gitleaks              |

## Run it locally

Requirements: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node.js 22 or later.

```bash
# backend, on http://127.0.0.1:8000 (API docs at /docs)
cd backend
uv sync
uv run alembic upgrade head   # creates or updates job_buddy.db
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

```bash
# frontend, on http://127.0.0.1:5173 (proxies /api to the backend)
cd frontend
npm install
npm run dev
```

## Checks

```bash
cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check .
cd frontend && npm test && npm run lint && npm run build
```

Secrets are blocked before each commit by gitleaks: run `pre-commit install` once after cloning.

## License

[MIT](LICENSE)

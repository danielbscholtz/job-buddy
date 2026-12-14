**English** | [Português](README.pt-BR.md)

# Job Buddy

A local app that gathers job listings from several sources in one place, stores each listing once,
and tracks every application on a kanban board.

> Work in progress. Steps 1 to 7 of 8 are done: the skeleton, the database and API, the kanban board with the retro desktop theme, the first source (Himalayas) with automatic triage, and more sources (Gupy, We Work Remotely, saved companies' careers sites) with automatic collection, the Gmail job alerts (LinkedIn, Glassdoor, Indeed), and the company replies read in Gmail.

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

## Job sources and triage

"Buscar agora" in the top bar collects from every active source. Each listing is saved once
(by source and id), filtered (title, language, age) and scored by the rules in
`backend/config/triage.yaml`. That file holds a personal profile and is ignored by Git:
copy `backend/config/triage.example.yaml` to start. After editing it, "Refazer triagem" in
the Coletas window scores the open listings again.

While the backend is running it also collects from every active source every 4 hours
(`SYNC_INTERVAL_HOURS` in `backend/.env`, 0 turns it off); on start it catches up if the last
run is older than that. Sources: Himalayas (public API), Gupy (remote jobs from the public
search page), Sólides (remote jobs from the portal's search API, same terms as Gupy), We Work Remotely (category RSS feeds) and the careers sites listed in
`collection.company_sites` (Ashby, Greenhouse and Lever APIs).

The rules sort each title into a profile track (for example junior back-end development or
finance operations), each with its own limit on the years of experience a listing may ask for.

Optionally, Claude (Haiku by default) reads the listings that pass the rules and checks each
requirement against the profile. Code turns that into a verdict: 90% of the required items
covered is GO, 75% is GO with caveats. Tools and education never count against the person.
It is off by default and uses the paid Claude API, billed apart from claude.ai plans: set
`AI_TRIAGE_ENABLED=true` in `backend/.env` and sign in with `ant auth login` (or set
`ANTHROPIC_API_KEY`). Tests never call the API.

Listings from Himalayas come from its [public API](https://himalayas.app/docs/remote-jobs-api),
link to the original posting and stay on your machine.


## Gmail alerts (LinkedIn, Glassdoor, Indeed)

These sites have no public search API, so the app reads the job alert emails they
send you. Access is read-only (`gmail.readonly`), the app never sees your password,
the token is kept in the system keyring (never in a file), and the searches only ask
for the alert senders. Alerts carry title, company and place, with no description, so
these jobs are triaged by title and place.

One-time setup, in your own Google account:

1. At console.cloud.google.com, create a project and enable the Gmail API.
2. In "Google Auth Platform", set up the consent screen (External), add the
   `gmail.readonly` scope and add your address as a test user. In "Testing" the login
   lasts 7 days; publishing it ("In production", unverified) removes that limit and
   shows an "unverified app" warning on the first login.
3. Create an OAuth client of type "Desktop app", download the JSON and save it as
   `backend/credentials.json` (ignored by Git).
4. Sign in: `cd backend && uv run python -m app.gmail login`. A Google page opens in the
   browser. `uv run python -m app.gmail status` checks it and `logout` removes the token;
   revoke the access at myaccount.google.com/permissions.

## Company replies (Atualizações)

With every collection the app also reads, with the same Gmail access, the replies to your
applications: emails from recruiting systems (Greenhouse, Lever, Ashby, Workday, Gupy,
Sólides and others) and emails that name the company of a job you applied to. Rules in
Portuguese, English, Spanish and French sort each one into rejection, interview,
assessment, application received or other, and link it to a job by the sender's domain,
the company name or the job title.

Nothing moves by itself: the Atualizações window shows each reply with the suggested
status, and Aceitar moves the job and adds a note with the email's date and subject. A
reply with no matching job waits for you to link it. Only sender, subject, date, a short
snippet and the message id are stored, never the body. Replies that say nothing new (a
confirmation for a job already in Aplicações, a rejection already on the board) are not
shown. The first check reads 30 days back (`GMAIL_UPDATES_FIRST_DAYS` in `.env`).

## Checks

```bash
cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check .
cd frontend && npm test && npm run lint && npm run build
```

Run `pre-commit install` once after cloning. Before each commit, gitleaks blocks secrets and
another hook refuses personal files.

Personal data never goes in the repository. Your profile lives in `backend/config/triage.yaml`
and your Claude credential in `backend/.env` or in `ant auth login`; Git ignores both files and
the hook refuses them. The repository only ships generic templates: `triage.example.yaml` and
`.env.example`.

## License

[MIT](LICENSE)

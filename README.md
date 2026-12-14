**English** | [Português](README.pt-BR.md)

# Job Buddy

[![CI](https://github.com/danielbscholtz/job-buddy/actions/workflows/ci.yml/badge.svg)](https://github.com/danielbscholtz/job-buddy/actions/workflows/ci.yml)

A local app that gathers job listings from several sources in one place, stores each listing
once, scores it against your profile and tracks every application on a kanban board, including
the companies' replies read from Gmail.

![Job Buddy: accepting a company reply moves the job to Entrevista and adds a note](docs/images/demo.gif)

*Demo data: every company and listing shown is made up.*

## The problem

A remote job search spreads over a dozen places: LinkedIn, Glassdoor and Indeed alerts in the
inbox, job boards, Brazilian portals (Gupy, Sólides), the careers pages of companies you follow.
The same listing shows up three times, most of them don't fit, and the replies (a rejection, an
interview invite) arrive weeks later in the middle of other email, so the spreadsheet of
applications is always out of date.

Job Buddy does that bookkeeping:

- **Collects** from every source on demand and every 4 hours, and saves each listing once.
- **Triages** each listing with rules kept in a config file (title track, years asked, language,
  location, age): GO, GO with caveats or NO-GO. Optionally, Claude checks each requirement
  against the profile.
- **Tracks** applications on a kanban board with drag and drop, notes, favorites and a trash.
- **Reads company replies** in Gmail, classifies them (rejection, interview, assessment, received)
  and links each one to its job. Nothing moves until you accept.

Everything runs on `127.0.0.1`. Gmail access is read-only and the token stays in the system
keychain.

| Board | Company replies | Job detail |
| --- | --- | --- |
| ![Board](docs/images/board.png) | ![Atualizações](docs/images/updates.png) | ![Job detail with Claude's analysis](docs/images/detail.png) |

The interface is in Portuguese, with a retro desktop theme (light and dark).

## Try the demo (no Gmail needed)

Requirements: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node.js 22 or later.

```bash
cd backend
uv sync
uv run python scripts/seed.py    # creates demo.db with 18 made-up jobs
DATABASE_URL=sqlite:///./demo.db SYNC_INTERVAL_HOURS=0 \
  uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
cd frontend
npm install
npm run dev                      # http://127.0.0.1:5173
```

The demo has jobs in every column, a Claude analysis, notes and two replies waiting in
Atualizações. Stop the backend before running `seed.py` again: it replaces `demo.db`.
The script never touches `job_buddy.db`.

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        A[Public APIs and feeds<br/>Himalayas, Gupy, Sólides,<br/>We Work Remotely,<br/>Ashby, Greenhouse, Lever]
        G[Gmail, read-only<br/>LinkedIn, Glassdoor, Indeed alerts<br/>company replies]
    end
    subgraph Backend [Backend: FastAPI on 127.0.0.1:8000]
        S[Collectors<br/>every 4 h + on demand]
        T[Triage rules<br/>triage.yaml]
        C[Optional Claude analysis]
        R[Reply classifier<br/>rules in pt, en, es, fr]
        DB[(SQLite)]
    end
    UI[React frontend<br/>kanban, Atualizações]
    A --> S
    G --> S
    G --> R
    S --> T --> DB
    T -.-> C -.-> DB
    R --> DB
    DB <--> UI
```

| Layer    | Technology |
| -------- | ---------- |
| Frontend | React, Vite, TypeScript, TanStack Query, dnd-kit, Radix UI |
| Backend  | Python 3.12, FastAPI, Pydantic, APScheduler, httpx |
| Database | SQLite, SQLAlchemy 2.0, Alembic |
| Gmail    | OAuth with `gmail.readonly`, token in the system keyring |
| AI (optional) | Anthropic SDK, Claude Haiku |
| Tests    | pytest, Vitest, GitHub Actions |
| Quality  | Ruff, ESLint, Prettier, gitleaks |

## Technical decisions

- **SQLite.** One person, one machine: a single file needs no server, is easy to back up and
  is enough for tens of thousands of listings. SQLAlchemy and Alembic keep the move to
  PostgreSQL a configuration change. A unique key on (source, external id) is what keeps
  each listing once, whatever a source sends again.
- **Read-only Gmail.** The app asks for `gmail.readonly` only, searches only the alert senders
  and the recruiting systems, and never stores an email body: for replies it keeps sender,
  subject, date, a short snippet and the message id. The token lives in the system keychain,
  not in a file.
- **Parsers that survive template changes.** Each alert parser anchors on the most stable
  part of the email, the link to the job and its id (`/jobs/view/<id>` on LinkedIn), reads the
  plain-text part and treats the rest as optional. One email that fails is counted and skipped,
  not the whole run, and the Coletas window shows emails read against jobs found per source,
  so a template change shows up as "read 11, found 0" instead of silence. Every parser has
  tests against saved alert emails, anonymized.
- **Rules first, AI optional.** Triage and reply classification are plain rules, testable and
  free. Claude only adds a requirement-by-requirement check of listings that already passed
  the rules, is off by default, and code (not the model) turns its answer into a verdict.
- **Nothing changes behind your back.** A reply suggests a status; only Aceitar moves the job,
  and it leaves a note saying which email did it.
- **Respecting the sources.** Public APIs and feeds only, with a pause between requests;
  no scraping behind logins and no bypassing bot protection.

## Run it with your own data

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
search page), Sólides (remote jobs from the portal's search API, same terms as Gupy), We Work
Remotely (category RSS feeds) and the careers sites listed in `collection.company_sites`
(Ashby, Greenhouse and Lever APIs).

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

The same checks run in GitHub Actions on every push.

```bash
cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check .
cd frontend && npm test && npm run lint && npm run format:check && npm run build
```

Run `pre-commit install` once after cloning. Before each commit, gitleaks blocks secrets and
another hook refuses personal files.

Personal data never goes in the repository. Your profile lives in `backend/config/triage.yaml`
and your Claude credential in `backend/.env` or in `ant auth login`; Git ignores both files and
the hook refuses them. The repository only ships generic templates: `triage.example.yaml` and
`.env.example`.

## License

[MIT](LICENSE)

# Platforma web de monitorizare real-time a întârzierilor STB

MOPS lab project: an open, continuously updated history of real delays for Bucharest-Ilfov surface public transport, built from the TPBI GTFS / GTFS-RT feeds.

| Folder | Content |
|---|---|
| `docs/` | Requirements, user stories, product backlog, estimation, diagrams |
| `collector/` | Raw GTFS-RT archiver running 24/7 on the VPS (T-01), see its README |
| `backend/` | FastAPI API, SQLAlchemy + Alembic, PostgreSQL |
| `frontend/` | React + TypeScript web app (Vite) |
| `deploy/` | Production setup for the VPS (Docker Compose, Caddy), see its README |

## Run locally

Requirements: Docker with Compose.

Quick start (macOS / Linux / WSL / Git Bash): starts everything, imports the timetable and generates fake arrivals if the database has none; safe to run again.

```bash
./start.sh            # --no-fake: no fake arrivals, --test: also run the backend tests
```

Or step by step, as below:

```bash
docker compose up --build
```

- Web app: http://localhost:5173
- API docs (OpenAPI): http://localhost:8000/api/docs
- Health check: http://localhost:8000/api/health

The backend and frontend folders are mounted into the containers, so code changes reload automatically.

### Load the timetable

The database starts empty. Download the TPBI GTFS archive and import it with the US-01 importer (run each command on its own; the import prints nothing until it ends and can take a few minutes):

```bash
curl -L -A "Mozilla/5.0" -o backend/gtfs.zip https://gtfs.tpbi.ro/regional/BUCHAREST-REGION.zip
docker compose exec backend python -m app.gtfs gtfs.zip
rm backend/gtfs.zip
```

- On Windows PowerShell use `curl.exe` (plain `curl` is another command there), `backend\gtfs.zip` and `Remove-Item` instead of `rm`.
- The TPBI server rejects requests without a browser-like User-Agent, hence `-A`.
- The import should print `gtfs.zip: imported <version> (feed_version_id=<n>)`. An archive already imported is skipped.
- The VPS collector keeps every timetable version in `/var/lib/stb-collector/static/`; copy that folder locally and run `python -m app.gtfs --all <folder>` to import them all.

### Detect arrivals and compute delays

From the snapshots archived by the collector (`/var/lib/stb-collector/raw/`), copy the same day or hour of `vehiclePositions/` and `tripUpdates/` into `backend/`, then:

```bash
# US-02: store the arrivals
docker compose exec backend python -m app.arrivals <vehiclePositions folder> --trip-updates <tripUpdates folder> --save
# US-03: compute their delays
docker compose exec backend python -m app.delays
```

- `--trip-updates` fills the stops a vehicle skipped between two positions with the Trip Updates estimate (US-02b); without it they are left out.
- `--save` also stores when each trip left its first stop, with the delay against the timetable (US-17, table `departures`). Trips that are not in an imported timetable are left out.
- `python -m app.arrivals <folder>` without `--save` only prints a summary; `--csv arrivals.csv` also writes the arrivals to a file.
- `python -m app.delays` prints how many delays were computed, how many arrivals are at the first stop of their trip (no delay: vehicles wait at the terminus) and how many have no match in the timetable.
- Both are safe to run again: arrivals and delays already stored are kept. Import the timetables first: each arrival uses the one downloaded last before it.

To do all of this in one step, for every finished day of a copied archive (`static/`, `raw/` and `polls/`, in the same folders as on the VPS), including the data coverage below:

```bash
docker compose exec backend python -m app.daily <archive folder> --days 3
```

A processed day is remembered and skipped next time. In production the `job` container runs this every hour (T-08, see `deploy/README.md`).

### Fake arrivals for the statistics pages

Until arrival detection fills `arrivals` with real data, generate fake arrivals from the imported timetable (random delays, tagged `vehicle_id = 'DEV-FAKE'`). Never run this in production.

```bash
docker compose exec backend python -m scripts.dev_fake_arrivals --days 30 --lines 41,178,1
docker compose exec backend python -m scripts.dev_fake_arrivals --clear
```

- `--days`: how many days back from today (default 7); `--lines`: line numbers (default: all lines).
- `--sample 0.1` keeps 10% of the scheduled stops, useful for all lines (all lines for 30 days is ~16M rows).
- `--clear` removes all fake arrivals.
- The script refuses to run once `arrivals` holds real data. Clear the fake arrivals before saving real ones: real arrivals for a trip and stop that already has a fake row are skipped.

### Data coverage

The "Analiză" section shows when the collector worked (US-09). Load it from the collector's logs; copy the whole `/var/lib/stb-collector/polls/` folder into `backend/`, then:

```bash
docker compose exec backend python -m app.coverage polls
```

Each run replaces what was stored, so always use the logs of all days.

### Accounts

Login uses a 15-minute access token and a 7-day session kept in an httpOnly cookie (decision 20 in `docs/model-date.md`). Locally the defaults work as they are; anywhere else set:

- `JWT_SECRET`: a long random value (e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"`);
- `COOKIE_SECURE=true`: the session cookie is then sent over HTTPS only.

### Public API

The statistics and the recorded arrivals can be read by any script, without an account (US-16). The documentation is at `/api/docs`, with a short introduction in the web app, under Analiză (`#/analysis/api`).

```bash
curl "http://localhost:8000/api/arrivals?route_id=57&date_from=2026-12-07&date_to=2026-12-07"
```

`GET /api/arrivals` returns pages of at most 1000: repeat the request with `cursor` set to the `next_cursor` received, until it is `null`.

Each IP address can make 120 requests a minute, the web app included:

- `RATE_LIMIT_PER_MINUTE` changes the limit;
- `FORWARDED_ALLOW_IPS` must name the proxy in front of the backend (`*` when only the proxy can reach it). Without it, all visitors behind the proxy count as one.

### Run the tests

The tests expect an empty database, so they use a separate `stb_test` database (create it once; recreate it after `docker compose down -v`):

```bash
docker compose exec db psql -U stb -c "create database stb_test"
docker compose exec -e DATABASE_URL=postgresql+psycopg://stb:stb@db:5432/stb_test backend sh -c "alembic upgrade head && pytest"
```

Frontend checks (the same as CI):

```bash
cd frontend
npm run lint
npm run build
```

### Reset the database

Deletes all data (timetable, test database); the migrations run again at the next start:

```bash
docker compose down -v
docker compose up --build
```

Needed when switching to a branch that lacks a migration the database already has (`Can't locate revision ...` at startup).

## Backend without Docker

Needs a PostgreSQL database (e.g. `docker compose up db`).

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload
```

Tests against the separate test database (see [Run the tests](#run-the-tests)):

```bash
DATABASE_URL=postgresql+psycopg://stb:stb@localhost:5432/stb_test .venv/bin/alembic upgrade head
DATABASE_URL=postgresql+psycopg://stb:stb@localhost:5432/stb_test .venv/bin/pytest
```

New table: add the model under `app/` (subclass `app.db.Base`), import it in `alembic/env.py`, then:

```bash
.venv/bin/alembic revision --autogenerate -m "describe the change"
.venv/bin/alembic upgrade head
```

## Frontend without Docker

```bash
cd frontend
npm install
npm run dev     # proxies /api to http://localhost:8000
npm run lint
npm run build
```

The UI uses Tailwind CSS and shadcn/ui (T-05). Components are copied into `src/components/ui/` (generated code, not linted); add one with `npx shadcn@latest add <name>` (e.g. `dialog`), then import it from `@/components/ui/<name>`. Design for a phone first: one column, and `sm:` classes for wider screens.

## Workflow

- One branch per story or task (`feat/us-01-...`, `fix/...`, `docs/...`), merged through a Pull Request.
- Every PR is reviewed by a developer other than the author.
- CI (GitHub Actions) runs on every PR: backend tests with coverage against PostgreSQL, migrations, collector tests, frontend lint and build.
- TDD stories: separate commits for Red (failing test), Green, Refactor.

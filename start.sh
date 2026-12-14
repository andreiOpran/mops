#!/usr/bin/env bash
# Start the app locally with something to look at (see README, "Run locally").
#
#   ./start.sh            start db + API + web app, import the timetable and
#                         generate fake arrivals if the database has none
#   ./start.sh --no-fake  skip the fake arrivals
#   ./start.sh --test     also run the backend tests (separate stb_test database)
#
# Safe to run again: steps already done are skipped. Stop with `docker compose down`.
set -euo pipefail

GTFS_URL="https://gtfs.tpbi.ro/regional/BUCHAREST-REGION.zip"
FAKE_DAYS=7
FAKE_SAMPLE=0.2   # share of the scheduled stops kept, for every line

fake=1
test=0
for arg in "$@"; do
  case "$arg" in
    --no-fake) fake=0 ;;
    --test) test=1 ;;
    -h | --help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $arg (see --help)" >&2; exit 1 ;;
  esac
done

cd "$(dirname "$0")"

step() { printf '\n==> %s\n' "$*"; }
sql() { docker compose exec -T db psql -U stb -tAc "$1"; }

if ! docker info >/dev/null 2>&1; then
  echo "Docker is not running: start Docker Desktop and try again." >&2
  exit 1
fi

step "Starting the database, API and web app"
docker compose up --build -d

step "Waiting for the API (it applies the migrations first)"
for _ in $(seq 1 60); do
  if curl -fs http://localhost:8000/api/health >/dev/null 2>&1; then break; fi
  sleep 2
done
if ! curl -fs http://localhost:8000/api/health >/dev/null 2>&1; then
  echo "The API did not start. Look at: docker compose logs backend" >&2
  echo "('Can't locate revision' = database from another branch: docker compose down -v)" >&2
  exit 1
fi

if [ "$(sql 'select count(*) from feed_versions')" = "0" ]; then
  step "Importing the TPBI timetable (download + a few minutes of silence)"
  trap 'rm -f backend/gtfs.zip' EXIT
  curl -fL -A "Mozilla/5.0" -o backend/gtfs.zip "$GTFS_URL"
  docker compose exec -T backend python -m app.gtfs gtfs.zip
  rm -f backend/gtfs.zip
else
  step "Timetable already imported, skipping"
fi

if [ "$fake" = 1 ]; then
  if [ "$(sql 'select count(*) from arrivals')" = "0" ]; then
    step "Generating fake arrivals: last $FAKE_DAYS days, all lines, ${FAKE_SAMPLE} of the stops"
    docker compose exec -T backend python -m scripts.dev_fake_arrivals --days "$FAKE_DAYS" --sample "$FAKE_SAMPLE"
  else
    step "Arrivals already present, skipping the fake ones"
  fi
fi

if [ "$test" = 1 ]; then
  step "Running the backend tests on the stb_test database"
  if [ "$(sql "select count(*) from pg_database where datname = 'stb_test'")" = "0" ]; then
    sql "create database stb_test" >/dev/null
  fi
  docker compose exec -T -e DATABASE_URL=postgresql+psycopg://stb:stb@db:5432/stb_test backend \
    sh -c "alembic upgrade head && pytest -q"
fi

cat <<'EOF'

Ready:
  Web app   http://localhost:5173
  API docs  http://localhost:8000/api/docs

  Logs:     docker compose logs -f
  Stop:     docker compose down
  Reset:    docker compose down -v   (deletes all data)
EOF

#!/usr/bin/env bash
# Puts one version of main in production (T-07). See deploy/README.md.
#
#   mops-deploy <full commit id>
#
# Installed on the server as /usr/local/sbin/mops-deploy and run as root by
# GitHub Actions, over SSH, with a key that can do nothing else. The argument is
# the only thing it takes from outside, and only commits of main are accepted.
set -euo pipefail

# sudo clears the environment, so on the server these are always the defaults;
# the tests set their own.
DIR=${MOPS_DIR:-/home/mops/mops}
REPO=${MOPS_REPO:-https://github.com/andreiOpran/mops.git}
STATE=${MOPS_STATE:-/var/lib/mops-deploy}
KEEP_BACKUPS=10

fail() {
  echo "error: $1" >&2
  exit "${2:-1}"
}

[[ $# -eq 1 && $1 =~ ^[0-9a-f]{40}$ ]] || fail "expected one full commit id (40 characters)" 2
version=$1

mkdir -p "$STATE"
exec 9>"$STATE/lock"
flock -n 9 || fail "another deployment is running"

# The repository is public and GitHub serves the commits of any pull request
# from it, so it is not enough that the commit exists: it must be part of main.
git=(git --git-dir="$STATE/repo.git")
[[ -d $STATE/repo.git ]] || git init -q --bare "$STATE/repo.git"
"${git[@]}" fetch -q "$REPO" +refs/heads/main:refs/heads/main
"${git[@]}" merge-base --is-ancestor "$version" refs/heads/main 2>/dev/null ||
  fail "$version is not a commit of main"

cd "$DIR"
compose=(docker compose --project-directory "$DIR" -f "$DIR/docker-compose.yml")
previous=$(sed -n 's/^TAG=//p' .env)
old=$(mktemp -d "$STATE/old.XXXXXX")
trap 'rm -rf "$old"' EXIT
cp docker-compose.yml Caddyfile .env "$old/"

# Written in place, so that owner and permissions stay the same.
restore() {
  local file
  for file in docker-compose.yml Caddyfile .env; do cat "$old/$file" >"$file"; done
}

start() {
  "${compose[@]}" up -d --no-build --wait --wait-timeout 300 || return 1
  # a changed Caddyfile is only read when the web server starts
  cmp -s Caddyfile "$old/Caddyfile" || "${compose[@]}" restart web
}

# Accounts and favorites exist nowhere else. The arrivals and the timetables
# can be computed again from the collector's files.
backup() {
  local file
  mkdir -p backups && chmod 700 backups
  file=backups/$(date -u +%Y%m%dT%H%M%SZ).dump
  if ! (umask 077 && "${compose[@]}" exec -T db pg_dump -U stb -Fc \
    --exclude-table-data=arrivals --exclude-table-data=stop_times stb >"$file"); then
    rm -f "$file"
    return 1
  fi
  find backups -name '*.dump' | sort | head -n "-$KEEP_BACKUPS" | xargs -r rm --
}

"${git[@]}" show "$version:deploy/docker-compose.yml" >docker-compose.yml
"${git[@]}" show "$version:deploy/Caddyfile" >Caddyfile
sed "s/^TAG=.*/TAG=$version/" "$old/.env" >.env

# What is printed ends up in the public log of GitHub Actions: never print .env
# or the logs of the containers, which have the addresses of the visitors.
echo "deploying $version (running: $previous)"
# The job uses the backend image. The database is not updated here.
"${compose[@]}" pull -q backend web || { restore; fail "could not download the images, nothing was changed"; }
backup || { restore; fail "could not back up the database, nothing was changed"; }
if ! start; then
  restore
  echo "error: $version did not start, going back to $previous" >&2
  "${compose[@]}" up -d --no-build --wait --wait-timeout 300 || fail "$previous does not start either"
  fail "$version was not deployed, $previous is running again"
fi
echo "deployed $version"

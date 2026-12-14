# Production deployment (T-06)

```text
Browser --HTTPS--> web (Caddy) --+-- /      built React app
                                 +-- /api   backend (FastAPI) --> db (PostgreSQL)
                                                                  ^
collector's files (read only) --> job (arrivals, delays) ---------+
```

Only Caddy is reachable from outside, on ports 80 and 443. It gets and renews the HTTPS certificate by itself. The collector (`collector/`) is separate: deploying never restarts it.

| File | Content |
|---|---|
| `docker-compose.yml` | the four services, with memory limits so the collector always has room |
| `Caddyfile` | HTTPS, security headers, `/api` proxy, web app |
| `mops-deploy.sh` | puts a version online; started by GitHub Actions |
| `.env.example` | settings to copy to `.env`; **`.env` holds the passwords and is never committed** |

## Prepare the server (once)

1. Point the DNS name to the server's IP.
2. On the server:

```bash
# Docker from Ubuntu's packages, updated together with the system
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2

# 2 GB of swap: the server has 2 GB of RAM
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# let the web traffic in (also check the firewall in the provider's panel)
sudo ufw allow 80/tcp && sudo ufw allow 443
```

Do not install Docker with `snap` (Ubuntu suggests it when the command is missing): it runs in a sandbox that cannot see `/var/lib`, so the `job` container does not find the collector's files. `which docker` must say `/usr/bin/docker`.

The collector's files are on a separate 150 GB disk (T-02), mounted by this line in `/etc/fstab`:

```text
UUID=<id from: sudo blkid> /var/lib/stb-collector ext4 defaults,noatime,nofail 0 2
```

3. From the repository, on your computer, copy the deployment files:

```bash
ssh mops 'mkdir -p ~/mops'
rsync -a deploy/docker-compose.yml deploy/Caddyfile deploy/.env.example mops:mops/
```

4. On the server, create `.env` with the site name and two generated passwords:

```bash
cd ~/mops && umask 077 && cp .env.example .env
sed -i "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 32)/; s/^JWT_SECRET=.*/JWT_SECRET=$(openssl rand -hex 32)/" .env
getent group stbcollector    # the number is COLLECTOR_GID
nano .env    # set SITE_ADDRESS and COLLECTOR_GID
```

## Deploy a version

After every merge to `main`, GitHub Actions runs the tests and publishes the images in `ghcr.io`, named after the commit. There are two ways to put a version online:

- **By itself, after a merge:** write `[deploy]` in the title of the pull request, or in the message of any of its commits. The merge is then deployed as soon as the tests pass and the images are published. Without it, a merge changes nothing on the server.
- **By hand:** **Actions > Deploy > Run workflow**. Leave the version empty for the latest commit of `main`, or give the full commit id of an older one.

On the server this runs `mops-deploy`, which:

1. accepts only commits of `main`;
2. takes `docker-compose.yml` and `Caddyfile` from that commit and downloads the images;
3. backs up the database in `~/mops/backups` (the last 10, without arrivals and stop times, which can be computed again);
4. starts the new version and waits for it to work; if it does not, the previous version is started again.

The backend applies the database migrations when it starts. **Going back over a migration does not work:** an older version does not start on a newer database. Fix the problem in a new version instead.

**A migration that takes minutes has to be prepared by hand:** a backend that is not ready after about two minutes counts as broken and is rolled back. New indexes on `arrivals` are such a case. Build them before the deployment, while the site is running; the migration then finds them and only records them. For migration `0008`:

```bash
sudo docker compose exec -T db psql -U stb -d stb -v ON_ERROR_STOP=1 <<'SQL'
CREATE INDEX CONCURRENTLY ix_arrivals_line_stats ON arrivals (route_id, service_date)
  INCLUDE (delay_seconds, scheduled_at, feed_version_id, trip_id);
CREATE INDEX CONCURRENTLY ix_arrivals_stop_stats ON arrivals (stop_id, service_date)
  INCLUDE (route_id, delay_seconds, scheduled_at, feed_version_id, trip_id);
CREATE INDEX CONCURRENTLY ix_arrivals_rankings ON arrivals (service_date, route_id, stop_id)
  INCLUDE (delay_seconds);
SQL
```

An interrupted `CREATE INDEX CONCURRENTLY` leaves an unusable index behind: drop it with `DROP INDEX <name>` and build it again.

If a version needs a new setting, add it to `~/mops/.env` on the server **before** deploying it. The log of the deployment is public and does not say why a container failed; look on the server: `sudo docker compose logs --tail 50 backend`.

## Set up the deployment from GitHub (once)

`mops-deploy` runs as root and GitHub gets an SSH key that can only start it. On your computer:

```bash
ssh-keygen -t ed25519 -N '' -C github-actions -f ~/.ssh/mops-deploy-key    # not in the repository
scp deploy/mops-deploy.sh ~/.ssh/mops-deploy-key.pub mops:
```

On the server:

```bash
sudo install -o root -g root -m 755 mops-deploy.sh /usr/local/sbin/mops-deploy
echo 'mops ALL=(root) NOPASSWD: /usr/local/sbin/mops-deploy' | sudo tee /etc/sudoers.d/mops-deploy
sudo chmod 440 /etc/sudoers.d/mops-deploy && sudo visudo -c
echo "restrict,command=\"sudo -n /usr/local/sbin/mops-deploy \\\"\$SSH_ORIGINAL_COMMAND\\\"\" $(cat mops-deploy-key.pub)" >> ~/.ssh/authorized_keys
tail -1 ~/.ssh/authorized_keys    # restrict,command="sudo -n /usr/local/sbin/mops-deploy \"$SSH_ORIGINAL_COMMAND\"" ssh-ed25519 ...
rm mops-deploy.sh mops-deploy-key.pub
```

Check the key from your computer: `ssh -i ~/.ssh/mops-deploy-key -o IdentitiesOnly=yes mops@<server IP> id` must answer `expected one full commit id`, not run `id`.

In the repository settings on GitHub:

1. **Environments**: create `production` and allow only the branch `main` to deploy to it.
2. In this environment, add the secrets `DEPLOY_HOST` (the server's IP), `DEPLOY_SSH_KEY` (the content of `~/.ssh/mops-deploy-key`) and `DEPLOY_KNOWN_HOSTS` (the output of `ssh-keyscan -t ed25519 <server IP>`), and the variable `SITE_URL` (`https://<site>`).
3. After the first images are published: check that the packages `mops-backend` and `mops-web` are public, so that the server can download them without an account. If they are not: **Package settings > Change visibility**.

Then delete `~/.ssh/mops-deploy-key` and its `.pub` file from your computer. When `mops-deploy.sh` changes, install it on the server again: it never updates itself.

## Deploy without GitHub

If GitHub Actions does not work, build on your computer, not on the server: a build there could take the memory the collector needs. From an up-to-date `main`:

```bash
export TAG=$(git rev-parse HEAD)
SITE_ADDRESS=x POSTGRES_PASSWORD=x JWT_SECRET=x COLLECTOR_GID=0 docker compose -f deploy/docker-compose.yml build
docker save ghcr.io/andreiopran/mops-backend:$TAG ghcr.io/andreiopran/mops-web:$TAG | gzip > /tmp/mops-$TAG.tar.gz
rsync -a --progress /tmp/mops-$TAG.tar.gz deploy/docker-compose.yml deploy/Caddyfile mops:mops/
```

On the server, with the same version:

```bash
cd ~/mops
sudo docker load -i mops-<version>.tar.gz
sed -i "s/^TAG=.*/TAG=<version>/" .env
sudo docker compose up -d --no-build
sudo docker compose ps        # all four "Up", backend and db "healthy"
```

After a `Caddyfile` change also run `sudo docker compose restart web`.

## Process the collected data

The `job` container does it by itself, from the collector's files (it can only read them). Every hour it imports the new timetables, updates the data coverage and looks for finished days that were not processed yet, at most 3 days back. A day is finished at 00:00 UTC (02:00 in Bucharest, 03:00 in summer) and is processed once.

```bash
sudo docker compose logs --tail 30 job
sudo docker compose exec db psql -U stb -c "select * from processed_days order by day"
```

**Older days:** process them once, with the hourly job stopped so that only one runs at a time. Each day takes several minutes, so start it in the background:

```bash
cd ~/mops
sudo docker compose stop job
sudo docker compose run -d --name backfill job python -m app.daily /data --days 60
sudo docker logs -f backfill      # Ctrl+C stops only the display
# when it is done:
sudo docker rm backfill && sudo docker compose start job
```

If it is interrupted, run it again: the days already processed are skipped.

## Check and maintain

```bash
curl https://<site>/api/health                  # {"status":"ok","database":"ok"}
sudo docker compose logs --tail 50 backend
systemctl is-active stb-collector               # the collector is still running
```

Never run `docker compose down -v` here: it deletes the database and the certificates.

## Back up and restore the database

Every deployment saves the accounts and favorites in `~/mops/backups`. For a copy of everything, also the arrivals:

```bash
umask 077
sudo docker exec mops-prod-db-1 pg_dump -U stb -Fc stb < /dev/null > ~/stb-$(date +%F).dump
```

Keep `< /dev/null`, and `docker exec` instead of `docker compose exec`: with `sudo` in a terminal, Compose can hang waiting for the keyboard.

**Everything, from a full copy**, into a new empty database, before the backend starts:

```bash
sudo docker compose up -d --no-build --wait db
sudo docker exec -i mops-prod-db-1 pg_restore -U stb -d stb --exit-on-error < ~/stb-<date>.dump
sudo docker compose up -d --no-build --wait
```

**Only the accounts and favorites, from a backup of a deployment**, into a new database where nobody has signed up yet. Start the site first, so that the backend creates the tables, then:

```bash
for table in users favorites users_id_seq; do    # in this order
  sudo cat ~/mops/backups/<time>.dump | sudo docker exec -i mops-prod-db-1 pg_restore -U stb -d stb --data-only --exit-on-error -t $table
done
```

Users have to log in again. The `job` container imports the timetables and processes the last 3 days by itself; for the rest see "Older days" above.

## Try it locally

```bash
cd deploy && cp .env.example .env
# in .env: SITE_ADDRESS=localhost, any two passwords, HTTP_PORT=8088, HTTPS_PORT=8443
docker compose up --build -d web    # without the job, which needs the collector's files
```

Then open https://localhost:8443 (the browser warns about the certificate: it is a local one). Stop with `docker compose down -v`.

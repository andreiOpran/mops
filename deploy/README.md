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
| `.env.example` | settings to copy to `.env`; **`.env` holds the passwords and is never committed** |

## Prepare the server (once)

1. Point the DNS name to the server's IP.
2. On the server:

```bash
# 2 GB of swap: the server has 2 GB of RAM
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# let the web traffic in (also check the firewall in the provider's panel)
sudo ufw allow 80/tcp && sudo ufw allow 443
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

Images are built on your computer, not on the server: a build there could take the memory the collector needs. From an up-to-date `main`:

```bash
export TAG=$(git rev-parse --short HEAD)
SITE_ADDRESS=x POSTGRES_PASSWORD=x JWT_SECRET=x COLLECTOR_GID=0 docker compose -f deploy/docker-compose.yml build
docker save ghcr.io/andreiopran/mops-backend:$TAG ghcr.io/andreiopran/mops-web:$TAG | gzip > /tmp/mops-$TAG.tar.gz
rsync -a --progress /tmp/mops-$TAG.tar.gz mops:mops/
```

On the server, with the same version:

```bash
cd ~/mops
sudo docker load -i mops-<version>.tar.gz
sed -i "s/^TAG=.*/TAG=<version>/" .env
sudo docker compose up -d --no-build
sudo docker compose ps        # all four "Up", backend and db "healthy"
```

The backend applies the database migrations when it starts. If `docker-compose.yml` or `Caddyfile` changed, copy them again first; after a `Caddyfile` change also run `sudo docker compose restart web`.

**Going back:** set `TAG` to the previous version and run `up -d --no-build` again. This does not undo a database migration.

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
sudo docker compose exec -T db pg_dump -U stb -Fc stb > stb-$(date +%F).dump    # database backup
```

Never run `docker compose down -v` here: it deletes the database and the certificates.

## Try it locally

```bash
cd deploy && cp .env.example .env
# in .env: SITE_ADDRESS=localhost, any two passwords, HTTP_PORT=8088, HTTPS_PORT=8443
docker compose up --build -d web    # without the job, which needs the collector's files
```

Then open https://localhost:8443 (the browser warns about the certificate: it is a local one). Stop with `docker compose down -v`.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml ./
COPY app ./app
# .[dev] adds the test tools; deploy/docker-compose.yml installs only "."
ARG INSTALL=.[dev]
RUN pip install --no-cache-dir -e "$INSTALL"

COPY . .

EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]

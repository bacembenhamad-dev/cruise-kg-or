# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    PYTHONPATH=/app/src \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-dev || uv sync --no-dev

# Tests, lint, scripts: the repo is mounted at /app by docker-compose.
FROM base AS dev
RUN uv sync --frozen || uv sync

# Dashboard image.
FROM base AS app
COPY src/ ./src/
COPY conf/ ./conf/
COPY seed/ ./seed/
COPY scenarios/ ./scenarios/
COPY .streamlit/ ./.streamlit/
EXPOSE 8501
CMD ["uv", "run", "--no-sync", "streamlit", "run", "src/cruise/app/main.py"]

FROM python:3.14.11-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.13.16 /uv /usr/local/bin/uv
RUN apt-get update \
    && apt-get install -y --no-install-recommends libmagic1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/fastapi-clean-template
ENV PATH="/opt/fastapi-clean-template/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY .python-version pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache

COPY src/ src/
COPY migrations/ migrations/
COPY staticfiles/ staticfiles/
COPY alembic.ini ./
RUN mkdir -p media

EXPOSE 60800
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "60800"]

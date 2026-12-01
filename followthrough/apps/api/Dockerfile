FROM ghcr.io/astral-sh/uv:0.13.7 AS uv
FROM python:3.12-slim
COPY --from=uv /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/followthrough/apps/api
COPY followthrough/connectors /app/followthrough/connectors
COPY followthrough/apps/api/pyproject.toml followthrough/apps/api/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
RUN useradd --system --uid 10001 followthrough && mkdir -p /run/followthrough-google && chown 10001:10001 /run/followthrough-google && chmod 700 /run/followthrough-google
COPY --chown=10001:10001 followthrough/apps/api/app ./app
COPY --chown=10001:10001 followthrough/fixtures /app/followthrough/fixtures
RUN uv sync --frozen --no-dev && chmod -R a+rX .venv /app/followthrough/connectors
USER followthrough
EXPOSE 8100
HEALTHCHECK --interval=30s --timeout=3s CMD ["/app/followthrough/apps/api/.venv/bin/python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8100/health',timeout=2)"]
CMD ["/app/followthrough/apps/api/.venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8100", "--no-access-log", "--no-proxy-headers"]

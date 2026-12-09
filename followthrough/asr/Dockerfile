FROM ghcr.io/astral-sh/uv:0.13.7 AS uv
FROM python:3.12-slim
COPY --from=uv /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LOCAL_ASR_CACHE=/cache
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev && useradd --system --uid 10001 asr && mkdir /cache && chown 10001:10001 /cache
COPY --chown=10001:10001 app.py worker.py preload.py ./
USER asr
EXPOSE 8200
CMD ["/app/.venv/bin/uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8200", "--workers", "1", "--no-access-log", "--no-proxy-headers"]

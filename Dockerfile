# COP-ilot API (feature 21). Built by docker-compose.yml; see docs/on-prem.md.
# The source stays in /app and is installed in editable mode: config/, prompts/ and the rules read files relative to
# the repository root, so a plain (non-editable) install would not find them.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY core ./core
COPY ingest ./ingest
COPY align ./align
COPY sim ./sim
COPY api ./api
COPY config ./config
COPY prompts ./prompts
RUN pip install -e . \
    && mkdir -p data cache runs \
    && useradd --system --no-create-home --uid 10001 copilot \
    && chown copilot cache runs

COPY deploy/start-api.sh /usr/local/bin/start-api
RUN chmod +x /usr/local/bin/start-api

# not root (docs/security.md S0.6). On Linux the mounted cache/ and runs/ must be writable for uid 10001.
USER copilot
EXPOSE 8000
CMD ["start-api"]

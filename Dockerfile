# COP-ilot API (feature 21). Built by docker-compose.yml; see docs/on-prem.md.
# The source stays in /app and is installed in editable mode: config/, prompts/ and the rules read files relative to
# the repository root, so a plain (non-editable) install would not find them.
# base image pinned by digest (docs/security.md S1.5); Dependabot proposes updates
# Python 3.12: the version CI, the lock files and every test run use (3.13 came in by a Dependabot bump, untested).
# Debian trixie: OpenSSL 3.5, so Python's own TLS (model calls, sign-in) offers the hybrid post-quantum
# X25519MLKEM768 key exchange (phase 3). Same digest as python:3.12-slim today.
FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# stop the build rather than ship a TLS library without post-quantum key exchange
RUN python -c "import ssl,sys; v=ssl.OPENSSL_VERSION_INFO; print(ssl.OPENSSL_VERSION); sys.exit(0 if v[:2] >= (3, 5) else 1)"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md requirements.lock ./
COPY core ./core
COPY ingest ./ingest
COPY align ./align
COPY sim ./sim
COPY api ./api
COPY config ./config
COPY prompts ./prompts
# the locked versions only, every file checked against its hash; then the app itself without resolving again
RUN pip install --require-hashes -r requirements.lock \
    && pip install --no-deps -e . \
    && mkdir -p data cache runs anchors \
    && useradd --system --no-create-home --uid 10001 copilot \
    && chown copilot cache runs anchors

COPY deploy/start-api.sh /usr/local/bin/start-api
RUN chmod +x /usr/local/bin/start-api

# not root (docs/security.md S0.6). On Linux the mounted cache/ and runs/ must be writable for uid 10001.
USER copilot
EXPOSE 8000
CMD ["start-api"]

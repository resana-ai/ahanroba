ARG MIRROR=docker.io
ARG PYTHON_VERSION=3.14
ARG UV_VERSION=0.11

FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

FROM ${MIRROR}/library/python:${PYTHON_VERSION}-slim AS build
COPY --from=uv /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=secret,id=ca_bundle,required=false \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=apps,target=apps \
    --mount=type=bind,source=packages,target=packages \
    --mount=type=bind,source=platform,target=platform \
    if [ -s /run/secrets/ca_bundle ]; then export SSL_CERT_FILE=/run/secrets/ca_bundle; fi; \
    uv sync --locked --no-dev --package resana-core --no-install-workspace
COPY pyproject.toml uv.lock ./
COPY packages packages
COPY platform platform
COPY apps/api/pyproject.toml apps/api/pyproject.toml
COPY apps/search/pyproject.toml apps/search/pyproject.toml
COPY apps/import/pyproject.toml apps/import/pyproject.toml
COPY apps/agent/pyproject.toml apps/agent/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=secret,id=ca_bundle,required=false \
    if [ -s /run/secrets/ca_bundle ]; then export SSL_CERT_FILE=/run/secrets/ca_bundle; fi; \
    uv sync --locked --no-dev --package resana-core --no-editable

FROM ${MIRROR}/library/python:${PYTHON_VERSION}-slim AS runtime
ARG VERSION=dev
ARG REVISION=unknown
LABEL org.opencontainers.image.title="resana-core" \
      org.opencontainers.image.source="https://github.com/resana-ai/ahanroba" \
      org.opencontainers.image.vendor="Resana AI" \
      org.opencontainers.image.licenses="LicenseRef-Proprietary" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}"
# Debian drops superseded package versions after security updates, so exact pins
# would break rebuilds; the base image tag and the image scan bound what ships.
# hadolint ignore=DL3008
RUN apt-get update \
 && apt-get install --yes --no-install-recommends \
      tesseract-ocr tesseract-ocr-fas tesseract-ocr-eng \
      poppler-utils libreoffice-writer-nogui \
 && rm -rf /var/lib/apt/lists/* \
 && python -m pip uninstall --yes --quiet pip \
 && groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid 10001 --home-dir /tmp --shell /usr/sbin/nologin app \
 && mkdir -p /var/cache/resana/models \
 && chown 10001:10001 /var/cache/resana/models
COPY --from=build --chown=10001:10001 /opt/venv /opt/venv
COPY --chown=10001:10001 platform/core/alembic.ini /app/core/alembic.ini
COPY --chown=10001:10001 platform/core/migrations /app/core/migrations
COPY --chown=10001:10001 prompts /app/prompts
COPY --chown=10001:10001 deploy/core/clients.yaml /app/clients.yaml
ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOME=/tmp \
    CORE_MIGRATIONS_ROOT=/app/core \
    CORE_PROMPTS_DIR=/app/prompts \
    CORE_CLIENTS_FILE=/app/clients.yaml \
    CORE_MODEL_CACHE_DIR=/var/cache/resana/models
WORKDIR /app
USER 10001:10001
EXPOSE 8090
ENTRYPOINT ["python", "-m", "resana_core"]
CMD ["serve"]

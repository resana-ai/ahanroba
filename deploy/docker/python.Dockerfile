ARG MIRROR=docker.io
ARG PYTHON_VERSION=3.14
ARG UV_VERSION=0.11

FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

FROM ${MIRROR}/library/python:${PYTHON_VERSION}-slim AS build
COPY --from=uv /uv /uvx /bin/
ARG APP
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
    uv sync --locked --no-dev --package "ahanroba-${APP}" --no-install-workspace
COPY pyproject.toml uv.lock ./
COPY packages packages
COPY apps apps
COPY platform/core/pyproject.toml platform/core/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=secret,id=ca_bundle,required=false \
    if [ -s /run/secrets/ca_bundle ]; then export SSL_CERT_FILE=/run/secrets/ca_bundle; fi; \
    uv sync --locked --no-dev --package "ahanroba-${APP}" --no-editable
RUN mkdir -p /app \
 && if [ -d "apps/${APP}/migrations" ]; then cp -r "apps/${APP}/migrations" "apps/${APP}/alembic.ini" /app/; fi

FROM ${MIRROR}/library/python:${PYTHON_VERSION}-slim AS runtime
ARG APP
ARG VERSION=dev
ARG REVISION=unknown
LABEL org.opencontainers.image.title="ahanroba-${APP}" \
      org.opencontainers.image.source="https://github.com/resana-ai/ahanroba" \
      org.opencontainers.image.vendor="Resana AI" \
      org.opencontainers.image.licenses="LicenseRef-Proprietary" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}"
# The services run from /opt/venv; the base image's pip and the packages it
# vendors are never used and only widen what the image scan must clear.
RUN python -m pip uninstall --yes --quiet pip \
 && groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid 10001 --home-dir /nonexistent --shell /usr/sbin/nologin app
COPY --from=build --chown=10001:10001 /opt/venv /opt/venv
COPY --from=build --chown=10001:10001 /app /app
ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    AHANROBA_ALEMBIC_INI=/app/alembic.ini \
    AHANROBA_AGENT_ALEMBIC_INI=/app/alembic.ini \
    APP_MODULE="ahanroba_${APP}"
WORKDIR /app
USER 10001:10001
EXPOSE 8000
ENTRYPOINT ["sh", "-c", "exec python -m \"$APP_MODULE\" \"$@\"", "--"]
CMD ["serve"]

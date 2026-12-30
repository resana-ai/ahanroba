ARG MIRROR=docker.io
ARG NODE_VERSION=24

FROM ${MIRROR}/library/node:${NODE_VERSION}-alpine AS base
RUN --mount=type=secret,id=ca_bundle,required=false \
    if [ -s /run/secrets/ca_bundle ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca_bundle; fi; \
    npm install --global pnpm@12.10.1
WORKDIR /repo

FROM base AS deps
ARG APP=web
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/${APP}/package.json apps/${APP}/
COPY packages/ui/package.json packages/ui/
# The copied manifests already select the app and its workspace dependencies.
RUN --mount=type=cache,id=pnpm,target=/root/.local/share/pnpm/store \
    --mount=type=secret,id=ca_bundle,required=false \
    if [ -s /run/secrets/ca_bundle ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca_bundle; fi; \
    pnpm install --frozen-lockfile

FROM deps AS build
ARG APP=web
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
RUN pnpm --filter "${APP}" build

FROM ${MIRROR}/library/node:${NODE_VERSION}-alpine AS runtime
# Refresh BusyBox and its matching applets without changing the Node runtime.
RUN apk add --no-cache --upgrade 'busybox>=1.38.0-r12'
ARG APP=web
ARG VERSION=dev
ARG REVISION=unknown
LABEL org.opencontainers.image.title="ahanroba-${APP}" \
      org.opencontainers.image.source="https://github.com/resana-ai/ahanroba" \
      org.opencontainers.image.vendor="Resana AI" \
      org.opencontainers.image.licenses="LicenseRef-Proprietary" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}"
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0 APP=${APP}
WORKDIR /app
# The server needs only node; npm, npx and corepack ship their own dependencies.
RUN rm -rf /usr/local/lib/node_modules /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack /usr/local/bin/yarn /usr/local/bin/yarnpkg /opt/yarn* \
 && addgroup -S -g 10001 app && adduser -S -u 10001 -G app app
COPY --from=build --chown=10001:10001 /repo/apps/${APP}/.next/standalone ./
COPY --from=build --chown=10001:10001 /repo/apps/${APP}/.next/static ./apps/${APP}/.next/static
COPY --from=build --chown=10001:10001 /repo/apps/${APP}/public ./apps/${APP}/public
USER 10001
EXPOSE 3000
CMD ["sh", "-c", "exec node apps/${APP}/server.js"]

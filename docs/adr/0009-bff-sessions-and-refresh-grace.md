# 9. Server-held sessions in the web BFF with a refresh grace window

- Status: Accepted
- Date: 2026-10-06

## Context

The web app signs in with Resana Core (authorization code with PKCE). Keeping tokens in browser storage exposes them to any script on the page. Refresh tokens rotate on every use; when several tabs or parallel requests refresh at the same moment, all but one present an already rotated token, which looks exactly like token theft.

## Decision

The Next.js server is a backend-for-frontend. `/bff/auth/*` handles login, callback, refresh and logout; tokens live only in `HttpOnly`, `Secure`, `SameSite` cookies; `/api/v1/*` forwards calls to the API with the bearer token and the selected organisation, refreshes once on `401`, and rejects cross-site mutations. In Core, a rotated refresh token is still accepted for `CORE_REFRESH_REUSE_GRACE_S` (30 s) when it has a successor; reuse outside that window, or of a token without a successor, revokes the whole token family.

## Consequences

- No token is readable from JavaScript, and the API never sees cookies.
- Concurrent refreshes do not sign users out, while real replay attacks still revoke the session.
- The web server needs the internal API and Core URLs (see `docs/configuration.md`).

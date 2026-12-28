# 12. TypeScript toolchain for the web app

- Status: Accepted
- Date: 2026-10-06

## Context

The web app is Next.js 16 with the App Router, in English and right-to-left Persian. Type checking with the JavaScript `tsc` was the slowest step of the web job.

## Decision

- Type checking uses the native TypeScript preview (`tsgo --noEmit`), with TypeScript 6 kept for editor tooling.
- Next.js builds a `standalone` server image; the React Compiler is on.
- `next-intl` provides routing (English without a prefix and Persian under `/fa` since [ADR 0013](0013-english-first-with-persian.md)) and ICU messages; numbers and dates are formatted per locale so Persian screens show Persian digits.
- API types are generated from the OpenAPI document with `openapi-typescript` and checked for drift in CI.
- Vitest with jsdom covers `lib/` and components; Playwright with axe covers journeys on desktop and a phone, and records the demo media.

## Consequences

- Type checking is fast enough to run on every save and in CI.
- The web app cannot drift from the API contract unnoticed.

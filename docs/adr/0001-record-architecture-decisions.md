# 1. Record architecture decisions

- Status: Accepted
- Date: 2026-10-01

## Context

Ahanroba is built by a product team inside the Resana group and will be operated by people who were not in the room when it was designed. The engineering handbook requires an ADR for every significant decision and for every major dependency upgrade.

## Decision

We keep short ADRs in `docs/adr/`, numbered in order, in English. Each has a status, a date, the context, the decision and its consequences. An accepted ADR is not rewritten; a new ADR supersedes it and both link to each other.

## Consequences

- Reviews can point to an ADR instead of repeating a design discussion.
- Decisions that turn out wrong stay visible together with the reason they were made.

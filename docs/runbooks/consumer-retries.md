# Consumer handlers keep failing

**Alert:** `AhanrobaConsumerRetrying` · **Severity:** ticket

## What it means

`ahanroba_events_handled_total{outcome="retry"}` is above 0.1 per second for 15 minutes. The consumer loop retries a failing event with exponential backoff (0.5 s up to 30 s) and never skips it, so one bad event blocks its partition and lag grows behind it.

## Check

1. Logs of the group's deployment: `grep event_handler_failed` shows the event `type` and `id` and the exception.
2. Typical causes: a dependency that is down (Core, Postgres, OpenSearch), a migration that has not run, or an event shape the handler does not expect after a producer change.
3. Is it one event or all of them? Compare `outcome="ok"` and `outcome="retry"` rates for the same topic.

## Mitigate

- Dependency down: fix it; the handler resumes by itself.
- Bug in the handler: roll back, or ship a fix with a test that replays the event payload. Handlers are idempotent, so replaying is safe.
- Never commit an offset past an event by hand without recording it; if an event truly must be skipped, capture its payload in the incident notes first.

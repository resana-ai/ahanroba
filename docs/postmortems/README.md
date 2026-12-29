# Postmortems

Every `page` incident gets a blameless postmortem here within five working days, named `YYYY-MM-DD-short-title.md`. It describes what the system and the process allowed, never who to blame, and every action item has an owner and an issue.

## Template

```markdown
# <Title>

- Date: YYYY-MM-DD · Duration: hh:mm · Severity: page
- Alert: <alert name> · Runbook: docs/runbooks/<file>.md
- Authors: <names>

## Summary

Two or three sentences: what broke, who noticed, how long, what it cost people (missed opt-outs, delayed replies, failed searches).

## Impact

Numbers: affected organisations, requests or messages, error budget spent, any personal data involved.

## Timeline (Asia/Tehran)

| Time | Event |
|---|---|
| 10:02 | Alert fired |

## Root cause

What in the system allowed this to happen, traced to the change, dependency or assumption.

## What went well · What went badly · Where we got lucky

## Action items

| Action | Owner | Issue | Due |
|---|---|---|---|
| Add a test or alert that would have caught this | | | |
```

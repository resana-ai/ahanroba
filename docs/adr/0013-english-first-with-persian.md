# 13. English first, with Persian as a full second language

- Status: Accepted
- Date: 2026-10-16
- Supersedes the locale routing in [ADR 0012](0012-typescript-toolchain.md)

## Context

Ahanroba started Persian first: the web app served Persian without a URL prefix, Core and the API fell back to Persian, and server-written text (notifications, task titles, timeline entries, default templates) was stored in Persian only. The product owner decided the product is English first, while agencies and candidates who work in Persian must keep a complete Persian product: right-to-left layout, Persian digits, the Jalali calendar, Persian search and CV parsing.

## Decision

- English is the default everywhere. The web app serves English without a prefix and Persian under `/fa`; the API and Core answer in English unless a request asks for Persian (`Accept-Language: fa`, `?lang=fa`, or a saved user locale).
- Text written by the server comes from one catalogue of English and Persian pairs (`apps/api/src/ahanroba_api/domain/texts.py`), never from string literals in services. Persian renderings get Persian digits; text supplied by people keeps its own digits.
- The language of a piece of text follows who reads it:
  - in-app notifications store a message key and parameters and render in the reader's language; email and push use each recipient's saved locale;
  - text the whole team shares (system task titles, timeline entries, default campaign, pool and sender names) uses the organisation's `locale` setting, English by default;
  - text a candidate reads (templates, provenance sentence, preference page, one-tap pages, data-request and preference-link emails, agent drafts) uses the campaign, message or page language.
- Persian language support is not a default and stays as it is: normalisation, the lexicon of Persian skills and cities, Jalali dates, Persian unsubscribe and auto-reply words, Persian CV parsing and Persian prompt evals.

## Consequences

- A team can switch its shared language in organisation settings and each person can choose their own interface language; mixed teams see notifications in their own language.
- Every new server-written string needs an entry in both languages; a unit test fails when an entry is missing a language or the two languages use different placeholders.
- Text written before this change keeps the language it was stored in.

# Workspace search

Resana Core calls `ahanroba.search_records` from the organization search. A direct MCP client uses the local tool name `search_records` and the same organization and person as the product page. The caller needs `ahanroba.missions:read`. The tool has read access only.

Search covers sourcing missions by title, subject to the mission permission. The request takes a query of 2 to 80 characters and an optional limit of 1 to 20. Core requests six results. To retrieve three results through MCP, send this request to the authenticated MCP endpoint.

```json
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_records","arguments":{"q":"تهران","limit":3}}}
```

The response contains `total`, the count of visible matches, and `items`. Each item has `id`, `kind` (`mission`), `title`, `note`, and an absolute `url` for `/missions/{id}`. Core accepts links only on the configured product origin. Keep the product web origin and Core’s registered public URL in sync. A person following a link must still pass the page’s access checks.

An empty result means no visible records matched. If the product does not answer, check the product’s availability and access settings before interpreting the results. The [tool catalog](agent-actions.md) describes other available actions.

## Send a person to Kadr

A workspace administrator enables Kadr in settings. On a shared Core the destination is the current workspace. A recruiter opens the person's record, chooses **Actions → Send to Kadr**, searches by title and selects a specific job. Editing the search clears the selection. Check consent and contact details before pressing **Send to this job**. Search alone cannot create an application.

The connection uses the private Kadr API and Core token endpoint configured in [configuration](configuration.md). If Kadr is unreachable, retry the search after service recovery. A workspace with handoffs enabled but no live connection can create a manual task. The task never indicates that an application was sent. If email and phone match different people, ask a recruiter to reconcile the records in Kadr before sending again.

The `list_kadr_jobs` read tool requires `ahanroba.talent:read`. Use the same workspace and filters for each page.

```json
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"list_kadr_jobs","arguments":{"q":"پشتیبانی","limit":20}}}
```

Titles accept up to 100 characters. MCP accepts 1–50 results per page and defaults to 20. The corresponding `GET /v1/kadr/jobs` accepts 1–100 and defaults to 100. Both return newest open and paused jobs first and omit confidential postings. Pass `next_cursor` back as `cursor` until it is null. Start over after a filter change. The same job identifier is `job_id` in MCP and `id` in the HTTP list.

A successful transfer links a single application to the profile. Use **Check now** to refresh its stage. Repeating the same handoff preserves its last known stage during a temporary status outage. The card displays only a title, status and timestamps. Interview notes and applicant scores stay in Kadr.

## معرفی به کادر

مدیر سازمان اتصال کادر را در تنظیمات فعال می‌کند. در پروندهٔ فرد، «اقدام‌ها» و سپس «ارسال به کادر» را انتخاب کنید. بخشی از عنوان آگهی را جست‌وجو کنید و یک فرصت را برگزینید. تغییر عبارت جست‌وجو انتخاب قبلی را پاک می‌کند. پس از بررسی رضایت فرد و راه ارتباطی او، ارسال را تأیید کنید. ثبت کار برای پیگیری دستی به معنی ارسال پرونده نیست.

اگر ایمیل و شمارهٔ همراه با دو پروندهٔ جداگانه مطابقت دارند، پیش از ارسال دوباره هر دو پرونده را در کادر بررسی کنید. پس از معرفی، با «همین حالا بررسی کن» مرحلهٔ جاری درخواست را بگیرید. آخرین وضعیت ثبت‌شده هنگام قطع اتصال حفظ می‌شود.

from typing import Any

from ahanroba_common.normalize import to_fa_digits

TEXTS: dict[str, tuple[str, str]] = {
    "notify.import_ready.title": (
        "The import batch is ready to commit",
        "دسته‌ی import آماده‌ی نهایی شدن است",
    ),
    "notify.import_mapping.title": ("Confirm the column mapping", "نگاشت ستون‌ها را تأیید کنید"),
    "notify.import_finished.title": (
        "Import finished: {created} new records, {merged} merged",
        "import تمام شد: {created} رکورد تازه، {merged} ادغام",
    ),
    "notify.mission_brief.title": (
        "The agent's brief for “{title}” is ready for review",
        "برداشت ایجنت از «{title}» آماده‌ی تأیید است",
    ),
    "notify.shortlist_ready.title": (
        "The shortlist for “{title}” is ready ({count} people)",
        "shortlist «{title}» آماده است ({count} نفر)",
    ),
    "notify.saved_search_alert.title": (
        "{count} new matches for “{name}”",
        "{count} نفر جدید منطبق با «{name}»",
    ),
    "notify.reply_interested.title": (
        "Interested reply from {name}",
        "پاسخ «علاقه‌مندم» از {name}",
    ),
    "notify.reply_interested.body": ("{campaign}", "{campaign}"),
    "notify.campaign_approved.title": (
        "Campaign “{name}” was approved and is running",
        "کمپین «{name}» تأیید و اجرا شد",
    ),
    "notify.campaign_changes_requested.title": (
        "Campaign sent back to draft: {name}",
        "کمپین به پیش‌نویس برگشت: {name}",
    ),
    "notify.campaign_rejected.title": ("Campaign rejected: {name}", "کمپین رد شد: {name}"),
    "notify.campaign_pending_approval.title": (
        "Campaign “{name}” is waiting for your approval",
        "کمپین «{name}» منتظر تأیید شماست",
    ),
    "notify.campaign_pending_approval.body": (
        "{included} recipients · {excluded} excluded",
        "{included} مخاطب · {excluded} کنارگذاشته",
    ),
    "notify.sender_suspended.title": (
        "Sender “{name}” was suspended",
        "فرستنده‌ی «{name}» متوقف شد",
    ),
    "notify.sender_suspended.body": (
        "Unsubscribe rate {unsubscribes:.1%} · complaints {complaints:.2%} over 7 days",
        "نرخ لغو {unsubscribes:.1%} · شکایت {complaints:.2%} در ۷ روز",
    ),
    "notify.webhook_disabled_failing.title": (
        "Webhook to {host} was turned off after three days of failures",
        "webhook به {host} پس از سه روز خطا خاموش شد",
    ),
    "notify.webhook_disabled_gone.title": (
        "Webhook to {host} was turned off: the receiver answered 410 Gone",
        "webhook به {host} خاموش شد: گیرنده پاسخ ۴۱۰ Gone داد",
    ),
    "notify.linked_task_overdue.title": ("A follow-up is overdue", "زمان پیگیری گذشته است"),
    "notify.linked_task_due.title": ("A follow-up is due soon", "زمان پیگیری نزدیک است"),
    "notify.task_due_overdue.title": ("Overdue: {title}", "گذشته: {title}"),
    "notify.task_due_soon.title": ("Due soon: {title}", "نزدیک: {title}"),
    "notify.anomaly_mass_network_view.title": (
        "Bulk harvesting pattern on the network",
        "الگوی برداشت انبوه از شبکه",
    ),
    "notify.anomaly_mass_network_view.body": (
        "User {user}: {count} in one hour",
        "کاربر {user}: {count} مورد در یک ساعت",
    ),
    "notify.anomaly_mass_export.title": ("Bulk export pattern", "الگوی خروجی انبوه"),
    "notify.anomaly_mass_export.body": (
        "User {user}: {count} in one hour",
        "کاربر {user}: {count} مورد در یک ساعت",
    ),
    "notify.re_permission_suggested.title": (
        "{count} people are ready for a re-permission campaign",
        "{count} نفر برای «اجازه‌ی دوباره» آماده‌اند",
    ),
    "notify.re_permission_suggested.body": (
        "Their retention ends within 60 days or their permission to contact is stale.",
        "این افراد کمتر از ۶۰ روز تا پایان نگه‌داشت دارند یا اجازه‌ی تماسشان کهنه شده است.",
    ),
    "notify.contact_request_accepted.title": (
        "Your contact request was accepted",
        "درخواست تماس شما پذیرفته شد",
    ),
    "notify.view_anomaly.title": ("Unusual viewing pattern", "الگوی مشاهده‌ی غیرعادی"),
    "notify.view_anomaly.body": (
        "User {user} viewed more than 200 profiles in one hour.",
        "کاربر {user} بیش از ۲۰۰ پروفایل در یک ساعت دیده است.",
    ),
    "notify.network_view_anomaly.title": (
        "Bulk viewing of network profiles",
        "مشاهده‌ی انبوه پروفایل‌های شبکه",
    ),
    "notify.network_view_anomaly.body": (
        "User {user} viewed more than 200 network profiles in one hour.",
        "کاربر {user} بیش از ۲۰۰ پروفایل شبکه در یک ساعت دیده است.",
    ),
    "notify.outreach_suspended.title": (
        "Resana trust & safety suspended your organization's outreach",
        "ارسال پیام سازمان توسط اعتماد و ایمنی رسانا متوقف شد",
    ),
    "notify.outreach_suspended.body": ("{reason}", "{reason}"),
    "notify.outreach_lifted.title": (
        "Your organization's outreach is allowed again",
        "ارسال پیام سازمان دوباره آزاد شد",
    ),
    "notify.outreach_lifted.body": (
        "You can resume your paused campaigns.",
        "کمپین‌های متوقف‌شده را می‌توانید دوباره ادامه دهید.",
    ),
    "task.follow_up": ("Follow up", "پیگیری"),
    "task.follow_up_interested": (
        "Follow up on an “interested” reply",
        "پیگیری پاسخ «علاقه‌مندم»",
    ),
    "task.review_reply": ("Review the reply", "بررسی پاسخ"),
    "task.not_now": ("“Not now” reminder", "یادآوری «الان نه»"),
    "task.not_now_due": (
        "“Not now” reminder: the time they asked for has come",
        "یادآوری «الان نه»: زمانی که خودش گفته رسیده است",
    ),
    "task.review_unknown": ("Review unknown provenance", "بازبینی منشأ نامعلوم"),
    "task.kadr_pipeline": (
        "Send to the Kadr pipeline (waiting for the person's consent)",
        "ارسال به پایپ‌لاین کادر (منتظر رضایت فرد)",
    ),
    "reply.interested": ("Interested", "علاقه‌مند"),
    "reply.not_now": ("Not now", "الان نه"),
    "reply.not_interested": ("Not interested", "علاقه‌ای ندارد"),
    "reply.unsubscribe": ("Unsubscribe", "لغو"),
    "reply.auto_reply": ("Auto-reply", "پاسخ خودکار"),
    "reply.other": ("Needs review", "نیاز به بررسی"),
    "timeline.unsubscribed": ("Unsubscribed from {channel}", "لغو {channel}"),
    "timeline.unsubscribed_all": ("Unsubscribed from all channels", "لغو همه‌ی کانال‌ها"),
    "timeline.campaign_step": ("Step {step} — {campaign}", "قدم {step} — {campaign}"),
    "timeline.contact_request_accepted": (
        "Contact request accepted",
        "درخواست تماس پذیرفته شد",
    ),
    "timeline.resubscribed": ("Resubscribed", "اشتراک دوباره"),
    "timeline.snoozed": ("Not now for {months} months", "الان نه تا {months} ماه"),
    "timeline.re_permission_granted": ("Re-permission granted", "اجازه‌ی دوباره داده شد"),
    "timeline.updated_by_person": ("Updated by the person", "به‌روزرسانی توسط خود فرد"),
    "timeline.created_manually": ("Created manually", "ساخت دستی"),
    "timeline.profile_captured": ("Profile taken from {provider}", "پروفایل از {provider}"),
    "timeline.profile_seen_again": (
        "Seen again on {provider}",
        "دوباره در {provider} دیده شد",
    ),
    "timeline.github_signals": (
        "Public GitHub work read: {languages}",
        "کار عمومی در گیت‌هاب خوانده شد: {languages}",
    ),
    "timeline.basis_evidence_added": (
        "Lawful-basis evidence added",
        "شاهد مبنای قانونی افزوده شد",
    ),
    "timeline.record_edited": ("Record edited", "ویرایش رکورد"),
    "timeline.imported": ("Imported", "import"),
    "timeline.merged_with_newer_cv": ("Merged with a newer CV", "ادغام با رزومه‌ی تازه"),
    "timeline.records_merged": ("Two records merged", "ادغام دو رکورد"),
    "timeline.merge_undone": ("Merge undone", "بازگردانی ادغام"),
    "timeline.pool_stage": ("{pool}: {stage}", "{pool}: {stage}"),
    "provenance.network_consent": (
        "Accepted a contact request on Resana",
        "پذیرش درخواست تماس در رسانا",
    ),
    "provenance.preference_page": (
        "Confirmed by the person on the preference page",
        "تأیید خود فرد از صفحه‌ی ترجیحات",
    ),
    "shortlist.profile_hidden": (
        "This profile is no longer discoverable",
        "پروفایل دیگر قابل کشف نیست",
    ),
    "shortlist.summary": ("{count} people in the shortlist", "{count} نفر در shortlist"),
    "pool.agent_note": ("Sourcing agent", "ایجنت منبع‌یابی"),
    "pool.mission": ("Mission: {title}", "مأموریت: {title}"),
    "pool.stage.new": ("New", "تازه"),
    "pool.stage.contacted": ("Contacted", "تماس گرفته شد"),
    "pool.stage.replied": ("Replied", "پاسخ داد"),
    "pool.stage.interested": ("Interested", "علاقه‌مند"),
    "pool.stage.not_now": ("Not now", "الان نه"),
    "pool.stage.not_a_fit": ("Not a fit", "مناسب نیست"),
    "pool.stage.handed_off": ("Handed off", "تحویل داده شد"),
    "kadr.status.new": ("Received in Kadr", "در کادر دریافت شد"),
    "kadr.status.reviewing": ("Under review in Kadr", "در کادر در حال بررسی است"),
    "kadr.status.interview": ("Interviewing in Kadr", "در کادر به مصاحبه رسید"),
    "kadr.status.offer": ("Offer stage in Kadr", "در کادر به مرحله‌ی پیشنهاد رسید"),
    "kadr.status.hired": ("Hired", "استخدام شد"),
    "kadr.status.rejected": ("Closed in Kadr without a hire", "در کادر بدون استخدام بسته شد"),
    "kadr.status.withdrawn": ("Withdrew in Kadr", "در کادر انصراف داد"),
    "approval.audience": (
        "{included} recipients · {excluded} excluded",
        "{included} مخاطب · {excluded} کنارگذاشته",
    ),
    "campaign.copy_suffix": (" (copy)", " (کپی)"),
    "campaign.from_mission": ("Campaign: {title}", "کمپین {title}"),
    "campaign.re_permission": ("Re-permission — {date}", "اجازه‌ی دوباره — {date}"),
    "sender.resana_domain": ("Resana sending domain", "دامنه‌ی ارسال رسانا"),
    "sender.sms": ("Organization SMS", "پیامک سازمان"),
    "message.footer": (
        "Manage preferences or request deletion: {preference_url}\n"
        "To stop receiving messages: {unsubscribe_url}",
        "تنظیم ترجیحات یا درخواست حذف: {preference_url}\nلغو دریافت پیام: {unsubscribe_url}",
    ),
    "preferences.unsubscribed": (
        "You will not receive any more messages from this sender.",
        "دیگر پیامی از این فرستنده نمی‌گیرید.",
    ),
    "preferences.interested": (
        "Thank you! The recruiter will contact you soon.",
        "ممنون! ریکروتر به‌زودی با شما تماس می‌گیرد.",
    ),
    "preferences.not_now": (
        "Noted; you will not receive messages for 3 months.",
        "ثبت شد؛ تا ۳ ماه پیامی نمی‌گیرید.",
    ),
    "preferences.unsubscribe": (
        "Unsubscribed; you will not receive any more messages.",
        "لغو شد؛ دیگر پیامی نمی‌گیرید.",
    ),
    "preferences.manage": ("Manage preferences", "مدیریت ترجیحات"),
    "preferences.link_requested": (
        "If we hold any details about you, a preference link has been sent to you.",
        "اگر اطلاعاتی از شما ثبت شده باشد، لینک ترجیحات برایتان فرستاده می‌شود.",
    ),
    "preferences.export_subject": ("Your data export", "خروجی داده‌های شما"),
    "preferences.export_body": (
        "Download link (valid for 72 hours): {url}",
        "لینک دریافت (۷۲ ساعت): {url}",
    ),
    "preferences.link_subject": (
        "Your preference link at {org}",
        "لینک ترجیحات شما در {org}",
    ),
    "preferences.link_body": (
        "See where your data came from, unsubscribe or request deletion: {url}",
        "برای دیدن منشأ داده‌ها، لغو یا درخواست حذف: {url}",
    ),
}


class _FaNumber:
    def __init__(self, value: int | float) -> None:
        self.value = value

    def __format__(self, spec: str) -> str:
        return to_fa_digits(format(self.value, spec))


def _localized(value: Any, locale: str) -> Any:
    if value is None:
        return ""
    if locale == "fa" and isinstance(value, int | float) and not isinstance(value, bool):
        return _FaNumber(value)
    return value


def text(key: str, locale: str, **params: Any) -> str:
    en, fa = TEXTS[key]
    template = fa if locale == "fa" else en
    return template.format_map({k: _localized(v, locale) for k, v in params.items()})


def has_text(key: str) -> bool:
    return key in TEXTS


def notification_text(message: dict[str, Any], locale: str) -> tuple[str, str | None]:
    key = str(message["key"])
    params = dict(message.get("params") or {})
    title = text(f"notify.{key}.title", locale, **params)
    body_key = f"notify.{key}.body"
    body = text(body_key, locale, **params).strip() if has_text(body_key) else ""
    return title, body or None

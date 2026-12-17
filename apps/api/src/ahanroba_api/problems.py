from ahanroba_common.errors import register_titles

AHANROBA_PROBLEMS: dict[str, tuple[str, str]] = {
    "sender-unavailable": (
        "ارسال پیام تا راه‌اندازی فرستندهٔ تأییدشده غیرفعال است",
        "Sending is disabled until a verified sender is configured",
    ),
    "browser-files-unavailable": (
        "بارگذاری و دریافت فایل از مرورگر در این محیط غیرفعال است",
        "Browser uploads and downloads are disabled in this deployment",
    ),
    "missing-provenance": (
        "منشأ، مبنای قانونی یا تأیید منبع داده مشخص نیست",
        "Provenance, lawful basis or attestation is missing",
    ),
    "import-not-committable": (
        "این دسته هنوز آماده‌ی نهایی شدن نیست",
        "The batch is not ready to commit",
    ),
    "revert-window-closed": ("مهلت بازگرداندن این دسته گذشته است", "The revert window has closed"),
    "sensitive-filter-rejected": (
        "فیلتر بر اساس ویژگی حساس مجاز نیست",
        "Filtering on a sensitive attribute is not allowed",
    ),
    "network-quota-exhausted": (
        "سهمیه‌ی شبکه‌ی این صندلی تمام شده است",
        "The seat's network quota is exhausted",
    ),
    "duplicate-contact-request": (
        "درخواست تماس باز یا ردشده‌ی اخیر برای این فرد هست",
        "An open or recently declined request exists",
    ),
    "contact-not-allowed": (
        "این فرد از این کانال قابل تماس نیست",
        "This person cannot be contacted on this channel",
    ),
    "frequency-cap": (
        "این فرد در ۳۰ روز اخیر کمپین دیگری داشته است",
        "Contacted by another campaign in the last 30 days",
    ),
    "off-limits": (
        "این فرد در شرکتی از فهرست ممنوع است",
        "This person works at an off-limits company",
    ),
    "template-lint-failed": (
        "قالب پیام بلوک منشأ یا لغو را ندارد یا متن نامناسب دارد",
        "The template failed the lint",
    ),
    "campaign-not-editable": (
        "کمپین در حال اجرا قابل ویرایش نیست",
        "A running campaign cannot be edited",
    ),
    "approval-pending": ("کمپین هنوز تأیید نشده است", "Approval is still pending"),
    "sender-suspended": (
        "فرستنده به‌خاطر سلامت متوقف شده است",
        "The sender is suspended for health reasons",
    ),
    "sender-not-connected": (
        "اتصال صندوق ایمیل برقرار نیست",
        "The mailbox connection is missing or revoked",
    ),
    "outreach-suspended": (
        "ارسال پیام سازمان توسط رسانا متوقف شده است",
        "Outreach is suspended by Resana trust & safety",
    ),
    "quota-exceeded": ("سهمیه‌ی پلن شما تمام شده است", "Plan quota exceeded"),
    "invalid-state": ("این کار در وضعیت فعلی ممکن نیست", "Not possible in the current state"),
    "settings-conflict": (
        "این تغییر با بقیه‌ی تنظیمات فعلی سازگار نیست",
        "The change conflicts with the current settings",
    ),
    "steps-too-close": (
        "فاصله‌ی قدم‌ها از حداقل تعیین‌شده در تنظیمات کمتر است",
        "Steps are closer together than the minimum set in settings",
    ),
    "single-step-only": (
        "کمپین درخواست اجازه‌ی دوباره فقط یک پیام دارد",
        "Re-permission campaigns send exactly one message",
    ),
    "search-unavailable": ("جست‌وجو موقتاً در دسترس نیست", "Search is temporarily unavailable"),
    "kadr-not-connected": ("اتصال کادر فعال نیست", "Kadr is not connected"),
    "kadr-job-not-found": ("این آگهی در کادر پیدا نشد", "The job was not found in Kadr"),
    "kadr-contact-conflict": (
        "ایمیل و شمارهٔ همراه با دو پروندهٔ متفاوت در کادر مطابقت دارند. پیش از ارسال، آن‌ها را بررسی کنید.",
        "The email and phone match different people in Kadr. Review both profiles before sending.",
    ),
    "kadr-job-closed": ("این آگهی در کادر دیگر نیرو نمی‌پذیرد", "The Kadr job is not open"),
    "kadr-unavailable": ("کادر موقتاً در دسترس نیست", "Kadr is temporarily unavailable"),
    "receipt-redacted": (
        "درخواست قبلی ثبت شده است. صفحه را به‌روز و وضعیت فعلی را بررسی کنید.",
        "This request was completed. Refresh the page to review the current record.",
    ),
    "idempotency-in-progress": (
        "درخواست مشابه در حال انجام است",
        "The same request is in progress",
    ),
    "invalid-cursor": ("نشانگر صفحه نامعتبر است", "Invalid cursor"),
    "token-invalid": ("لینک نامعتبر یا منقضی است", "The link is invalid or expired"),
    "otp-failed": ("کد تأیید درست نیست", "The verification code is not valid"),
    "export-limit": ("سقف خروجی امروز پر شده است", "Today's export limit is reached"),
    "too-many-records": (
        "حداکثر ۱٬۰۰۰ رکورد در هر اقدام گروهی",
        "At most 1,000 records per bulk action",
    ),
    "conflict": ("تعارض", "Conflict"),
    "webhook-url-rejected": (
        "این آدرس برای webhook پذیرفته نیست",
        "This URL cannot receive webhooks",
    ),
    "webhook-limit": ("سقف تعداد webhookها پر شده است", "The webhook limit is reached"),
    "webhook-delivery-pending": (
        "این ارسال هنوز در صف است",
        "This delivery is still queued",
    ),
    "payload-too-large": (
        "حجم ورودی بیش از حد مجاز است",
        "The request body is too large",
    ),
    "human-decision-required": (
        "این تصمیم را باید خود شما بگیرید، نه دستیار هوشمند",
        "A person has to make this decision, not an agent",
    ),
}


def register() -> None:
    register_titles(AHANROBA_PROBLEMS)

from typing import Any

from fastapi import Request

LOCALES = ("en", "fa")
DEFAULT_LOCALE = "en"
LANG_COOKIE = "resana_lang"

STRINGS: dict[str, tuple[str, str]] = {
    "brand": ("رسانا", "Resana"),
    "tagline": ("حساب یکپارچه‌ی رسانا برای همه‌ی محصولات", "One Resana account for every product"),
    "lang.switch": ("English", "فارسی"),
    "nav.account": ("حساب من", "My account"),
    "nav.profile": ("پروفایل شبکه", "Network profile"),
    "nav.requests": ("درخواست‌های تماس", "Contact requests"),
    "nav.privacy": ("حریم خصوصی و داده‌ها", "Privacy & data"),
    "nav.signout": ("خروج", "Sign out"),
    "signin.title": ("ورود به رسانا", "Sign in to Resana"),
    "signin.subtitle": ("با ایمیل و رمز عبورتان وارد شوید.", "Use your email and password."),
    "signin.continueTo": ("ادامه در {client}", "Continue to {client}"),
    "signin.submit": ("ورود", "Sign in"),
    "signin.noAccount": ("حساب ندارید؟", "No account yet?"),
    "signin.createAccount": ("ساختن حساب", "Create an account"),
    "signin.forgot": ("رمز را فراموش کرده‌اید؟", "Forgot your password?"),
    "signin.invalid": ("ایمیل یا رمز عبور درست نیست.", "Email or password is incorrect."),
    "signin.throttled": (
        "تلاش‌های ناموفق زیاد بود؛ ۱۵ دقیقه‌ی دیگر دوباره امتحان کنید.",
        "Too many failed attempts. Try again in 15 minutes.",
    ),
    "field.email": ("ایمیل", "Email"),
    "field.password": ("رمز عبور", "Password"),
    "field.passwordNew": ("رمز عبور تازه", "New password"),
    "field.passwordRepeat": ("تکرار رمز عبور", "Repeat password"),
    "field.passwordHint": ("دست‌کم ۱۰ نویسه", "At least 10 characters"),
    "field.name": ("نام و نام خانوادگی", "Full name"),
    "field.nameEn": ("نام لاتین", "Name in English"),
    "field.title": ("عنوان شغلی", "Job title"),
    "field.phone": ("موبایل", "Mobile"),
    "field.locale": ("زبان", "Language"),
    "field.orgName": ("نام سازمان یا آژانس", "Organization or agency name"),
    "field.orgNameEn": ("نام لاتین سازمان", "Organization name in English"),
    "field.role": ("نقش", "Role"),
    "field.code": ("کد تأیید", "Verification code"),
    "optional": ("اختیاری", "optional"),
    "signup.title": ("ساختن حساب رسانا", "Create your Resana account"),
    "signup.subtitle": (
        "یک حساب برای همه‌ی محصولات رسانا.",
        "One account for every Resana product.",
    ),
    "signup.kind": ("چطور از رسانا استفاده می‌کنید؟", "How will you use Resana?"),
    "signup.kind.hiring": ("استخدام می‌کنم", "I'm hiring"),
    "signup.kind.hiringHint": (
        "برای تیم جذب، آژانس یا ریکروتر مستقل",
        "For hiring teams, agencies and independent recruiters",
    ),
    "signup.kind.candidate": ("دنبال کار هستم", "I'm looking for work"),
    "signup.kind.candidateHint": (
        "پروفایل بسازید و خودتان تصمیم بگیرید چه کسی پیدایتان کند",
        "Build a profile and decide who can find you",
    ),
    "signup.terms": (
        "با شرایط استفاده و سیاست حریم خصوصی رسانا موافقم.",
        "I agree to Resana's terms and privacy policy.",
    ),
    "signup.submit": ("ساختن حساب", "Create account"),
    "signup.haveAccount": ("حساب دارید؟", "Already have an account?"),
    "signup.disabled": (
        "ثبت‌نام در این نصب بسته است؛ از مدیر سازمان دعوت‌نامه بگیرید.",
        "Sign-up is closed on this installation; ask your admin for an invitation.",
    ),
    "error.emailTaken": (
        "با این ایمیل قبلاً حساب ساخته شده است.",
        "An account with this email already exists.",
    ),
    "error.passwordShort": (
        "رمز عبور باید دست‌کم ۱۰ نویسه باشد.",
        "Password must be at least 10 characters.",
    ),
    "error.passwordMismatch": ("رمزها یکسان نیستند.", "Passwords do not match."),
    "error.required": ("این بخش را کامل کنید.", "Please complete this field."),
    "error.emailInvalid": ("ایمیل معتبر نیست.", "This email is not valid."),
    "error.phoneInvalid": ("شماره‌ی موبایل معتبر نیست.", "This mobile number is not valid."),
    "error.terms": (
        "برای ادامه باید شرایط را بپذیرید.",
        "You need to accept the terms to continue.",
    ),
    "error.csrf": ("نشست فرم منقضی شده؛ صفحه را تازه کنید.", "The form expired; refresh the page."),
    "error.generic": (
        "مشکلی پیش آمد؛ دوباره امتحان کنید.",
        "Something went wrong; please try again.",
    ),
    "error.linkInvalid": ("این لینک نامعتبر یا منقضی است.", "This link is invalid or has expired."),
    "error.client": (
        "برنامه‌ی درخواست‌کننده ثبت نشده یا نشانی بازگشت آن مجاز نیست.",
        "The requesting app is not registered or its return address is not allowed.",
    ),
    "error.forbidden": ("به این بخش دسترسی ندارید.", "You don't have access to this page."),
    "error.notFound": ("صفحه پیدا نشد.", "Page not found."),
    "error.codeInvalid": ("کد درست نیست یا منقضی شده است.", "The code is wrong or has expired."),
    "forgot.title": ("بازیابی رمز عبور", "Reset your password"),
    "forgot.subtitle": (
        "ایمیل حسابتان را وارد کنید تا لینک تغییر رمز را بفرستیم.",
        "Enter your account email and we'll send a reset link.",
    ),
    "forgot.submit": ("فرستادن لینک", "Send link"),
    "forgot.sent": (
        "اگر حسابی با این ایمیل باشد، لینک تغییر رمز فرستاده شد.",
        "If an account exists for this email, a reset link is on its way.",
    ),
    "reset.title": ("رمز عبور تازه", "Choose a new password"),
    "reset.submit": ("ذخیره‌ی رمز", "Save password"),
    "reset.done": (
        "رمز عبور تغییر کرد؛ حالا وارد شوید.",
        "Your password was changed; sign in now.",
    ),
    "verify.done": ("ایمیل شما تأیید شد.", "Your email is verified."),
    "verify.pending": ("ایمیلتان را تأیید نکرده‌اید.", "Your email isn't verified yet."),
    "verify.resend": ("فرستادن دوباره", "Resend"),
    "verify.sent": ("لینک تأیید فرستاده شد.", "Verification link sent."),
    "invite.title": ("دعوت به {org}", "Invitation to {org}"),
    "invite.body": (
        "{inviter} شما را با نقش «{role}» به {org} دعوت کرده است.",
        "{inviter} invited you to {org} as {role}.",
    ),
    "invite.accept": ("پذیرفتن دعوت", "Accept invitation"),
    "invite.signinAs": (
        "برای پذیرفتن، با {email} وارد شوید یا حساب بسازید.",
        "To accept, sign in or create an account with {email}.",
    ),
    "invite.wrongUser": (
        "این دعوت برای {email} است؛ با همان حساب وارد شوید.",
        "This invitation is for {email}; sign in with that account.",
    ),
    "invite.accepted": ("به {org} پیوستید.", "You joined {org}."),
    "account.title": ("حساب من", "My account"),
    "account.profile": ("مشخصات", "Profile"),
    "account.security": ("امنیت", "Security"),
    "account.changePassword": ("تغییر رمز عبور", "Change password"),
    "account.currentPassword": ("رمز فعلی", "Current password"),
    "account.saved": ("ذخیره شد.", "Saved."),
    "account.orgs": ("سازمان‌های من", "My organizations"),
    "account.noOrgs": ("عضو هیچ سازمانی نیستید.", "You're not a member of any organization."),
    "account.newOrg": ("ساختن سازمان تازه", "Create a new organization"),
    "account.manage": ("مدیریت", "Manage"),
    "account.open": ("ورود به آهنربا", "Open Ahanroba"),
    "account.sessions": ("نشست‌های فعال", "Active sessions"),
    "account.signOutAll": ("خروج از همه‌ی دستگاه‌ها", "Sign out everywhere"),
    "account.delete": ("حذف حساب", "Delete account"),
    "account.deleteHint": (
        "همه‌ی داده‌های حساب و پروفایل شبکه حذف و به محصولات اطلاع داده می‌شود.",
        "Your account and network profile are deleted and every product is notified.",
    ),
    "account.deleteConfirm": (
        "برای تأیید، رمز عبورتان را وارد کنید.",
        "Enter your password to confirm.",
    ),
    "save": ("ذخیره", "Save"),
    "cancel": ("انصراف", "Cancel"),
    "remove": ("برداشتن", "Remove"),
    "revoke": ("لغو", "Revoke"),
    "back": ("بازگشت", "Back"),
    "continue": ("ادامه", "Continue"),
    "role.owner": ("مالک", "Owner"),
    "role.admin": ("مدیر", "Admin"),
    "role.recruiter": ("ریکروتر", "Recruiter"),
    "role.hiring_manager": ("مدیر استخدام", "Hiring manager"),
    "role.viewer": ("بیننده", "Viewer"),
    "org.title": ("مدیریت {org}", "Manage {org}"),
    "org.members": ("اعضا", "Members"),
    "org.invite": ("دعوت عضو تازه", "Invite a member"),
    "org.inviteSubmit": ("فرستادن دعوت", "Send invitation"),
    "org.invited": ("دعوت‌نامه برای {email} فرستاده شد.", "Invitation sent to {email}."),
    "org.pending": ("دعوت‌های در انتظار", "Pending invitations"),
    "org.expires": ("انقضا", "Expires"),
    "org.lastOwner": (
        "سازمان باید دست‌کم یک مالک داشته باشد.",
        "An organization needs at least one owner.",
    ),
    "org.plan": ("پلن و سهمیه‌ها", "Plan & quotas"),
    "org.seats": ("صندلی‌ها", "Seats"),
    "org.usage": ("مصرف این ماه", "Usage this month"),
    "usage.networkViews": ("مشاهده‌ی پروفایل شبکه", "Network profile views"),
    "usage.missions": ("مأموریت ایجنت", "Agent missions"),
    "usage.campaignEmails": ("ایمیل کمپین", "Campaign emails"),
    "org.connections": ("صندوق‌های ایمیل متصل", "Connected mailboxes"),
    "org.connectionsHint": (
        "پیام‌های کمپین از صندوق خود شما با SMTP فرستاده می‌شود؛ رمز با رمزنگاری نگه‌داری می‌شود.",
        "Campaign emails are sent from your own mailbox over SMTP; the password is stored encrypted.",
    ),
    "org.addConnection": ("اتصال صندوق", "Connect mailbox"),
    "org.connected": ("صندوق متصل شد.", "Mailbox connected."),
    "org.connectionFailed": ("اتصال برقرار نشد: {error}", "Couldn't connect: {error}"),
    "field.address": ("نشانی فرستنده", "Sender address"),
    "field.org": ("سازمان", "Organization"),
    "field.displayName": ("نام نمایشی", "Display name"),
    "field.smtpHost": ("سرور SMTP", "SMTP host"),
    "field.smtpPort": ("پورت", "Port"),
    "field.smtpUser": ("نام کاربری", "Username"),
    "field.smtpPassword": ("رمز یا App Password", "Password or app password"),
    "field.security": ("امنیت اتصال", "Connection security"),
    "status.connected": ("متصل", "Connected"),
    "status.error": ("خطا", "Error"),
    "profile.title": ("پروفایل شبکه‌ی رسانا", "Your Resana network profile"),
    "profile.subtitle": (
        "کارفرماها فقط فیلدهایی را می‌بینند که خودتان قابل مشاهده کرده‌اید؛ نام و راه تماس‌تان فقط پس از پذیرش درخواست تماس نمایش داده می‌شود.",
        "Employers only see the fields you make visible; your name and contact details are shared only after you accept a contact request.",
    ),
    "profile.discoverable": ("قابل کشف برای کارفرماها", "Discoverable by employers"),
    "profile.discoverableHint": (
        "با خاموش کردن، ظرف چند دقیقه از نتایج همه‌ی کارفرماها حذف می‌شوید.",
        "Turning this off removes you from every employer's results within minutes.",
    ),
    "profile.headline": ("عنوان حرفه‌ای", "Professional headline"),
    "profile.city": ("شهر", "City"),
    "profile.remote": ("آماده‌ی دورکاری", "Open to remote work"),
    "profile.years": ("سال‌های سابقه", "Years of experience"),
    "profile.skills": ("مهارت‌ها", "Skills"),
    "profile.skillsHint": ("با ویرگول جدا کنید", "Separate with commas"),
    "profile.industries": ("صنعت‌ها", "Industries"),
    "profile.summary": ("خلاصه", "Summary"),
    "profile.visible": ("فیلدهای قابل مشاهده", "Visible fields"),
    "profile.saved": ("پروفایل ذخیره شد.", "Profile saved."),
    "profile.delete": ("حذف پروفایل شبکه", "Delete network profile"),
    "requests.title": ("درخواست‌های تماس", "Contact requests"),
    "requests.subtitle": (
        "کارفرماهایی که می‌خواهند با شما صحبت کنند. با پذیرش، نام و راه تماس‌تان برای همان سازمان آشکار می‌شود.",
        "Employers who want to talk to you. Accepting shares your name and contact details with that organization only.",
    ),
    "requests.empty": ("درخواستی ندارید.", "No requests yet."),
    "requests.accept": ("پذیرفتن", "Accept"),
    "requests.decline": ("رد کردن", "Decline"),
    "requests.revoke": ("پس گرفتن اجازه", "Withdraw permission"),
    "requests.status.pending": ("در انتظار", "Pending"),
    "requests.status.accepted": ("پذیرفته", "Accepted"),
    "requests.status.declined": ("ردشده", "Declined"),
    "requests.status.expired": ("منقضی", "Expired"),
    "requests.status.revoked": ("پس‌گرفته", "Withdrawn"),
    "privacy.title": ("داده‌های شما در رسانا", "Your data at Resana"),
    "privacy.subtitle": (
        "می‌توانید رونوشت داده‌هایتان را بگیرید یا حذف آن را از همه‌ی محصولات و سازمان‌هایی که از رسانا استفاده می‌کنند بخواهید. پاسخ ظرف ۷۲ ساعت.",
        "Get a copy of your data or ask every product and organization using Resana to delete it. We respond within 72 hours.",
    ),
    "privacy.contact": (
        "ایمیل یا موبایلی که با آن با شما تماس گرفته‌اند",
        "Email or mobile number you were contacted at",
    ),
    "privacy.sendCode": ("فرستادن کد", "Send code"),
    "privacy.codeSent": (
        "کد تأیید به {destination} فرستاده شد.",
        "A verification code was sent to {destination}.",
    ),
    "privacy.kind": ("چه می‌خواهید؟", "What would you like?"),
    "privacy.export": ("رونوشت داده‌هایم", "A copy of my data"),
    "privacy.delete": ("حذف داده‌هایم", "Delete my data"),
    "privacy.submit": ("ثبت درخواست", "Submit request"),
    "privacy.submitted": (
        "درخواست شما ثبت شد؛ نتیجه را به {destination} می‌فرستیم.",
        "Your request is in; we'll send the result to {destination}.",
    ),
    "privacy.status": ("وضعیت درخواست", "Request status"),
    "privacy.due": ("مهلت پاسخ", "Due by"),
    "dsr.status.open": ("در حال انجام", "In progress"),
    "dsr.status.completed": ("انجام شد", "Completed"),
    "mail.footer": ("این پیام را رسانا فرستاده است.", "This message was sent by Resana."),
    "mail.verify.subject": ("ایمیل‌تان را در رسانا تأیید کنید", "Verify your email at Resana"),
    "mail.verify.body": (
        "برای تأیید ایمیل‌تان روی لینک زیر بزنید. این لینک ۴۸ ساعت معتبر است.",
        "Open the link below to verify your email. It's valid for 48 hours.",
    ),
    "mail.reset.subject": ("تغییر رمز عبور رسانا", "Reset your Resana password"),
    "mail.reset.body": (
        "برای انتخاب رمز تازه روی لینک زیر بزنید. این لینک یک ساعت معتبر است. اگر شما درخواست نداده‌اید، این پیام را نادیده بگیرید.",
        "Open the link below to choose a new password. It's valid for one hour. If you didn't ask for this, ignore this email.",
    ),
    "mail.invite.subject": ("دعوت به {org} در رسانا", "You're invited to {org} on Resana"),
    "mail.invite.body": (
        "{inviter} شما را با نقش «{role}» به {org} دعوت کرده است. این دعوت ۷ روز معتبر است.",
        "{inviter} invited you to join {org} as {role}. The invitation is valid for 7 days.",
    ),
    "mail.otp.subject": ("کد تأیید رسانا: {code}", "Your Resana code: {code}"),
    "mail.otp.body": (
        "کد تأیید شما {code} است و ۱۰ دقیقه اعتبار دارد. آن را به کسی ندهید.",
        "Your verification code is {code}. It's valid for 10 minutes; don't share it.",
    ),
    "sms.otp": ("رسانا\nکد تأیید: {code}\nاعتبار: ۱۰ دقیقه", "Resana code: {code} (valid 10 min)"),
    "mail.request.subject": (
        "{org} می‌خواهد با شما در رسانا صحبت کند",
        "{org} wants to talk to you on Resana",
    ),
    "mail.request.body": (
        "{org} از طریق شبکه‌ی رسانا برای شما پیام فرستاده است. نام و راه تماس شما فقط اگر بپذیرید با آن‌ها به اشتراک گذاشته می‌شود.",
        "{org} sent you a message through the Resana network. Your name and contact details are shared only if you accept.",
    ),
    "mail.request.review": ("دیدن و پاسخ دادن", "Review and respond"),
    "mail.notification.open": ("باز کردن", "Open"),
    "mail.dsr.subject": (
        "نتیجه‌ی درخواست داده‌ی شما در رسانا",
        "The result of your data request at Resana",
    ),
    "mail.dsr.export": (
        "رونوشت داده‌هایتان آماده است. لینک‌های زیر ۷ روز معتبرند:",
        "Your data copy is ready. These links are valid for 7 days:",
    ),
    "mail.dsr.delete": (
        "داده‌های شما از همه‌ی محصولات و سازمان‌های متصل به رسانا حذف شد.",
        "Your data was deleted from every product and organization connected to Resana.",
    ),
    "mail.dsr.none": ("هیچ داده‌ای مرتبط با شما پیدا نشد.", "No data related to you was found."),
}


def t(locale: str, key: str, **values: Any) -> str:
    fa, en = STRINGS.get(key, (key, key))
    text = fa if locale == "fa" else en
    return text.format(**values) if values else text


def normalize(value: object) -> str:
    tag = str(value or "").strip().lower().replace("_", "-").split("-")[0]
    return tag if tag in LOCALES else DEFAULT_LOCALE


def detect(request: Request, user_locale: str | None = None) -> str:
    requested = request.query_params.get("lang")
    if requested in LOCALES:
        return requested
    cookie = request.cookies.get(LANG_COOKIE)
    if cookie in LOCALES:
        return cookie
    if user_locale in LOCALES:
        return str(user_locale)
    header = request.headers.get("accept-language", "").strip().lower()
    return "fa" if header.startswith("fa") else DEFAULT_LOCALE

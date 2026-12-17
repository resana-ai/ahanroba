import re
from dataclasses import dataclass, field
from datetime import date

from ahanroba_api.domain.enums import Channel, LawfulBasis, SourceType, TemplateKind
from ahanroba_common.jalali import jalali_year
from ahanroba_common.normalize import fold, to_fa_digits
from ahanroba_common.sensitive import detect_sensitive_terms

VARIABLES = frozenset(
    {
        "first_name",
        "personal_line",
        "provenance",
        "org_name",
        "sender_name",
        "sender_title",
        "role_title",
        "unsubscribe_url",
        "list_unsubscribe_url",
        "preference_url",
        "interested_url",
        "not_now_url",
        "signature",
    }
)
REQUIRED_BLOCKS = ("provenance", "unsubscribe")
_VAR = re.compile(r"\{\{\s*([a-zA-Z_]+)\s*\}\}")
_URL = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_FALSE_PROMISE = (
    "تضمین",
    "guarantee",
    "۱۰۰٪",
    "100%",
    "قطعا استخدام",
    "قطعاً استخدام",
    "حقوق نجومی",
)
_PRESSURE = ("فقط امروز", "آخرین فرصت", "عجله کنید", "last chance", "only today", "act now")
NETWORK_REQUEST_MAX = 500
SMS_SEGMENT = 70


@dataclass(frozen=True, slots=True)
class Violation:
    kind: str
    term: str | None = None
    severity: str = "error"


@dataclass(frozen=True, slots=True)
class LintReport:
    violations: tuple[Violation, ...] = field(default_factory=tuple)

    @property
    def passed(self) -> bool:
        return not any(v.severity == "error" for v in self.violations)

    def as_dict(self) -> dict[str, object]:
        return {
            "passed": self.passed,
            "required_blocks": list(REQUIRED_BLOCKS),
            "violations": [
                {"kind": v.kind, "term": v.term, "severity": v.severity} for v in self.violations
            ],
        }


def variables_in(text: str) -> set[str]:
    return {m.group(1) for m in _VAR.finditer(text)}


def lint(
    body: str,
    *,
    channel: Channel,
    kind: TemplateKind,
    subject: str | None = None,
    model_violations: list[dict[str, str]] | None = None,
) -> LintReport:
    full = f"{subject or ''}\n{body}"
    used = variables_in(full)
    out: list[Violation] = []
    if kind == TemplateKind.NETWORK_REQUEST:
        if len(body) > NETWORK_REQUEST_MAX:
            out.append(Violation("too_long", str(len(body))))
        if _URL.search(body):
            out.append(Violation("external_link"))
    else:
        if "provenance" not in used:
            out.append(Violation("missing_provenance_block"))
        if "unsubscribe_url" not in used and "preference_url" not in used:
            out.append(Violation("missing_unsubscribe_block"))
        if channel == Channel.SMS and len(_VAR.sub("", body)) > SMS_SEGMENT * 4:
            out.append(Violation("sms_too_long", severity="warning"))
    out.extend(Violation("unknown_variable", v) for v in sorted(used - VARIABLES))
    folded = fold(full)
    out.extend(Violation("false_promise", w) for w in _FALSE_PROMISE if fold(w) in folded)
    out.extend(Violation("pressure", w) for w in _PRESSURE if fold(w) in folded)
    out.extend(Violation("sensitive", str(a)) for a in detect_sensitive_terms(_VAR.sub(" ", full)))
    seen = {(v.kind, v.term) for v in out}
    for mv in model_violations or []:
        key = (mv.get("kind", "model"), mv.get("term"))
        if key not in seen:
            out.append(Violation(key[0], key[1]))
            seen.add(key)
    return LintReport(tuple(out))


def render(text: str, variables: dict[str, str]) -> str:
    return _VAR.sub(lambda m: variables.get(m.group(1), ""), text)


def provenance_sentence(
    source: SourceType | str,
    basis: LawfulBasis | str,
    collected: date | None,
    org_name: str,
    locale: str = "en",
) -> str:
    year = jalali_year(collected) if collected else None
    if locale == "en":
        when = f" in {collected.year}" if collected else ""
        if basis == LawfulBasis.EXPLICIT_CONSENT:
            return f"You agreed{when} that {org_name} may contact you."
        if basis == LawfulBasis.APPLIED_TO_ORG:
            return f"You applied to {org_name}{when}."
        if basis == LawfulBasis.REFERRAL_WITH_CONSENT:
            return f"You were referred to {org_name}{when} with your consent."
        if source == SourceType.CV_UPLOAD:
            return f"You sent your CV to {org_name}{when}."
        return f"Your details have been in {org_name}'s talent bank{when}."
    when = f" در {to_fa_digits(year)}" if year else ""
    if basis == LawfulBasis.EXPLICIT_CONSENT:
        return f"شما{when} اجازه دادید {org_name} با شما در تماس باشد."
    if basis == LawfulBasis.APPLIED_TO_ORG:
        return f"شما{when} برای فرصت شغلی به {org_name} درخواست داده بودید."
    if basis == LawfulBasis.REFERRAL_WITH_CONSENT:
        return f"شما{when} با رضایت خودتان به {org_name} معرفی شدید."
    if source == SourceType.CV_UPLOAD:
        return f"رزومه‌تان را{when} برای {org_name} فرستاده بودید."
    return f"اطلاعات شما{when} در بانک استعداد {org_name} ثبت شده است."


DEFAULT_TEMPLATES: dict[tuple[TemplateKind, Channel, str], tuple[str | None, str]] = {
    (TemplateKind.OUTREACH, Channel.EMAIL, "fa"): (
        "فرصت {{role_title}} در {{org_name}}",
        "سلام {{first_name}}،\n\n{{personal_line}}\n\nما در {{org_name}} برای نقش {{role_title}} دنبال همکار می‌گردیم و خوشحال می‌شویم کوتاه با هم صحبت کنیم.\n\n{{provenance}}\nتنظیم ترجیحات یا درخواست حذف اطلاعات: {{preference_url}}\nاگر نمی‌خواهید پیامی بگیرید: {{unsubscribe_url}}\n\n{{signature}}",
    ),
    (TemplateKind.OUTREACH, Channel.SMS, "fa"): (
        None,
        "سلام {{first_name}}، {{org_name}} برای نقش {{role_title}} با شما تماس گرفته است. {{provenance}} علاقه‌مندم: {{interested_url}} الان نه: {{not_now_url}} لغو: {{unsubscribe_url}}",
    ),
    (TemplateKind.NURTURE, Channel.EMAIL, "fa"): (
        "خبر تازه از {{org_name}}",
        "سلام {{first_name}}،\n\n{{personal_line}}\n\nموقعیت‌های تازه‌ای داریم که شاید برایتان جالب باشد.\n\n{{provenance}}\nتنظیم ترجیحات: {{preference_url}}\nلغو دریافت پیام: {{unsubscribe_url}}\n\n{{signature}}",
    ),
    (TemplateKind.RE_PERMISSION, Channel.EMAIL, "fa"): (
        "آیا همچنان مایلید {{org_name}} اطلاعاتتان را نگه دارد؟",
        "سلام {{first_name}}،\n\n{{provenance}}\nاگر مایلید اطلاعاتتان را نگه داریم و درباره‌ی فرصت‌های مناسب خبرتان کنیم، لطفاً از این صفحه تأیید کنید: {{preference_url}}\nاگر پاسخی ندهید، اطلاعاتتان طبق سیاست نگه‌داری حذف می‌شود.\nلغو: {{unsubscribe_url}}\n\n{{signature}}",
    ),
    (TemplateKind.OUTREACH, Channel.EMAIL, "en"): (
        "{{role_title}} at {{org_name}}",
        "Hi {{first_name}},\n\n{{personal_line}}\n\nWe are looking for a {{role_title}} at {{org_name}} and would love a short conversation.\n\n{{provenance}}\nManage preferences or request deletion: {{preference_url}}\nTo stop receiving messages: {{unsubscribe_url}}\n\n{{signature}}",
    ),
    (TemplateKind.OUTREACH, Channel.SMS, "en"): (
        None,
        "Hi {{first_name}}, {{org_name}} is reaching out about a {{role_title}} role. {{provenance}} Interested: {{interested_url}} Not now: {{not_now_url}} Stop: {{unsubscribe_url}}",
    ),
    (TemplateKind.NURTURE, Channel.EMAIL, "en"): (
        "News from {{org_name}}",
        "Hi {{first_name}},\n\n{{personal_line}}\n\nWe have new openings that may interest you.\n\n{{provenance}}\nManage preferences: {{preference_url}}\nTo stop receiving messages: {{unsubscribe_url}}\n\n{{signature}}",
    ),
    (TemplateKind.RE_PERMISSION, Channel.EMAIL, "en"): (
        "Would you like {{org_name}} to keep your details?",
        "Hi {{first_name}},\n\n{{provenance}}\nIf you would like us to keep your details and tell you about suitable opportunities, please confirm on this page: {{preference_url}}\nIf you do not respond, your details will be deleted under our retention policy.\nUnsubscribe: {{unsubscribe_url}}\n\n{{signature}}",
    ),
}

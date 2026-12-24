from html import escape

import structlog

from resana_core.i18n import t
from resana_core.services.mailer import Mailer, MailRejected, MailUnavailable, Outgoing
from resana_core.settings import Settings

log = structlog.get_logger()


def render(
    locale: str, title: str, paragraphs: list[str], action: tuple[str, str] | None = None
) -> tuple[str, str]:
    direction = "rtl" if locale == "fa" else "ltr"
    font = "Vazirmatn, Tahoma, sans-serif" if locale == "fa" else "Sora, Segoe UI, sans-serif"
    text_parts = [title, "", *paragraphs]
    button = ""
    if action:
        label, url = action
        text_parts += ["", f"{label}: {url}"]
        button = (
            f'<p style="margin:28px 0"><a href="{escape(url)}" style="background:#0369A1;color:#fff;'
            f'padding:12px 22px;border-radius:12px;text-decoration:none;font-weight:700">{escape(label)}</a></p>'
            f'<p style="font-size:12px;color:#5B6275;word-break:break-all">{escape(url)}</p>'
        )
    text_parts += ["", "—", t(locale, "mail.footer")]
    body = "".join(f'<p style="margin:0 0 14px">{escape(p)}</p>' for p in paragraphs)
    html = (
        f'<!doctype html><html lang="{locale}" dir="{direction}"><body style="margin:0;background:#F6F4EF;'
        f'font-family:{font};color:#0B1020;line-height:1.9">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:32px 12px">'
        '<table role="presentation" width="560" cellpadding="0" cellspacing="0" style="max-width:560px;background:#fff;'
        'border-radius:20px;border:1px solid rgba(11,16,32,.08)">'
        '<tr><td style="height:4px;background:linear-gradient(90deg,#FF9A4D,#FF5C47,#8B5CF6,#38BDF8);border-radius:20px 20px 0 0"></td></tr>'
        f'<tr><td style="padding:28px 32px" dir="{direction}"><p style="margin:0 0 6px;font-weight:800;color:#0369A1">'
        f'{escape(t(locale, "brand"))}</p><h1 style="font-size:20px;margin:0 0 16px">{escape(title)}</h1>{body}{button}'
        f'<p style="margin:24px 0 0;font-size:12px;color:#5B6275">{escape(t(locale, "mail.footer"))}</p></td></tr>'
        "</table></td></tr></table></body></html>"
    )
    return "\n".join(text_parts), html


async def send(
    mailer: Mailer,
    settings: Settings,
    *,
    to: str,
    locale: str,
    subject: str,
    title: str,
    paragraphs: list[str],
    action: tuple[str, str] | None = None,
) -> bool:
    text, html = render(locale, title, paragraphs, action)
    try:
        await mailer.send(
            Outgoing(
                to=to,
                subject=subject,
                text=text,
                html=html,
                from_address=_address(settings.mail_from),
                from_name=_name(settings.mail_from),
            )
        )
    except (MailUnavailable, MailRejected) as exc:
        log.warning("system_mail_failed", error=str(exc)[:200])
        return False
    return True


def _address(value: str) -> str:
    return value.rsplit("<", 1)[-1].rstrip(">").strip() if "<" in value else value.strip()


def _name(value: str) -> str | None:
    return value.split("<", 1)[0].strip() or None if "<" in value else None

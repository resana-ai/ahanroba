from dataclasses import dataclass
from email import policy
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

import aiosmtplib

from resana_core.settings import Settings

HEADER_POLICY = policy.SMTP.clone(max_line_length=998)


class MailUnavailable(Exception):
    pass


class MailRejected(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(f"{code} {message}")
        self.code = code
        self.permanent = 500 <= code < 600


@dataclass(frozen=True, slots=True)
class SmtpTarget:
    host: str
    port: int
    username: str | None
    password: str | None
    security: str


@dataclass(frozen=True, slots=True)
class Outgoing:
    to: str
    subject: str
    text: str
    from_address: str
    from_name: str | None = None
    html: str | None = None
    reply_to: str | None = None
    envelope_from: str | None = None
    headers: tuple[tuple[str, str], ...] = ()


class Mailer:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.default: SmtpTarget | None = (
            SmtpTarget(
                host=settings.smtp_host,
                port=settings.smtp_port,
                username=settings.smtp_username,
                password=settings.smtp_password.get_secret_value()
                if settings.smtp_password
                else None,
                security="tls"
                if settings.smtp_tls
                else ("starttls" if settings.smtp_starttls else "none"),
            )
            if settings.smtp_host
            else None
        )

    @property
    def configured(self) -> bool:
        return self.default is not None

    def build(self, mail: Outgoing) -> EmailMessage:
        message = EmailMessage(policy=HEADER_POLICY)
        message["From"] = (
            formataddr((mail.from_name or "", mail.from_address))
            if mail.from_name
            else mail.from_address
        )
        message["To"] = mail.to
        message["Subject"] = mail.subject
        domain = (
            mail.from_address.rsplit("@", 1)[-1] if "@" in mail.from_address else "resana.local"
        )
        message["Message-ID"] = make_msgid(domain=domain)
        if mail.reply_to:
            message["Reply-To"] = mail.reply_to
        for key, value in mail.headers:
            if value:
                message[key] = value
        message.set_content(mail.text)
        if mail.html:
            message.add_alternative(mail.html, subtype="html")
        return message

    async def send(self, mail: Outgoing, target: SmtpTarget | None = None) -> str:
        smtp = target or self.default
        if smtp is None:
            raise MailUnavailable("no SMTP server is configured")
        message = self.build(mail)
        try:
            await aiosmtplib.send(
                message.as_bytes(policy=HEADER_POLICY),
                sender=mail.envelope_from or mail.from_address,
                recipients=[mail.to],
                hostname=smtp.host,
                port=smtp.port,
                username=smtp.username or None,
                password=smtp.password or None,
                use_tls=smtp.security == "tls",
                start_tls=smtp.security == "starttls",
                timeout=20,
            )
        except aiosmtplib.SMTPRecipientsRefused as exc:
            first = exc.recipients[0] if exc.recipients else None
            raise MailRejected(
                first.code if first else 550, str(first.message if first else exc)
            ) from exc
        except aiosmtplib.SMTPResponseException as exc:
            raise MailRejected(exc.code, exc.message) from exc
        except (aiosmtplib.SMTPException, OSError) as exc:
            raise MailUnavailable(str(exc)) from exc
        return str(message["Message-ID"])

    async def check(self, target: SmtpTarget) -> None:
        client = aiosmtplib.SMTP(
            hostname=target.host,
            port=target.port,
            use_tls=target.security == "tls",
            start_tls=target.security == "starttls",
            timeout=15,
        )
        try:
            await client.connect()
            if target.username and target.password:
                await client.login(target.username, target.password)
        except (aiosmtplib.SMTPException, OSError) as exc:
            raise MailUnavailable(str(exc)) from exc
        finally:
            if client.is_connected:
                await client.quit()

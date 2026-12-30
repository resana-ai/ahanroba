import io
import os
import re
import time
from collections.abc import Iterator
from email import message_from_bytes, policy
from email.message import EmailMessage
from pathlib import Path
from string import Formatter
from typing import Any

import httpx
import pytest
from alembic import command
from fastapi import Request
from testcontainers.community.mailpit import MailpitContainer

import resana_core
from resana_core.i18n import LANG_COOKIE, STRINGS, detect, normalize, t
from resana_core.migrate import alembic_config
from resana_core.models import User
from resana_core.services import system_mail
from resana_core.services.mailer import Mailer
from resana_core.settings import Settings
from resana_core.web.common import lang_url, templates

PERSIAN = re.compile(r"[؀-ۿ]")


def _request(
    path: str = "/signin",
    query: str = "",
    headers: dict[str, str] | None = None,
    cookies: dict[str, str] | None = None,
) -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    if cookies:
        raw.append((b"cookie", "; ".join(f"{k}={v}" for k, v in cookies.items()).encode()))
    return Request(
        {
            "type": "http",
            "method": "GET",
            "scheme": "http",
            "server": ("core.test", 80),
            "path": path,
            "query_string": query.encode(),
            "headers": raw,
        }
    )


def _render(name: str, request: Request, user: User | None = None, **context: Any) -> str:
    locale = detect(request, user.locale if user else None)
    return templates.get_template(f"pages/{name}.html").render(
        request=request,
        locale=locale,
        t=lambda key, **kw: t(locale, key, **kw),
        user=user,
        csrf="c" * 32,
        lang_url=lang_url(request, locale),
        active=None,
        flashes=[],
        **context,
    )


@pytest.mark.parametrize(
    "headers",
    [{}, {"Accept-Language": "en-US,en;q=0.9"}, {"Accept-Language": "de-DE,de;q=0.8"}],
)
def test_requests_default_to_english(headers: dict[str, str]) -> None:
    assert detect(_request(headers=headers)) == "en"


@pytest.mark.parametrize(
    ("query", "headers", "cookies", "saved"),
    [
        ("", {"Accept-Language": "fa-IR,fa;q=0.9,en;q=0.5"}, None, None),
        ("lang=fa", {"Accept-Language": "en-US"}, None, None),
        ("", {"Accept-Language": "en-US"}, {LANG_COOKIE: "fa"}, None),
        ("", {"Accept-Language": "en-US"}, None, "fa"),
    ],
)
def test_persian_is_used_when_asked_for(
    query: str, headers: dict[str, str], cookies: dict[str, str] | None, saved: str | None
) -> None:
    assert detect(_request(query=query, headers=headers, cookies=cookies), saved) == "fa"


def test_explicit_english_wins_over_saved_persian() -> None:
    request = _request(query="lang=en", headers={"Accept-Language": "fa-IR"})
    assert detect(request, "fa") == "en"
    assert lang_url(request, "en") == "/signin?lang=fa"


def test_unknown_locales_fall_back_to_english() -> None:
    assert t("de", "signin.title") == "Sign in to Resana"
    assert t("fa", "signin.title") == "ورود به رسانا"
    assert [normalize(v) for v in ("fa-IR", "FA", "en_US", "", None, "de")] == [
        "fa",
        "fa",
        "en",
        "en",
        "en",
        "en",
    ]


def test_every_string_has_english_and_persian() -> None:
    formatter = Formatter()
    for key, (fa, en) in STRINGS.items():
        assert fa.strip(), key
        assert en.strip(), key
        fields_fa = {f for _, f, _, _ in formatter.parse(fa) if f}
        fields_en = {f for _, f, _, _ in formatter.parse(en) if f}
        assert fields_fa == fields_en, key
        if key != "lang.switch":
            assert not PERSIAN.search(en), key
            assert PERSIAN.search(fa), key


def test_signin_page_follows_the_request_locale() -> None:
    page = dict(continue_url="/account", client_name=None, allow_signup=True, error=None)
    english = _render("signin", _request(), **page)
    assert '<html lang="en" dir="ltr">' in english
    assert "Sign in to Resana" in english
    assert not PERSIAN.search(english.replace("فارسی", ""))
    persian = _render("signin", _request(headers={"Accept-Language": "fa-IR"}), **page)
    assert '<html lang="fa" dir="rtl">' in persian
    assert "ورود به رسانا" in persian
    assert 'hreflang="en"' in persian


def test_account_page_language_choice_defaults_to_english() -> None:
    user = User(
        id="usr_1",
        email="sara@example.test",
        name="Sara Ahmadi",
        locale="en",
        email_verified_at=None,
    )
    context = dict(orgs=[], mailbox_orgs=[], mailboxes=[], product_url=None)
    english = _render("account", _request("/account"), user, **context)
    assert '<html lang="en" dir="ltr">' in english
    assert '<option value="en" lang="en" selected>English</option>' in english
    user.locale = "fa"
    persian = _render("account", _request("/account"), user, **context)
    assert '<html lang="fa" dir="rtl">' in persian
    assert '<option value="fa" lang="fa" selected>فارسی</option>' in persian


def test_user_locale_defaults_to_english() -> None:
    column = User.__table__.c.locale
    assert column.default is not None
    assert column.default.arg == "en"
    assert column.server_default is not None
    assert column.server_default.arg == "en"
    config = alembic_config("postgresql+asyncpg://core:core@localhost/core")
    config.output_buffer = io.StringIO()
    command.upgrade(config, "0001:0002", sql=True)
    command.downgrade(config, "0002:0001", sql=True)
    sql = config.output_buffer.getvalue()
    assert "ALTER TABLE users ALTER COLUMN locale SET DEFAULT 'en'" in sql
    assert "ALTER TABLE users ALTER COLUMN locale SET DEFAULT 'fa'" in sql


@pytest.fixture(scope="module")
def mailpit() -> Iterator[MailpitContainer]:
    with MailpitContainer(
        f"{os.environ.get('MIRROR', 'mirror.gcr.io')}/axllent/mailpit:latest"
    ) as box:
        yield box


def _received(box: MailpitContainer, count: int) -> list[EmailMessage]:
    api = box.get_base_api_url()
    deadline = time.monotonic() + 10
    while True:
        listed = httpx.get(f"{api}/api/v1/messages", timeout=5).json()["messages"]
        if len(listed) >= count or time.monotonic() > deadline:
            break
        time.sleep(0.2)
    return [
        message_from_bytes(
            httpx.get(f"{api}/api/v1/message/{m['ID']}/raw", timeout=5).content,
            _class=EmailMessage,
            policy=policy.default,
        )
        for m in listed
    ]


@pytest.mark.integration
@pytest.mark.anyio
async def test_otp_mail_follows_the_locale_with_resana_and_code_in_the_subject(
    mailpit: MailpitContainer,
) -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://core:core@localhost/core",
        secret_key="s" * 32,
        contact_hash_key="h" * 32,
        kafka_bootstrap="localhost:9092",
        smtp_host=mailpit.get_container_host_ip(),
        smtp_port=mailpit.get_exposed_smtp_port(),
        smtp_starttls=False,
        mail_from="Resana <no-reply@resana.test>",
    )
    mailer = Mailer(settings)
    for locale in ("en", "fa"):
        assert await system_mail.send(
            mailer,
            settings,
            to=f"sara+{locale}@example.test",
            locale=locale,
            subject=t(locale, "mail.otp.subject", code="482913"),
            title=t(locale, "mail.otp.subject", code="482913"),
            paragraphs=[t(locale, "mail.otp.body", code="482913")],
        )
    messages = _received(mailpit, 2)
    assert len(messages) == 2
    delivered = {str(message["To"]): message for message in messages}
    assert set(delivered) == {"sara+en@example.test", "sara+fa@example.test"}
    english, persian = delivered["sara+en@example.test"], delivered["sara+fa@example.test"]
    assert english["Subject"] == "Your Resana code: 482913"
    english_html = english.get_body(("html",))
    assert english_html is not None
    assert '<html lang="en" dir="ltr">' in english_html.get_content()
    assert "رسانا" in persian["Subject"]
    assert "482913" in persian["Subject"]
    persian_html = persian.get_body(("html",))
    assert persian_html is not None
    assert '<html lang="fa" dir="rtl">' in persian_html.get_content()


def test_templates_have_no_inline_styles_the_csp_would_block() -> None:
    pages = Path(resana_core.__file__).parent / "templates"
    offenders = [p.name for p in pages.rglob("*.html") if 'style="' in p.read_text("utf-8")]
    assert offenders == []

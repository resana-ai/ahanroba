import base64
import hashlib
import re
import secrets
import smtplib
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from email.message import EmailMessage
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Protocol
from urllib.parse import parse_qs, urlparse

import httpx
from stack import CALLBACK, Stack


class Endpoints(Protocol):
    @property
    def core(self) -> str: ...

    @property
    def api(self) -> str: ...


class Invitable(Endpoints, Protocol):
    @property
    def mailpit(self) -> str: ...


PASSWORD = "e2e-correct-horse-battery"


def idem() -> dict[str, str]:
    return {"Idempotency-Key": secrets.token_hex(16)}


def eventually[T](
    fn: Callable[[], T | None], timeout: float = 60, interval: float = 0.5, what: str = "condition"
) -> T:
    deadline = time.monotonic() + timeout
    last: BaseException | None = None
    while time.monotonic() < deadline:
        try:
            value = fn()
        except AssertionError as exc:
            last = exc
        else:
            if value:
                return value
        time.sleep(interval)
    raise AssertionError(f"{what} not reached in {timeout:.0f}s") from last


def _csrf(html: str) -> str:
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    if match is None:
        raise AssertionError(f"no csrf token in page: {html[:400]}")
    return match.group(1)


@dataclass
class Persona:
    stack: Endpoints
    email: str
    name: str
    browser: httpx.Client
    user_id: str = ""
    org_id: str = ""
    token: str = ""
    refresh: str = ""
    scopes: list[str] = field(default_factory=list)
    locale: str = "en"

    def speaking(self, locale: str) -> Persona:
        return replace(self, locale=locale)

    def page(self, path: str) -> httpx.Response:
        return self.browser.get(path)

    def form(self, path: str, data: dict[str, Any], *, source: str | None = None) -> httpx.Response:
        html = self.browser.get(source or path).text
        return self.browser.post(path, data={"csrf": _csrf(html), **data}, follow_redirects=False)

    def login(self) -> Persona:
        verifier = secrets.token_urlsafe(48)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )
        resp = self.browser.get(
            "/oauth/authorize",
            params={
                "client_id": "ahanroba-web",
                "redirect_uri": CALLBACK,
                "response_type": "code",
                "scope": "openid profile ahanroba",
                "state": secrets.token_hex(8),
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
            follow_redirects=False,
        )
        location = resp.headers.get("location", "")
        assert location.startswith(CALLBACK), (
            f"unexpected authorize redirect: {resp.status_code} {location}"
        )
        code = parse_qs(urlparse(location).query)["code"][0]
        tokens = httpx.post(
            f"{self.stack.core}/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": CALLBACK,
                "client_id": "ahanroba-web",
            },
        ).json()
        self.token = tokens["access_token"]
        self.refresh = tokens["refresh_token"]
        self.scopes = tokens["scope"].split()
        info = httpx.get(
            f"{self.stack.core}/oauth/userinfo", headers={"Authorization": f"Bearer {self.token}"}
        ).json()
        self.user_id = info["sub"]
        if info["orgs"] and not self.org_id:
            self.org_id = info["orgs"][0]["id"]
        return self

    @property
    def api(self) -> httpx.Client:
        headers = {"Authorization": f"Bearer {self.token}", "Accept-Language": self.locale}
        if self.org_id:
            headers["X-Resana-Org"] = self.org_id
        return httpx.Client(base_url=self.stack.api, headers=headers, timeout=120)

    def get(self, path: str, **params: Any) -> Any:
        resp = self.api.get(path, params=params or None)
        assert resp.status_code == 200, f"GET {path} -> {resp.status_code}: {resp.text[:500]}"
        return resp.json()

    def post(
        self,
        path: str,
        body: Any = None,
        *,
        expect: tuple[int, ...] = (200, 201, 202),
        **headers: str,
    ) -> Any:
        resp = self.api.post(path, json=body, headers={**idem(), **headers})
        assert resp.status_code in expect, f"POST {path} -> {resp.status_code}: {resp.text[:800]}"
        return resp.json() if resp.content else None


def sign_up(
    stack: Endpoints,
    *,
    name: str,
    kind: str = "hiring",
    org: str | None = None,
    name_en: str | None = None,
    org_en: str | None = None,
    locale: str = "en",
) -> Persona:
    email = f"{kind}.{secrets.token_hex(4)}@e2e.test"
    browser = httpx.Client(base_url=stack.core, timeout=60, headers={"Accept-Language": locale})
    html = browser.get("/signup").text
    data = {
        "csrf": _csrf(html),
        "name": name,
        "name_en": name_en or "",
        "email": email,
        "password": PASSWORD,
        "kind": kind,
        "terms": "1",
        "org_name": org or "",
        "org_name_en": org_en or "",
        "continue": "/account",
    }
    resp = browser.post("/signup", data=data, follow_redirects=False)
    assert resp.status_code == 303, f"signup failed: {resp.status_code} {resp.text[:400]}"
    return Persona(stack, email, name, browser, locale=locale)


def sign_in(stack: Endpoints, email: str, password: str) -> Persona:
    browser = httpx.Client(base_url=stack.core, timeout=60)
    html = browser.get("/signin").text
    resp = browser.post(
        "/signin",
        data={"csrf": _csrf(html), "email": email, "password": password, "continue": "/account"},
        follow_redirects=False,
    )
    assert resp.status_code == 303, f"sign-in failed: {resp.status_code} {resp.text[:400]}"
    return Persona(stack, email, "", browser)


def join(stack: Invitable, owner: Persona, *, name: str, role: str) -> Persona:
    email = f"{role}.{secrets.token_hex(4)}@e2e.test"
    resp = owner.form(
        f"/orgs/{owner.org_id}/invitations",
        {"email": email, "role": role},
        source=f"/orgs/{owner.org_id}",
    )
    assert resp.status_code == 303, resp.text[:400]
    mail = Mailbox(stack).find(email, "/invite/")
    link = re.search(r"(http\S+/invite/\S+?)(?:\s|$)", mail["Text"])
    assert link is not None, mail["Text"]
    path = urlparse(link.group(1)).path
    browser = httpx.Client(base_url=stack.core, timeout=60)
    html = browser.get(f"/signup?invite={path.rsplit('/', 1)[-1]}&continue={path}").text
    resp = browser.post(
        "/signup",
        data={
            "csrf": _csrf(html),
            "name": name,
            "email": email,
            "password": PASSWORD,
            "kind": "invited",
            "terms": "1",
            "continue": path,
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303, resp.text[:400]
    invited = Persona(stack, email, name, browser)
    resp = invited.form(path, {})
    assert resp.status_code == 200, resp.text[:400]
    invited.org_id = owner.org_id
    return invited.login()


class Mailbox:
    def __init__(self, stack: Invitable) -> None:
        self.base = stack.mailpit

    def all(self, to: str) -> list[dict[str, Any]]:
        found = (
            httpx.get(f"{self.base}/api/v1/search", params={"query": f"to:{to}"})
            .json()
            .get("messages", [])
        )
        return [httpx.get(f"{self.base}/api/v1/message/{m['ID']}").json() for m in found]

    def find(self, to: str, contains: str | None = None, timeout: float = 60) -> dict[str, Any]:
        def probe() -> dict[str, Any] | None:
            for message in self.all(to):
                text = f"{message.get('Subject', '')}\n{message.get('Text', '')}"
                if contains is None or contains in text:
                    return message
            return None

        return eventually(probe, timeout, what=f"mail to {to} containing {contains!r}")

    def headers(self, message: dict[str, Any]) -> dict[str, list[str]]:
        result: dict[str, list[str]] = httpx.get(
            f"{self.base}/api/v1/message/{message['ID']}/headers"
        ).json()
        return result


def reply_by_email(stack: Stack, message: dict[str, Any], text: str, *, auto: bool = False) -> None:
    reply_to = message["ReplyTo"][0]["Address"]
    sender = message["To"][0]["Address"]
    email = EmailMessage()
    email["From"] = sender
    email["To"] = reply_to
    email["Subject"] = f"Re: {message['Subject']}"
    if auto:
        email["Auto-Submitted"] = "auto-replied"
    quoted = "\n".join(f"> {line}" for line in (message.get("Text") or "").splitlines()[:5])
    email.set_content(f"{text}\n\nOn a previous day, the recruiter wrote:\n{quoted}")
    host, port = stack.inbound_smtp
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.send_message(email)


def report_spam(stack: Stack, message: dict[str, Any], headers: dict[str, list[str]]) -> None:
    complainant = message["To"][0]["Address"]
    original = "\r\n".join(
        f"{name}: {values[0]}"
        for name, values in headers.items()
        if name in {"From", "To", "Subject", "Date", "Message-Id", "Reply-To", "Return-Path"}
    )
    report = MIMEMultipart("report", report_type="feedback-report")
    report["From"] = "feedback@mailbox-provider.test"
    report["To"] = "fbl@reply.resana.test"
    report["Subject"] = "Abuse report"
    report.attach(MIMEText("This is an email abuse report for a message you sent.", "plain"))
    feedback = MIMEBase("message", "feedback-report")
    feedback.set_payload(
        "Feedback-Type: abuse\r\nUser-Agent: e2e-fbl/1.0\r\nVersion: 1\r\n"
        f"Original-Rcpt-To: {complainant}\r\n"
    )
    report.attach(feedback)
    rfc822 = MIMEBase("text", "rfc822-headers")
    rfc822.set_payload(original)
    report.attach(rfc822)
    host, port = stack.inbound_smtp
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.sendmail(report["From"], ["fbl@reply.resana.test"], report.as_bytes())


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def upload_import(
    persona: Persona, name: str, files: dict[str, tuple[bytes, str]], basis: dict[str, Any]
) -> dict[str, Any]:
    created: dict[str, Any] = persona.post(
        "/v1/imports",
        {
            "name": name,
            "declared_basis": basis,
            "attestation": {"not_purchased_or_scraped": True},
            "files": [
                {"name": n, "size": len(c), "sha256": sha256(c), "content_type": t}
                for n, (c, t) in files.items()
            ],
        },
    )
    for instruction in created["upload"]["files"]:
        content = files[instruction["name"]][0]
        if instruction["method"] == "put":
            resp = httpx.put(
                instruction["url"], content=content, headers={"Origin": "http://localhost:3000"}
            )
            assert resp.status_code == 200, resp.text[:300]
            parts: list[dict[str, Any]] = []
        else:
            size = int(instruction["part_size"])
            parts = []
            for index, url in enumerate(instruction["part_urls"], start=1):
                chunk = content[(index - 1) * size : index * size]
                resp = httpx.put(url, content=chunk)
                assert resp.status_code == 200, resp.text[:300]
                parts.append({"part_number": index, "etag": resp.headers["etag"].strip('"')})
        persona.post(
            f"/v1/imports/{created['id']}/files/{instruction['file_id']}/complete", {"parts": parts}
        )
    return created


def wait_import(
    persona: Persona, batch_id: str, statuses: set[str], timeout: float = 240
) -> dict[str, Any]:
    def probe() -> dict[str, Any] | None:
        state: dict[str, Any] = persona.get(f"/v1/imports/{batch_id}")
        if state["status"] == "failed":
            raise AssertionError(f"import failed: {state}")
        return state if state["status"] in statuses else None

    return eventually(probe, timeout, 1, f"import {batch_id} in {statuses}")

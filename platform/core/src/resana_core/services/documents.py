import asyncio
import io
import re
import shutil
import tempfile
import zipfile
from datetime import date
from pathlib import Path
from typing import Any

import anyio

from ahanroba_common.jalali import from_jalali, parse_any_date
from ahanroba_common.lexicon import Kind, concepts_of
from ahanroba_common.normalize import (
    normalize_email,
    normalize_fa,
    normalize_phone,
    to_latin_digits,
)
from ahanroba_common.queryparse import years_in
from ahanroba_common.sensitive import detect_sensitive_column

# Bounded to RFC 5321 lengths so a long CV is scanned in linear time.
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{1,255}\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?:\+98|0098|0)?9\d{2}[\s\-]?\d{3}[\s\-]?\d{4}")
_EXP = re.compile(
    r"^(?P<title>[^|@()]+?)\s*(?:[|@—–]|\s-\s|\sدر\s|\sat\s)\s*(?P<company>[^()]+?)\s*[(\[]\s*(?P<from>\d{4})\s*(?:[-–—]|تا|to)\s*(?P<to>\d{4}|تاکنون|اکنون|حال|present|now)\s*[)\]]"
)
# An experience line is a title, a company and two years; longer lines are prose, and the
# nested lazy groups in _EXP cost quadratic time on them.
_EXP_LINE_MAX = 240
_DATE_LINE = re.compile(r"^(?:تاریخ|date|updated|به‌روزرسانی)\s*[:：]\s*(?P<d>.+)$", re.IGNORECASE)
_HEADINGS = {"رزومه", "resume", "cv", "curriculum vitae", "سوابق", "مشخصات"}
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp")
MIN_TEXT_PER_PAGE = 40


class ParseError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


async def _run(*args: str, stdin: bytes | None = None, limit_s: float = 120) -> bytes:
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(stdin), timeout=limit_s)
    except TimeoutError as exc:
        proc.kill()
        raise ParseError("timeout") from exc
    if proc.returncode != 0:
        raise ParseError("converter_failed")
    return out


def ocr_available() -> bool:
    return shutil.which("tesseract") is not None


async def ocr_image(content: bytes) -> str:
    if not ocr_available():
        raise ParseError("ocr_unavailable")
    out = await _run("tesseract", "stdin", "stdout", "-l", "fas+eng", "--psm", "3", stdin=content)
    return out.decode("utf-8", errors="ignore")


async def _ocr_pdf(content: bytes, pages: int) -> str:
    if not ocr_available() or shutil.which("pdftoppm") is None:
        raise ParseError("ocr_unavailable")
    with tempfile.TemporaryDirectory() as tmp:
        folder = anyio.Path(tmp)
        src = folder / "in.pdf"
        await src.write_bytes(content)
        last = str(min(pages, 10))
        await _run("pdftoppm", "-r", "200", "-png", "-l", last, str(src), str(folder / "p"))
        images = sorted([img async for img in folder.glob("p*.png")])
        texts = [await ocr_image(await img.read_bytes()) for img in images]
    return "\n".join(texts)


async def _soffice_to_text(name: str, content: bytes) -> str:
    binary = shutil.which("soffice") or shutil.which("libreoffice")
    if binary is None:
        raise ParseError("unsupported_type")
    with tempfile.TemporaryDirectory() as tmp:
        src = anyio.Path(tmp) / Path(name).name
        await src.write_bytes(content)
        convert = ("--headless", "--convert-to", "txt:Text", "--outdir", tmp, str(src))
        await _run(binary, *convert, limit_s=180)
        out = src.with_suffix(".txt")
        if not await out.exists():
            raise ParseError("converter_failed")
        return await out.read_text(encoding="utf-8", errors="ignore")


async def extract_text(name: str, content: bytes) -> tuple[str, str]:
    lower = name.lower()
    if lower.endswith(".pdf"):
        from pypdf import PdfReader
        from pypdf.errors import LimitReachedError, PdfReadError

        try:
            reader = PdfReader(io.BytesIO(content))
            if reader.is_encrypted:
                raise ParseError("encrypted")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            pages = len(reader.pages)
        except (LimitReachedError, PdfReadError) as exc:
            raise ParseError("corrupt") from exc
        if len(text.strip()) < MIN_TEXT_PER_PAGE * max(1, pages) // 2:
            return await _ocr_pdf(content, pages), "ocr"
        return text, "text"
    if lower.endswith(".docx"):
        from docx import Document

        try:
            doc = Document(io.BytesIO(content))
        except (zipfile.BadZipFile, KeyError, ValueError) as exc:
            raise ParseError("corrupt") from exc
        parts = [p.text for p in doc.paragraphs]
        parts.extend(
            " | ".join(cell.text for cell in row.cells)
            for table in doc.tables
            for row in table.rows
        )
        return "\n".join(parts), "text"
    if lower.endswith(IMAGE_SUFFIXES):
        return await ocr_image(content), "ocr"
    if lower.endswith((".doc", ".rtf", ".odt")):
        return await _soffice_to_text(name, content), "converted"
    if lower.endswith((".txt", ".md")):
        for encoding in ("utf-8", "utf-16", "cp1256"):
            try:
                return content.decode(encoding), "text"
            except UnicodeDecodeError:
                continue
        raise ParseError("unsupported_encoding")
    raise ParseError("unsupported_type")


def _year_to_gregorian(raw: str) -> int | None:
    if not raw.isdigit():
        return None
    y = int(raw)
    if 1300 <= y < 1500:
        return from_jalali(y, 6, 1).year
    if 1950 <= y <= 2100:
        return y
    return None


def rule_fields(text: str, today: date) -> dict[str, Any]:
    clean = normalize_fa(text)
    lines = [normalize_fa(line).strip(" •-*\t") for line in text.splitlines()]
    lines = [line for line in lines if line]
    latin = to_latin_digits(clean)
    sensitive_found: list[str] = []
    kept: list[str] = []
    for line in lines:
        key, sep, _ = line.partition(":")
        attr = detect_sensitive_column(key) if sep and len(key) < 30 else None
        if attr:
            sensitive_found.append(str(attr))
        else:
            kept.append(line)
    name = next(
        (
            ln
            for ln in kept[:5]
            if 1 < len(ln.split()) <= 4
            and not re.search(r"[\d@:]", to_latin_digits(ln))
            and ln.casefold() not in _HEADINGS
        ),
        None,
    )
    emails = list(
        dict.fromkeys(e for e in (normalize_email(m) for m in _EMAIL.findall(latin)) if e)
    )
    phones = list(
        dict.fromkeys(p for p in (normalize_phone(m) for m in _PHONE.findall(latin)) if p)
    )
    headline = None
    for ln in kept[:8]:
        if ln == name:
            continue
        if concepts_of(ln, Kind.ROLE) or concepts_of(ln, Kind.SENIORITY):
            headline = ln
            break
    experiences = []
    total_years = 0
    latest_year: int | None = None
    for ln in kept:
        m = _EXP.search(to_latin_digits(ln)) if len(ln) <= _EXP_LINE_MAX else None
        if not m:
            continue
        start = _year_to_gregorian(m["from"])
        end_raw = m["to"]
        ongoing = not end_raw.isdigit()
        end = today.year if ongoing else _year_to_gregorian(end_raw)
        if start and end and end >= start:
            total_years += end - start
            latest_year = max(latest_year or 0, end if not ongoing else today.year)
        experiences.append(
            {
                "title": m["title"].strip(),
                "company": m["company"].strip(),
                "from": m["from"],
                "to": end_raw,
                "current": ongoing,
            }
        )
    resume_date = None
    for ln in kept:
        dm = _DATE_LINE.match(ln)
        if dm and (parsed := parse_any_date(dm["d"])):
            resume_date = parsed.isoformat()
            break
    if resume_date is None and latest_year and latest_year < today.year:
        resume_date = date(latest_year, 6, 1).isoformat()
    concepts = concepts_of(clean)
    city = next((c.key for c in concepts if c.kind == Kind.CITY), None)
    education = [
        ln
        for ln in kept
        if re.search(
            r"کارشناسی|دانشگاه|university|bsc|msc|phd|دکتری|b\.sc|m\.sc", ln, re.IGNORECASE
        )
    ]
    explicit_years = years_in(clean)
    return {
        "name": name,
        "emails": emails,
        "phones": phones,
        "headline": headline,
        "city": city,
        "remote_ok": any(c.kind == Kind.REMOTE for c in concepts) or None,
        "skills": sorted({c.key for c in concepts if c.kind == Kind.SKILL}),
        "industries": sorted({c.key for c in concepts if c.kind == Kind.INDUSTRY}),
        "experience_years": explicit_years or (total_years or None),
        "experiences": experiences,
        "education": education[:4],
        "links": re.findall(r"https?://(?:www\.)?linkedin\.com/\S+", latin),
        "resume_date": resume_date,
        "sensitive_found": sensitive_found,
        "confidence": {
            "name": 0.9 if name else 0.0,
            "emails": 0.99 if emails else 0.0,
            "phones": 0.97 if phones else 0.0,
            "headline": 0.8 if headline else 0.0,
            "experience_years": 0.85 if explicit_years else (0.6 if total_years else 0.0),
        },
    }


def merge_ai_fields(rules: dict[str, Any], ai: dict[str, Any]) -> dict[str, Any]:
    out = dict(rules)
    for key in ("name", "headline", "city", "experience_years", "remote_ok", "resume_date"):
        if out.get(key) in (None, "", []) and ai.get(key) not in (None, "", []):
            out[key] = ai[key]
    if ai.get("summary"):
        out["summary"] = ai["summary"]
    for key in ("skills", "industries", "education", "links"):
        merged = list(dict.fromkeys([*(rules.get(key) or []), *(ai.get(key) or [])]))
        if merged:
            out[key] = merged
    if ai.get("experiences") and len(ai["experiences"]) >= len(rules.get("experiences") or []):
        out["experiences"] = ai["experiences"]
    out["emails"] = rules.get("emails") or []
    out["phones"] = rules.get("phones") or []
    confidence = dict(rules.get("confidence") or {})
    for key in ("name", "headline"):
        if out.get(key):
            confidence[key] = max(confidence.get(key, 0.0), 0.9)
    out["confidence"] = confidence
    return out

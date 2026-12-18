import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from ahanroba_common.crypto import contact_hash
from ahanroba_common.jalali import parse_any_date
from ahanroba_common.lexicon import Kind, canonical_city, canonical_skill, concepts_of
from ahanroba_common.normalize import (
    normalize_email,
    normalize_fa,
    normalize_phone,
    to_latin_digits,
)
from ahanroba_common.sensitive import detect_sensitive_column, detect_sensitive_terms

_PERSIAN = re.compile("[؀-ۿ]")
# Split on the separator alone and strip each part: "\s*" on both sides rescans long blanks.
_SPLIT = re.compile(r"[,،;؛|/\n]")
_NUMBER = re.compile(r"\d+")
_TRUE = {"بله", "آره", "دارد", "yes", "true", "1", "y", "دورکاری", "remote", "✓"}


@dataclass
class Candidate:
    row_ref: str
    source_type: str
    fields: dict[str, Any] = field(default_factory=dict)
    contacts: list[dict[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def hashes(self, key: bytes) -> list[str]:
        return [contact_hash(key, c["type"], c["value"]) for c in self.contacts]

    def payload(self) -> dict[str, Any]:
        return {
            "row_ref": self.row_ref,
            "source_type": self.source_type,
            "fields": self.fields,
            "contacts": self.contacts,
        }

    def identity_ok(self) -> bool:
        return bool(self.fields.get("name_fa") or self.fields.get("name_en") or self.contacts)


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return normalize_fa(str(value)).strip()


def _assign_name(fields: dict[str, Any], name: str) -> None:
    name = " ".join(name.split())
    if not name:
        return
    fields["name_fa" if _PERSIAN.search(name) else "name_en"] = name


def _years(value: Any) -> int | None:
    match = _NUMBER.search(to_latin_digits(_text(value)))
    if not match:
        return None
    years = int(match.group())
    return years if 0 <= years <= 60 else None


def _date(value: Any) -> str | None:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    parsed = parse_any_date(_text(value)) if _text(value) else None
    return parsed.isoformat() if parsed else None


def _add_contact(cand: Candidate, kind: str, raw: str) -> None:
    for part in (p.strip() for p in _SPLIT.split(raw)):
        if not part:
            continue
        value = normalize_email(part) if kind == "email" else normalize_phone(part)
        if value is None:
            cand.warnings.append(f"invalid_{kind}")
            continue
        if not any(c["type"] == kind and c["value"] == value for c in cand.contacts):
            cand.contacts.append({"type": kind, "value": value})


def scrub_text(text: str) -> str:
    kept: list[str] = []
    for line in text.splitlines():
        key, sep, _ = line.partition(":")
        if sep and len(key) < 30 and detect_sensitive_column(key):
            continue
        kept.append(line)
    return "\n".join(kept).strip()


def from_row(
    headers: list[str], row: list[Any], mapping: dict[str, str], row_ref: str, source_type: str
) -> Candidate:
    cand = Candidate(row_ref, source_type)
    f = cand.fields
    first = last = ""
    for idx, header in enumerate(headers):
        target = mapping.get(header, "do_not_import")
        if target == "do_not_import" or detect_sensitive_column(header):
            continue
        raw = row[idx] if idx < len(row) else None
        text = _text(raw)
        if not text:
            continue
        if target == "full_name":
            _assign_name(f, text)
        elif target == "first_name":
            first = text
        elif target == "last_name":
            last = text
        elif target in {"email", "phone"}:
            _add_contact(cand, target, text)
        elif target == "headline":
            f["headline"] = text[:300]
        elif target == "city":
            f["city"] = canonical_city(text) or text[:100]
        elif target == "experience_years":
            f["experience_years"] = _years(raw)
        elif target == "skills":
            f["skills"] = sorted(
                {canonical_skill(s.strip()) for s in _SPLIT.split(text) if s.strip()}
            )
        elif target == "current_company":
            f["companies"] = [text[:200]]
        elif target == "industry":
            f["industries"] = sorted({c.key for c in concepts_of(text, Kind.INDUSTRY)}) or [
                text[:100]
            ]
        elif target == "resume_date":
            f["resume_date"] = _date(raw)
        elif target == "linkedin_url":
            f["links"] = [text]
        elif target == "notes":
            if not detect_sensitive_terms(text):
                f["summary"] = text[:2000]
        elif target == "remote_ok":
            f["remote_ok"] = text.casefold() in _TRUE
    if first or last:
        _assign_name(f, f"{first} {last}")
    if f.get("companies"):
        f["experiences"] = [
            {"title": f.get("headline") or "", "company": f["companies"][0], "current": True}
        ]
    cand.fields = {k: v for k, v in f.items() if v not in (None, "", [])}
    return cand


def from_cv(
    name: str, parsed: dict[str, Any], resume_key: str | None, source_type: str
) -> Candidate:
    fields = dict(parsed.get("fields") or {})
    cand = Candidate(name, source_type)
    f: dict[str, Any] = {}
    if fields.get("name"):
        _assign_name(f, _text(fields["name"]))
    for email in fields.get("emails") or []:
        _add_contact(cand, "email", str(email))
    for phone in fields.get("phones") or []:
        _add_contact(cand, "phone", str(phone))
    for key in (
        "headline",
        "city",
        "remote_ok",
        "experience_years",
        "experiences",
        "education",
        "links",
        "resume_date",
        "confidence",
        "industries",
    ):
        if fields.get(key) not in (None, "", []):
            f[key] = fields[key]
    if fields.get("skills"):
        f["skills"] = sorted({canonical_skill(s) for s in fields["skills"]})
    companies = [str(e.get("company")) for e in fields.get("experiences") or [] if e.get("company")]
    if companies:
        f["companies"] = sorted(set(companies))
    if parsed.get("text"):
        f["resume_text"] = scrub_text(str(parsed["text"]))[:20000]
    if resume_key:
        f["resume_file_key"] = resume_key
    cand.fields = f
    if fields.get("sensitive_found"):
        cand.warnings.append("sensitive_lines_removed")
    return cand


def _newer(a: Candidate, b: Candidate) -> bool:
    return str(b.fields.get("resume_date") or "") > str(a.fields.get("resume_date") or "")


def merge(into: Candidate, other: Candidate) -> None:
    newer = _newer(into, other)
    for key, value in other.fields.items():
        if isinstance(value, list):
            current = into.fields.get(key) or []
            if key in {"experiences", "education"}:
                into.fields[key] = value if newer or not current else current
            else:
                into.fields[key] = sorted({*map(str, current), *map(str, value)})
        elif key not in into.fields or newer:
            into.fields[key] = value
    for c in other.contacts:
        if c not in into.contacts:
            into.contacts.append(c)
    into.row_ref = f"{into.row_ref}+{other.row_ref}"


def dedupe(candidates: Iterable[Candidate], key: bytes) -> tuple[list[Candidate], int]:
    owner: dict[str, Candidate] = {}
    unique: list[Candidate] = []
    duplicates = 0
    for cand in candidates:
        target = next((owner[h] for h in cand.hashes(key) if h in owner), None)
        if target is None:
            unique.append(cand)
            target = cand
        else:
            merge(target, cand)
            duplicates += 1
        for h in target.hashes(key):
            owner[h] = target
    return unique, duplicates

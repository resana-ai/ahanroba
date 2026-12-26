import io
import json
import time
import zipfile

import pytest
from openpyxl import Workbook

from ahanroba_import import mapping, records
from ahanroba_import.sources import SourceError, expand_zip, read_table

KEY = b"test-hash-key-0123456789abcdef!!"


def xlsx(headers: list[str], rows: list[list[object]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_reads_xlsx_csv_and_ats_json() -> None:
    table = read_table(
        "bank.xlsx", xlsx(["نام", "ایمیل"], [["سارا", "s@x.ir"], [None, None]]), 1000
    )
    assert table.headers == ["نام", "ایمیل"]
    assert table.rows == [["سارا", "s@x.ir"]]
    csv_table = read_table("bank.csv", "name;email\nAli;ali@x.com\n".encode("utf-8-sig"), 1000)
    assert csv_table.rows == [["Ali", "ali@x.com"]]
    cp1256 = read_table("old.csv", "نام,شهر\nرضا,تهران\n".encode("cp1256"), 1000)
    assert cp1256.rows == [["رضا", "تهران"]]
    ats = read_table(
        "ats.json",
        json.dumps({"candidates": [{"name": "Neda", "skills": ["go", "k8s"]}]}).encode(),
        1000,
    )
    assert ats.headers == ["name", "skills"]
    assert ats.rows == [["Neda", "go، k8s"]]
    with pytest.raises(SourceError, match="too_many_rows"):
        read_table("big.csv", ("a\n" + "x\n" * 5).encode(), 3)


def test_zip_expansion_is_bounded() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("cvs/a.pdf", b"%PDF-1.4 a")
        z.writestr("__MACOSX/._a.pdf", b"junk")
        z.writestr("cvs/notes.exe", b"MZ")
        z.writestr("../escape.pdf", b"x")
    docs = list(
        expand_zip("batch.zip", buf.getvalue(), max_entries=10, max_total=10_000, max_entry=1_000)
    )
    assert [d.name for d in docs] == ["batch.zip/cvs/a.pdf"]
    with pytest.raises(SourceError, match="too_many_files"):
        list(
            expand_zip(
                "batch.zip", buf.getvalue(), max_entries=1, max_total=10_000, max_entry=1_000
            )
        )


def test_fallback_mapping_and_sensitive_columns() -> None:
    headers = ["نام و نام خانوادگی", "موبایل", "جنسیت", "تاریخ تولد", "مهارت‌ها", "رنگ مورد علاقه"]
    proposal = mapping.fallback(headers)
    assert proposal["نام و نام خانوادگی"]["field"] == "full_name"
    assert proposal["موبایل"]["field"] == "phone"
    assert proposal["رنگ مورد علاقه"]["field"] == "do_not_import"
    preview = mapping.preview(
        headers, [["سارا", "0912", "زن", "1370", "پایتون", "آبی"]], ["جنسیت", "تاریخ تولد"]
    )
    assert preview[1][2] == "—"
    assert preview[1][3] == "—"


def test_row_normalization() -> None:
    headers = [
        "نام",
        "نام خانوادگی",
        "ایمیل",
        "موبایل",
        "شهر",
        "سابقه",
        "مهارت‌ها",
        "جنسیت",
        "تاریخ رزومه",
    ]
    mapped = {
        "نام": "first_name",
        "نام خانوادگی": "last_name",
        "ایمیل": "email",
        "موبایل": "phone",
        "شهر": "city",
        "سابقه": "experience_years",
        "مهارت‌ها": "skills",
        "جنسیت": "full_name",
        "تاریخ رزومه": "resume_date",
    }
    row = [
        "سارا",
        "احمدی",
        " Sara@Example.COM ",
        "۰۹۱۲ ۳۴۵ ۶۷۸۹",
        "تهران",
        "۶ سال",
        "پایتون، جنگو; React",
        "زن",
        "1403/02/10",
    ]
    cand = records.from_row(headers, row, mapped, "bank.xlsx#2", "spreadsheet")
    assert cand.fields["name_fa"] == "سارا احمدی"
    assert cand.contacts == [
        {"type": "email", "value": "sara@example.com"},
        {"type": "phone", "value": "+989123456789"},
    ]
    assert cand.fields["city"] == "tehran"
    assert cand.fields["experience_years"] == 6
    assert cand.fields["skills"] == ["django", "python", "react"]
    assert cand.fields["resume_date"] == "2024-04-29"
    assert "زن" not in json.dumps(cand.payload(), ensure_ascii=False)


def test_cv_parse_result_and_scrubbing() -> None:
    parsed = {
        "status": "completed",
        "text": "رضا موسوی\nتاریخ تولد: ۱۳۶۵\nتوسعه‌دهنده‌ی بک‌اند\nPython, Django",
        "fields": {
            "name": "رضا موسوی",
            "emails": ["reza@x.ir"],
            "phones": [],
            "skills": ["Python", "django"],
            "sensitive_found": ["birth_date"],
        },
    }
    cand = records.from_cv("cvs/reza.pdf", parsed, "tenants/t/resumes/b/x.pdf", "cv_upload")
    assert cand.fields["name_fa"] == "رضا موسوی"
    assert "۱۳۶۵" not in cand.fields["resume_text"]
    assert cand.fields["skills"] == ["django", "python"]
    assert cand.fields["resume_file_key"].endswith(".pdf")
    assert "sensitive_lines_removed" in cand.warnings


def test_in_batch_dedupe_keeps_newer_resume() -> None:
    old = records.Candidate(
        "a.pdf",
        "cv_upload",
        {"name_fa": "علی", "headline": "قدیمی", "resume_date": "2020-01-01", "skills": ["go"]},
        [{"type": "email", "value": "ali@x.ir"}],
    )
    new = records.Candidate(
        "b.pdf",
        "cv_upload",
        {"name_fa": "علی", "headline": "جدید", "resume_date": "2025-01-01", "skills": ["python"]},
        [{"type": "email", "value": "ali@x.ir"}, {"type": "phone", "value": "+989121111111"}],
    )
    other = records.Candidate(
        "c.pdf", "cv_upload", {"name_fa": "مینا"}, [{"type": "email", "value": "mina@x.ir"}]
    )
    unique, duplicates = records.dedupe([old, new, other], KEY)
    assert duplicates == 1
    assert len(unique) == 2
    merged = unique[0]
    assert merged.fields["headline"] == "جدید"
    assert merged.fields["skills"] == ["go", "python"]
    assert len(merged.contacts) == 2
    assert not records.Candidate("x", "cv_upload").identity_ok()


def test_utf16_with_bom() -> None:
    table = read_table("excel.csv", "name\tcity\nNeda\tShiraz\n".encode("utf-16"), 10)
    assert table.rows == [["Neda", "Shiraz"]]


def test_long_blank_cells_are_split_in_linear_time() -> None:
    started = time.perf_counter()
    cand = records.from_row(
        ["skills", "email"],
        ["Go" + "\t" * 20_000 + ", Python", " " * 20_000 + "sara@example.com ;"],
        {"skills": "skills", "email": "email"},
        "bank.xlsx#3",
        "spreadsheet",
    )
    assert time.perf_counter() - started < 1.0
    assert cand.fields["skills"] == ["go", "python"]
    assert cand.contacts == [{"type": "email", "value": "sara@example.com"}]

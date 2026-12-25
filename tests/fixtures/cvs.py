import io
import zipfile
from collections.abc import Sequence


def make_pdf(lines: Sequence[str]) -> bytes:
    def esc(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    stream = (
        "BT /F1 11 Tf 14 TL 50 790 Td " + " ".join(f"({esc(line)}) Tj T*" for line in lines) + " ET"
    )
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream.encode('latin-1'))} >>\nstream\n{stream}\nendstream",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n{obj}\nendobj\n".encode("latin-1"))
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return out.getvalue()


def make_encrypted_pdf() -> bytes:
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt("secret")
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def make_docx(lines: Sequence[str]) -> bytes:
    from docx import Document

    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def make_zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buf.getvalue()


def make_xlsx(rows: Sequence[Sequence[object]]) -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    if ws is None:
        raise RuntimeError("workbook has no sheet")
    for row in rows:
        ws.append(list(row))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


FA_CVS: list[list[str]] = [
    [
        "رزومه",
        "علی رضایی",
        "برنامه‌نویس ارشد بک‌اند (Go)",
        "ایمیل: ali.rezaei@mail.example",
        "موبایل: ۰۹۱۲۱۱۱۲۲۳۳",
        "شهر: تهران",
        "۶ سال سابقه‌ی برنامه‌نویسی Go در شرکت‌های پرداخت",
        "Senior Backend Engineer | پرداخت‌یار نوین (1399 - تاکنون)",
        "Backend Developer | کیف پول آسان (1396 - 1399)",
        "مهارت‌ها: Go، Kubernetes، PostgreSQL، Kafka، gRPC",
        "تاریخ: ۱۴۰۱/۰۳/۱۵",
        "تاریخ تولد: ۱۳۷۰/۰۱/۰۱",
    ],
    [
        "مریم صادقی",
        "مهندس دواپس",
        "maryam.sadeghi@mail.example | 09122223344",
        "تهران - امکان دورکاری",
        "۵ سال تجربه در Kubernetes، Terraform و Linux",
        "DevOps Engineer | ابرآوا (1400 - تاکنون)",
        "System Administrator | داده‌پرداز (1397 - 1400)",
        "تاریخ: ۱۴۰۴/۰۲/۰۱",
        "وضعیت تأهل: متأهل",
    ],
    [
        "حسین محمدی",
        "توسعه‌دهنده‌ی فرانت‌اند React",
        "hossein.m@mail.example",
        "۰۹۱۳۳۳۳۴۴۵۵",
        "اصفهان",
        "۴ سال سابقه با React، TypeScript و Next.js در فروشگاه اینترنتی",
        "Frontend Engineer | بازارچه (1401 - تاکنون)",
        "تاریخ: ۱۴۰۳/۰۹/۱۰",
    ],
    [
        "زهرا کاظمی",
        "دانشمند داده ارشد",
        "zahra.kazemi@mail.example",
        "شیراز",
        "۷ سال سابقه در یادگیری ماشین و Python در بانک",
        "Data Scientist | بانک آینده‌سازان (1397 - تاکنون)",
        "تاریخ: ۱۳۹۹/۰۷/۰۱",
    ],
]

EN_CVS: list[list[str]] = [
    [
        "Reza Ahmadi",
        "Senior Go Developer",
        "reza.ahmadi@mail.example  +98 912 555 6677",
        "Tehran, open to remote",
        "8 years of experience building payment systems with Golang and PostgreSQL",
        "Senior Backend Engineer | PayLine (2019 - present)",
        "Backend Engineer | Wallet Co (2016 - 2019)",
        "Skills: Go, gRPC, Kafka, Kubernetes, Redis",
        "Date: 2024-05-01",
    ],
    [
        "Sara Moradi",
        "Product Manager",
        "sara.moradi@mail.example",
        "Isfahan",
        "6 years in e-commerce product management",
        "Product Manager | ShopNow (2020 - present)",
        "Date: 2023-11-20",
    ],
    [
        "Daniel Novak",
        "Senior Backend Engineer (Go)",
        "daniel.novak@mail.example | +44 7700 900456",
        "London, open to remote",
        "7 years of Go development for payment companies",
        "Senior Backend Engineer | PayBridge (2020 - present)",
        "Backend Developer | CoinCart (2017 - 2020)",
        "Skills: Go, Kubernetes, PostgreSQL, Kafka, gRPC",
        "Date: 2026-06-01",
        "Date of birth: 1991-04-12",
    ],
    [
        "Emma Clarke",
        "Lead Data Scientist",
        "emma.clarke@mail.example",
        "Manchester",
        "9 years of machine learning and Python in banking",
        "Data Scientist | Northbank (2017 - present)",
        "Date: 2025-08-10",
        "Marital status: Married",
    ],
]


EICAR = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"

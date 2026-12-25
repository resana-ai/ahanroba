import io
import time
import zlib

import pytest
from pypdf import PdfWriter

from resana_core.services import documents

LINE = "Sara Karimi - accountant - sara@example.com - seven years of payroll work"

pytestmark = pytest.mark.anyio


def pdf(texts: list[str], filler: bytes = b"") -> bytes:
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    kids = []
    for text in texts:
        number = len(objects) + 1
        body = zlib.compress(b"BT /F1 12 Tf 40 700 Td (" + text.encode() + b") Tj ET " + filler)
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents %d 0 R "
            b"/Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>"
            % (number + 1)
        )
        objects.append(
            b"<< /Length %d /Filter /FlateDecode >>\nstream\n%s\nendstream" % (len(body), body)
        )
        kids.append(b"%d 0 R" % number)
    objects[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(kids), len(kids))
    out = bytearray(b"%PDF-1.7\n")
    offsets = []
    for number, item in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, item)
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        start,
    )
    return bytes(out)


def locked(algorithm: str) -> bytes:
    writer = PdfWriter(clone_from=io.BytesIO(pdf([LINE])))
    writer.encrypt("secret", algorithm=algorithm)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def damaged() -> list[bytes]:
    whole = pdf([LINE, LINE])
    cut = [whole[: len(whole) * part // 8] for part in range(8)]
    torn = [whole[:at] + b"\x00\xff/(<<" + whole[at + 6 :] for at in range(9, len(whole) - 6, 61)]
    return [*cut, *torn]


@pytest.fixture(autouse=True)
def _no_text_recognition(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(documents, "ocr_available", lambda: False)


async def failure(data: bytes) -> str:
    with pytest.raises(documents.ParseError) as error:
        await documents.extract_text("cv.pdf", data)
    return error.value.code


async def test_a_text_resume_is_read() -> None:
    assert await documents.extract_text("cv.pdf", pdf([LINE, LINE])) == (f"{LINE}\n{LINE}", "text")


@pytest.mark.parametrize("algorithm", ["RC4-128", "AES-128", "AES-256"])
async def test_a_locked_resume_says_so(algorithm: str) -> None:
    assert await failure(locked(algorithm)) == "encrypted"


async def test_a_damaged_resume_ends_in_text_or_a_named_error() -> None:
    started = time.perf_counter()
    for data in damaged():
        text, code = "", None
        try:
            text, _ = await documents.extract_text("cv.pdf", data)
        except documents.ParseError as error:
            code = error.code
        assert isinstance(text, str)
        assert code in {None, "corrupt", "encrypted", "ocr_unavailable"}
    assert time.perf_counter() - started < 30


async def test_a_page_that_unpacks_to_a_huge_size_is_refused() -> None:
    data = pdf([LINE], filler=b" " * 120_000_000)
    assert len(data) < 1_000_000
    assert await failure(data) == "corrupt"


async def test_a_scanned_resume_needs_text_recognition() -> None:
    assert await failure(pdf(["", ""])) == "ocr_unavailable"

import csv
import io
import json
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from openpyxl import load_workbook

SPREADSHEET = (".xlsx", ".csv")
STRUCTURED = (".json",)
ARCHIVE = (".zip",)
DOCUMENT = (
    ".pdf",
    ".docx",
    ".doc",
    ".rtf",
    ".odt",
    ".txt",
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".tif",
    ".tiff",
)
ENCODINGS = ("utf-8-sig", "cp1256", "latin-1")


class SourceError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class Table:
    name: str
    headers: list[str]
    rows: list[list[Any]]


@dataclass(frozen=True, slots=True)
class Document:
    name: str
    content: bytes


def suffix(name: str) -> str:
    return PurePosixPath(name.lower()).suffix


def _clean_headers(raw: list[Any]) -> list[str]:
    headers: list[str] = []
    for i, h in enumerate(raw):
        text = str(h).strip() if h not in (None, "") else f"column_{i + 1}"
        while text in headers:
            text = f"{text}_{i + 1}"
        headers.append(text)
    return headers


def read_xlsx(name: str, content: bytes, max_rows: int) -> Table:
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise SourceError("unreadable_spreadsheet") from exc
    try:
        ws = wb.worksheets[0]
        rows_iter = ws.iter_rows(values_only=True)
        header = next(rows_iter, None)
        if header is None:
            raise SourceError("empty_spreadsheet")
        rows: list[list[Any]] = []
        for row in rows_iter:
            if all(v in (None, "") for v in row):
                continue
            rows.append(list(row))
            if len(rows) > max_rows:
                raise SourceError("too_many_rows")
        return Table(name, _clean_headers(list(header)), rows)
    finally:
        wb.close()


def _decode(content: bytes) -> str:
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        return content.decode("utf-16")
    for encoding in ENCODINGS:
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise SourceError("unknown_encoding")


def read_csv(name: str, content: bytes, max_rows: int) -> Table:
    text = _decode(content)
    try:
        dialect: Any = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    header = next(reader, None)
    if header is None:
        raise SourceError("empty_spreadsheet")
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if len(rows) > max_rows:
        raise SourceError("too_many_rows")
    return Table(name, _clean_headers(list(header)), [list(r) for r in rows])


def read_json(name: str, content: bytes, max_rows: int) -> Table:
    try:
        data = json.loads(_decode(content))
    except (ValueError, SourceError) as exc:
        raise SourceError("unreadable_json") from exc
    items = (
        data.get("candidates") or data.get("items") or data.get("data")
        if isinstance(data, dict)
        else data
    )
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        raise SourceError("unsupported_json_shape")
    if len(items) > max_rows:
        raise SourceError("too_many_rows")
    headers: list[str] = []
    for item in items:
        for key in item:
            if key not in headers:
                headers.append(str(key))
    rows = [[_flatten(item.get(h)) for h in headers] for item in items]
    return Table(name, headers, rows)


def _flatten(value: Any) -> Any:
    if isinstance(value, list):
        return "، ".join(str(v) for v in value if v not in (None, ""))
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return value


def read_table(name: str, content: bytes, max_rows: int) -> Table:
    ext = suffix(name)
    if ext == ".xlsx":
        return read_xlsx(name, content, max_rows)
    if ext == ".csv":
        return read_csv(name, content, max_rows)
    if ext == ".json":
        return read_json(name, content, max_rows)
    raise SourceError("unsupported_table")


def expand_zip(
    name: str, content: bytes, *, max_entries: int, max_total: int, max_entry: int
) -> Iterator[Document]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise SourceError("bad_archive") from exc
    with archive:
        infos = [
            i
            for i in archive.infolist()
            if not i.is_dir() and not PurePosixPath(i.filename).name.startswith((".", "__MACOSX"))
        ]
        if len(infos) > max_entries:
            raise SourceError("too_many_files")
        if sum(i.file_size for i in infos) > max_total:
            raise SourceError("archive_too_large")
        for info in infos:
            entry = PurePosixPath(info.filename)
            if ".." in entry.parts or entry.is_absolute():
                continue
            if info.file_size > max_entry or (
                info.compress_size and info.file_size / info.compress_size > 200
            ):
                yield Document(f"{name}/{info.filename}", b"")
                continue
            if suffix(info.filename) not in DOCUMENT:
                continue
            yield Document(f"{name}/{info.filename}", archive.read(info))

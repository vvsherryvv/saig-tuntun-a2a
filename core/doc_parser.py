"""Provenance-preserving parsers for Excel, CSV, PDF, and Word files."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docx import Document
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from pypdf import PdfReader

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB trust-boundary cap


@dataclass
class TableSheet:
    source_file: str
    sheet_name: str
    header_row: int
    headers: list[str]
    rows: list[dict[str, Any]]  # Each row includes "_row_num" and "_source"


@dataclass
class TextChunk:
    source: str
    text: str


def safe_filename(name: str) -> str:
    base = Path(name or "upload.bin").name
    return base.replace("\x00", "") or "upload.bin"


def ensure_size(data: bytes, limit: int = MAX_UPLOAD_BYTES) -> None:
    if len(data) > limit:
        raise ValueError(f"上传文件超过大小限制 ({limit // (1024 * 1024)} MB)")


def _clean_cell(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _detect_header_index(raw_rows: list[tuple[Any, ...]], max_scan: int = 8) -> int:
    """Pick the first non-empty row with at least 2 non-empty cells as header."""
    for idx, row in enumerate(raw_rows[:max_scan]):
        non_empty = [c for c in row if _clean_cell(c)]
        if len(non_empty) >= 2:
            return idx
    return 0


def parse_tabular_bytes(filename: str, data: bytes) -> list[TableSheet]:
    ensure_size(data)
    name = safe_filename(filename)
    ext = Path(name).suffix.lower()
    if ext == ".csv":
        return _parse_csv(name, data)
    if ext in (".xlsx", ".xlsm"):
        return _parse_xlsx(name, data)
    if ext == ".xls":
        return _parse_xls(name, data)
    raise ValueError(f"不支持的表格格式: {ext}（支持 .xlsx / .xls / .csv）")


def _parse_csv(name: str, data: bytes) -> list[TableSheet]:
    text = None
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError(f"{name} 编码无法识别，请另存为 UTF-8 CSV")
    raw_rows = [tuple(r) for r in csv.reader(io.StringIO(text))]
    if not raw_rows:
        return []
    return [_build_table_sheet(name, "CSV", raw_rows)]


def _parse_xlsx(name: str, data: bytes) -> list[TableSheet]:
    book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    sheets: list[TableSheet] = []
    try:
        for sheet in book.worksheets:
            if sheet.sheet_state != "visible":
                continue
            raw_rows = list(sheet.iter_rows(values_only=True))
            if not raw_rows:
                continue
            ts = _build_table_sheet(name, sheet.title, raw_rows)
            if ts.headers:
                sheets.append(ts)
    finally:
        book.close()
    return sheets


def _parse_xls(name: str, data: bytes) -> list[TableSheet]:
    import xlrd

    book = xlrd.open_workbook(file_contents=data)
    sheets: list[TableSheet] = []
    for sheet in book.sheets():
        raw_rows = [tuple(sheet.row_values(r)) for r in range(sheet.nrows)]
        if not raw_rows:
            continue
        ts = _build_table_sheet(name, sheet.name, raw_rows)
        if ts.headers:
            sheets.append(ts)
    return sheets


def _build_table_sheet(name: str, sheet_title: str, raw_rows: list[tuple[Any, ...]]) -> TableSheet:
    header_idx = _detect_header_index(raw_rows)
    raw_header = raw_rows[header_idx]
    headers: list[str] = []
    seen: dict[str, int] = {}
    for col_i, cell in enumerate(raw_header):
        label = _clean_cell(cell) or f"列{col_i + 1}"
        if label in seen:
            seen[label] += 1
            label = f"{label}_{seen[label]}"
        else:
            seen[label] = 1
        headers.append(label)

    end_col = get_column_letter(max(1, len(headers)))
    records: list[dict[str, Any]] = []
    for offset, row in enumerate(raw_rows[header_idx + 1 :], start=header_idx + 2):
        if all(c is None or _clean_cell(c) == "" for c in row):
            continue
        rec: dict[str, Any] = {
            "_row_num": offset,
            "_source": f"{name} / {sheet_title}!A{offset}:{end_col}{offset}",
        }
        for idx, h in enumerate(headers):
            rec[h] = row[idx] if idx < len(row) else None
        records.append(rec)

    return TableSheet(
        source_file=name,
        sheet_name=sheet_title,
        header_row=header_idx + 1,
        headers=headers,
        rows=records,
    )


def parse_document_bytes(filename: str, data: bytes) -> list[TextChunk]:
    """Extract text chunks with page/paragraph provenance from PDF, DOCX, TXT, or tabular files."""
    ensure_size(data)
    name = safe_filename(filename)
    ext = Path(name).suffix.lower()
    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(data))
        chunks: list[TextChunk] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                chunks.append(TextChunk(source=f"{name} / 第{idx}页", text=text))
        return chunks
    if ext == ".docx":
        doc = Document(io.BytesIO(data))
        chunks = []
        for idx, para in enumerate(doc.paragraphs, start=1):
            text = para.text.strip()
            if text:
                chunks.append(TextChunk(source=f"{name} / 第{idx}段", text=text))
        for t_idx, table in enumerate(doc.tables, start=1):
            lines = [" | ".join(c.text.strip() for c in row.cells) for row in table.rows]
            body = "\n".join(line for line in lines if line.strip(" |"))
            if body:
                chunks.append(TextChunk(source=f"{name} / 表{t_idx}", text=body))
        return chunks
    if ext in (".txt", ".md"):
        text = data.decode("utf-8-sig", errors="replace").strip()
        return [TextChunk(source=f"{name} / 全文", text=text)] if text else []
    if ext in (".xlsx", ".xlsm", ".xls", ".csv"):
        sheets = parse_tabular_bytes(name, data)
        chunks = []
        for s in sheets:
            for row in s.rows:
                summary = "，".join(f"{h}: {row.get(h, '')}" for h in s.headers if _clean_cell(row.get(h)))
                if summary:
                    chunks.append(TextChunk(source=row["_source"], text=summary))
        return chunks
    raise ValueError(f"不支持的文档格式: {ext}")

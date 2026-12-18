"""Client-ready report exporters: HTML, formula-safe CSV/Excel, Word (.docx), and PPTX."""
from __future__ import annotations

import csv
import io
from decimal import Decimal
from html import escape
from typing import Any, Sequence

from docx import Document
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from pptx import Presentation
from pptx.util import Inches, Pt


def safe_spreadsheet_cell(value: Any) -> Any:
    """Neutralize CSV/Excel formula injection for untrusted text."""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def format_cell_text(value: Any) -> str:
    if isinstance(value, Decimal):
        return f"{value:,.2f}"
    return "" if value is None else str(value)


def render_html_report(
    title: str,
    summary_line: str,
    sections: Sequence[tuple[str, Sequence[str], Sequence[Sequence[Any]]]],
    note: str = "",
) -> str:
    def render_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
        if not rows:
            return '<p class="empty">暂无记录。</p>'
        th = "".join(f"<th>{escape(str(h))}</th>" for h in headers)
        tr_list = []
        for row in rows:
            tds = []
            for val in row:
                if isinstance(val, Decimal):
                    tds.append(f'<td class="num">{val:,.2f}</td>')
                else:
                    tds.append(f"<td>{escape(format_cell_text(val))}</td>")
            tr_list.append(f"<tr>{''.join(tds)}</tr>")
        return f'<div class="scroll"><table><thead><tr>{th}</tr></thead><tbody>{"".join(tr_list)}</tbody></table></div>'

    body_parts = [f"<h1>{escape(title)}</h1>", f'<p class="summary">{escape(summary_line)}</p>']
    for sec_title, headers, rows in sections:
        body_parts.append(f"<h2>{escape(sec_title)}</h2>")
        body_parts.append(render_table(headers, rows))
    if note:
        body_parts.append(f'<p class="note">{escape(note)}</p>')

    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(title)}</title>"
        "<style>"
        "body{font:15px/1.6 system-ui,-apple-system,sans-serif;color:#132138;background:#f4f6f9;margin:0}"
        "main{max-width:1280px;margin:32px auto;padding:0 20px 48px}"
        "h1{margin:0 0 8px} h2{font-size:18px;margin:28px 0 10px}"
        ".summary{font-size:18px;font-weight:600;color:#1d3557}"
        ".scroll{overflow:auto;background:#fff;border-radius:8px;box-shadow:0 1px 4px rgba(0,0,0,.06)}"
        "table{border-collapse:collapse;width:100%} th,td{padding:9px 11px;text-align:left;border-bottom:1px solid #e2e8f0}"
        "th{background:#1e3a5f;color:#fff;white-space:nowrap} .num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}"
        ".note,.empty{color:#4a5d75;font-size:14px}"
        "</style></head><body><main>"
        + "".join(body_parts)
        + "</main></body></html>"
    )


def export_csv_bytes(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([safe_spreadsheet_cell(str(h)) for h in headers])
    for row in rows:
        writer.writerow([safe_spreadsheet_cell(format_cell_text(v) if isinstance(v, Decimal) else v) for v in row])
    return buf.getvalue().encode("utf-8-sig")


def export_xlsx_bytes(sheets: Sequence[tuple[str, Sequence[str], Sequence[Sequence[Any]]]]) -> bytes:
    wb = Workbook()
    header_fill = PatternFill("solid", fgColor="1E3A5F")
    header_font = Font(color="FFFFFF", bold=True)
    for idx, (sheet_name, headers, rows) in enumerate(sheets):
        ws = wb.active if idx == 0 else wb.create_sheet()
        ws.title = sheet_name[:31] or f"Sheet{idx + 1}"
        ws.append([safe_spreadsheet_cell(str(h)) for h in headers])
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
        for row in rows:
            out_row = [float(v) if isinstance(v, Decimal) else safe_spreadsheet_cell(v) for v in row]
            ws.append(out_row)
        ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def export_docx_bytes(
    title: str,
    summary_line: str,
    sections: Sequence[tuple[str, Sequence[str], Sequence[Sequence[Any]]]],
    note: str = "",
) -> bytes:
    doc = Document()
    doc.add_heading(title, level=1)
    doc.add_paragraph(summary_line)
    for sec_title, headers, rows in sections:
        doc.add_heading(sec_title, level=2)
        if not rows:
            doc.add_paragraph("暂无记录。")
            continue
        table = doc.add_table(rows=1 + len(rows), cols=len(headers))
        table.style = "Table Grid"
        for c_idx, h in enumerate(headers):
            table.cell(0, c_idx).text = str(h)
        for r_idx, row in enumerate(rows, start=1):
            for c_idx, val in enumerate(row):
                table.cell(r_idx, c_idx).text = format_cell_text(val)
    if note:
        doc.add_paragraph(note)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_pptx_bytes(title: str, summary_lines: Sequence[str], highlights: Sequence[str]) -> bytes:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    slide1 = prs.slides.add_slide(prs.slide_layouts[0])
    slide1.shapes.title.text = title
    slide1.placeholders[1].text = "\n".join(summary_lines[:5])

    slide2 = prs.slides.add_slide(prs.slide_layouts[1])
    slide2.shapes.title.text = "关键结论与复核要点"
    tf = slide2.placeholders[1].text_frame
    tf.clear()
    for idx, item in enumerate(highlights[:10] or ["暂无重点条目"]):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.text = item
        p.font.size = Pt(18)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()

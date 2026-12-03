"""Export transcripts as PDF, plain text, Markdown or JSON."""

from __future__ import annotations

import html
import json
from datetime import datetime
from itertools import groupby
from pathlib import Path

from . import config
from .storage import Entry

FORMATS = {
    "pdf": ("PDF", "PDF document (*.pdf)"),
    "txt": ("Text", "Text file (*.txt)"),
    "md": ("Markdown", "Markdown (*.md)"),
    "json": ("JSON", "JSON (*.json)"),
}


def _day_label(d: datetime) -> str:
    return f"{d:%A}, {d.day} {d:%B %Y}"


def _by_day(entries: list[Entry]):
    ordered = sorted(entries, key=lambda e: (e.created_at, e.id))
    return [(day, list(items)) for day, items in groupby(ordered, key=lambda e: e.created_at.date())]


def default_filename(fmt: str) -> str:
    return f"superflow-transcripts-{datetime.now():%Y%m%d-%H%M}.{fmt}"


def to_text(entries: list[Entry]) -> str:
    lines = ["SuperFlow transcripts", f"Exported {datetime.now():%Y-%m-%d %H:%M}", ""]
    for day, items in _by_day(entries):
        lines.append(_day_label(datetime.combine(day, datetime.min.time())))
        for e in items:
            lines.append(f"{e.created_at:%H:%M}  {e.text}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def to_markdown(entries: list[Entry]) -> str:
    lines = ["# SuperFlow transcripts", "", f"Exported {datetime.now():%Y-%m-%d %H:%M}", ""]
    for day, items in _by_day(entries):
        lines += [f"## {_day_label(datetime.combine(day, datetime.min.time()))}", ""]
        for e in items:
            lines.append(f"- **{e.created_at:%H:%M}** {e.text}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def to_json(entries: list[Entry]) -> str:
    payload = {
        "app": "SuperFlow",
        "version": config.APP_VERSION,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "entries": [e.as_dict() for e in sorted(entries, key=lambda e: (e.created_at, e.id))],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def _pdf_html(entries: list[Entry]) -> str:
    first = min(e.created_at for e in entries)
    last = max(e.created_at for e in entries)
    span = _day_label(first) if first.date() == last.date() else f"{_day_label(first)} to {_day_label(last)}"
    words = sum(e.words for e in entries)
    logo = config.asset("brand/fox-128.png").as_uri()
    parts = [
        "<html><body style=\"font-family:'Instrument Sans'; color:#000;\">",
        "<table width='100%' cellspacing='0' cellpadding='0'><tr>",
        f"<td width='54' valign='middle'><img src='{logo}' width='44' height='44'></td>",
        "<td valign='middle'><span style=\"font-family:'Pixelify Sans'; font-size:22pt;\">SuperFlow</span><br>",
        f"<span style='color:#5C5C5C; font-size:9.5pt;'>{html.escape(span)}. "
        f"{len(entries)} transcripts, {words:,} words.</span></td></tr></table>",
        "<hr style='border:0; height:1px; background:#000;'>",
    ]
    for day, items in _by_day(entries):
        parts.append(
            f"<p style='font-size:11pt; font-weight:600; margin-top:18px; margin-bottom:6px;'>"
            f"{html.escape(_day_label(datetime.combine(day, datetime.min.time())))}</p>"
        )
        parts.append("<table width='100%' cellspacing='0' cellpadding='6' style='border-collapse:collapse;'>")
        for e in items:
            parts.append(
                "<tr>"
                f"<td width='60' valign='top' style='color:#5C5C5C; font-size:9.5pt; border-top:1px solid #E3E3E3;'>"
                f"{e.created_at:%H:%M}</td>"
                f"<td valign='top' style='font-size:10.5pt; border-top:1px solid #E3E3E3;'>{html.escape(e.text)}</td>"
                "</tr>"
            )
        parts.append("</table>")
    parts.append("</body></html>")
    return "".join(parts)


def to_pdf(entries: list[Entry], path: Path) -> None:
    from PySide6.QtCore import QMarginsF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

    writer = QPdfWriter(str(path))
    writer.setTitle("SuperFlow transcripts")
    writer.setCreator(f"SuperFlow {config.APP_VERSION}")
    writer.setResolution(96)
    writer.setPageLayout(
        QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                    QMarginsF(18, 18, 18, 18), QPageLayout.Unit.Millimeter)
    )
    doc = QTextDocument()
    doc.setDocumentMargin(0)
    doc.setHtml(_pdf_html(entries))
    rect = writer.pageLayout().paintRectPixels(writer.resolution())
    doc.setPageSize(QSizeF(rect.width(), rect.height()))
    doc.print_(writer)


def export(entries: list[Entry], path: Path, fmt: str) -> Path:
    if not entries:
        raise ValueError("There are no transcripts to export.")
    path = Path(path)
    if fmt == "pdf":
        to_pdf(entries, path)
    elif fmt == "txt":
        path.write_text(to_text(entries), encoding="utf-8")
    elif fmt == "md":
        path.write_text(to_markdown(entries), encoding="utf-8")
    elif fmt == "json":
        path.write_text(to_json(entries), encoding="utf-8")
    else:
        raise ValueError(f"Unknown format: {fmt}")
    return path

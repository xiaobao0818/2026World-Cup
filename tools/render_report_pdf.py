#!/usr/bin/env python3
"""Render a Markdown match report to a watermarked PDF."""

from __future__ import annotations

import argparse
import re
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont


FONT_NAME = "STSong-Light"
WATERMARK_TEXT = "张小宝世界杯预测"
SIGNATURE_TEXT = "署名：张小宝"


def register_fonts() -> None:
    pdfmetrics.registerFont(UnicodeCIDFont(FONT_NAME))


def clean_inline(text: str) -> str:
    text = text.strip()
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return escape(text)


def build_styles():
    base = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle(
            "title",
            parent=base["Title"],
            fontName=FONT_NAME,
            fontSize=20,
            leading=26,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#111827"),
            spaceAfter=8,
            wordWrap="CJK",
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base["Heading2"],
            fontName=FONT_NAME,
            fontSize=14,
            leading=19,
            textColor=colors.HexColor("#111827"),
            spaceBefore=8,
            spaceAfter=5,
            wordWrap="CJK",
        ),
        "h3": ParagraphStyle(
            "h3",
            parent=base["Heading3"],
            fontName=FONT_NAME,
            fontSize=12,
            leading=16,
            textColor=colors.HexColor("#1f2937"),
            spaceBefore=6,
            spaceAfter=4,
            wordWrap="CJK",
        ),
        "body": ParagraphStyle(
            "body",
            parent=base["BodyText"],
            fontName=FONT_NAME,
            fontSize=10,
            leading=15,
            alignment=TA_LEFT,
            textColor=colors.HexColor("#111827"),
            spaceAfter=5,
            wordWrap="CJK",
        ),
        "small": ParagraphStyle(
            "small",
            parent=base["BodyText"],
            fontName=FONT_NAME,
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#111827"),
            wordWrap="CJK",
        ),
        "footer": ParagraphStyle(
            "footer",
            parent=base["BodyText"],
            fontName=FONT_NAME,
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#6b7280"),
            alignment=TA_CENTER,
            wordWrap="CJK",
        ),
    }
    return styles


def is_table_separator(line: str) -> bool:
    parts = [p.strip() for p in line.strip().strip("|").split("|")]
    return bool(parts) and all(re.fullmatch(r":?-{3,}:?", p or "") for p in parts)


def parse_table(lines: list[str], start: int) -> tuple[list[list[str]], int]:
    raw_rows: list[str] = []
    i = start
    while i < len(lines) and lines[i].strip().startswith("|") and "|" in lines[i].strip()[1:]:
        raw_rows.append(lines[i])
        i += 1
    rows: list[list[str]] = []
    for idx, line in enumerate(raw_rows):
        if idx == 1 and is_table_separator(line):
            continue
        rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return rows, i


def make_table(rows: list[list[str]], styles, doc_width: float) -> Table:
    col_count = max(len(r) for r in rows)
    normalized = [r + [""] * (col_count - len(r)) for r in rows]
    cell_style = styles["small"]
    data = [[Paragraph(clean_inline(cell), cell_style) for cell in row] for row in normalized]
    col_widths = [doc_width / col_count] * col_count
    table = Table(data, colWidths=col_widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), FONT_NAME),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f4f6")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#111827")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d1d5db")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def markdown_to_story(markdown: str, styles, doc_width: float):
    story = []
    lines = markdown.splitlines()
    for idx, line in enumerate(lines):
        if line.strip() == "## 来源":
            lines = lines[:idx]
            break
    i = 0
    in_code = False
    while i < len(lines):
        raw = lines[i]
        line = raw.rstrip()
        stripped = line.strip()

        if stripped.startswith("```"):
            in_code = not in_code
            i += 1
            continue
        if in_code:
            if stripped:
                story.append(Paragraph(clean_inline(stripped), styles["small"]))
            i += 1
            continue
        if not stripped:
            story.append(Spacer(1, 2.5))
            i += 1
            continue
        if stripped.startswith("|") and "|" in stripped[1:]:
            rows, i = parse_table(lines, i)
            if rows:
                story.append(make_table(rows, styles, doc_width))
                story.append(Spacer(1, 5))
            continue
        if stripped.startswith("# "):
            story.append(Paragraph(clean_inline(stripped[2:]), styles["title"]))
        elif stripped.startswith("## "):
            story.append(Paragraph(clean_inline(stripped[3:]), styles["h2"]))
        elif stripped.startswith("### "):
            story.append(Paragraph(clean_inline(stripped[4:]), styles["h3"]))
        elif stripped.startswith("- "):
            story.append(Paragraph("• " + clean_inline(stripped[2:]), styles["body"]))
        elif re.match(r"^\d+\.\s+", stripped):
            story.append(Paragraph(clean_inline(stripped), styles["body"]))
        else:
            story.append(Paragraph(clean_inline(stripped), styles["body"]))
        i += 1
    return story


def draw_watermark(canvas, doc, generated_at: str) -> None:
    canvas.saveState()
    page_width, page_height = A4
    try:
        canvas.setFillAlpha(0.10)
    except AttributeError:
        pass
    canvas.setFillColor(colors.HexColor("#6b7280"))
    canvas.translate(page_width / 2, page_height - 24 * mm)
    canvas.rotate(16)
    canvas.setFont(FONT_NAME, 34)
    canvas.drawCentredString(0, 0, WATERMARK_TEXT)
    canvas.restoreState()

    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#e5e7eb"))
    canvas.line(18 * mm, 16 * mm, page_width - 18 * mm, 16 * mm)
    canvas.setFillColor(colors.HexColor("#6b7280"))
    canvas.setFont(FONT_NAME, 8)
    footer = f"{SIGNATURE_TEXT} | 生成时间：{generated_at} | 第 {doc.page} 页"
    canvas.drawCentredString(page_width / 2, 10 * mm, footer)
    canvas.restoreState()


def render_pdf(input_path: Path, output_path: Path) -> None:
    register_fonts()
    styles = build_styles()
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=44 * mm,
        bottomMargin=22 * mm,
        title=input_path.stem,
        author="张小宝",
        subject="世界杯AI预测报告",
    )
    markdown = input_path.read_text(encoding="utf-8")
    story = markdown_to_story(markdown, styles, doc.width)
    on_page = lambda canvas, doc: draw_watermark(canvas, doc, generated_at)
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render a Markdown report to a watermarked PDF.")
    parser.add_argument("input", type=Path, help="Markdown report path")
    parser.add_argument("--output", "-o", type=Path, help="PDF output path; defaults to same stem in reports/")
    args = parser.parse_args()

    input_path = args.input
    if not input_path.exists():
        raise SystemExit(f"Input report not found: {input_path}")
    output_path = args.output or input_path.with_suffix(".pdf")
    render_pdf(input_path, output_path)
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

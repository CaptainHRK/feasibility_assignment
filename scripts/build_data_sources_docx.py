"""
Converts DATA_SOURCES_REFERENCE.md into a cleanly formatted, landscape
Microsoft Word document (DATA_SOURCES_REFERENCE.docx) suitable for
review and deliverable submission.
"""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

BASE_DIR = Path(__file__).resolve().parent.parent
MD_PATH = BASE_DIR / "DATA_SOURCES_REFERENCE.md"
DOCX_PATH = BASE_DIR / "DATA_SOURCES_REFERENCE.docx"

NAVY_HEX = "1E3A8A"
ALT_ROW_HEX = "F8FAFC"
BORDER_HEX = "CBD5E1"
CALLOUT_BG_HEX = "EFF6FF"


def _set_cell_shading(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cell_margins(cell, top=80, bottom=80, left=105, right=105) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _set_table_borders(table) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{BORDER_HEX}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{BORDER_HEX}"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{BORDER_HEX}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{BORDER_HEX}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{BORDER_HEX}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{BORDER_HEX}"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def _prevent_row_split(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def _repeat_header_row(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def _add_formatted_runs(
    paragraph, text: str, base_size: float = 9.5, base_color=None, force_bold: bool = False
) -> None:
    """Renders inline **bold**, *italic*, and `code` spans cleanly."""
    tokens = re.split(r"(\*\*.*?\*\*|`[^`]+`|\*[^*]+\*)", text)
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**"):
            r = paragraph.add_run(tok[2:-2])
            r.bold = True
            r.font.name = "Calibri"
            r.font.size = Pt(base_size)
            if base_color:
                r.font.color.rgb = base_color
        elif tok.startswith("`") and tok.endswith("`"):
            r = paragraph.add_run(tok[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt(max(8.0, base_size - 0.8))
            r.bold = force_bold
            r.font.color.rgb = base_color or RGBColor(0x1E, 0x3A, 0x8A)
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            r = paragraph.add_run(tok[1:-1])
            r.italic = True
            r.bold = force_bold
            r.font.name = "Calibri"
            r.font.size = Pt(base_size)
            if base_color:
                r.font.color.rgb = base_color
        else:
            r = paragraph.add_run(tok)
            r.bold = force_bold
            r.font.name = "Calibri"
            r.font.size = Pt(base_size)
            if base_color:
                r.font.color.rgb = base_color


def _add_page_number_footer(section) -> None:
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r1 = p.add_run("PropFeas AI — Deliverable 1: Data Sources, Schemas & Field-Level Logic   |   Page ")
    r1.font.name = "Calibri"
    r1.font.size = Pt(8.5)
    r1.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    fldSimple = OxmlElement("w:fldSimple")
    fldSimple.set(qn("w:instr"), "PAGE")
    p._p.append(fldSimple)


def _split_md_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _add_styled_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    num_cols = len(headers)
    table = doc.add_table(rows=1 + len(rows), cols=num_cols)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    _set_table_borders(table)

    # Column widths tailored for Landscape 9.9" printable width
    if num_cols == 5:
        widths = [Inches(1.85), Inches(1.40), Inches(1.25), Inches(2.20), Inches(3.20)]
    elif num_cols == 4:
        widths = [Inches(2.45), Inches(1.25), Inches(1.45), Inches(4.75)]
    elif num_cols == 3:
        widths = [Inches(3.20), Inches(2.10), Inches(4.60)]
    else:
        w_each = Inches(9.90 / max(num_cols, 1))
        widths = [w_each] * num_cols

    hdr_row = table.rows[0]
    _repeat_header_row(hdr_row)
    _prevent_row_split(hdr_row)
    for idx, h_text in enumerate(headers):
        cell = hdr_row.cells[idx]
        cell.width = widths[idx]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _set_cell_shading(cell, NAVY_HEX)
        _set_cell_margins(cell, top=95, bottom=95, left=105, right=105)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        _add_formatted_runs(p, h_text, base_size=9.5, base_color=RGBColor(0xFF, 0xFF, 0xFF), force_bold=True)

    for r_idx, row_vals in enumerate(rows):
        row = table.rows[r_idx + 1]
        _prevent_row_split(row)
        bg = ALT_ROW_HEX if r_idx % 2 == 1 else "FFFFFF"
        for c_idx in range(num_cols):
            val = row_vals[c_idx] if c_idx < len(row_vals) else ""
            cell = row.cells[c_idx]
            cell.width = widths[c_idx]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            _set_cell_shading(cell, bg)
            _set_cell_margins(cell, top=70, bottom=70, left=105, right=105)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            _add_formatted_runs(p, val, base_size=8.8, base_color=RGBColor(0x0F, 0x17, 0x2A))

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)


def build_docx() -> None:
    lines = MD_PATH.read_text(encoding="utf-8").splitlines()

    doc = Document()
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width = Inches(11.0)
    section.page_height = Inches(8.5)
    section.left_margin = Inches(0.55)
    section.right_margin = Inches(0.55)
    section.top_margin = Inches(0.55)
    section.bottom_margin = Inches(0.55)

    _add_page_number_footer(section)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10)
    normal_style.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        stripped = line.strip()

        if not stripped or stripped == "---":
            i += 1
            continue

        if stripped.startswith("# "):
            title_p = doc.add_paragraph()
            title_p.paragraph_format.space_before = Pt(0)
            title_p.paragraph_format.space_after = Pt(4)
            r = title_p.add_run(stripped[2:].strip())
            r.bold = True
            r.font.name = "Calibri"
            r.font.size = Pt(19)
            r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
            i += 1
            continue

        if stripped.startswith("> "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(8)
            pPr = p._p.get_or_add_pPr()
            pPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{CALLOUT_BG_HEX}"/>'))
            _add_formatted_runs(p, stripped[2:].strip(), base_size=9.5, base_color=RGBColor(0x1E, 0x3A, 0x8A))
            i += 1
            continue

        if stripped.startswith("## "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(12)
            p.paragraph_format.space_after = Pt(4)
            p.paragraph_format.keep_with_next = True
            r = p.add_run(stripped[3:].strip())
            r.bold = True
            r.font.name = "Calibri"
            r.font.size = Pt(13.5)
            r.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
            i += 1
            continue

        if stripped.startswith("### "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(7)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.keep_with_next = True
            r = p.add_run(stripped[4:].strip())
            r.bold = True
            r.font.name = "Calibri"
            r.font.size = Pt(11.0)
            r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
            i += 1
            continue

        if stripped.startswith("|") and i + 1 < len(lines) and lines[i + 1].strip().startswith("|") and "---" in lines[i + 1]:
            headers = _split_md_row(stripped)
            i += 2
            data_rows: list[list[str]] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                data_rows.append(_split_md_row(lines[i]))
                i += 1
            _add_styled_table(doc, headers, data_rows)
            continue

        if re.match(r"^\d+\.\s+", stripped):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.22)
            p.paragraph_format.space_before = Pt(1.5)
            p.paragraph_format.space_after = Pt(2.5)
            _add_formatted_runs(p, stripped, base_size=9.5, base_color=RGBColor(0x1E, 0x29, 0x3B))
            i += 1
            continue

        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(4)
        _add_formatted_runs(p, stripped, base_size=9.5, base_color=RGBColor(0x33, 0x41, 0x55))
        i += 1

    doc.save(str(DOCX_PATH))
    print(f"Generated {DOCX_PATH} ({DOCX_PATH.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build_docx()


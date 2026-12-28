"""Helpers for building decks and workbooks from the team's templates in brand/.

Needs the office extra: pip install -e "tools/storylens[office]". Typical use from a build script:

    from storylens import office
    prs = office.open_deck()                                  # brand/deck.* with the team's layouts
    s = office.add_slide(prs, "Key Numbers", "Retention is driving growth")
    office.key_numbers(s, [("31.2%", "Win rate, Nov 2026"), ("112%", "NRR, Q3 2026")], "What it means")
    office.source(s, "Source: Report tab of pipeline-review.xlsx, data as of 2026-12-01")
    prs.save("dev/20261201 Pipeline review/Pipeline review 20261201.pptx")
"""
from __future__ import annotations

import io
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Iterable, Sequence

import yaml

from storylens.config import find_repo_root

POTX = b"application/vnd.openxmlformats-officedocument.presentationml.template.main+xml"
PPTX = b"application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"


# ── Theme and files ─────────────────────────────────────────────────────────────────────────────────
_active_root: Path | None = None


def _root(root: str | Path | None) -> Path:
    """The team repo: the one given, else the one used last (open_deck/open_workbook), else found from here."""
    global _active_root
    found = Path(root) if root else (_active_root or find_repo_root())
    if found is None:
        raise FileNotFoundError("No StoryLens repo found (no storylens.yaml here or above).")
    _active_root = found
    return found


def theme(root: str | Path | None = None) -> dict[str, Any]:
    """brand/theme.yaml (colours, fonts, template file names). Empty outside a repo: helpers use neutral colours."""
    try:
        path = _root(root) / "brand" / "theme.yaml"
    except FileNotFoundError:
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return data or {}


def template_path(kind: str, root: str | Path | None = None) -> Path:
    base = _root(root)
    name = theme(base).get(kind) or {"deck": "deck.potx", "workbook": "workbook.xlsx"}[kind]
    path = base / "brand" / name
    if not path.is_file():
        raise FileNotFoundError(f"{path} not found. Run `storylens scaffold` or `storylens brand status`.")
    return path


def _rgb(hex_color: str):
    from pptx.dml.color import RGBColor
    return RGBColor.from_string(hex_color.lstrip("#").upper())


# ── Decks ───────────────────────────────────────────────────────────────────────────────────────────
def open_deck(path: str | Path | None = None, keep_slides: bool = False, root: str | Path | None = None):
    """Open the team's deck template (.potx or .pptx). Example slides in a company template are removed."""
    from pptx import Presentation

    path = Path(path) if path else template_path("deck", root)
    data = path.read_bytes()
    if path.suffix.lower() == ".potx":
        src = zipfile.ZipFile(io.BytesIO(data))
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as out:
            for info in src.infolist():
                payload = src.read(info.filename)
                if info.filename == "[Content_Types].xml":
                    payload = payload.replace(POTX, PPTX)
                out.writestr(info, payload)
        data = buffer.getvalue()
    prs = Presentation(io.BytesIO(data))
    if not keep_slides:
        id_list = prs.slides._sldIdLst
        for sld_id in list(id_list):
            prs.part.drop_rel(sld_id.rId)
            id_list.remove(sld_id)
    return prs


def layout_names(prs) -> list[str]:
    return [layout.name for layout in prs.slide_layouts]


def layout(prs, name: str, root: str | Path | None = None):
    """A slide layout by StoryLens name. `layouts:` in brand/theme.yaml maps StoryLens names to the names in a
    company template (for example `Key Numbers: Title Only`)."""
    mapped = (theme(root).get("layouts") or {}).get(name)
    for wanted in [n for n in (mapped, name) if n]:
        for item in prs.slide_layouts:
            if item.name.lower() == str(wanted).lower():
                return item
    raise KeyError(f"No layout named {name!r}" + (f" (mapped to {mapped!r})" if mapped else "")
                   + f". Available: {', '.join(layout_names(prs))}. Map it in brand/theme.yaml under `layouts:` "
                   "(`storylens brand layouts` suggests a mapping).")


def add_slide(prs, layout_name: str, title: str | None = None):
    slide = prs.slides.add_slide(layout(prs, layout_name))
    if title is not None and slide.shapes.title is not None:
        slide.shapes.title.text = title
    return slide


def placeholder(slide, idx: int):
    for ph in slide.placeholders:
        if ph.placeholder_format.idx == idx:
            return ph
    return None


def body(slide):
    """The main content placeholder (the first one that isn't title, footer, date or slide number)."""
    for ph in slide.placeholders:
        if ph.placeholder_format.idx not in (0, 10, 11, 12):
            return ph
    return None


def bullets(target, items: Sequence[str | tuple[str, int]]) -> None:
    """Fill a placeholder with bullet points. An item can be (text, level) for sub-points."""
    frame = target.text_frame
    frame.clear()
    for i, item in enumerate(items):
        text, level = (item, 0) if isinstance(item, str) else item
        para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        para.text = text
        para.level = level


def key_numbers(slide, items: Sequence[tuple[str, str]], takeaway: str | None = None) -> None:
    """Fill the Key Numbers layout: up to three (number, label) pairs and a takeaway line.

    On a company layout without the Key Numbers placeholders, the numbers are drawn as text boxes in the
    body area instead.
    """
    if placeholder(slide, 14) is None:
        _key_numbers_boxes(slide, items[:3], takeaway)
        return
    for i in range(3):
        number, label = placeholder(slide, 14 + i), placeholder(slide, 18 + i)
        value = items[i] if i < len(items) else ("", "")
        for ph, text in ((number, value[0]), (label, value[1])):
            if ph is not None:
                if text:
                    ph.text = text
                else:
                    ph._element.getparent().remove(ph._element)
    takeaway_ph = placeholder(slide, 17)
    if takeaway_ph is not None:
        if takeaway:
            takeaway_ph.text = takeaway
        else:
            takeaway_ph._element.getparent().remove(takeaway_ph._element)


def _key_numbers_boxes(slide, items: Sequence[tuple[str, str]], takeaway: str | None) -> None:
    from pptx.util import Emu, Inches, Pt

    colors = theme().get("colors", {})
    width = slide.part.package.presentation_part.presentation.slide_width
    left, top, gap = Inches(0.6), Inches(1.6), Inches(0.3)
    usable = width - 2 * left
    box_w = Emu(int((usable - gap * (max(len(items), 1) - 1)) / max(len(items), 1)))
    for i, (number, label) in enumerate(items):
        x = left + i * (box_w + gap)
        for text, y, size, bold, color in ((number, top, 40, True, colors.get("primary", "#1F2A44")),
                                           (label, top + Inches(0.95), 14, False, colors.get("text", "#333F48"))):
            frame = slide.shapes.add_textbox(x, y, box_w, Inches(0.9)).text_frame
            frame.word_wrap = True
            run = frame.paragraphs[0].add_run()
            run.text, run.font.size, run.font.bold = text, Pt(size), bold
            run.font.color.rgb = _rgb(color)
    if takeaway:
        frame = slide.shapes.add_textbox(left, top + Inches(2.2), usable, Inches(0.8)).text_frame
        frame.word_wrap = True
        run = frame.paragraphs[0].add_run()
        run.text, run.font.size = takeaway, Pt(18)
        run.font.color.rgb = _rgb(colors.get("text", "#333F48"))
    # Remove the layout's own empty content placeholder so it doesn't show "Click to add text".
    holder = body(slide)
    if holder is not None and (not holder.has_text_frame or not holder.text_frame.text):
        holder._element.getparent().remove(holder._element)


def source(slide, text: str) -> None:
    """Source / data-as-of line at the bottom of a slide (uses the footer area)."""
    from pptx.util import Inches, Pt

    footer = placeholder(slide, 11)
    if footer is not None:
        footer.text = text
        return
    box = slide.shapes.add_textbox(Inches(0.6), Inches(6.95), Inches(9.6), Inches(0.3))
    run = box.text_frame.paragraphs[0].add_run()
    run.text = text
    run.font.size = Pt(9)
    run.font.color.rgb = _rgb(theme().get("colors", {}).get("muted", "#9CA3AF"))


def _border(cell, side: str, color: str | None, width_pt: float = 0.75) -> None:
    from lxml import etree
    from pptx.oxml.ns import qn

    tc_pr = cell._tc.get_or_add_tcPr()
    tag = {"left": "a:lnL", "right": "a:lnR", "top": "a:lnT", "bottom": "a:lnB"}[side]
    for old in tc_pr.findall(qn(tag)):
        tc_pr.remove(old)
    ln = etree.SubElement(tc_pr, qn(tag), w=str(int(width_pt * 12700)))
    if color:
        fill = etree.SubElement(ln, qn("a:solidFill"))
        etree.SubElement(fill, qn("a:srgbClr"), val=color.lstrip("#").upper())
    else:
        etree.SubElement(ln, qn("a:noFill"))


def table(slide, header: Sequence[str], rows: Sequence[Sequence[Any]], align: Sequence[str] | None = None,
          font_pt: float = 12, total: bool = False, area=None):
    """A clean 'hairline' table: bold header with a strong rule, thin rules between rows, no fills.

    align: per column 'l', 'c' or 'r' (numbers right-aligned by default). total=True makes the last row a bold
    total with a strong rule above it. Uses the Table layout's placeholder when present, otherwise `area` =
    (left, top, width, height) in EMU, otherwise the body area.
    """
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches, Pt

    colors = theme().get("colors", {})
    strong, faint, ink = (colors.get("primary", "#1F2A44"), colors.get("grid", "#E5E7EB"),
                          colors.get("text", "#333F48"))
    n_rows, n_cols = len(rows) + 1, len(header)
    holder = placeholder(slide, 13)
    if holder is not None and holder.placeholder_format.type is not None and "TABLE" in str(
            holder.placeholder_format.type):
        shape = holder.insert_table(n_rows, n_cols)
    else:
        left, top, width, height = area or (Inches(0.6), Inches(1.45), Inches(12.133), Inches(0.4) * n_rows)
        shape = slide.shapes.add_table(n_rows, n_cols, left, top, width, height)
    tbl = shape.table
    tbl.first_row = True
    tbl.horz_banding = False
    tbl_pr = tbl._tbl.tblPr
    style_id = tbl_pr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}tableStyleId")
    if style_id is not None:
        style_id.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"  # built-in "No Style, No Grid"
    if align is None:
        align = ["r" if all(isinstance(r[c], (int, float)) for r in rows if c < len(r)) else "l"
                 for c in range(n_cols)]
    mapping = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}
    last = n_rows - 1
    for r in range(n_rows):
        for c in range(n_cols):
            cell = tbl.cell(r, c)
            value = header[c] if r == 0 else rows[r - 1][c]
            cell.text = "" if value is None else str(value)
            # Borders first: PowerPoint ignores border elements placed after the cell fill.
            _border(cell, "left", None)
            _border(cell, "right", None)
            _border(cell, "top", strong if (total and r == last) else None, 1.25)
            _border(cell, "bottom", strong if r in (0, last) and (r == 0 or total) else faint,
                    1.25 if r == 0 or (total and r == last) else 0.75)
            cell.fill.background()
            para = cell.text_frame.paragraphs[0]
            para.alignment = mapping[align[c]]
            for run in para.runs:
                run.font.size = Pt(font_pt)
                run.font.bold = r == 0 or (total and r == last)
                run.font.color.rgb = _rgb(strong if r == 0 else ink)
    return shape


def chart(slide, kind: str, categories: Sequence[Any], series: dict[str, Iterable[float]],
          number_format: str = "#,##0", data_labels: bool = False, zero_based: bool = True,
          highlight: Sequence[int] = (), title: str | None = None, area=None):
    """A chart in the team's colours. kind: 'column', 'bar', 'line', 'stacked' (stacked columns) or 'pie'.

    Column, bar and stacked charts start the value axis at zero (zero_based=True); a cut axis exaggerates
    differences. Turn it off only on purpose, for example for a line chart of rates.
    highlight: positions of categories to draw in the highlight colour (single-series column/bar charts),
    for example the month the slide title talks about. No chart title unless `title` is given: the slide
    title already says what the chart shows.
    """
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    from pptx.util import Inches, Pt

    kinds = {"column": XL_CHART_TYPE.COLUMN_CLUSTERED, "bar": XL_CHART_TYPE.BAR_CLUSTERED,
             "line": XL_CHART_TYPE.LINE_MARKERS, "stacked": XL_CHART_TYPE.COLUMN_STACKED, "pie": XL_CHART_TYPE.PIE}
    data = CategoryChartData(number_format=number_format)
    data.categories = list(categories)
    for name, values in series.items():
        data.add_series(name, list(values))
    holder = placeholder(slide, 13)
    if holder is not None and "CHART" in str(holder.placeholder_format.type):
        frame = holder.insert_chart(kinds[kind], data)
    else:
        left, top, width, height = area or (Inches(0.6), Inches(1.45), Inches(12.133), Inches(5.2))
        frame = slide.shapes.add_chart(kinds[kind], left, top, width, height, data)
    chart_obj = frame.chart
    th = theme()
    palette = th.get("series") or ["#1F2A44", "#0F766E", "#D97706", "#3B6E8F", "#9CA3AF", "#B42318"]
    colors = th.get("colors", {})
    chart_obj.font.size = Pt(11)
    chart_obj.font.color.rgb = _rgb(colors.get("text", "#333F48"))
    chart_obj.has_title = bool(title)
    if title:
        chart_obj.chart_title.text_frame.text = title
    chart_obj.has_legend = len(series) > 1 or kind == "pie"
    if chart_obj.has_legend:
        chart_obj.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart_obj.legend.include_in_layout = False
    plot = chart_obj.plots[0]
    if kind == "pie":
        for i, point in enumerate(plot.series[0].points):
            point.format.fill.solid()
            point.format.fill.fore_color.rgb = _rgb(palette[i % len(palette)])
    else:
        for i, s in enumerate(plot.series):
            color = _rgb(palette[i % len(palette)])
            if kind == "line":
                s.format.line.color.rgb = color
                s.format.line.width = Pt(2.25)
                s.marker.format.fill.solid()
                s.marker.format.fill.fore_color.rgb = color
                s.marker.format.line.color.rgb = color
            else:
                s.format.fill.solid()
                s.format.fill.fore_color.rgb = color
        if highlight and kind in ("column", "bar") and len(plot.series) == 1:
            accent = _rgb(colors.get("highlight", "#D97706"))
            for i in highlight:
                point = plot.series[0].points[i]
                point.format.fill.solid()
                point.format.fill.fore_color.rgb = accent
        if kind != "line":
            plot.gap_width = 60
        value_axis = chart_obj.value_axis
        if zero_based and kind in ("column", "bar", "stacked"):
            value_axis.minimum_scale = 0
        value_axis.has_major_gridlines = True
        value_axis.major_gridlines.format.line.color.rgb = _rgb(colors.get("grid", "#E5E7EB"))
        value_axis.format.line.fill.background()
        value_axis.tick_labels.number_format = number_format
        value_axis.tick_labels.number_format_is_linked = False
        chart_obj.category_axis.format.line.color.rgb = _rgb(colors.get("grid", "#E5E7EB"))
        if kind == "bar":
            chart_obj.category_axis.reverse_order = True  # read top to bottom in the order given
    if data_labels:
        plot.has_data_labels = True
        plot.data_labels.number_format = number_format
        plot.data_labels.number_format_is_linked = False
        plot.data_labels.font.size = Pt(10)
    return frame


def render(deck_path: str | Path, out_dir: str | Path, width: int = 1600) -> list[Path]:
    """Export each slide as PNG for a visual check (Windows with PowerPoint installed). Returns the images."""
    deck_path, out_dir = Path(deck_path).resolve(), Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":
        raise RuntimeError("Slide rendering needs PowerPoint on Windows; open the deck to check it visually.")
    height = int(width * 9 / 16)
    deck_ps, out_ps = str(deck_path).replace("'", "''"), str(out_dir).replace("'", "''")
    script = (
        "$ppt = New-Object -ComObject PowerPoint.Application; "
        f"$p = $ppt.Presentations.Open('{deck_ps}', $true, $false, $false); "
        "foreach ($s in $p.Slides) { "
        f"$s.Export(('{out_ps}\\slide{{0:D2}}.png' -f $s.SlideIndex), 'PNG', {width}, {height}) }}; "
        "$p.Close(); $ppt.Quit()"
    )
    result = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Rendering failed: {result.stderr.strip() or result.stdout.strip()}")
    return sorted(out_dir.glob("slide*.png"))


# ── Workbooks ───────────────────────────────────────────────────────────────────────────────────────
def recalculate(path: str | Path) -> Path:
    """Open the workbook in Excel, recalculate every formula and save, so formula results are stored
    (openpyxl can't calculate). Windows with Excel installed; elsewhere, open and save it in Excel by hand."""
    path = Path(path).resolve()
    if sys.platform != "win32":
        raise RuntimeError("Recalculating needs Excel on Windows: open the workbook in Excel and save it.")
    target = str(path).replace("'", "''")
    script = (
        "$x = New-Object -ComObject Excel.Application; $x.DisplayAlerts = $false; "
        f"$w = $x.Workbooks.Open('{target}'); $x.CalculateFull(); $w.Save(); $w.Close(); $x.Quit()"
    )
    result = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Recalculating failed: {result.stderr.strip() or result.stdout.strip()}")
    return path


def formula_errors(path: str | Path) -> list[tuple[str, str, str]]:
    """(sheet, cell, error) for every saved formula result that is an Excel error (#REF!, #DIV/0!, …)."""
    from openpyxl import load_workbook

    wb = load_workbook(path, data_only=True)
    errors = {"#REF!", "#NAME?", "#DIV/0!", "#VALUE!", "#N/A", "#NUM!", "#NULL!", "#SPILL!", "#CALC!"}
    return [(ws.title, c.coordinate, c.value) for ws in wb for row in ws.iter_rows() for c in row
            if isinstance(c.value, str) and c.value in errors]
def open_workbook(path: str | Path | None = None, root: str | Path | None = None):
    """Open the team's workbook template with openpyxl, ready to fill and save as a new .xlsx.

    The StoryLens cell styles (SL Header, SL Rate, …) are added when the template lacks them (company
    templates), so build scripts work the same on any template.
    """
    from openpyxl import load_workbook

    path = Path(path) if path else template_path("workbook", root)
    wb = load_workbook(path)
    wb.template = False
    ensure_styles(wb)
    return wb


SL_STYLES = ("SL Header", "SL Title", "SL Note", "SL Text", "SL Amount", "SL Amount 2dp", "SL Rate", "SL Count",
             "SL Date")


def ensure_styles(wb) -> list[str]:
    """Add missing StoryLens named styles. SL Header copies the template's own header look (the first bold
    cell with a solid fill near the top of a sheet); the others use the template's font. Returns what was added."""
    from copy import copy

    from openpyxl.styles import Alignment, Font, NamedStyle, PatternFill

    existing = {s if isinstance(s, str) else s.name for s in wb.named_styles}
    missing = [name for name in SL_STYLES if name not in existing]
    if not missing:
        return []
    header = next((c for ws in wb for row in ws.iter_rows(min_row=1, max_row=10) for c in row
                   if c.fill is not None and c.fill.fill_type == "solid" and c.font is not None and c.font.b), None)
    sample = next((c for ws in wb for row in ws.iter_rows(min_row=1, max_row=10) for c in row if c.value), None)
    colors = theme().get("colors", {})
    font_name = (sample.font.name if sample is not None and sample.font is not None else None) or \
        (theme().get("fonts") or {}).get("body", "Arial")

    def hexc(key: str, default: str) -> str:
        return "FF" + colors.get(key, default).lstrip("#").upper()

    specs = {
        "SL Header": dict(font=copy(header.font) if header is not None else Font(name=font_name, bold=True, color="FFFFFFFF"),
                          fill=copy(header.fill) if header is not None else PatternFill("solid", fgColor=hexc("primary", "#1F2A44")),
                          alignment=Alignment(vertical="center", wrap_text=True)),
        "SL Title": dict(font=Font(name=font_name, bold=True, size=14)),
        "SL Note": dict(font=Font(name=font_name, italic=True, size=9, color=hexc("muted", "#9CA3AF"))),
        "SL Text": dict(font=Font(name=font_name)),
        "SL Amount": dict(font=Font(name=font_name), number_format="#,##0"),
        "SL Amount 2dp": dict(font=Font(name=font_name), number_format="#,##0.00"),
        "SL Rate": dict(font=Font(name=font_name), number_format="0.0%"),
        "SL Count": dict(font=Font(name=font_name), number_format="#,##0"),
        "SL Date": dict(font=Font(name=font_name), number_format="yyyy-mm-dd"),
    }
    for name in missing:
        style = NamedStyle(name=name)
        for attr, value in specs[name].items():
            setattr(style, attr, value)
        wb.add_named_style(style)
    return missing

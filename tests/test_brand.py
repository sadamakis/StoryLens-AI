from __future__ import annotations

import zipfile

import pytest
import yaml

from conftest import ROOT, render, run_cli

pptx = pytest.importorskip("pptx")
openpyxl = pytest.importorskip("openpyxl")

from storylens import office  # noqa: E402

BRAND = ROOT / "template" / ".storylens" / "brand"
LAYOUTS = ["Title", "Section", "Title and Content", "Two Columns", "Comparison", "Chart", "Table", "Key Numbers",
           "Title Only", "Closing", "Blank"]


def test_default_templates_are_neutral_and_complete():
    prs = office.open_deck(BRAND / "deck.potx")
    assert office.layout_names(prs) == LAYOUTS
    assert len(prs.slides) == 0
    assert prs.core_properties.author == "StoryLens"

    wb = openpyxl.load_workbook(BRAND / "workbook.xlsx")
    assert wb.sheetnames == ["README", "Parameters", "SQL", "Raw_Data", "Calc", "Report"]
    assert {"PeriodStart", "PeriodEnd"} <= set(wb.defined_names)
    assert wb["Report"]["B5"].value == "=Calc!B2"
    assert wb.properties.creator == "StoryLens"
    for name in ("deck.potx", "workbook.xlsx"):
        with zipfile.ZipFile(BRAND / name) as archive:
            app = archive.read("docProps/app.xml").decode("utf-8")
        assert "<Company>" not in app or "<Company></Company>" in app or "<Company/>" in app, name

    theme = yaml.safe_load((BRAND / "theme.yaml").read_text(encoding="utf-8"))
    assert theme["deck"] == "deck.potx" and theme["workbook"] == "workbook.xlsx"


def test_brand_commands_and_office_helpers(template_src, tmp_path, home, no_git_index_sync):
    repo = render(template_src, tmp_path / "team", output_excel=False)
    assert run_cli(repo, home, "scaffold").returncode == 0
    assert (repo / "brand" / "deck.potx").is_file() and not (repo / "brand" / "workbook.xlsx").exists()
    status = run_cli(repo, home, "brand", "status").stdout
    assert "brand/deck.potx (neutral StoryLens template)" in status and "Excel: not used" in status

    company = tmp_path / "Company.pptx"
    pptx.Presentation().save(company)
    used = run_cli(repo, home, "brand", "use", "--deck", str(company))
    assert used.returncode == 0, used.stderr
    assert (repo / "brand" / "deck.pptx").is_file() and not (repo / "brand" / "deck.potx").exists()
    assert yaml.safe_load((repo / "brand" / "theme.yaml").read_text(encoding="utf-8"))["deck"] == "deck.pptx"
    assert "team's own template" in run_cli(repo, home, "brand", "status").stdout
    assert run_cli(repo, home, "scaffold").returncode == 0
    assert not (repo / "brand" / "deck.potx").exists(), "scaffold must not bring back the neutral deck"

    fake = tmp_path / "old.potx"
    fake.write_text("not a presentation", encoding="utf-8")
    rejected = run_cli(repo, home, "brand", "use", "--deck", str(fake))
    assert rejected.returncode == 1 and "not a valid PowerPoint file" in rejected.stderr
    assert (repo / "brand" / "deck.pptx").is_file(), "a rejected file must not replace the current template"

    assert run_cli(repo, home, "brand", "reset", "--deck").returncode == 0
    assert (repo / "brand" / "deck.potx").read_bytes() == (BRAND / "deck.potx").read_bytes()
    assert not (repo / "brand" / "deck.pptx").exists()

    # A company deck with the standard Office layout names: map, then build with StoryLens names.
    assert run_cli(repo, home, "brand", "use", "--deck", str(company)).returncode == 0
    report = run_cli(repo, home, "brand", "layouts").stdout
    assert "Key Numbers        -> Title Only (suggested)" in report and "Section            -> Section Header" in report
    assert run_cli(repo, home, "brand", "layouts", "--write").returncode == 0
    mapping = yaml.safe_load((repo / "brand" / "theme.yaml").read_text(encoding="utf-8"))["layouts"]
    assert mapping["Key Numbers"] == "Title Only" and mapping["Title"] == "Title Slide"
    prs = office.open_deck(root=repo)
    s = office.add_slide(prs, "Key Numbers", "Win rate recovered")
    office.key_numbers(s, [("31.2%", "Win rate"), ("400", "Deals")], "Driven by the West region")
    texts = [sh.text_frame.text for sh in s.shapes if sh.has_text_frame]
    assert {"31.2%", "Win rate", "400", "Deals", "Driven by the West region"} <= set(texts)
    assert "layout mapping was removed" in run_cli(repo, home, "brand", "reset", "--deck").stdout
    assert "layouts" not in yaml.safe_load((repo / "brand" / "theme.yaml").read_text(encoding="utf-8"))

    prs = office.open_deck(root=repo)
    office.add_slide(prs, "Title", "Pipeline review")
    s = office.add_slide(prs, "Key Numbers", "Win rate recovered")
    office.key_numbers(s, [("31.2%", "Win rate")], "Driven by the West region")
    assert office.placeholder(s, 15) is None and office.placeholder(s, 14).text == "31.2%"
    s = office.add_slide(prs, "Chart", "Win rate by month")
    frame = office.chart(s, "column", ["Oct", "Nov"], {"Win rate": [0.31, 0.312]}, number_format="0.0%", highlight=[1])
    assert not frame.chart.has_title
    assert str(frame.chart.plots[0].series[0].points[1].format.fill.fore_color.rgb) == "D97706"
    office.source(s, "Source: Report tab")
    s = office.add_slide(prs, "Table", "Regions vs plan")
    table = office.table(s, ["Region", "vs plan"], [["West", "-4.6%"], ["Total", "-5.4%"]], total=True).table
    assert table.cell(2, 0).text_frame.paragraphs[0].runs[0].font.bold
    office.bullets(office.body(office.add_slide(prs, "Title and Content", "Next steps")), ["One", ("Two", 1)])
    out = tmp_path / "deck.pptx"
    prs.save(out)
    assert len(pptx.Presentation(out).slides) == 5
    s = office.add_slide(prs, "Chart", "Bars read top to bottom")
    assert office.chart(s, "bar", ["A", "B"], {"x": [1, 2]}).chart.category_axis.reverse_order

    book = tmp_path / "book.xlsx"
    wb = office.open_workbook(BRAND / "workbook.xlsx")
    wb["Calc"]["B3"] = "#DIV/0!"  # what a saved formula error looks like to openpyxl
    wb.save(book)
    assert office.formula_errors(book) == [("Calc", "B3", "#DIV/0!")]

    # A company workbook without StoryLens styles gets them, with the header copied from its own header cells.
    from openpyxl.styles import Font, PatternFill

    company_book = tmp_path / "company.xlsx"
    cwb = openpyxl.Workbook()
    cwb.active["A1"] = "Title"
    cwb.active["A3"] = "Header"
    cwb.active["A3"].font, cwb.active["A3"].fill = Font(bold=True, color="FFFFFFFF"), PatternFill("solid", fgColor="FF123456")
    cwb.save(company_book)
    styled = office.open_workbook(company_book)
    names = {s if isinstance(s, str) else s.name for s in styled.named_styles}
    assert set(office.SL_STYLES) <= names
    header = styled._named_styles["SL Header"]
    assert header.fill.fgColor.rgb == "FF123456"

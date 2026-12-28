---
name: deck
description: How to build an executive PowerPoint deck from the team's template in brand/, with storylens.office.
---

# Building a deck

## Contents

- Where the template is
- Story rules
- Layouts
- Building with `storylens.office`
- Checking the result

## Where the template is

| File | What it is |
|---|---|
| `brand/deck.potx` (or `.pptx`) | The team's PowerPoint template. Starts as the neutral StoryLens template; the team can swap in its company template with `storylens brand use --deck <file>`. |
| `brand/theme.yaml` | Colours (`colors`, `series`) and fonts used for charts and tables. |

Always start from this file; never from a blank deck or a copy saved in a project folder. Run
`storylens brand status` if you are unsure which template the team uses.

## Story rules

- **The title states the takeaway**, not the topic: "Win rate recovered to 31.2% in November", not
  "Win rate".
- **One message per slide.** If a slide needs two titles, it is two slides.
- **Numbers come from the saved workbook** (its Report tab), or from a query result already tied to its
  golden metric. Never type numbers by hand or recompute them in the deck script.
- **Every data slide has a source line** with the source and the data-as-of date (`office.source`).
- Business labels only: no table names, column names or internal codes on slides.
- Amounts formatted (thousands separators, currency where known); rates with one decimal.
- Red (`colors.negative`) only for declines and alerts. Column and bar charts start at zero.
- Changes: show the sign (+1.5 pts, −2.0%), and write "flat" when the change rounds to zero at the display
  precision (never "-0.0"). Say "pts" for percentage-point changes in rates.
- Charts: no chart title (the slide title says it); highlight the one bar the title talks about
  (`highlight=[index]`); data labels only when there are few points. Bar charts list categories top to
  bottom in the order given.
- Cover and section titles: one line. Company covers are narrower than they look; render and shorten
  any title that wraps into the subtitle.
- Tables: only the rows and columns that support the title; details belong in the workbook or an appendix.

## Layouts

The neutral template has these layouts. A company template usually names them differently: the team maps
StoryLens names to its layouts in `brand/theme.yaml` under `layouts:` (`storylens brand layouts` suggests a
mapping, `--write` saves it), and `office.add_slide` follows the mapping. Without a Key Numbers layout,
`office.key_numbers` draws the numbers as text boxes; charts and tables use the body area.

| Layout | Use for | Placeholders (idx) |
|---|---|---|
| Title | First slide: deck title, subtitle (audience, date) | title, subtitle (1) |
| Section | Divider between parts | title |
| Title and Content | Bullets or one visual | title, body |
| Two Columns | Two lists side by side | title, two bodies |
| Comparison | Before vs after, option A vs B | title, two headings, two bodies |
| Chart | One chart | title, chart area (13) |
| Table | One table | title, table area (13) |
| Key Numbers | Up to three headline numbers and a takeaway | title, numbers (14–16), labels (18–20), takeaway (17) |
| Title Only | Custom visuals | title |
| Closing | Next steps, questions | title, subtitle |
| Blank | Full-page images | none |

## Building with `storylens.office`

Write a build script in the project's `build/` folder and run it with the repo's Python shortcut:
`.storylens-local\python.cmd build\make_deck.py` on Windows, `.storylens-local/python build/make_deck.py`
on macOS/Linux. The script reads values from the saved workbook with `data_only=True`; the workbook must
have been opened and saved in Excel so its formula results are stored (see the workbook skill).

```python
from openpyxl import load_workbook
from storylens import office

report = load_workbook("Pipeline review 20261201.xlsx", data_only=True)["Report"]
win_rate = report["B6"].value
if win_rate is None:
    raise SystemExit("No saved values: open the workbook in Excel, save it, then run this again.")

prs = office.open_deck()  # brand/deck.* ; example slides in a company template are removed
s = office.add_slide(prs, "Title", "Pipeline review")
office.placeholder(s, 1).text = "Sales leadership · December 2026"

s = office.add_slide(prs, "Key Numbers", f"Win rate recovered to {win_rate:.1%} in November")
office.key_numbers(s, [(f"{win_rate:.1%}", "Win rate, Nov 2026")], "Recovery came from the West region.")
office.source(s, "Source: Report tab, Pipeline review 20261201.xlsx · data as of 2026-12-01")

s = office.add_slide(prs, "Chart", "September was the only month below 28%")
office.chart(s, "column", ["Sep", "Oct", "Nov"], {"Win rate": [0.26, 0.31, win_rate]},
             number_format="0.0%", data_labels=True)
office.source(s, "Source: Report tab · won ÷ (won + lost), by count")

s = office.add_slide(prs, "Table", "All three regions are behind plan")
office.table(s, ["Region", "Bookings", "vs plan"],
             [["West", "1,240,000", "-4.6%"], ["East", "980,000", "-6.7%"], ["Total", "2,220,000", "-5.5%"]],
             align=["l", "r", "r"], total=True)
office.source(s, "Source: Report tab · bookings in USD")

prs.save("Pipeline review 20261201.pptx")
```

(The example's literal chart and table values stand in for values read from the Report tab.)

Helpers: `add_slide`, `placeholder(slide, idx)`, `body(slide)`, `bullets(target, items)` (an item can be
`(text, level)` for sub-points), `key_numbers`, `chart` (`column`, `bar`, `line`, `stacked`, `pie`;
`highlight=`, `title=`), `table` (hairline style; `total=True` for a bold total row), `source`, `theme()`,
`render`; for workbooks `recalculate` and `formula_errors`.

If `pptx` or `openpyxl` can't be imported, ask the user to run `storylens update` or
`pip install -e "tools/storylens[office]"` in the team's environment, and report that the deck wasn't built.

## Checking the result

1. Render the slides and look at every image: `office.render("Pipeline review 20261201.pptx", "build/render")`
   (Windows with PowerPoint installed). Elsewhere, ask the user to open the deck and check it.
2. Check: no text overflowing or overlapping, no empty placeholders ("Click to add…"), titles are
   takeaways, every data slide has a source line, numbers match the workbook.
3. Fix and render again until it is clean, then delete the render folder.

---
name: workbook
description: How to build a reproducible Excel workbook from the team's template in brand/, where every number is an Excel formula.
---

# Building a workbook

## Contents

- Where the template is
- The refresh contract
- Tabs (layers)
- Formula rules
- Building with `storylens.office`
- Checking the result

## Where the template is

| File | What it is |
|---|---|
| `brand/workbook.xlsx` (or `.xltx`) | The team's Excel template. Starts as the neutral StoryLens template; the team can swap in its company template with `storylens brand use --workbook <file>`. |
| `brand/theme.yaml` | Colours and fonts, if you need them for charts. |

Always start from this file; never from a blank workbook or a copy saved in a project folder.

## The refresh contract

Someone without Python must be able to refresh the workbook: copy the SQL from the SQL tab → run it in
their own database tool → paste the result into the `Raw_` tab → every formula, chart and headline updates.
Python may **write** formulas and paste query output, but must never compute a number that appears in the
workbook. A different row count must still work.

## Tabs (layers)

| Tab | Holds | Rules |
|---|---|---|
| `README` | Title, asked by, data as of, how to refresh, layers | Replace every `<placeholder>` in column B |
| `Parameters` | Period start/end and other inputs | Named ranges (`PeriodStart`, `PeriodEnd`); formulas use the names |
| `SQL` | One row per query: id, connection, Raw tab, exact SQL (column D) | The exact text that was run, never a summary |
| `Raw_<name>` | Query output pasted as-is from A1, headers in row 1 | No edits, no formulas, no sorting |
| `Input_<name>` | Data from outside the database, values as received | Cite the source and date above the table |
| `Calc` / `Calc_<name>` | Excel formulas over Raw, Input and Parameters | No typed numbers except true constants, labelled |
| `Report` | What people read, and the source for deck numbers | Formulas pointing at Calc only |

The neutral template has one `Raw_Data` tab. For more queries, add `Raw_<name>` tabs with the same header
style. If a company template lacks some of these tabs, add them with these names and the template's header
style.

## Formula rules

- Dynamic ranges: whole columns (`Raw_Data!C:C`) or `COUNTA`-based sizes, so a longer or shorter paste
  still works. Never hard-code the last row.
- Prefer `SUMIFS`, `COUNTIFS`, `AVERAGEIFS` and `INDEX`/`MATCH` over helper columns in Raw tabs.
- Rates: guard divisions (`=IFERROR(B3/(B3+B4),"")`); rates use one decimal.
- Use the template's styles: `SL Header`, `SL Title`, `SL Text`, `SL Note`, `SL Amount`, `SL Amount 2dp`,
  `SL Rate`, `SL Count`, `SL Date`. A company template may have its own; reuse them.
- Every tab has a header row in the header style, including SQL and Raw tabs.
- openpyxl does not update formulas when a tab is renamed. If you rename `Raw_Data`, rewrite every formula
  and SQL-tab cell that names it.

## Building with `storylens.office`

Write a build script in the project's `build/` folder and run it with the repo's Python shortcut:
`.storylens-local\python.cmd build\make_workbook.py` on Windows, `.storylens-local/python
build/make_workbook.py` on macOS/Linux.

```python
import csv
from storylens import office

wb = office.open_workbook()  # brand/workbook.* , ready to save as a new .xlsx

sql = wb["SQL"]
sql["A2"], sql["B2"], sql["C2"] = "q01", "warehouse", "Raw_Data"
sql["D2"] = open("sql/q01_opportunities.sql", encoding="utf-8").read()

raw = wb["Raw_Data"]
with open("data/q01_opportunities.csv", newline="", encoding="utf-8") as f:   # query output, as-is
    for r, row in enumerate(csv.reader(f), start=1):
        for c, value in enumerate(row, start=1):
            raw.cell(row=r, column=c, value=value)

calc = wb["Calc"]
rows = [("Won", '=COUNTIFS(Raw_Data!C:C,"Closed Won")', "SL Count", "Stage = Closed Won"),
        ("Lost", '=COUNTIFS(Raw_Data!C:C,"Closed Lost")', "SL Count", "Stage = Closed Lost"),
        ("Win rate", '=IFERROR(B3/(B3+B4),"")', "SL Rate", "Won ÷ (won + lost), by count")]
for i, (label, formula, style, note) in enumerate(rows, start=3):
    calc.cell(row=i, column=1, value=label).style = "SL Text"
    calc.cell(row=i, column=2, value=formula).style = style
    calc.cell(row=i, column=3, value=note).style = "SL Note"

report = wb["Report"]
report["A1"] = "Pipeline review, November 2026"
report["A6"], report["B6"] = "Win rate", "=Calc!B5"
report["A6"].style, report["B6"].style = "SL Text", "SL Rate"
wb.save("Pipeline review 20261201.xlsx")
```

Values pasted from CSV are text; convert numbers and dates to numbers before writing them, or Excel
formulas will not sum them. openpyxl writes formulas but cannot calculate them: after saving, run
`office.recalculate(path)` (Windows with Excel; elsewhere ask the user to open and save the workbook in
Excel), then `office.formula_errors(path)` must return an empty list before a deck script reads values
(`data_only=True`).

## Checking the result

1. Open the workbook in Excel (or ask the user to): no `#REF!`, `#NAME?`, `#DIV/0!` or `#VALUE!`.
2. Paste a smaller or larger result into the Raw tab (or delete some rows): the Report still updates.
3. Report numbers tie to the canonical query's golden metrics, when there are any.
4. The README tab has no `<placeholder>` left.

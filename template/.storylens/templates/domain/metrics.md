# [[DOMAIN_NAME]] — metric definitions

> One entry per metric. If a metric has a canonical query with golden metrics, link it.

## <Metric name>
- **Formula:** <numerator> ÷ <denominator>
- **Numerator:** <exact definition and filters>
- **Denominator:** <exact definition and filters>
- **Grain and period:** <e.g. monthly, as of month-end>
- **Segments:** <standard breakdowns>
- **Display:** <e.g. percentage with 1 decimal; amounts in $ with thousands separators>
- **Golden numbers:** <value as published> · <period> · <where published, YYYY-MM-DD> · <tier> — or
  `Missing` (owner: <name>) when nothing has been published yet. Once the metric has a canonical query,
  keep golden numbers only there and write "see canonical query", so the two can't disagree.
- **Canonical query:** <link, or "pending: no SQL yet">

## Display standards
- Amounts: <e.g. $1,234,567 or $1.2M in executive summaries>
- Rates: <e.g. 12.3%>
- Counts: <e.g. 1,234>
- Business labels: <translate internal codes to plain labels in executive output>

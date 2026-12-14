"""
Build index.html from data/cds_admissions.json.

Charts are drawn here as static SVG, so the page works with JavaScript turned
off, every number is real HTML text, and search engines, screen readers and AI
tools read the same content a sighted visitor sees.

Usage:
    python build_page.py [data/cds_admissions.json] [index.html]
"""

import json
import sys
from html import escape
from pathlib import Path

SITE_URL = "https://b7israel-lwamba.github.io/vanderbilt-common-data-set/"
REPO_URL = "https://github.com/B7ISRAEL-LWAMBA/vanderbilt-common-data-set"

# Chart geometry (SVG viewBox units)
W, H = 720, 320
M = dict(top=24, right=120, bottom=40, left=64)
PW, PH = W - M["left"] - M["right"], H - M["top"] - M["bottom"]


def fmt_int(n):
    return f"{int(n):,}"


def fmt_pct(x, digits=1):
    return f"{x * 100:.{digits}f}%"


def nice_max(v, step):
    return step * (int(v / step) + 1)


def x_pos(i, n, band=False):
    if band:
        return M["left"] + PW * (i + 0.5) / n
    return M["left"] + PW * i / (n - 1)


def y_pos(v, vmax):
    return M["top"] + PH * (1 - v / vmax)


def axis(labels, vmax, ticks, tick_fmt, band=False):
    """Recessive grid, y tick labels and x labels."""
    parts = []
    for t in ticks:
        y = y_pos(t, vmax)
        parts.append(f'<line class="grid" x1="{M["left"]}" x2="{M["left"] + PW}" y1="{y:.1f}" y2="{y:.1f}"/>')
        parts.append(f'<text class="tick" x="{M["left"] - 8}" y="{y + 4:.1f}" text-anchor="end">{tick_fmt(t)}</text>')
    n = len(labels)
    for i, lab in enumerate(labels):
        x = x_pos(i, n, band)
        parts.append(f'<text class="tick" x="{x:.1f}" y="{H - M["bottom"] + 20}" text-anchor="middle">{lab}</text>')
    parts.append(f'<line class="baseline" x1="{M["left"]}" x2="{M["left"] + PW}" y1="{M["top"] + PH}" y2="{M["top"] + PH}"/>')
    return "\n".join(parts)


def bar_chart(labels, values, vmax, ticks, series_cls, tip):
    n = len(values)
    bw = PW / n * 0.62
    parts = [axis(labels, vmax, ticks, lambda t: f"{int(t / 1000)}k" if t else "0", band=True)]
    for i, v in enumerate(values):
        x = x_pos(i, n, True) - bw / 2
        y = y_pos(v, vmax)
        h = M["top"] + PH - y
        r = 4
        # rounded top corners, square at the baseline
        d = (f"M{x:.1f},{y + h:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} "
             f"H{x + bw - r:.1f} Q{x + bw:.1f},{y:.1f} {x + bw:.1f},{y + r:.1f} V{y + h:.1f} Z")
        parts.append(f'<g class="mark"><title>{escape(tip(i))}</title>'
                     f'<rect class="hit" x="{x - 4:.1f}" y="{M["top"]}" width="{bw + 8:.1f}" height="{PH}"/>'
                     f'<path class="{series_cls}" d="{d}"/></g>')
    # label first and last bars only
    for i in (0, n - 1):
        parts.append(f'<text class="val" x="{x_pos(i, n, True):.1f}" y="{y_pos(values[i], vmax) - 8:.1f}" '
                     f'text-anchor="middle">{fmt_int(values[i])}</text>')
    return "\n".join(parts)


def line_chart(labels, series, vmax, ticks, tick_fmt, val_fmt, tip):
    """series: list of (name, css_class, values). Direct-labeled at the line ends."""
    n = len(labels)
    parts = [axis(labels, vmax, ticks, tick_fmt)]
    end_labels = []
    for name, cls, vals in series:
        pts = " ".join(f"{x_pos(i, n):.1f},{y_pos(v, vmax):.1f}" for i, v in enumerate(vals))
        parts.append(f'<polyline class="line {cls}" points="{pts}"/>')
        for i, v in enumerate(vals):
            parts.append(f'<circle class="dot {cls}" cx="{x_pos(i, n):.1f}" cy="{y_pos(v, vmax):.1f}" r="4"/>')
        end_labels.append([y_pos(vals[-1], vmax), name, val_fmt(vals[-1]), cls, vals[0]])
        parts.append(f'<text class="val" x="{x_pos(0, n) + 6:.1f}" y="{y_pos(vals[0], vmax) - 10:.1f}" '
                     f'text-anchor="start">{val_fmt(vals[0])}</text>')
    # keep end labels at least 30 units apart
    end_labels.sort()
    for k in range(1, len(end_labels)):
        if end_labels[k][0] - end_labels[k - 1][0] < 30:
            end_labels[k][0] = end_labels[k - 1][0] + 30
    for y, name, v, cls, _ in end_labels:
        x = x_pos(n - 1, n) + 12
        parts.append(f'<text class="end" x="{x:.1f}" y="{y - 2:.1f}">{escape(name)}</text>'
                     f'<text class="endval" x="{x:.1f}" y="{y + 14:.1f}">{v}</text>')
    # one hover column per year, describing every series
    for i in range(n):
        x0 = M["left"] + PW * (i - 0.5) / (n - 1)
        parts.append(f'<g class="mark"><title>{escape(tip(i))}</title>'
                     f'<rect class="hit" x="{max(x0, M["left"] - 10):.1f}" y="{M["top"]}" width="{PW / (n - 1):.1f}" height="{PH}"/></g>')
    return "\n".join(parts)


def svg(chart_id, title, desc, body):
    return (f'<svg viewBox="0 0 {W} {H}" role="img" aria-labelledby="{chart_id}-t {chart_id}-d" '
            f'xmlns="http://www.w3.org/2000/svg">'
            f'<title id="{chart_id}-t">{escape(title)}</title><desc id="{chart_id}-d">{escape(desc)}</desc>'
            f'{body}</svg>')


def table(caption, headers, rows):
    head = "".join(f'<th scope="col">{h}</th>' for h in headers)
    body = "".join("<tr>" + f'<th scope="row">{r[0]}</th>' + "".join(f"<td>{c}</td>" for c in r[1:]) + "</tr>"
                   for r in rows)
    return (f'<table><caption>{caption}</caption><thead><tr>{head}</tr></thead>'
            f'<tbody>{body}</tbody></table>')


def build(data):
    recs = data["records"]
    first, last = recs[0], recs[-1]
    falls = [f"’{str(r['fall'])[2:]}" for r in recs]  # short x labels: ’15 ... ’25
    years = [f"Fall {r['fall']}" for r in recs]

    app_growth = last["applied"] / first["applied"] - 1
    admit_change = last["admitted"] / first["admitted"] - 1
    span = f"fall {first['fall']} to fall {last['fall']}"

    # --- Chart 1: applications -------------------------------------------------
    c1_find = (f"Applications rose {fmt_pct(app_growth, 0)} from {span}, "
               f"from {fmt_int(first['applied'])} to {fmt_int(last['applied'])}.")
    c1 = svg("c1", "First-year applications to Vanderbilt by fall term", c1_find,
             bar_chart(falls, [r["applied"] for r in recs], 50000, range(0, 50001, 10000), "s1",
                       lambda i: f"{years[i]}: {fmt_int(recs[i]['applied'])} applicants"))
    t1 = table("Applications by fall term", ["Fall term", "Applicants", "Change from prior year"],
               [[years[i], fmt_int(r["applied"]),
                 "—" if i == 0 else f"{(r['applied'] / recs[i - 1]['applied'] - 1) * 100:+.1f}%"]
                for i, r in enumerate(recs)])

    # --- Chart 2: admit rate and yield ------------------------------------------
    c2_find = (f"The admit rate fell from {fmt_pct(first['admit_rate'])} to {fmt_pct(last['admit_rate'])}, "
               f"while yield, the share of admitted students who enroll, rose from "
               f"{fmt_pct(first['yield_rate'], 0)} to {fmt_pct(last['yield_rate'], 0)}.")
    c2 = svg("c2", "Admit rate and yield by fall term", c2_find,
             line_chart(falls, [("Yield", "s2", [r["yield_rate"] for r in recs]),
                                ("Admit rate", "s1", [r["admit_rate"] for r in recs])],
                        0.8, [0, 0.2, 0.4, 0.6, 0.8], lambda t: f"{int(t * 100)}%", lambda v: fmt_pct(v),
                        lambda i: f"{years[i]}: admit rate {fmt_pct(recs[i]['admit_rate'])}, "
                                  f"yield {fmt_pct(recs[i]['yield_rate'])}"))
    t2 = table("Admit rate and yield by fall term", ["Fall term", "Admit rate", "Yield"],
               [[years[i], fmt_pct(r["admit_rate"]), fmt_pct(r["yield_rate"])] for i, r in enumerate(recs)])

    # --- Chart 3: admitted vs enrolled ------------------------------------------
    c3_find = (f"Vanderbilt admitted {fmt_pct(-admit_change, 0)} fewer students in fall {last['fall']} than in "
               f"fall {first['fall']}, yet the entering class stayed near 1,600 because more admitted students enrolled.")
    c3 = svg("c3", "Admitted and enrolled first-year students by fall term", c3_find,
             line_chart(falls, [("Admitted", "s1", [r["admitted"] for r in recs]),
                                ("Enrolled", "s2", [r["enrolled"] for r in recs])],
                        5000, range(0, 5001, 1000), lambda t: f"{t:,}", fmt_int,
                        lambda i: f"{years[i]}: {fmt_int(recs[i]['admitted'])} admitted, "
                                  f"{fmt_int(recs[i]['enrolled'])} enrolled"))
    t3 = table("Admitted and enrolled students by fall term", ["Fall term", "Admitted", "Enrolled"],
               [[years[i], fmt_int(r["admitted"]), fmt_int(r["enrolled"])] for i, r in enumerate(recs)])

    jsonld = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": "Vanderbilt University first-year admissions, 2015–2025 (Common Data Set Section C1)",
        "description": "Applicants, admitted and enrolled first-time, first-year students at Vanderbilt University "
                       f"by fall term, {first['fall']}–{last['fall']}, extracted from the university's published "
                       "Common Data Sets, with admit rate and yield.",
        "url": SITE_URL,
        "isBasedOn": data["source"],
        "temporalCoverage": f"{first['fall']}/{last['fall']}",
        "spatialCoverage": "Vanderbilt University, Nashville, Tennessee",
        "variableMeasured": ["Applicants", "Admitted students", "Enrolled students", "Admit rate", "Yield"],
        "creator": {"@type": "Person", "name": "Israel Lwamba"},
        "distribution": [
            {"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": SITE_URL + "data/cds_admissions.csv"},
            {"@type": "DataDownload", "encodingFormat": "application/json",
             "contentUrl": SITE_URL + "data/cds_admissions.json"},
        ],
    }

    def figure(fid, heading, finding, chart, tbl, note=""):
        return f"""
  <section aria-labelledby="{fid}-h">
    <h2 id="{fid}-h">{heading}</h2>
    <figure>
      {chart}
      <figcaption>{finding}{note}</figcaption>
    </figure>
    <details>
      <summary>Show the data as a table</summary>
      {tbl}
    </details>
  </section>"""

    pandemic = next((r for r in recs if r["fall"] == 2020), None)
    c2_note = (f" Fall 2020, the first admissions cycle of the COVID-19 pandemic, is the exception: "
               f"the admit rate rose to {fmt_pct(pandemic['admit_rate'])}.") if pandemic else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Vanderbilt first-year admissions, {first['fall']}–{last['fall']} | Common Data Set, machine-readable</title>
<meta name="description" content="{escape(c1_find)} {escape(c2_find)} Data extracted from Vanderbilt's Common Data Sets, with CSV and JSON downloads.">
<link rel="alternate" type="text/csv" href="data/cds_admissions.csv" title="Admissions data (CSV)">
<link rel="alternate" type="application/json" href="data/cds_admissions.json" title="Admissions data (JSON)">
<script type="application/ld+json">
{json.dumps(jsonld, indent=2, ensure_ascii=False)}
</script>
<style>
  :root {{
    color-scheme: light;
    --surface: #ffffff; --page: #fbfaf7; --ink: #191919; --ink-2: #555555; --line: #dddddd; --grid: #ececec;
    --accent: #866d4b; --s1: #257de0; --s2: #f47230;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      color-scheme: dark;
      --surface: #191919; --page: #121212; --ink: #efefef; --ink-2: #a8a8a8; --line: #333333; --grid: #2a2a2a;
      --accent: #cfb991; --s1: #338ced; --s2: #e76624;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: var(--page); color: var(--ink); font-family: Georgia, "Times New Roman", serif; line-height: 1.6; }}
  main {{ max-width: 820px; margin: 0 auto; padding: 48px 24px 64px; }}
  .kicker {{ font: 600 .78rem/1.4 system-ui, sans-serif; letter-spacing: .08em; text-transform: uppercase; color: var(--accent); margin: 0 0 8px; }}
  h1 {{ font-size: 2.1rem; line-height: 1.2; margin: 0 0 12px; }}
  h2 {{ font-size: 1.3rem; margin: 0 0 12px; }}
  .lead {{ font-size: 1.15rem; color: var(--ink-2); margin: 0 0 28px; }}
  .stats {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 0 0 40px; padding: 0; list-style: none; }}
  .stats li {{ background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 14px 16px; }}
  .stats .num {{ display: block; font: 700 1.6rem/1.2 system-ui, sans-serif; }}
  .stats .lbl {{ display: block; font: .85rem/1.35 system-ui, sans-serif; color: var(--ink-2); margin-top: 4px; }}
  section {{ background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 24px; margin: 0 0 24px; }}
  figure {{ margin: 0; }}
  svg {{ width: 100%; height: auto; display: block; font-family: system-ui, sans-serif; }}
  figcaption {{ font-size: 1.02rem; margin-top: 12px; }}
  .grid {{ stroke: var(--grid); stroke-width: 1; }}
  .baseline {{ stroke: var(--ink-2); stroke-width: 1; }}
  .tick {{ fill: var(--ink-2); font-size: 12px; }}
  .val {{ fill: var(--ink); font-size: 12px; font-weight: 600; }}
  .end {{ fill: var(--ink); font-size: 13px; font-weight: 600; }}
  .endval {{ fill: var(--ink-2); font-size: 12px; }}
  path.s1 {{ fill: var(--s1); }}
  .line {{ fill: none; stroke-width: 2; stroke-linejoin: round; }}
  .line.s1 {{ stroke: var(--s1); }} .line.s2 {{ stroke: var(--s2); }}
  .dot {{ stroke: var(--surface); stroke-width: 2; }}
  .dot.s1 {{ fill: var(--s1); }} .dot.s2 {{ fill: var(--s2); }}
  .hit {{ fill: transparent; }}
  .mark:hover .hit {{ fill: var(--ink); fill-opacity: .05; }}
  details {{ margin-top: 14px; font-family: system-ui, sans-serif; font-size: .92rem; }}
  summary {{ cursor: pointer; color: var(--accent); font-weight: 600; }}
  table {{ border-collapse: collapse; width: 100%; margin-top: 10px; font-variant-numeric: tabular-nums; }}
  caption {{ text-align: left; font-weight: 600; padding-bottom: 6px; }}
  th, td {{ padding: 6px 10px; border-bottom: 1px solid var(--line); text-align: right; }}
  th:first-child {{ text-align: left; }}
  thead th {{ color: var(--ink-2); font-weight: 600; }}
  .prose {{ background: none; border: 0; padding: 0; }}
  .prose h2 {{ border-bottom: 1px solid var(--line); padding-bottom: 6px; margin-top: 36px; }}
  .downloads a {{ font-family: system-ui, sans-serif; font-weight: 600; }}
  a {{ color: var(--accent); }}
  a:focus-visible, summary:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
  footer {{ margin-top: 40px; font: .85rem/1.5 system-ui, sans-serif; color: var(--ink-2); border-top: 1px solid var(--line); padding-top: 16px; }}
  @media (max-width: 640px) {{ .stats {{ grid-template-columns: repeat(2, 1fr); }} h1 {{ font-size: 1.7rem; }} }}
</style>
</head>
<body>
<main>
  <p class="kicker">Proof of concept · Israel Lwamba</p>
  <h1>Vanderbilt admissions, {first['fall']}–{last['fall']}: half the admit rate, same class size</h1>
  <p class="lead">{c1_find} Over the same period the admit rate halved and the entering class held near 1,600 students.
  The figures come from Vanderbilt's published <a href="{data['source']}">Common Data Sets</a>, extracted from eleven spreadsheets into one dataset.</p>

  <ul class="stats" aria-label="Fall {last['fall']} at a glance">
    <li><span class="num">{fmt_int(last['applied'])}</span><span class="lbl">applicants, fall {last['fall']}</span></li>
    <li><span class="num">{fmt_pct(last['admit_rate'])}</span><span class="lbl">admit rate (was {fmt_pct(first['admit_rate'])} in {first['fall']})</span></li>
    <li><span class="num">{fmt_pct(last['yield_rate'], 0)}</span><span class="lbl">yield (was {fmt_pct(first['yield_rate'], 0)} in {first['fall']})</span></li>
    <li><span class="num">{fmt_int(last['enrolled'])}</span><span class="lbl">first-year students enrolled</span></li>
  </ul>
{figure("f1", "Applications", c1_find, c1, t1)}
{figure("f2", "Admit rate and yield", c2_find, c2, t2, c2_note)}
{figure("f3", "Admitted and enrolled students", c3_find, c3, t3)}

  <section class="prose" aria-labelledby="dl-h">
    <h2 id="dl-h">Get the data</h2>
    <p class="downloads"><a href="data/cds_admissions.csv" download>CSV</a> · <a href="data/cds_admissions.json">JSON</a> ·
    <a href="data/validation.md">Validation report</a> · <a href="{REPO_URL}">Code on GitHub</a></p>
    <p>One row per fall term: applicants, admitted and enrolled first-time, first-year students, admit rate (admitted ÷ applied) and yield (enrolled ÷ admitted), with the gender breakdown and the source file for each year.</p>

    <h2>How it was built</h2>
    <p>The Common Data Set template changed several times between 2015 and 2025, so the same number sits in a different place almost every year. One Python script reads all eleven files, finds the admissions rows by their wording rather than by cell position, sums the gender and full-time/part-time rows itself, and checks its totals against any total the file reports.</p>
    <ul>
      <li><strong>Three layouts.</strong> 2015–2024 list one figure per row; 2023–24 uses a grid with gender as columns; 2025–26 adds a machine-readable answer key beside the form, which the script uses as a cross-check.</li>
      <li><strong>Automated checks.</strong> In the four years that report their own totals, every extracted figure matches. The check also caught a bug in an early version of the parser, which missed 3 part-time students in 2023–24.</li>
      <li><strong>A source issue, flagged.</strong> The 2015–16 file reports 792 of 1,607 new students as part-time men and none as women; every other year is under 1% part-time. The total is consistent with other years, so the page uses it, but the gender split for that year is marked unreliable in the data.</li>
    </ul>

    <h2>Accessibility and machine-readability</h2>
    <p>Charts are static SVG with a title and description, each caption states the finding, and every chart has the same numbers as an HTML table that works without JavaScript. No value is shown only through color or a hover. The page carries schema.org <code>Dataset</code> markup pointing to the CSV and JSON files, so search engines and AI tools can find and cite the data.</p>
  </section>

  <footer>
    Built by <a href="https://www.linkedin.com/in/israel-lwamba">Israel Lwamba</a>, M.S. Data Science, Vanderbilt University.
    An independent student project, not an official Vanderbilt publication. Source: <a href="{data['source']}">Vanderbilt Common Data Sets</a>, Office of Data and Strategic Analytics.
  </footer>
</main>
</body>
</html>
"""


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/cds_admissions.json")
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("index.html")
    out.write_text(build(json.loads(src.read_text())), encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()

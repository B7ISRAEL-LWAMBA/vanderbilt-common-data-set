# Vanderbilt's Common Data Set, made machine-readable

**Live page:** https://b7israel-lwamba.github.io/vanderbilt-common-data-set/

Vanderbilt publishes its [Common Data Sets](https://www.vanderbilt.edu/data/public-data/common-data-sets/) as one spreadsheet per year. This proof of concept turns eleven of them (fall 2015 to fall 2025) into a single tidy dataset of first-year admissions (CDS Section C1) and an accessible page of charts built from it.

**What the data shows:** applications rose 53% (31,464 → 48,196), the admit rate fell from 11.7% to 5.4%, and yield rose from 44% to 63%, while the entering class held near 1,600 students.

## Files

| Path | What it is |
| --- | --- |
| `index.html` | The published page (generated; do not edit by hand) |
| `data/cds_admissions.csv` | One row per fall term: applicants, admitted, enrolled, admit rate, yield, gender breakdown, source file |
| `data/cds_admissions.json` | Same data with source and notes |
| `data/validation.md` | Every check the extraction ran, by year |
| `extract_cds.py` | Reads the raw CDS files and writes `data/` |
| `build_page.py` | Builds `index.html` from `data/cds_admissions.json` |
| `raw/` | The CDS spreadsheets as downloaded from Vanderbilt |

## Reproduce it

```bash
pip install -r requirements.txt
python extract_cds.py raw data      # raw spreadsheets -> data/
python build_page.py                # data/ -> index.html
```

To add a new year, download its file into `raw/` and run both commands.

## The messy parts

The CDS template changed several times, so the same number sits somewhere different almost every year:

- **Three layouts.** 2015–16 to 2024–25 list one figure per row ("Total first-time, first-year men who applied") with the value a few columns over. 2023–24 uses a grid with Men / Women / Another Gender as columns. 2025–26 says "males/females" and adds a machine-readable answer key (question codes C.116–C.118) to the right of the form.
- **Find by wording, not position.** The script matches rows by their text, takes a value only from the few cells beside its label (in 2025–26 a blank cell would otherwise pick up a number from the answer key), and sums the gender and full-/part-time rows itself.
- **Cross-check against reported totals.** Four files (2022–23 onward) state their own totals; every extracted figure matches. This check caught a bug in an early version of the parser, which missed 3 part-time students in 2023–24.
- **A source-data issue.** The 2015–16 file reports 792 of 1,607 new students as part-time men and zero women; every other year is under 1% part-time, so the values look shifted by a row. The total is consistent with other years and is used; `gender_split_reliable` is `false` for that year.

## Accessibility and machine-readability

- Charts are static SVG generated in Python, each with a `<title>` and `<desc>`, so the page needs no JavaScript.
- Every chart sits in a `<figure>` whose `<figcaption>` states the finding, and has the same numbers as an HTML table beside it.
- No value appears only through color or a hover; lines are labeled directly; colors are checked for color-blind separation; dark mode is supported.
- The page includes schema.org `Dataset` markup linking to the CSV and JSON, so search engines and AI tools can find and cite the data.

## Next steps

- Extend to the remaining 2001–2015 files (including the `.doc` years) and to other sections: enrollment (B), retention and graduation (B), cost (G), financial aid (H).
- Add the residency breakdown (in-state, out-of-state, international) reported from 2022–23.
- Run extraction automatically when a new CDS file is posted.

---

Independent student project by [Israel Lwamba](https://www.linkedin.com/in/israel-lwamba), M.S. Data Science, Vanderbilt University. Not an official Vanderbilt publication. Source data: Vanderbilt University Office of Data and Strategic Analytics.
